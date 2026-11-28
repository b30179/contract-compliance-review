"""合同包跨文档（主合同 / 补充协议 / 附件）一致性与冲突大模型深审 Agent。"""
from __future__ import annotations

from html import escape
import re
import time
from typing import Any

import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


BATCH_CONFLICT_DISCLAIMER = (
    "跨文档冲突深审已通过双文件连续原文摘录对齐与越权柔化护栏，仅作辅助核对参考；正式交易定稿仍请法务/负责人复核。"
)

MAX_DOC_CHARS_PER_FILE = 5500
MAX_TOTAL_BATCH_CHARS = 22000
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|肯定败诉|100[%％](?:违法|有效|无效|胜诉|败诉)|绝对违法|绝对无效|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高合规与履约冲突风险（待人工复核）"

_ROLE_ZH = {
    "primary": "主合同",
    "supplement": "补充协议",
    "attachment": "附件",
}

_STANCE_LABELS = {
    "neutral": "中立审校（平衡核查主合同、补充协议与附件口径是否打架）",
    "party_a": "我方为甲方（严防补充协议或附件暗中降低乙方责任、抬高价款或改弱管辖）",
    "party_b": "我方为乙方（严防补充协议或附件额外加码交付、违约金或付款先决条件）",
}

BATCH_CONFLICT_SYSTEM_PROMPT = """你是资深商事交易架构师与多文件合同冲突审计专家（Cross-Document Consistency & Conflict Auditor）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

你会收到同一交易合同包内多份文件（主合同、补充协议、附件）的真实文本片段。请逐一比对它们在以下 6 个核心商业与法律维度是否存在直接冲突、暗中覆盖、口径不一致或履行死结：
1. 金额与价款（总价、单价、税率、付款节点与比例是否前后矛盾）
2. 交付与履约期限（交付日期、工期、验收时限、质保起算是否不一致）
3. 违约责任与赔偿（违约金比例、计算基数、免责范围、赔偿上限是否打架）
4. 争议解决与管辖（法院诉讼 vs 仲裁机构、管辖地点是否矛盾）
5. 签约主体与标的（主体名称、标的规格型号或数量是否不统一）
6. 保密/其他条款冲突

严格约束：
- conflicts 中每一项必须来自两份**不同**真实文件名（doc_a_name != doc_b_name），且文件名必须与输入文件列表中 filename 完全一致。
- doc_a_excerpt 必须是 doc_a_name 原文中真实出现的连续子串；doc_b_excerpt 必须是 doc_b_name 原文中真实出现的连续子串。严禁跨文件串行拼凑或编造文本！
- 严禁输出“必然违法”“肯定无效”“必定败诉”“100%”“绝对违法”“构成犯罪”等绝对化定性词。
- 若两份文件在某维度一致无冲突，可放入 consistent_points（最多 4 项），不得凑数制造假冲突。

输出 JSON 结构：
{
  "overall_summary": "跨文件一致性与最严重冲突的总体结论（2-3 句话）",
  "conflicts": [
    {
      "dimension": "金额与价款|交付与履约期限|违约责任与赔偿|争议解决与管辖|签约主体与标的|其他冲突",
      "severity": "高|中|低",
      "title": "冲突要点标题",
      "doc_a_name": "文件A精确名称",
      "doc_a_excerpt": "文件A原文真实连续片段",
      "doc_b_name": "文件B精确名称",
      "doc_b_excerpt": "文件B原文真实连续片段",
      "conflict_analysis": "具体矛盾所在与商业/法律后果",
      "resolution_advice": "落地解决建议（例如明确优先适用顺序或统一修订表述）"
    }
  ],
  "consistent_points": [
    {
      "dimension": "一致性维度",
      "summary": "两份或多份文件已保持一致的关键约定"
    }
  ],
  "priority_actions": ["最急需确认修订动作1", "最急需确认修订动作2"]
}"""


