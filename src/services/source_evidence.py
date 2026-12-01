"""从已保存审查正文构建可回查的证据。"""
from __future__ import annotations

from urllib.parse import urlencode


def evidence_at(review: dict, start: int, end: int) -> dict:
    rule = review.get("rule_result") or {}
    original = rule.get("text") or ""
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(original):
        return {}
    evidence = {"review_id": review["review_id"], "start": start, "end": end, "excerpt": original[start:end]}
    clauses = (rule.get("extraction_result") or {}).get("clauses") or rule.get("clauses") or []
    for index, clause in enumerate(clauses):
        if not isinstance(clause, dict):
            continue
        first, last = clause.get("start_offset"), clause.get("end_offset")
        if (type(first) is int and type(last) is int and 0 <= first <= start < end <= last <= len(original)
                and original[first:last] == clause.get("text")):
            evidence["clause_index"] = index
            break
    return evidence


def evidence_url(evidence: dict) -> str:
    query = {"review_id": evidence["review_id"]}
    if "clause_index" in evidence:
        query.update(clause_index=evidence["clause_index"], evidence_start=evidence["start"], evidence_end=evidence["end"])
    return "/ui/03-review/?" + urlencode(query)
