"""我方立场分析与双方违约对等性检查专家节点（甲方 / 乙方 / 中立）。"""
from __future__ import annotations

import re
from typing import Any

from src.services.parties import extract_parties

from .state import AgentState


ALLOWED_STANCES = ("neutral", "party_a", "party_b")
STANCE_LABELS = {
    "neutral": "中立审查",
    "party_a": "我方为甲方",
    "party_b": "我方为乙方",
}

_PARTY_A_LINE = re.compile(
    r"(?:^|\n)[ \t]*(?:甲方|出卖人|发包人|出租人|采购方|委托人|用人单位|出借人)[ \t]*(?:[（(][^）)\n]{1,16}[）)])?[ \t]*[:：][ \t]*([^\n\r]{1,60})"
)
_PARTY_B_LINE = re.compile(
    r"(?:^|\n)[ \t]*(?:乙方|买受人|承包人|承租人|供货方|受托人|受托方|服务方|劳动者|借款人)[ \t]*(?:[（(][^）)\n]{1,16}[）)])?[ \t]*[:：][ \t]*([^\n\r]{1,60})"
)
_PARTY_A_BENEFIT_PAT = re.compile(r"解释权(?:归|由|属于).{0,8}甲方|甲方.{0,12}(?:随时|任意)(?:解除|变更|终止)|甲方.{0,6}不承担")
_PARTY_B_BENEFIT_PAT = re.compile(r"解释权(?:归|由|属于).{0,8}乙方|乙方.{0,12}(?:随时|任意)(?:解除|变更|终止)|乙方.{0,6}不承担")
_PARTY_A_OBLIGED_PAT = re.compile(r"甲方.{0,16}(?:支付违约金|违约|逾期|承担赔偿|负责赔偿)")
_PARTY_B_OBLIGED_PAT = re.compile(r"乙方.{0,16}(?:支付违约金|违约|逾期|承担赔偿|负责赔偿)")
_BREACH_SENTENCE = re.compile(r"[^。；;！？!?\n]*(?:违约|逾期|赔偿|违约金)[^。；;！？!?\n]*")


def normalize_stance(value: str | None) -> str:
    """规范化用户提交的审查立场；空值归为 neutral，非法值抛出 ValueError。"""
    cleaned = (value or "").strip().lower()
    if not cleaned:
        return "neutral"
    if cleaned not in ALLOWED_STANCES:
        raise ValueError("审查立场仅支持 neutral、party_a 或 party_b。")
    return cleaned


def extract_named_parties(text: str) -> dict[str, Any]:
    """保守抽取合同抬头的甲乙方主体名称与正文指代定义。"""
    if not isinstance(text, str) or not text.strip():
        return {"party_a_name": "", "party_b_name": "", "definitions": {}}
    head = text[:2500]
    match_a = _PARTY_A_LINE.search(head)
    match_b = _PARTY_B_LINE.search(head)
    return {
        "party_a_name": match_a.group(1).strip() if match_a else "",
        "party_b_name": match_b.group(1).strip() if match_b else "",
        "definitions": extract_parties(text),
    }


def _clause_impact_for_stance(clause_text: str, matched_ids: list[str], stance: str) -> tuple[str, str]:
    has_a_adv = bool(_PARTY_A_BENEFIT_PAT.search(clause_text))
    has_b_adv = bool(_PARTY_B_BENEFIT_PAT.search(clause_text))
    has_a_duty = bool(_PARTY_A_OBLIGED_PAT.search(clause_text))
    has_b_duty = bool(_PARTY_B_OBLIGED_PAT.search(clause_text))

    if stance == "party_b":
        if has_a_adv or has_b_duty:
            return (
                "direct_risk",
                "该条款明显偏向甲方或加重乙方义务，建议我方（乙方）要求删去单方解释权/免责，并增加违约金封顶或同等条件。",
            )
        if has_b_adv or has_a_duty:
            return (
                "counterparty_side",
                "条款主要约束或指向甲方义务，签约前仍需核对是否会引发甲方异议或影响履行可执行性。",
            )
    elif stance == "party_a":
        if has_b_adv or has_a_duty:
            return (
                "direct_risk",
                "该条款偏袒乙方或放大甲方单方违约责任，建议我方（甲方）收紧免责边界并限定赔偿上限。",
            )
        if has_a_adv or has_b_duty:
            return (
                "counterparty_side",
                "该条款形式上对我方（甲方）有利，但过度不对等的格式免责/单方任意解除在争议中存在被司法认定无效的风险，建议补充合理条件与通知程序。",
            )

    if "R-TEMPLATE-BLANK" in matched_ids:
        return ("shared_or_unclear", "关键字段存在模板占位符，双方签署前必须核实填齐。")
    if "R-OLD-CONTRACT-LAW" in matched_ids:
        return ("shared_or_unclear", "仍引用旧《合同法》，建议统一更新为《中华人民共和国民法典》相应条款。")
    return ("shared_or_unclear", "条款涉及双方通用合规风险，建议结合交易地位明确具体触发条件与边界。")