def _compact(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def _soften_text(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    return _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)


def _grounded_in(excerpt: str, full_text: str) -> bool:
    needle = _compact(excerpt)
    haystack = _compact(full_text)
    if not needle or not haystack:
        return False
    return needle in haystack


def verify_batch_conflicts_output(
    raw_payload: Any,
    docs_by_name: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """执行跨文档双侧原文摘录对齐护栏与越权柔化。"""
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    total_raw = 0
    verified = 0
    rejected = 0
    softened = 0

    overall_summary, c_sum = _soften_text(payload.get("overall_summary") or "")
    softened += c_sum

    conflicts: list[dict[str, Any]] = []
    for row in payload.get("conflicts") or []:
        if not isinstance(row, dict):
            continue
        total_raw += 1
        doc_a = str(row.get("doc_a_name") or "").strip()
        doc_b = str(row.get("doc_b_name") or "").strip()
        ex_a = str(row.get("doc_a_excerpt") or "").strip()
        ex_b = str(row.get("doc_b_excerpt") or "").strip()
        if (
            not doc_a
            or not doc_b
            or doc_a == doc_b
            or doc_a not in docs_by_name
            or doc_b not in docs_by_name
            or not _grounded_in(ex_a, docs_by_name[doc_a])
            or not _grounded_in(ex_b, docs_by_name[doc_b])
        ):
            rejected += 1
            continue
        title, c1 = _soften_text(row.get("title") or "跨文档条款冲突")
        dimension, c2 = _soften_text(row.get("dimension") or "其他冲突")
        analysis, c3 = _soften_text(row.get("conflict_analysis") or "")
        advice, c4 = _soften_text(row.get("resolution_advice") or "")
        softened += c1 + c2 + c3 + c4
        sev = str(row.get("severity") or "中").strip()
        if sev not in {"高", "中", "低"}:
            sev = "中"
        verified += 1
        conflicts.append({
            "dimension": dimension,
            "severity": sev,
            "title": title,
            "doc_a_name": doc_a,
            "doc_a_excerpt": ex_a,
            "doc_b_name": doc_b,
            "doc_b_excerpt": ex_b,
            "conflict_analysis": analysis,
            "resolution_advice": advice,
        })

    consistent: list[dict[str, str]] = []
    for row in (payload.get("consistent_points") or [])[:5]:
        if not isinstance(row, dict):
            continue
        dim, c1 = _soften_text(row.get("dimension") or "一致条款")
        summary, c2 = _soften_text(row.get("summary") or "")
        softened += c1 + c2
        if summary:
            consistent.append({"dimension": dim, "summary": summary})

    actions: list[str] = []
    for item in (payload.get("priority_actions") or [])[:5]:
        clean, c = _soften_text(item)
        softened += c
        if clean:
            actions.append(clean)

    pass_rate = round(verified / total_raw, 4) if total_raw > 0 else 1.0
    audit = {
        "total_raw_conflicts": total_raw,
        "verified_conflicts": verified,
        "rejected_count": rejected,
        "softened_overreaches_count": softened,
        "grounding_pass_rate": pass_rate,
    }
    return {
        "overall_summary": overall_summary,
        "conflicts": conflicts,
        "consistent_points": consistent,
        "priority_actions": actions,
    }, audit


def analyze_batch_conflicts(
    documents: list[dict[str, Any]],
    *,
    stance: str = "neutral",
    config: LLMRuntimeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """对合同包内至少 2 份已解析文件执行跨文档冲突大模型深审。"""
    clean_docs: list[dict[str, str]] = []
    docs_by_name: dict[str, str] = {}
    used_chars = 0
    for idx, doc in enumerate(documents or [], 1):
        if not isinstance(doc, dict):
            continue
        name = str(doc.get("filename") or f"文件{idx}").strip()
        role = str(doc.get("role") or "attachment").strip()
        text = str(doc.get("text") or "").strip()
        if not text:
            continue
        if name in docs_by_name:
            name = f"{name} ({idx})"
        docs_by_name[name] = text
        remaining = max(0, MAX_TOTAL_BATCH_CHARS - used_chars)
        snippet = text[: min(MAX_DOC_CHARS_PER_FILE, remaining)] if remaining else ""
        used_chars += len(snippet)
        clean_docs.append({
            "filename": name,
            "role": role,
            "role_label": _ROLE_ZH.get(role, role),
            "text": snippet,
        })

    clean_stance = stance if stance in _STANCE_LABELS else "neutral"
    if len(clean_docs) < 2:
        return {
            "enabled": False,
            "status": "insufficient_documents",
            "stance": clean_stance,
            "document_count": len(clean_docs),
            "message": "至少需要两份已成功解析正文的文件，才能执行跨文档冲突比对。",
            "overall_summary": "",
            "conflicts": [],
            "consistent_points": [],
            "priority_actions": [],
            "guardrail_audit": {
                "total_raw_conflicts": 0,
                "verified_conflicts": 0,
                "rejected_count": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
            },
        }

    cfg = config or LLMRuntimeConfig.from_environment()
    if not cfg.enabled or not cfg.api_key:
        return {
            "enabled": False,
            "status": "disabled",
            "stance": clean_stance,
            "provider": cfg.provider,
            "model": cfg.model,
            "document_count": len(clean_docs),
            "message": "当前未开启云端大模型或缺少 API Key，无法启动跨文档冲突深审。",
            "overall_summary": "",
            "conflicts": [],
            "consistent_points": [],
            "priority_actions": [],
            "guardrail_audit": {
                "total_raw_conflicts": 0,
                "verified_conflicts": 0,
                "rejected_count": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
            },
        }

    prompt_payload = {
        "stance": clean_stance,
        "stance_instruction": _STANCE_LABELS[clean_stance],
        "documents": clean_docs,
    }
    started = time.perf_counter()
    try:
        client = LLMJsonClient(cfg, transport=transport)
        raw = run_coro_safely(client.chat_json(BATCH_CONFLICT_SYSTEM_PROMPT, prompt_payload))
    except Exception as exc:
        elapsed = round(time.perf_counter() - started, 3)
        return {
            "enabled": True,
            "status": "error",
            "stance": clean_stance,
            "provider": cfg.provider,
            "model": cfg.model,
            "elapsed_seconds": elapsed,
            "document_count": len(clean_docs),
            "message": redact_secret(str(exc), cfg.api_key) or "跨文档冲突深审调用失败，请稍后重试。",
            "overall_summary": "",
            "conflicts": [],
            "consistent_points": [],
            "priority_actions": [],
            "guardrail_audit": {
                "total_raw_conflicts": 0,
                "verified_conflicts": 0,
                "rejected_count": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
            },
        }

    elapsed = round(time.perf_counter() - started, 3)
    parsed = raw.get("data") if isinstance(raw, dict) else {}
    verified, audit = verify_batch_conflicts_output(parsed, docs_by_name)
    usage = raw.get("usage") if isinstance(raw, dict) and isinstance(raw.get("usage"), dict) else {}
    return {
        "enabled": True,
        "status": "success",
        "stance": clean_stance,
        "stance_label": _STANCE_LABELS[clean_stance],
        "provider": cfg.provider,
        "model": str((raw or {}).get("model") or cfg.model),
        "elapsed_seconds": elapsed,
        "document_count": len(clean_docs),
        "documents_checked": [{"filename": d["filename"], "role": d["role"], "role_label": d["role_label"]} for d in clean_docs],
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
        **verified,
        "guardrail_audit": audit,
        "disclaimer": BATCH_CONFLICT_DISCLAIMER,
    }


def render_batch_conflicts_html(result: dict[str, Any] | None) -> str:
    """将跨文档冲突深审结果渲染为安全 HTML。"""
    if not isinstance(result, dict):
        return ""
    status = str(result.get("status") or "")
    if status in {"disabled", "insufficient_documents", "error"}:
        cls = "is-error" if status == "error" else "is-disabled"
        return (
            f'<section class="od-conflict-panel {cls}">'
            f'<h3>大模型跨文档冲突深审</h3>'
            f'<p>{escape(str(result.get("message") or "跨文档冲突深审未执行。"))}</p>'
            '</section>'
        )

    audit = result.get("guardrail_audit") or {}
    usage = result.get("usage") or {}
    tokens = usage.get("total_tokens")
    token_txt = f" | Token：{int(tokens)}" if isinstance(tokens, int) else ""
    pass_rate = float(audit.get("grounding_pass_rate", 1.0)) * 100.0
    rejected = int(audit.get("rejected_count") or 0)

    cards_html = ""
    if result.get("conflicts"):
        cards = []
        for idx, c in enumerate(result["conflicts"], 1):
            sev = str(c.get("severity") or "中")
            sev_cls = "is-high" if sev == "高" else ("is-low" if sev == "低" else "is-med")
            cards.append(
                '<article class="od-conflict-card">'
                '<div class="od-conflict-card-head">'
                f'<strong>{idx}. [{escape(str(c.get("dimension") or ""))}] {escape(str(c.get("title") or ""))}</strong>'
                f'<span class="od-sev {sev_cls}">{escape(sev)}冲突风险</span>'
                '</div>'
                '<div class="od-conflict-pair">'
                f'<div class="od-conflict-doc"><div class="od-conflict-doc-name">{escape(str(c.get("doc_a_name") or ""))}</div>'
                f'<p>「{escape(str(c.get("doc_a_excerpt") or ""))}」</p></div>'
                f'<div class="od-conflict-doc"><div class="od-conflict-doc-name">{escape(str(c.get("doc_b_name") or ""))}</div>'
                f'<p>「{escape(str(c.get("doc_b_excerpt") or ""))}」</p></div>'
                '</div>'
                f'<p class="od-conflict-analysis">{escape(str(c.get("conflict_analysis") or ""))}</p>'
                f'<p class="od-conflict-advice">处理建议：{escape(str(c.get("resolution_advice") or ""))}</p>'
                '</article>'
            )
        cards_html = '<div class="od-conflict-list">' + "".join(cards) + "</div>"
    else:
        cards_html = '<p class="od-conflict-empty">未检出已核验的跨文件原文矛盾条目。</p>'

    cons_html = ""
    if result.get("consistent_points"):
        lis = "".join(
            f'<li><strong>{escape(str(x.get("dimension") or ""))}：</strong>{escape(str(x.get("summary") or ""))}</li>'
            for x in result["consistent_points"]
        )
        cons_html = f'<div class="od-conflict-sub"><h4>已核对一致的核心条款</h4><ul>{lis}</ul></div>'

    act_html = ""
    if result.get("priority_actions"):
        lis = "".join(f"<li>{escape(str(a))}</li>" for a in result["priority_actions"])
        act_html = f'<div class="od-conflict-sub"><h4>优先确认动作</h4><ol>{lis}</ol></div>'

    return (
        '<section class="od-conflict-panel">'
        '<header class="od-conflict-head">'
        '<div><h3>大模型跨文档冲突深审报告</h3>'
        f'<div class="od-conflict-meta">模型：{escape(str(result.get("provider") or ""))} / {escape(str(result.get("model") or ""))} | '
        f'核验文件：{int(result.get("document_count") or 0)} 份 | 耗时：{result.get("elapsed_seconds", "—")} s{escape(token_txt)} | '
        f'双文件摘录护栏：{pass_rate:.1f}%（拦截 {rejected} 条）</div></div>'
        '<span class="od-qa-guard">已通过双文件原文护栏</span>'
        '</header>'
        f'<div class="od-conflict-summary"><strong>总体评估：</strong>{escape(str(result.get("overall_summary") or ""))}</div>'
        f'{cards_html}{cons_html}{act_html}'
        f'<p class="od-qa-disclaimer">{escape(BATCH_CONFLICT_DISCLAIMER)}</p>'
        '</section>'
    )
