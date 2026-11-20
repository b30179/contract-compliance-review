"""Describe provenance from recorded rule hits without evaluating text again."""
from __future__ import annotations

CHECKER = "src/agents/compliance_checker.py"
W19_SAMPLES = "docs/reports/evidence/W19/recall_corpus_20261109/samples.json"
W22_SAMPLES = "docs/reports/evidence/W22/rule_gate_20261109/samples.json"

# References are examples that verified the rule, independent of the input text.
_RULE_BASIS = {
    "R-OLD-CONTRACT-LAW": ("旧《合同法》名称引用", (W19_SAMPLES, "OL-P01")),
    "R-ABSOLUTE-EXEMPTION": ("免责主体与限定语境", (W22_SAMPLES, "RS-03")),
    "R-UNILATERAL-DISCRETION": ("单方解释、解除或变更权", (W22_SAMPLES, "RS-12")),
    "R-DAILY-PENALTY": ("日违约金比例高于工程阈值", (W19_SAMPLES, "DP-P01")),
    "R-TEMPLATE-BLANK": ("模板字段或条款正文留白", None),
}


def finding_basis(finding: dict) -> dict:
    """Read a saved basis or derive it from this finding's recorded rule IDs."""
    stored = finding.get("basis")
    if (isinstance(stored, dict) and stored.get("version") == 1
            and isinstance(stored.get("source"), dict) and isinstance(stored.get("rules"), list)):
        return stored
    recorded = finding.get("matched_rules")
    records = recorded if isinstance(recorded, list) else []
    matched = list(dict.fromkeys(
        rule_id for rule in records if isinstance(rule, dict)
        for rule_id in (rule.get("rule_id") or rule.get("id"),) if isinstance(rule_id, str) and rule_id
    ))
    entries = []
    for rule_id in matched:
        known = _RULE_BASIS.get(rule_id)
        if known is None:
            entries.append({"rule_id": rule_id, "category": "历史规则定义未定位",
                            "definition": None, "sample_refs": []})
            continue
        category, sample = known
        entries.append({"rule_id": rule_id, "category": category,
                        "definition": {"path": CHECKER, "symbol": rule_id},
                        "sample_refs": [{"path": sample[0], "id": sample[1]}] if sample else []})
    if entries:
        kind, category = "rule_match", "命中固定规则"
    elif isinstance(recorded, list) and not recorded and finding.get("risk_level") not in {"高", "中", "低"}:
        kind, category = "checked_no_hit", "已检查，未命中规则信号"
    else:
        kind, category = "unrecorded", "原结果缺少逐条规则依据"
    return {"version": 1, "kind": kind, "category": category,
            "source": {"path": CHECKER, "symbol": "evaluate_rules"}, "rules": entries}


def enrich_findings(result: dict, *, include_basis: bool = True, include_statute_basis: bool = True) -> None:
    """Attach the same post-review provenance to live and replayed findings."""
    from .rule_statute_basis import attach_statute_basis

    for finding in (result.get("compliance_result") or {}).get("findings") or []:
        if include_basis:
            finding["basis"] = finding_basis(finding)
        if include_statute_basis:
            finding["statute_basis"] = attach_statute_basis(finding)


def advisory_basis() -> dict:
    return {"version": 1, "kind": "model_advisory", "category": "模型建议，待人工复核",
            "source": {"path": "src/services/advisory_policy.py", "symbol": "guard_advice"}, "rules": []}


def basis_text(basis: dict) -> str:
    entries = []
    for rule in basis["rules"]:
        definition = rule["definition"]
        where = f"{definition['path']}::{definition['symbol']}" if definition else rule["rule_id"]
        sample_ids = "、".join(sample["id"] for sample in rule["sample_refs"])
        examples = f"，验证样本 {sample_ids}" if sample_ids else ""
        entries.append(f"{rule['category']}（{where}{examples}）")
    if entries:
        return " · ".join(entries)
    source = basis["source"]
    return f"{basis['category']}（{source['path']}::{source['symbol']}）"


def context_evidence_lines(finding: dict):
    for pair in finding.get("context_evidence") or ():
        for key, label in (("main_clause", "拒赔主句"), ("exemption_clause", "免责列举句")):
            span = pair[key]
            yield f"{label} [{span['start_offset']}, {span['end_offset']}) {span['text']}"
