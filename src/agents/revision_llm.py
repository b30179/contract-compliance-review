"""版本对比大模型商业实质让步与新陷阱解读模块（按需调用 + 原文护栏校验）。"""
from __future__ import annotations

from html import escape
import re
import time
from typing import Any

import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


REVISION_LLM_DISCLAIMER = (
    "大模型二稿谈判损益解读已通过原文连续子串对齐与越权柔化护栏，仅作辅助参考、待人工最终确认；不构成正式法律效力认定。"
)

MAX_COMPARISON_BUDGET_CHARS = 16000
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|100[%％]|绝对违法|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高法律风险（待人工/法务复核）"

_STANCE_LABELS = {
    "neutral": "中立审查（平衡评估双方权利义务变动）",
    "party_a": "我方为甲方（重点审视供方免责扩大、交付延后及违约金下调风险）",
    "party_b": "我方为乙方（重点审视我方义务加重、赔付上限放开与验收付款收紧风险）",
}

REVISION_BUSINESS_SYSTEM_PROMPT = """你是资深商事合同谈判复盘与版本对比专家（Version-Diff Business & Risk Analyst）。
请只返回一个合法 JSON 对象，不要输出任何额外解释或 Markdown 文本。
你将收到同一合同旧版（左侧）与新版（右侧）的变动条款对照及立场视角，请客观解读二稿谈判后的商业得失与新潜藏风险：
1. overall_verdict：用 2–3 句话总结二稿整体谈判偏向及最关键的商业条件变化；
2. wins_for_us：对我方有利的实质改进（如删除绝对免责、修正错误法规引用、缩短账期等）；
3. commercial_concessions：商业条款数值、期限或义务边界的关键让步（例如总价款下调金额、交付时间推迟天数、质保期或违约金比例变化）；
4. new_hidden_risks：二稿虽表面消除了旧问题但可能新引入或仍潜藏的风险点；
5. next_round_talking_points：建议下一轮邮件或谈判沟通的具体回应要点（最多 4 条）。

严格约束：
- 若填写 before_excerpt，必须是左侧旧版原文中真实出现的连续子串；若为新版全新条款则置为空字符串 ""。
- 若填写 after_excerpt，必须是右侧新版原文中真实出现的连续子串；若为新版已删除条款则置为空字符串 ""。
- 严禁输出“必然违法”“肯定无效”“必定败诉”“100%”“绝对违法”“构成犯罪”等绝对化定性词。
- 严禁凭空编造合同中未出现过的价格、天数或百分比数字。

输出 JSON 格式：
{
  "overall_verdict": "二稿谈判总评",
  "wins_for_us": [
    {
      "title": "改进点标题",
      "before_excerpt": "旧版原文连续片段或空串",
      "after_excerpt": "新版原文连续片段或空串",
      "impact": "对我方利好说明"
    }
  ],
  "commercial_concessions": [
    {
      "title": "商业条件变动/让步项",
      "before_excerpt": "旧版原文连续片段或空串",
      "after_excerpt": "新版原文连续片段或空串",
      "concession_analysis": "定量变化与商业影响评估（例如金额/天数/比例变化）",
      "risk_level": "高|中|低"
    }
  ],
  "new_hidden_risks": [
    {
      "title": "新引入或潜藏风险",
      "after_excerpt": "新版原文连续片段",
      "analysis": "风险说明与补强建议",
      "risk_level": "高|中|低"
    }
  ],
  "next_round_talking_points": ["下一步沟通话术1", "下一步沟通话术2"]
}"""


