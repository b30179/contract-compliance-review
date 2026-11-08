"""Deterministic structural extraction; no LLM or upstream labels are used."""

from __future__ import annotations

import re

from .state import AgentState, ExtractionUpdate
from .template_blank import analyze_template_blank


# HTML text extraction may put separate inline spans on different physical
# lines ("第\n三条" or "第\n十\n一\n条"). Match those original characters,
# rather than normalizing the text and invalidating its Unicode offsets.
ARTICLE = re.compile(r"(?m)^[^\S\r\n]*第\s*(?:[〇零一二三四五六七八九十百千万两0-9]\s*)+条")
CHINESE_NUMBER = re.compile(r"(?m)^[^\S\r\n]*(?:[一二三四五六七八九十百]+[、．.]|[（(][一二三四五六七八九十百]+[）)])")
ARABIC_NUMBER = re.compile(r"(?m)^[^\S\r\n]*(?:\d{1,3}[、．.]|[（(]\d{1,3}[）)])(?=\s|[^0-9])")
CLASSIFICATION_RULES = (
    ("法律适用", r"法律适用|适用法律|准据法|适用.{0,12}(?:法律|民法典)"),
    ("争议解决", r"争议|仲裁|管辖|纠纷解决|人民法院|诉讼"),
    ("违约责任", r"违约|赔偿责任|违约金|免责"),
    ("保密", r"保密|商业秘密|秘密信息|保密信息"),
    ("付款", r"付款|支付|价款|价金|费用|租金|结算|定金|预付款|发票|报酬"),
    ("期限终止", r"合同期限|履行期限|有效期|解除|终止|续约|期限|生效"),
    ("标的交付", r"交付|标的|质量|验收|供货|货物|服务内容|工作内容|租赁物|租赁事项|项目范围"),
    ("权利义务", r"权利|义务|双方责任|甲方责任|乙方责任|承诺"),
)


def _classify(text: str) -> str:
    # A heading has priority over references buried inside a long article.
    article = ARTICLE.match(text)
    heading_text = text[article.end():] if article else text
    lines = [line.strip() for line in heading_text.splitlines() if line.strip()]
    heading = "".join(lines[:2])[:80]
    heading = re.split(r"[。；;]", heading, maxsplit=1)[0]
    for scope in (heading, text):
        for category, pattern in CLASSIFICATION_RULES:
            if re.search(pattern, scope):
                return category
    return "其他"


def _trim_span(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _segments(text: str) -> tuple[list[tuple[int, int]], str, float]:
    for pattern, method, confidence in (
        (ARTICLE, "article_heading", 0.90),
        (CHINESE_NUMBER, "chinese_numbered_heading", 0.75),
        (ARABIC_NUMBER, "arabic_numbered_heading", 0.70),
    ):
        starts = [match.start() for match in pattern.finditer(text)]
        if starts:
            if starts[0] > 0:
                starts.insert(0, 0)
            return list(zip(starts, starts[1:] + [len(text)])), method, confidence
    blank_boundaries = list(re.finditer(r"\r?\n[^\S\r\n]*\r?\n", text))
    if blank_boundaries:
        starts = [0] + [match.end() for match in blank_boundaries]
        ends = [match.start() for match in blank_boundaries] + [len(text)]
        return list(zip(starts, ends)), "blank_line_paragraph", 0.55
    physical_lines = list(re.finditer(r"[^\r\n]+", text))
    if len(physical_lines) > 1:
        return [(match.start(), match.end()) for match in physical_lines], "physical_line_paragraph", 0.50
    sentences = list(re.finditer(r"[^。！？!?；;]+[。！？!?；;]*|[。！？!?；;]+", text))
    return [(match.start(), match.end()) for match in sentences], "sentence_fallback", 0.40


def clause_extractor(state: AgentState) -> ExtractionUpdate:
    """Slice original Unicode text at rule-detected structural boundaries."""
    mode = state.get("mode", "offline_stub")
    if mode == "offline_stub":
        return {
            "extraction_result": {
                "status": "stub", "clauses": [], "template_blank": None,
                "message": "待 W2 实现条款抽取；本次未抽取条款。",
            },
            "events": ["clause_extractor"],
        }
    if mode != "rule_based":
        raise ValueError(f"Unsupported extraction mode: {mode}")
    text = state.get("text", "")
    if not isinstance(text, str):
        raise TypeError("Contract text must be a string")
    if not text.strip():
        return {"clauses": [], "extraction_result": {
            "status": "empty", "clauses": [], "message": "原文为空或仅含空白，未抽取条款。",
            "method": "structural_rules_v1; 当前为规则实现，未接 LLM。", "template_blank": analyze_template_blank(text)},
            "events": ["clause_extractor"]}
    spans, method, confidence = _segments(text)
    clauses = []
    for start, end in spans:
        start, end = _trim_span(text, start, end)
        if start == end:
            continue
        fragment = text[start:end]
        clauses.append({"clause_type": _classify(fragment), "text": fragment,
                        "start_offset": start, "end_offset": end,
                        "confidence": confidence, "segmentation_method": method,
                        "confidence_basis": "结构边界启发值；不是概率、模型置信度或实测准确率。"})
    return {"clauses": clauses, "extraction_result": {
        "status": "success" if clauses else "empty", "clauses": clauses, "template_blank": analyze_template_blank(text),
        "message": f"已按结构规则抽取 {len(clauses)} 段；类别为关键词归类，未读取已有条款标注。当前为规则实现，未接 LLM。",
        "method": f"structural_rules_v1/{method}; Unicode字符左闭右开偏移；confidence为结构启发值，非概率；类别不覆盖CUAD全部41类。"},
        "events": ["clause_extractor"]}