def _check_breach_symmetry(text: str, stance: str) -> list[dict[str, Any]]:
    a_mentions = 0
    b_mentions = 0
    for sentence in _BREACH_SENTENCE.findall(text):
        has_a = "甲方" in sentence
        has_b = "乙方" in sentence
        if has_a and not has_b:
            a_mentions += 1
        elif has_b and not has_a:
            b_mentions += 1
    alerts: list[dict[str, Any]] = []
    if b_mentions > 0 and a_mentions == 0:
        priority = "高" if stance == "party_b" else "中"
        alerts.append({
            "kind": "asymmetry_breach",
            "priority": priority,
            "title": "违约责任表述疑似单向倾斜（仅明确乙方违约）",
            "detail": f"正文共出现 {b_mentions} 处仅针对乙方的违约/逾期/赔付条款，未检出针对甲方违约的对等责任条款。",
            "suggestion": "建议核对是否需补充甲方逾期付款、逾期验收或无故解约的对等违约责任。",
        })
    elif a_mentions > 0 and b_mentions == 0:
        priority = "高" if stance == "party_a" else "中"
        alerts.append({
            "kind": "asymmetry_breach",
            "priority": priority,
            "title": "违约责任表述疑似单向倾斜（仅明确甲方违约）",
            "detail": f"正文共出现 {a_mentions} 处仅针对甲方的违约/逾期/赔付条款，未检出针对乙方违约的对等责任条款。",
            "suggestion": "建议核对是否需补充乙方逾期交付、质量瑕疵或违约的对应约束条款。",
        })
    return alerts


def audit_stance(
    text: str,
    findings: list[dict[str, Any]],
    *,
    stance: str = "neutral",
    completeness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """结合我方立场与主体识别，对规则风险与失衡条款产出聚焦谈判清单。"""
    normalized = normalize_stance(stance)
    parties = extract_named_parties(text)
    focused: list[dict[str, Any]] = []
    for finding in findings or []:
        matched = finding.get("matched_rules") or []
        if not matched:
            continue
        matched_ids = [str(item.get("rule_id") or "") for item in matched if item.get("rule_id")]
        clause_text = str(finding.get("text") or "")
        impact, tip = _clause_impact_for_stance(clause_text, matched_ids, normalized)
        rank = 0 if impact == "direct_risk" else (1 if impact == "shared_or_unclear" else 2)
        focused.append({
            "clause_index": finding.get("clause_index"),
            "risk_level": finding.get("risk_level", "未判定"),
            "rule_ids": matched_ids,
            "impact": impact,
            "priority_rank": rank,
            "excerpt": clause_text[:140],
            "negotiation_tip": tip,
        })
    focused.sort(key=lambda item: (item["priority_rank"], item.get("clause_index") or 0))
    asymmetry_alerts = _check_breach_symmetry(text, normalized) if isinstance(text, str) else []
    high_priority_count = sum(1 for item in focused if item["impact"] == "direct_risk")
    missing_count = int((completeness or {}).get("missing_count") or 0)
    label = STANCE_LABELS[normalized]
    summary = (
        f"当前视角「{label}」：规则命中条款 {len(focused)} 处（直指我方不利 {high_priority_count} 处），"
        f"对等性失衡提示 {len(asymmetry_alerts)} 项"
        + (f"，另有缺失必备条款 {missing_count} 项。" if missing_count else "。")
    )
    return {
        "status": "success",
        "stance": normalized,
        "stance_label": label,
        "parties": parties,
        "high_priority_count": high_priority_count,
        "focused_findings": focused,
        "asymmetry_alerts": asymmetry_alerts,
        "summary": summary,
        "message": summary,
    }


def stance_auditor(state: AgentState) -> dict[str, Any]:
    """LangGraph 专家节点：站在用户指定立场做风险聚焦与违约对等性检查。"""
    compliance = state.get("compliance_result") or {}
    extraction = state.get("extraction_result") or {}
    if compliance.get("status") in {"skipped", "error"} or (extraction.get("template_blank") or {}).get("is_mostly_blank"):
        stance_val = normalize_stance(state.get("stance"))
        skipped = {
            "status": "skipped",
            "stance": stance_val,
            "stance_label": STANCE_LABELS[stance_val],
            "parties": extract_named_parties(state.get("text") or ""),
            "high_priority_count": 0,
            "focused_findings": [],
            "asymmetry_alerts": [],
            "summary": "前置合规校验跳过或失败，未生成立场博弈建议。",
            "message": "前置合规校验跳过或失败，跳过立场分析。",
        }
        return {"stance_result": skipped, "events": ["stance_auditor"]}
    result = audit_stance(
        state.get("text") or "",
        compliance.get("findings") or [],
        stance=state.get("stance") or "neutral",
        completeness=state.get("completeness_result") or {},
    )
    return {"stance_result": result, "events": ["stance_auditor"]}
