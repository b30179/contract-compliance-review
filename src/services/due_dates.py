"""Conservative date candidates from exact contract text; no date inference.

Candidates are evidence for human confirmation, not a finding that a contract
actually expires on that day. This module has no clock, database or model I/O.
Offsets refer to the original Unicode string, including its original whitespace.
"""
from __future__ import annotations

from datetime import date
import re


_DATE = r"(?:[0-9]{4}\s*年\s*[0-9]{1,2}\s*月\s*[0-9]{1,2}\s*日|[0-9]{4}-[0-9]{2}-[0-9]{2})"
_TERM = r"(?:合同有效期限|合同有效期|合同期限|有效期限|有效期|供货期限|供货期|履行期限|履约期限)"
_LABEL = r"(?:到期日期|到期日|终止日期|届满日期|履约截止日期|履约截止日|付款截止日期|付款截止日|交付截止日期|交付截止日|供货截止日期|供货截止日)"
_JOIN = r"\s*(?:(?:为|是)\s*)?(?:[:：]\s*)?"
_PATTERNS = (
    re.compile(rf"(?P<label>{_LABEL}){_JOIN}(?P<end>{_DATE})(?![0-9])"),
    re.compile(rf"(?P<label>{_TERM}){_JOIN}(?:截止至|截至|截止到|截止|至)\s*(?P<end>{_DATE})(?![0-9])"),
    re.compile(rf"(?P<label>{_TERM}){_JOIN}(?:自|从)?\s*(?P<start>{_DATE})\s*(?:起)?\s*(?:至|到|—|～|~)\s*(?P<end>{_DATE})(?![0-9])"),
)
_DATE_PARTS = re.compile(r"^([0-9]{4})\s*年\s*([0-9]{1,2})\s*月\s*([0-9]{1,2})\s*日$")
_BOUNDARY = re.compile(r"[。！？!?]")
_UNCERTAIN = re.compile(
    r"如果|若|如遇|如有|如需|如因|除非|倘若|假如|仅当|条件|"
    r"暂定|拟定|预计|待定|另行(?:约定|确定)|以[^。！？!?]{0,40}为准|"
    r"延期|顺延|延长|延至|展期|续期|续约|自动续|"
    r"变更|修改|冲突|矛盾|或者|或|而非|并非|不是|"
    r"取消|作废|撤销|无效|不生效|不适用|仅供参考|示例|样例|例如|举例"
)
_NEGATED_PREFIX = re.compile(r"(?:并非|不是|不以|不再|不得|不能|不应|不设|不确定|未设|未确定|未约定|未确认|未明确|没有|无|取消|作废|原定|原约定|原|曾定|非)\S{0,6}$")
_SIGNATURE_PREFIX = re.compile(r"(?:签署|签订|签约)(?:日期|时间|日)?\s*[:：]?\s*$")
_UNLABELLED_ALTERNATIVE = re.compile(rf"^\s*(?:[/／、]|以及|和|及|另为|另载)\s*{_DATE}")
_RELATIVE_SUFFIX = re.compile(r"^\s*(?:之前|之后|以前|以后|前|后|左右|起)")


def _parse(value: str) -> date | None:
    match = _DATE_PARTS.fullmatch(value)
    try:
        return date(*(int(part) for part in match.groups())) if match else date.fromisoformat(value)
    except ValueError:
        return None


def _sentence(text: str, start: int, end: int) -> str:
    """Keep wrapped lines and semicolon qualifications in the same statement."""
    before = list(_BOUNDARY.finditer(text, 0, start))
    left = before[-1].end() if before else 0
    following = _BOUNDARY.search(text, end)
    right = following.start() if following else len(text)
    return text[left:right]


def extract_due_date(text: str) -> dict:
    """Return one unambiguous supported date, or an explicit unknown.

    Recognized forms are full Chinese calendar dates / ISO calendar dates after
    an explicit expiry label, and a complete date range labelled as a term.
    Relative terms, signature dates, templates, conditional extensions and
    unsupported grammar are never resolved using today's date or a default.
    """
    if not isinstance(text, str):
        raise TypeError("合同正文必须为字符串。")
    found = []
    blocked = False
    invalid = False
    for pattern in _PATTERNS:
        for match in pattern.finditer(text):
            preceding = _BOUNDARY.split(text[max(0, match.start() - 24):match.start()])[-1]
            prefix = re.sub(r"\s+", "", preceding)
            if _NEGATED_PREFIX.search(prefix) or _SIGNATURE_PREFIX.search(prefix):
                blocked = True
                continue
            end_date = _parse(match["end"])
            if end_date is None:
                invalid = True
                continue
            if "start" in match.re.groupindex:
                start_date = _parse(match["start"])
                if start_date is None or start_date > end_date:
                    blocked = True
                    continue
            statement = _sentence(text, match.start(), match.end())
            suffix = text[match.end():]
            if (_UNCERTAIN.search(statement) or _UNLABELLED_ALTERNATIVE.match(suffix)
                    or _RELATIVE_SUFFIX.match(suffix)):
                blocked = True
            found.append({"due_date": end_date.isoformat(), "evidence": match.group(),
                          "start_offset": match.start(), "end_offset": match.end()})
    # Keep the first original evidence span for a repeated date. Order by its
    # actual text position, rather than by which supported grammar matched.
    candidates = []
    seen = set()
    for item in sorted(found, key=lambda item: item["start_offset"]):
        if item["due_date"] not in seen:
            candidates.append(item)
            seen.add(item["due_date"])
    if blocked or len(candidates) > 1 or (invalid and candidates):
        return {"status": "needs_review", "due_date": None, "candidates": candidates,
                "message": "到期表述含否定、冲突、多值或附条件期限，未自动填写；请人工确认。仅支持保守确定性语法。"}
    if not candidates:
        return {"status": "not_found", "due_date": None, "candidates": [],
                "message": "未抽取到明确完整的到期日；空白、无效日期和相对期限均不推算。仅支持保守确定性语法，请人工核验。"}
    return {"status": "extracted", "due_date": candidates[0]["due_date"], "candidates": candidates,
            "message": "从正文抽取到明确日期候选；仅支持保守确定性语法，保存前请人工核验。"}