def _compact(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def _soften_text(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    replaced, count = _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)
    return replaced, count


def _excerpt_grounded(excerpt: str, full_text: str) -> bool:
    needle = _compact(excerpt)
    if not needle:
        return True
    haystack = _compact(full_text)
    if not haystack:
        return False
    return needle in haystack


def verify_revision_llm_output(
    raw_payload: Any,
    left_text: str,
    right_text: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """对版本对比大模型输出执行双侧原文子串对齐校验与越权词柔化。"""
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    total_raw = 0
    verified = 0
    rejected = 0
    softened = 0

    verdict, c_v = _soften_text(payload.get("overall_verdict"))
    softened += c_v

    wins: list[dict[str, Any]] = []
    for row in payload.get("wins_for_us") or []:
        if not isinstance(row, dict):
            continue
        total_raw += 1
        before_ex = str(row.get("before_excerpt") or "").strip()
        after_ex = str(row.get("after_excerpt") or "").strip()
        if not (_excerpt_grounded(before_ex, left_text) and _excerpt_grounded(after_ex, right_text)):
            rejected += 1
            continue
        title, c1 = _soften_text(row.get("title") or "实质改进")
        impact, c2 = _soften_text(row.get("impact") or "")
        softened += c1 + c2
        verified += 1
        wins.append({
            "title": title,
            "before_excerpt": before_ex,
            "after_excerpt": after_ex,
            "impact": impact,
        })

    concessions: list[dict[str, Any]] = []
    for row in payload.get("commercial_concessions") or []:
        if not isinstance(row, dict):
            continue
        total_raw += 1
        before_ex = str(row.get("before_excerpt") or "").strip()
        after_ex = str(row.get("after_excerpt") or "").strip()
        if not (_excerpt_grounded(before_ex, left_text) and _excerpt_grounded(after_ex, right_text)):
            rejected += 1
            continue
        title, c1 = _soften_text(row.get("title") or "商业条件变动")
        analysis, c2 = _soften_text(row.get("concession_analysis") or "")
        softened += c1 + c2
        level = str(row.get("risk_level") or "中").strip()
        if level not in {"高", "中", "低"}:
            level = "中"
        verified += 1
        concessions.append({
            "title": title,
            "before_excerpt": before_ex,
            "after_excerpt": after_ex,
            "concession_analysis": analysis,
            "risk_level": level,
        })

    hidden_risks: list[dict[str, Any]] = []
    for row in payload.get("new_hidden_risks") or []:
        if not isinstance(row, dict):
            continue
        total_raw += 1
        after_ex = str(row.get("after_excerpt") or "").strip()
        if after_ex and not _excerpt_grounded(after_ex, right_text):
            rejected += 1
            continue
        title, c1 = _soften_text(row.get("title") or "潜藏风险")
        analysis, c2 = _soften_text(row.get("analysis") or "")
        softened += c1 + c2
        level = str(row.get("risk_level") or "中").strip()
        if level not in {"高", "中", "低"}:
            level = "中"
        verified += 1
        hidden_risks.append({
            "title": title,
            "after_excerpt": after_ex,
            "analysis": analysis,
            "risk_level": level,
        })

    talking_points: list[str] = []
    for item in (payload.get("next_round_talking_points") or [])[:4]:
        cleaned, c_t = _soften_text(item)
        softened += c_t
        if cleaned:
            talking_points.append(cleaned)

    pass_rate = round(verified / total_raw, 4) if total_raw else 1.0
    sanitized = {
        "overall_verdict": verdict,
        "wins_for_us": wins[:6],
        "commercial_concessions": concessions[:6],
        "new_hidden_risks": hidden_risks[:6],
        "next_round_talking_points": talking_points,
    }
    audit = {
        "total_raw_items": total_raw,
        "verified_items": verified,
        "rejected_count": rejected,
        "softened_overreaches_count": softened,
        "grounding_pass_rate": pass_rate,
    }
    return sanitized, audit


def _prepare_comparison_payload(
    comparison: dict[str, Any],
    impact: dict[str, Any] | None,
    stance: str,
) -> tuple[dict[str, Any], str, str]:
    clause_diff = [row for row in (comparison.get("clause_diff") or []) if isinstance(row, dict)]
    left_side_parts: list[str] = []
    right_side_parts: list[str] = []
    changed_rows: list[dict[str, Any]] = []
    used_chars = 0

    for idx, row in enumerate(clause_diff):
        lt = str(row.get("left_text") or "")
        rt = str(row.get("right_text") or "")
        if lt:
            left_side_parts.append(lt)
        if rt:
            right_side_parts.append(rt)
        change = str(row.get("change") or "unchanged")
        if change == "unchanged":
            continue
        item = {
            "diff_index": idx,
            "change": change,
            "left_text": lt[:2000],
            "right_text": rt[:2000],
            "rule_risk_change": row.get("risk_change"),
        }
        est = len(item["left_text"]) + len(item["right_text"])
        if used_chars + est > MAX_COMPARISON_BUDGET_CHARS:
            continue
        used_chars += est
        changed_rows.append(item)

    stance_key = stance if stance in _STANCE_LABELS else "neutral"
    user_payload = {
        "stance": stance_key,
        "stance_description": _STANCE_LABELS[stance_key],
        "left_label": (comparison.get("left") or {}).get("label") or "旧版一稿",
        "right_label": (comparison.get("right") or {}).get("label") or "新版二稿",
        "counts": comparison.get("counts") or {},
        "rule_revision_summary": (impact or {}).get("summary") or "",
        "changed_clauses": changed_rows,
    }
    return user_payload, "\n".join(left_side_parts), "\n".join(right_side_parts)


def analyze_revision_business_impact(
    comparison: dict[str, Any],
    *,
    impact: dict[str, Any] | None = None,
    stance: str = "neutral",
    config: LLMRuntimeConfig | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """按需调用大模型对一稿与二稿的变动条款进行商业实质让步与新陷阱解读。"""
    started = time.perf_counter()
    runtime = config or LLMRuntimeConfig.from_environment()
    stance_key = stance if stance in _STANCE_LABELS else "neutral"

    if not runtime.enabled or not (runtime.api_key or "").strip():
        return {
            "enabled": False,
            "status": "disabled",
            "provider": runtime.provider,
            "model": None,
            "stance": stance_key,
            "stance_label": _STANCE_LABELS[stance_key],
            "elapsed_seconds": round(time.perf_counter() - started, 4),
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "guardrail_audit": {"total_raw_items": 0, "verified_items": 0, "rejected_count": 0, "softened_overreaches_count": 0, "grounding_pass_rate": 1.0},
            "message": "当前未开启云端大模型运行时，仅展示离线规则与原文差异对照。",
            "disclaimer": REVISION_LLM_DISCLAIMER,
        }

    user_payload, left_text, right_text = _prepare_comparison_payload(comparison, impact, stance_key)
    if not user_payload["changed_clauses"]:
        return {
            "enabled": True,
            "status": "success",
            "provider": runtime.provider,
            "model": runtime.model,
            "stance": stance_key,
            "stance_label": _STANCE_LABELS[stance_key],
            "elapsed_seconds": round(time.perf_counter() - started, 4),
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "overall_verdict": "两份文本在结构条款层面未检测到实质增删改差异。",
            "wins_for_us": [],
            "commercial_concessions": [],
            "new_hidden_risks": [],
            "next_round_talking_points": [],
            "guardrail_audit": {"total_raw_items": 0, "verified_items": 0, "rejected_count": 0, "softened_overreaches_count": 0, "grounding_pass_rate": 1.0},
            "disclaimer": REVISION_LLM_DISCLAIMER,
        }

    client = LLMJsonClient(runtime, transport=transport)
    resp = run_coro_safely(
        client.chat_json(REVISION_BUSINESS_SYSTEM_PROMPT, user_payload)
    )
    elapsed = round(time.perf_counter() - started, 4)

    if not resp.get("ok"):
        return {
            "enabled": True,
            "status": "failed",
            "provider": runtime.provider,
            "model": resp.get("model") or runtime.model,
            "stance": stance_key,
            "stance_label": _STANCE_LABELS[stance_key],
            "elapsed_seconds": elapsed,
            "usage": resp.get("usage") or {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
            "error_code": resp.get("error_code") or "revision_llm_failed",
            "message": redact_secret(resp.get("error_detail") or "大模型二稿解读请求未成功返回。", runtime.api_key),
            "guardrail_audit": {"total_raw_items": 0, "verified_items": 0, "rejected_count": 0, "softened_overreaches_count": 0, "grounding_pass_rate": 1.0},
            "disclaimer": REVISION_LLM_DISCLAIMER,
        }

    sanitized, audit = verify_revision_llm_output(resp.get("data"), left_text, right_text)
    return {
        "enabled": True,
        "status": "success",
        "provider": runtime.provider,
        "model": resp.get("model") or runtime.model,
        "stance": stance_key,
        "stance_label": _STANCE_LABELS[stance_key],
        "elapsed_seconds": elapsed,
        "usage": resp.get("usage") or {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
        **sanitized,
        "guardrail_audit": audit,
        "disclaimer": REVISION_LLM_DISCLAIMER,
    }


def _esc(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def render_revision_llm_html(analysis: dict[str, Any] | None) -> str:
    """将版本对比大模型商业让步与新陷阱解读渲染为安全转义的 HTML 卡片。"""
    if not isinstance(analysis, dict) or not analysis:
        return ""
    status = str(analysis.get("status") or "").strip().lower()
    if status == "disabled":
        return (
            '<section class="od-panel od-rev-llm-panel is-disabled" aria-label="大模型二稿谈判损益解读">'
            f'<p class="source-note" style="margin:0;">{_esc(analysis.get("message") or "未配置云端大模型。")}</p>'
            '</section>'
        )
    if status == "failed":
        return (
            '<section class="od-panel od-rev-llm-panel is-failed" aria-label="大模型二稿谈判损益解读">'
            '<strong>大模型二稿解读未完成</strong>'
            f'<p class="source-note" style="margin:4px 0 0 0;">{_esc(analysis.get("message") or "请求未成功，请稍后重试。")}</p>'
            '</section>'
        )

    provider = _esc(analysis.get("provider") or "—")
    model = _esc(analysis.get("model") or "—")
    stance_label = _esc(analysis.get("stance_label") or "中立审查")
    elapsed = analysis.get("elapsed_seconds")
    elapsed_txt = f"{float(elapsed):.2f} s" if isinstance(elapsed, (int, float)) else "—"
    usage = analysis.get("usage") or {}
    total_tok = usage.get("total_tokens")
    audit = analysis.get("guardrail_audit") or {}
    pass_rate = audit.get("grounding_pass_rate")
    rate_txt = f"{float(pass_rate) * 100:.1f}%" if isinstance(pass_rate, (int, float)) else "—"

    header = (
        '<div class="od-rev-llm-header">'
        '<div class="od-llm-ma-title-row">'
        '<h3 style="margin:0;">大模型二稿谈判损益与新陷阱解读</h3>'
        '<span class="status-pill status-ready">已通过双侧原文护栏</span>'
        '</div>'
        '<div class="od-llm-ma-meta">'
        f'<span>模型：<strong>{provider} / {model}</strong></span>'
        f'<span>立场：<strong>{stance_label}</strong></span>'
        f'<span>耗时：<strong>{_esc(elapsed_txt)}</strong></span>'
        f'<span>Token：<strong>{_esc(total_tok if total_tok is not None else "—")}</strong></span>'
        f'<span>双侧原文核验：<strong>{_esc(rate_txt)}</strong>（拦截 {int(audit.get("rejected_count") or 0)} 条）</span>'
        '</div></div>'
    )

    verdict = str(analysis.get("overall_verdict") or "").strip()
    verdict_html = f'<div class="od-rev-llm-verdict"><strong>总评：</strong>{_esc(verdict)}</div>' if verdict else ""

    wins_cards = []
    for row in analysis.get("wins_for_us") or []:
        before_ex = str(row.get("before_excerpt") or "").strip()
        after_ex = str(row.get("after_excerpt") or "").strip()
        wins_cards.append(
            '<article class="od-rev-llm-card is-win">'
            f'<strong>{_esc(row.get("title"))}</strong>'
            + (f'<div class="od-rev-excerpt"><span>一稿：</span>{_esc(before_ex)}</div>' if before_ex else "")
            + (f'<div class="od-rev-excerpt"><span>二稿：</span>{_esc(after_ex)}</div>' if after_ex else "")
            + f'<p style="margin:6px 0 0 0;font-size:13px;">{_esc(row.get("impact"))}</p></article>'
        )

    conc_cards = []
    for row in analysis.get("commercial_concessions") or []:
        before_ex = str(row.get("before_excerpt") or "").strip()
        after_ex = str(row.get("after_excerpt") or "").strip()
        level = str(row.get("risk_level") or "中")
        conc_cards.append(
            '<article class="od-rev-llm-card is-concession">'
            f'<div class="od-llm-ma-card-head"><strong>{_esc(row.get("title"))}</strong><span class="badge">{_esc(level)}风险</span></div>'
            + (f'<div class="od-rev-excerpt"><span>一稿：</span>{_esc(before_ex)}</div>' if before_ex else "")
            + (f'<div class="od-rev-excerpt"><span>二稿：</span>{_esc(after_ex)}</div>' if after_ex else "")
            + f'<p style="margin:6px 0 0 0;font-size:13px;">{_esc(row.get("concession_analysis"))}</p></article>'
        )

    risk_cards = []
    for row in analysis.get("new_hidden_risks") or []:
        after_ex = str(row.get("after_excerpt") or "").strip()
        level = str(row.get("risk_level") or "中")
        risk_cards.append(
            '<article class="od-rev-llm-card is-risk">'
            f'<div class="od-llm-ma-card-head"><strong>{_esc(row.get("title"))}</strong><span class="badge risk-high">{_esc(level)}风险</span></div>'
            + (f'<div class="od-rev-excerpt"><span>二稿原文：</span>{_esc(after_ex)}</div>' if after_ex else "")
            + f'<p style="margin:6px 0 0 0;font-size:13px;">{_esc(row.get("analysis"))}</p></article>'
        )

    points = [str(p) for p in (analysis.get("next_round_talking_points") or []) if str(p).strip()]
    points_html = (
        '<div class="od-rev-llm-section"><h4>④ 下一轮谈判回应话术</h4><ol class="od-llm-ma-list">'
        + "".join(f'<li>{_esc(p)}</li>' for p in points)
        + '</ol></div>'
        if points else ""
    )

    disclaimer = _esc(analysis.get("disclaimer") or REVISION_LLM_DISCLAIMER)
    return (
        '<section class="od-panel od-rev-llm-panel" aria-label="大模型二稿谈判损益解读">'
        + header
        + verdict_html
        + '<div class="od-rev-llm-section"><h4>① 我方争取到的实质改进</h4>'
        + (f'<div class="od-rev-llm-grid">{"".join(wins_cards)}</div>' if wins_cards else '<p class="source-note">本次变动中未识别到明确的我方利好改进项。</p>')
        + '</div>'
        + '<div class="od-rev-llm-section"><h4>② 商业条件变动与让步评估</h4>'
        + (f'<div class="od-rev-llm-grid">{"".join(conc_cards)}</div>' if conc_cards else '<p class="source-note">未发现关键金额、交期或比例等商业让步变动。</p>')
        + '</div>'
        + '<div class="od-rev-llm-section"><h4>③ 二稿新引入的隐蔽风险</h4>'
        + (f'<div class="od-rev-llm-grid">{"".join(risk_cards)}</div>' if risk_cards else '<p class="source-note">二稿未发现新增隐蔽高危条款（仍需人工复核）。</p>')
        + '</div>'
        + points_html
        + f'<p class="source-note" style="margin:6px 0 0 0;">{disclaimer}</p>'
        + '</section>'
    )
