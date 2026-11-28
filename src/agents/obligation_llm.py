"""履约页大模型里程碑与条件型义务拆解 Agent（只读候选提取 + 原文锚定与 OCR 日期锁护栏）。"""
from __future__ import annotations

from datetime import date
from html import escape
import re
import time
from typing import Any

import httpx

from src.agents.obligation_candidates import OCR_CONFIRMATION_MESSAGE, input_uses_ocr
from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


OBLIGATION_LLM_DISCLAIMER = (
    "大模型拆解的里程碑与条件义务仅作辅助候选（全部强制锚定合同原句、未自动写入履约库）；保存前请核对合同原文与日期。"
)

MAX_OBLIGATION_TEXT_CHARS = 14000
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|肯定败诉|100[%％](?:违法|有效|无效|胜诉|败诉)|绝对违法|绝对无效|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高履约风险（待人工核对）"
_VALID_TYPES = {
    "payment",
    "delivery",
    "acceptance",
    "settlement",
    "warranty",
    "termination",
    "confidentiality",
    "other",
}
_TYPE_LABELS = {
    "payment": "付款义务",
    "delivery": "交付义务",
    "acceptance": "验收义务",
    "settlement": "结算/退还",
    "warranty": "质保/售后",
    "termination": "解除/通知",
    "confidentiality": "保密义务",
    "other": "其他履约义务",
}

OBLIGATION_LLM_SYSTEM_PROMPT = """你是资深合同履约管理与里程碑拆解专家（Contract Obligation & Milestone Analyst）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

你的任务是从合同正文中拆解所有可追踪的履约事项——特别是条件触发型、里程碑分段型和绝对日期型义务（例如：分阶段付款比例与节点、交货/工期、验收时限、质保期与质保金退还、通知到期条款）。

严格约束：
1. 每条义务必须给出 source_excerpt，必须是合同正文中真实存在的连续原文片段，严禁编造原文。
2. suggested_due_date 仅当合同原文给出了完整“年月日”（例如 2026年12月1日）或可从合同明确签署日直接精确换算时才可填写合法的 YYYY-MM-DD；如果只有“验收后15个工作日”“交付后30日”“质保期满12个月”等未确定具体日期的条件型表述，必须将 suggested_due_date 设为 null！严禁猜测年份或用当前日期补全。
3. 严禁输出“必然违法”“肯定无效”“必定败诉”“100%”等绝对化措辞。

输出 JSON 结构：
{
  "summary": "合同履约义务结构概览（1-2 句话）",
  "obligations": [
    {
      "title": "简明履约事项标题（20字以内）",
      "obligor": "甲方|乙方|双方|待确认",
      "obligation_type": "payment|delivery|acceptance|settlement|warranty|termination|confidentiality|other",
      "trigger_condition": "触发前置条件或时间起算口径（例如：设备验收合格后15个工作日内）",
      "amount_or_ratio": "涉及金额或比例（如：30%尾款 / 5%质保金；无则填 空字符串）",
      "suggested_due_date": "YYYY-MM-DD 或 null",
      "source_excerpt": "合同正文真实连续原句片段",
      "basis_note": "时间口径说明或核对提示"
    }
  ]
}"""


