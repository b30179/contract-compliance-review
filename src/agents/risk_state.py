"""Explain what a null rule-priority index means, without changing the index.

The rule priority index is ``max(matched_rules.weight)``; it is ``None`` when no
rule matched. ``None`` alone cannot tell the reader whether the review really
checked the clauses and found nothing, never had clauses to check, was left
unfinished, or was skipped because the input is a blank template. This module
derives that meaning from fields that already exist, so no new judgement and no
new risk logic is introduced here.
"""

from __future__ import annotations

from typing import Any

RISK_SCORE_STATES = ("hit", "checked_no_hit", "no_clause", "incomplete", "template_blank")
TEMPLATE_BLANK_NOTICE_TITLE = "未填写模板，已跳过实质审查"

RISK_SCORE_STATE_LABELS = {
    "hit": "已命中规则信号",
    "checked_no_hit": "已检查，未命中规则信号",
    "no_clause": "未抽取到可校验条款",
    "incomplete": "审查未完成",
    "template_blank": "空白模板，已跳过实质审查",
}

RISK_SCORE_STATE_NOTES = {
    "hit": "规则风险指数取命中规则中的最高权重，命中仍需人工复核。",
    "checked_no_hit": "本次已逐条校验可校验条款，未命中任何固定规则信号；规则覆盖有限，未命中不等于合同没有风险。",
    "no_clause": "本次未抽到可校验条款，未形成风险判断；这不表示合同无风险。",
    "incomplete": "审查未完成，部分阶段失败或被跳过；不能据此作出合规结论。",
    "template_blank": "本次只完成输入与结构检查，已跳过实体校验；风险指数保持未判定，不表示合同无风险。",
}

_SIGNAL_LEVELS = ("高", "中", "低")


def risk_score_state(compliance: Any = None, extraction: Any = None, errors: Any = None) -> str:
    """Return one of :data:`RISK_SCORE_STATES` from already computed results.

    The inputs are the existing ``compliance_result`` / ``extraction_result``
    payloads and the error list; nothing new is inspected and nothing is
    decided about the contract itself.
    """
    compliance = compliance if isinstance(compliance, dict) else {}
    extraction = extraction if isinstance(extraction, dict) else {}
    blank = (extraction.get("template_blank") or {}).get("is_mostly_blank") is True
    if blank:
        return "template_blank"
    if errors:
        return "incomplete"
    if compliance.get("status") not in ("success", "empty"):
        return "incomplete"
    if compliance.get("risk_score") is not None:
        return "hit"
    findings = compliance.get("findings") or []
    if not findings:
        return "no_clause"
    if not any(item.get("risk_level") in _SIGNAL_LEVELS for item in findings):
        return "checked_no_hit"
    return "hit"


def review_risk_score_state(review: dict) -> tuple[str, Any]:
    """Read the saved rule result for consistent presentation across views."""
    rule = review.get("rule_result") or review.get("display_rule_result") or {}
    compliance = rule.get("compliance_result") or {}
    extraction = rule.get("extraction_result") or {}
    if review.get("template_blank") and not extraction.get("template_blank"):
        extraction = {**extraction, "template_blank": review["template_blank"]}
    return (risk_score_state(compliance, extraction, rule.get("errors") or review.get("errors")),
            compliance.get("risk_score"))


def risk_score_state_label(state_id: str) -> str:
    return RISK_SCORE_STATE_LABELS.get(state_id, RISK_SCORE_STATE_LABELS["incomplete"])


def risk_score_state_note(state_id: str) -> str:
    return RISK_SCORE_STATE_NOTES.get(state_id, RISK_SCORE_STATE_NOTES["incomplete"])
