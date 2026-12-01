"""Read-only extracted-text and structural-clause comparison.

An upload pair is not proof of a historical business revision. All returned
text is plain text; the caller must escape it before inserting it into HTML.
"""

from __future__ import annotations

from collections import Counter
import difflib
import hashlib
from pathlib import Path
import re

from src.agents.clause_extractor import ARTICLE, clause_extractor
from src.data_loader.documents import load_contract


LEVELS = {"高", "中", "低", "未判定"}
MAX_CHARACTERS = 60_000
MAX_CLAUSES = 150


class ComparisonInputError(ValueError):
    """A comparison precondition failed with a message suitable for users."""


def _normalized(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _heading(text: str) -> str | None:
    match = ARTICLE.match(text)
    return _normalized(match.group()) if match else None


def _bigrams(text: str) -> set[str]:
    value = _normalized(text)
    return {value[i:i + 2] for i in range(len(value) - 1)} or {value}


def _replacement_pairs(left: list[dict], right: list[dict]) -> list[tuple[int | None, int | None]]:
    """Monotonic alignment, never a dictionary keyed by duplicate headings."""
    left_features = [_bigrams(row["text"]) for row in left]
    right_features = [_bigrams(row["text"]) for row in right]
    n, m = len(left), len(right)
    costs = [[0.0] * (m + 1) for _ in range(n + 1)]
    steps = [[""] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        costs[i][0], steps[i][0] = float(i), "delete"
    for j in range(1, m + 1):
        costs[0][j], steps[0][j] = float(j), "insert"
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            a, b = left_features[i - 1], right_features[j - 1]
            similarity = len(a & b) / max(1, len(a | b))
            same_heading = _heading(left[i - 1]["text"])
            same_heading = bool(same_heading and same_heading == _heading(right[j - 1]["text"]))
            options = [(costs[i - 1][j] + 1, "delete"),
                       (costs[i][j - 1] + 1, "insert")]
            if same_heading or similarity >= 0.25:
                # Headings are an alignment hint, not an identity or risk label.
                options.insert(0, (costs[i - 1][j - 1] + 1 - max(similarity, 0.5 if same_heading else 0), "pair"))
            costs[i][j], steps[i][j] = min(options, key=lambda option: option[0])
    pairs = []
    i, j = n, m
    while i or j:
        step = steps[i][j]
        if step == "pair":
            i, j = i - 1, j - 1
            pairs.append((i, j))
        elif step == "delete":
            i -= 1
            pairs.append((i, None))
        else:
            j -= 1
            pairs.append((None, j))
    return list(reversed(pairs))


def _risk(findings: list[dict] | None, index: int | None) -> str | None:
    if index is None:
        return None
    for row in findings or []:
        if type(row.get("clause_index")) is int and row["clause_index"] == index:
            level = row.get("risk_level")
            return level if level in LEVELS else None
    return None


def compare_texts(left_text: str, right_text: str, *,
                  left_findings: list[dict] | None = None,
                  right_findings: list[dict] | None = None,
                  left_label: str = "左侧", right_label: str = "右侧") -> dict:
    """Compare exact Unicode text. Missing review evidence means unknown risk."""
    if not isinstance(left_text, str) or not isinstance(right_text, str):
        raise TypeError("比较内容必须是文本。")
    if not left_text.strip() or not right_text.strip():
        raise ComparisonInputError("两侧均需包含可比较的正文。")
    if max(len(left_text), len(right_text)) > MAX_CHARACTERS:
        raise ComparisonInputError("单侧正文超过 60,000 字符比较上限，未截短后继续。")
    left_lines, right_lines = left_text.splitlines(keepends=True), right_text.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, left_lines, right_lines, autojunk=False)
    changes = {"equal": "unchanged", "insert": "added", "delete": "removed", "replace": "modified"}
    line_diff = [{"change": changes[tag], "left_start": a, "left_end": b,
                  "right_start": c, "right_end": d,
                  "left_text": "".join(left_lines[a:b]), "right_text": "".join(right_lines[c:d])}
                 for tag, a, b, c, d in matcher.get_opcodes()]
    left_clauses = clause_extractor({"text": left_text, "mode": "rule_based"})["clauses"]
    right_clauses = clause_extractor({"text": right_text, "mode": "rule_based"})["clauses"]
    if max(len(left_clauses), len(right_clauses)) > MAX_CLAUSES:
        raise ComparisonInputError("单侧超过 150 个结构段落比较上限，未仅比较前部。")
    clause_matcher = difflib.SequenceMatcher(None,
        [_normalized(row["text"]) for row in left_clauses],
        [_normalized(row["text"]) for row in right_clauses], autojunk=False)
    aligned: list[tuple[int | None, int | None]] = []
    for tag, a, b, c, d in clause_matcher.get_opcodes():
        if tag == "equal":
            aligned.extend(zip(range(a, b), range(c, d)))
        elif tag == "insert":
            aligned.extend((None, j) for j in range(c, d))
        elif tag == "delete":
            aligned.extend((i, None) for i in range(a, b))
        else:
            aligned.extend((None if i is None else a + i, None if j is None else c + j)
                           for i, j in _replacement_pairs(left_clauses[a:b], right_clauses[c:d]))
    clause_diff = []
    for i, j in aligned:
        old = left_clauses[i] if i is not None else None
        new = right_clauses[j] if j is not None else None
        old_text, new_text = old["text"] if old else "", new["text"] if new else ""
        change = "added" if old is None else "removed" if new is None else "unchanged" if old_text == new_text else "modified"
        old_risk, new_risk = _risk(left_findings, i), _risk(right_findings, j)
        known_both = old_risk is not None and new_risk is not None
        clause_diff.append({"change": change, "left_index": i, "right_index": j,
            "left_text": old_text, "right_text": new_text,
            "left_start_offset": old.get("start_offset") if old else None,
            "left_end_offset": old.get("end_offset") if old else None,
            "right_start_offset": new.get("start_offset") if new else None,
            "right_end_offset": new.get("end_offset") if new else None,
            "formatting_only": bool(old and new and old_text != new_text and _normalized(old_text) == _normalized(new_text)),
            "left_risk_level": old_risk, "right_risk_level": new_risk,
            "risk_changed": old_risk != new_risk if known_both else None,
            "risk_change": f"{old_risk} → {new_risk}" if known_both else "暂无双侧同来源审查依据",
            "risk_source": "rule_only; 原枚举未判定不等于低风险"})
    counts = Counter(row["change"] for row in clause_diff)
    verification = {
        "line_left_reconstructed": "".join(row["left_text"] for row in line_diff) == left_text,
        "line_right_reconstructed": "".join(row["right_text"] for row in line_diff) == right_text,
        "clause_left_order_preserved": [row["left_index"] for row in clause_diff if row["left_index"] is not None] == list(range(len(left_clauses))),
        "clause_right_order_preserved": [row["right_index"] for row in clause_diff if row["right_index"] is not None] == list(range(len(right_clauses))),
    }
    if not all(verification.values()):
        raise RuntimeError("差异对齐未通过原文重建校验。")
    def metadata(text: str, clauses: list, label: str) -> dict:
        return {"label": label, "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "character_count": len(text), "clause_count": len(clauses)}
    diff_lines = list(difflib.unified_diff(left_lines, right_lines, fromfile=left_label, tofile=right_label))
    unified_text = "".join(line if line.endswith("\n") else line + "\n" for line in diff_lines)
    return {"left": metadata(left_text, left_clauses, left_label),
            "right": metadata(right_text, right_clauses, right_label),
            "line_diff": line_diff, "clause_diff": clause_diff,
            "counts": {name: counts.get(name, 0) for name in ("added", "removed", "modified", "unchanged")},
            "unified_diff": unified_text,
            "verification": verification,
            "comparison_scope": "extracted_text; 不推定合同修订历史、签署时间或法律效果",
            "warnings": ["条款对齐使用原结构边界、空白归一化匹配和顺序约束；修改匹配需人工复核。",
                         "两侧均保留原文；跨格式提取差异可能来自表格、换行或解析范围，不必然是业务条款修改。",
                         "未审查的上传文件不生成风险等级；已有风险仅比较规则来源，不合并LLM建议。"]}


def compare_files(left: Path, right: Path) -> dict:
    """Read two real source files without creating a review or changing them."""
    a, b = load_contract(Path(left)), load_contract(Path(right))
    result = compare_texts(a["text"], b["text"], left_label=Path(left).name, right_label=Path(right).name)
    for key, record in (("left", a), ("right", b)):
        result[key].update({name: record.get(name) for name in ("input_sha256", "input_format", "source", "document_status")})
        result["warnings"].extend(record.get("input_warnings", []))
    return result


def compare_reviews(left: dict, right: dict) -> dict:
    """The caller must first authorize both review records and their contract."""
    a, b = left.get("rule_result", {}), right.get("rule_result", {})
    if left.get("review_id") and left.get("review_id") == right.get("review_id"):
        raise ComparisonInputError("请选择同一合同的两次不同审查。")
    left_contract = left.get("db_contract_id") or a.get("contract_id")
    right_contract = right.get("db_contract_id") or b.get("contract_id")
    if not left_contract or left_contract != right_contract:
        raise ComparisonInputError("历史版本比较必须选择同一合同的两次真实审查。")
    result = compare_texts(a.get("text", ""), b.get("text", ""),
        left_findings=a.get("compliance_result", {}).get("findings", []),
        right_findings=b.get("compliance_result", {}).get("findings", []),
        left_label=left.get("filename", "左侧"), right_label=right.get("filename", "右侧"))
    for key, review in (("left", left), ("right", right)):
        result[key].update({name: review.get(name) for name in ("review_id", "created_at_utc", "input_sha256", "db_contract_id")})
    return record_comparability(result, left, right)


def record_comparability(result: dict, left: dict, right: dict) -> dict:
    """补充可比性提示，历史已保存稿可在读取时补充。"""
    reasons = []
    for side, review in (("left", left), ("right", right)):
        compliance = (review.get("rule_result") or {}).get("compliance_result") or {}
        result[side].update(mode=review.get("mode"), law_date=(compliance.get("rag") or {}).get("as_of"))
    old, new = result["left"], result["right"]
    if not old["mode"] or not new["mode"] or old["mode"] != new["mode"]:
        reasons.append("审查模式不同或缺少记录")
    if not old["law_date"] or not new["law_date"] or old["law_date"] != new["law_date"]:
        reasons.append("法规审查日期不同或缺少记录")
    result["risk_comparable"] = not reasons
    result["comparability_warnings"] = reasons

    entries = result.get("clause_diff") or []
    left_headings = Counter(_heading(row["left_text"]) for row in entries)
    right_headings = Counter(_heading(row["right_text"]) for row in entries)
    ambiguous = False
    for row in entries:
        left_text, right_text = row["left_text"], row["right_text"]
        old_heading, new_heading = _heading(left_text), _heading(right_text)
        repeated = (bool(old_heading) and left_headings[old_heading] > 1
                    or bool(new_heading) and right_headings[new_heading] > 1)
        weak_match = False
        if left_text and right_text and row["change"] == "modified":
            old_words, new_words = _bigrams(left_text), _bigrams(right_text)
            weak_match = len(old_words & new_words) / len(old_words | new_words) < 0.25
        row["alignment_needs_review"] = repeated or weak_match
        ambiguous |= row["alignment_needs_review"]
        if row["alignment_needs_review"] or reasons:
            row["risk_changed"] = None
            row["risk_change"] = "待核对 · " + ("条款对齐存在歧义" if row["alignment_needs_review"] else "审查依据可比性待确认")
    if ambiguous:
        result["comparability_warnings"].append("存在重复条款编号或低相似度的结构匹配")
    if result["comparability_warnings"]:
        result["warnings"].append("待核对 · " + "、".join(result["comparability_warnings"]) + "。")
    return result