def _compact(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def _soften_text(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    return _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)


def _valid_iso_date(raw: Any) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        date.fromisoformat(text)
    except ValueError:
        return None
    return text


def verify_obligation_llm_output(
    raw_payload: Any,
    source_text: str,
    *,
    is_ocr: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """执行履约原句锚定校验、日期合法性护栏及 OCR 锁定日期归零。"""
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    haystack = _compact(source_text)
    total_raw = 0
    verified = 0
    rejected = 0
    softened = 0
    cleared_dates = 0

    summary, c_sum = _soften_text(payload.get("summary") or "")
    softened += c_sum

    items: list[dict[str, Any]] = []
    for row in payload.get("obligations") or []:
        if not isinstance(row, dict):
            continue
        total_raw += 1
        excerpt = str(row.get("source_excerpt") or "").strip()
        needle = _compact(excerpt)
        if not needle or not haystack or needle not in haystack:
            rejected += 1
            continue

        title, c1 = _soften_text(row.get("title") or "待核对履约事项")
        obligor, c2 = _soften_text(row.get("obligor") or "待确认")
        trigger, c3 = _soften_text(row.get("trigger_condition") or "")
        amount, c4 = _soften_text(row.get("amount_or_ratio") or "")
        basis, c5 = _soften_text(row.get("basis_note") or "")
        softened += c1 + c2 + c3 + c4 + c5

        ob_type = str(row.get("obligation_type") or "other").strip().lower()
        if ob_type not in _VALID_TYPES:
            ob_type = "other"

        raw_due = row.get("suggested_due_date")
        due_iso = None if is_ocr else _valid_iso_date(raw_due)
        if raw_due is not None and str(raw_due).strip() and due_iso is None:
            cleared_dates += 1
        if is_ocr and not basis:
            basis = OCR_CONFIRMATION_MESSAGE

        verified += 1
        items.append({
            "id": f"llm-ob-{verified}",
            "title": title,
            "obligor": obligor if obligor in {"甲方", "乙方", "双方", "待确认"} else obligor[:12],
            "obligation_type": ob_type,
            "obligation_type_label": _TYPE_LABELS.get(ob_type, "其他履约义务"),
            "trigger_condition": trigger or "详见合同原句",
            "amount_or_ratio": amount,
            "suggested_due_date": due_iso,
            "needs_date": due_iso is None,
            "source_excerpt": excerpt,
            "basis_note": basis or ("含 OCR 识别文本，请对照原 PDF 手工填写到期日。" if is_ocr else "需结合实际验收/签署日期人工核定到期日。"),
        })

    pass_rate = round(verified / total_raw, 4) if total_raw > 0 else 1.0
    audit = {
        "total_raw_items": total_raw,
        "verified_items": verified,
        "rejected_count": rejected,
        "cleared_invalid_or_ocr_dates": cleared_dates,
        "softened_overreaches_count": softened,
        "grounding_pass_rate": pass_rate,
        "ocr_date_locked": bool(is_ocr),
    }
    return {"summary": summary, "items": items}, audit


def extract_obligations_llm(
    review_payload: dict[str, Any],
    *,
    config: LLMRuntimeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """按需使用大模型拆解条件/里程碑履约义务（不直接写入数据库）。"""
    rule_result = review_payload.get("rule_result") or {}
    source_text = str(rule_result.get("text") or "").strip()
    is_ocr = input_uses_ocr(rule_result)

    if not source_text:
        return {
            "enabled": False,
            "status": "empty_source",
            "is_ocr": is_ocr,
            "message": "当前审查记录缺少合同正文文本，无法拆解履约义务。",
            "summary": "",
            "items": [],
            "guardrail_audit": {
                "total_raw_items": 0,
                "verified_items": 0,
                "rejected_count": 0,
                "cleared_invalid_or_ocr_dates": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
                "ocr_date_locked": is_ocr,
            },
        }

    cfg = config or LLMRuntimeConfig.from_environment()
    if not cfg.enabled or not cfg.api_key:
        return {
            "enabled": False,
            "status": "disabled",
            "is_ocr": is_ocr,
            "provider": cfg.provider,
            "model": cfg.model,
            "message": "当前未开启云端大模型或未检测到可用密钥，请继续使用确定性日期候选抽取或人工录入。",
            "summary": "",
            "items": [],
            "guardrail_audit": {
                "total_raw_items": 0,
                "verified_items": 0,
                "rejected_count": 0,
                "cleared_invalid_or_ocr_dates": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
                "ocr_date_locked": is_ocr,
            },
        }

    clipped = source_text[:MAX_OBLIGATION_TEXT_CHARS]
    if len(source_text) > MAX_OBLIGATION_TEXT_CHARS:
        clipped += "\n...（后文已按预算截断）"

    prompt_payload = {
        "filename": review_payload.get("filename") or "当前合同",
        "scenario": review_payload.get("scenario") or "未指定",
        "is_ocr": is_ocr,
        "contract_text": clipped,
    }
    started = time.perf_counter()
    try:
        client = LLMJsonClient(cfg, transport=transport)
        raw = run_coro_safely(client.chat_json(OBLIGATION_LLM_SYSTEM_PROMPT, prompt_payload))
    except Exception as exc:
        elapsed = round(time.perf_counter() - started, 3)
        return {
            "enabled": True,
            "status": "error",
            "is_ocr": is_ocr,
            "provider": cfg.provider,
            "model": cfg.model,
            "elapsed_seconds": elapsed,
            "message": redact_secret(str(exc), cfg.api_key) or "大模型履约拆解调用失败，请稍后重试。",
            "summary": "",
            "items": [],
            "guardrail_audit": {
                "total_raw_items": 0,
                "verified_items": 0,
                "rejected_count": 0,
                "cleared_invalid_or_ocr_dates": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
                "ocr_date_locked": is_ocr,
            },
        }

    elapsed = round(time.perf_counter() - started, 3)
    parsed = raw.get("data") if isinstance(raw, dict) else {}
    verified, audit = verify_obligation_llm_output(parsed, source_text, is_ocr=is_ocr)
    usage = raw.get("usage") if isinstance(raw, dict) and isinstance(raw.get("usage"), dict) else {}
    return {
        "enabled": True,
        "status": "success",
        "is_ocr": is_ocr,
        "provider": cfg.provider,
        "model": str((raw or {}).get("model") or cfg.model),
        "elapsed_seconds": elapsed,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
        **verified,
        "guardrail_audit": audit,
        "disclaimer": OCR_CONFIRMATION_MESSAGE if is_ocr else OBLIGATION_LLM_DISCLAIMER,
    }


def render_obligation_llm_html(result: dict[str, Any] | None) -> str:
    """将大模型履约里程碑拆解结果渲染为结构化安全 HTML 卡片。"""
    if not isinstance(result, dict):
        return ""
    status = str(result.get("status") or "")
    if status in {"disabled", "empty_source", "error"}:
        cls = "is-error" if status == "error" else "is-disabled"
        return (
            f'<section class="od-ob-llm-panel {cls}">'
            '<h3>大模型里程碑与条件义务拆解</h3>'
            f'<p>{escape(str(result.get("message") or "未启动大模型拆解。"))}</p>'
            '</section>'
        )

    audit = result.get("guardrail_audit") or {}
    usage = result.get("usage") or {}
    tokens = usage.get("total_tokens")
    token_txt = f" | Token：{int(tokens)}" if isinstance(tokens, int) else ""
    pass_rate = float(audit.get("grounding_pass_rate", 1.0)) * 100.0
    rejected = int(audit.get("rejected_count") or 0)
    ocr_tag = '<span class="od-ob-ocr-tag">OCR 原件日期锁定：需核对PDF后手填</span>' if result.get("is_ocr") else ""

    items = result.get("items") or []
    cards_html = ""
    if items:
        cards = []
        for idx, item in enumerate(items, 1):
            due = item.get("suggested_due_date")
            due_badge = f"建议到期日：{due}" if due else "条件/里程碑驱动（待核定日期）"
            amt = str(item.get("amount_or_ratio") or "").strip()
            amt_span = f'<span class="od-ob-chip">金额/比例：{escape(amt)}</span>' if amt else ""
            cards.append(
                '<article class="od-ob-llm-card">'
                '<div class="od-ob-llm-card-head">'
                f'<strong>{idx}. {escape(str(item.get("title") or ""))}</strong>'
                '<div class="od-ob-chips">'
                f'<span class="od-ob-chip is-actor">{escape(str(item.get("obligor") or "待确认"))}</span>'
                f'<span class="od-ob-chip">{escape(str(item.get("obligation_type_label") or ""))}</span>'
                f'{amt_span}'
                f'<span class="od-ob-chip is-date">{escape(due_badge)}</span>'
                '</div></div>'
                f'<div class="od-ob-trigger"><strong>触发条件：</strong>{escape(str(item.get("trigger_condition") or ""))}</div>'
                f'<blockquote class="od-qa-quote">「{escape(str(item.get("source_excerpt") or ""))}」</blockquote>'
                f'<div class="od-ob-basis">依据说明：{escape(str(item.get("basis_note") or ""))}</div>'
                '</article>'
            )
        cards_html = '<div class="od-ob-llm-list">' + "".join(cards) + "</div>"
    else:
        cards_html = '<p class="od-ob-empty">未从正文提取到满足原句锚定要求的履约里程碑。</p>'

    return (
        '<section class="od-ob-llm-panel">'
        '<header class="od-ob-llm-head">'
        '<div><h3>大模型里程碑与条件义务拆解</h3>'
        f'<div class="od-ob-llm-meta">模型：{escape(str(result.get("provider") or ""))} / {escape(str(result.get("model") or ""))} | '
        f'拆解出 {len(items)} 项 | 耗时：{result.get("elapsed_seconds", "—")} s{escape(token_txt)} | '
        f'原句核验：{pass_rate:.1f}%（拦截 {rejected} 条）</div></div>'
        f'<div class="od-ob-badges">{ocr_tag}<span class="od-qa-guard">已通过原句锚定护栏</span></div>'
        '</header>'
        + (f'<div class="od-ob-summary">{escape(str(result.get("summary") or ""))}</div>' if result.get("summary") else "")
        + f'{cards_html}'
        f'<p class="od-qa-disclaimer">{escape(str(result.get("disclaimer") or OBLIGATION_LLM_DISCLAIMER))}</p>'
        '</section>'
    )
