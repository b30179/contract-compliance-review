"""Daily penalty notation preserves the rate, raw span and existing threshold."""
import pytest

from src.agents.compliance_checker import evaluate_rules


def penalty(text, offset=0):
    return [hit for hit in evaluate_rules(text, offset) if hit["rule_id"] == "R-DAILY-PENALTY"]


@pytest.mark.parametrize(("text", "literal", "percent"), [
    ("每逾期一天，乙方按逾期金额的千分之三支付违约金", "千分之三", 0.3),
    ("每逾期一日，按合同价格的千分之五支付违约金", "千分之五", 0.5),
    ("每日按金额的千分之十二点五支付违约金。", "千分之十二点五", 1.25),
    ("每日按金额的千分之 ３．５支付违约金。", "千分之 ３．５", 0.35),
    ("每日按本合同价款\n总金额的 0.5 %向甲方支付违约金", "0.5 %", 0.5),
    ("每日按合同金额0.5%支付违约金。", "0.5%", 0.5),
    ("每日按合同金额０．５％支付违约金。", "０．５％", 0.5),
    ("每日按合同金额0．５ %支付违约金。", "0．５ %", 0.5),
    ("每日按合同金额0.5％支付违约金。", "0.5％", 0.5),
    ("每逾期一日，乙方按逾期金额的0.3%向甲方支付\n违约金。", "0.3%", 0.3),
    ("每日按合同总额的0.5%支付违\n约金。", "0.5%", 0.5),
])
def test_daily_penalty_preserves_raw_notation(text, literal, percent):
    hit, = penalty(text, offset=13)
    assert hit["daily_percent"] == pytest.approx(percent)
    assert (hit["weight"], hit["risk_level"]) == (50, "中")
    assert hit["review_threshold_percent"] == 0.1
    assert hit["threshold_is_legal_limit"] is False
    assert hit["matched_text"].endswith(literal)
    assert text[hit["start_offset"] - 13:hit["end_offset"] - 13] == hit["matched_text"]


@pytest.mark.parametrize("text", [
    "每日按总额千分之一作为违约金。",
    "每日按总额千分之零点五作为违约金。",
    "每日按合同金额０．１％支付违约金。",
    "每日按本合同价款\n总金额的 0.05 %向甲方支付违约金",
    "基金每日收益率0.5 %。",
    "每日按金额0.5 %。违约金另行约定。",
    "每日记录工时。另按金额0.5%支付违约金。",
    "每逾期一天，乙方按逾期金额的千分之五支付滞纳金。",
    "第一条 每日按金额0.5%计息\n第二条 违约金另行约定。",
    "每日收益率0.5%\n\n违约金按合同约定。",
    "1. 每日按金额0.5%计息\n2. 违约金另行约定。",
])
def test_at_or_below_threshold_or_without_same_sentence_penalty_is_rejected(text):
    assert penalty(text) == []


def test_thousandth_and_parenthetical_equivalent_are_not_counted_twice():
    text = "每逾期一日，应按逾期提供服务所涉金额的千分之三(3‰)按日向甲方支付违约金"
    hit, = penalty(text)
    assert hit["matched_text"].endswith("千分之三")
    assert hit["daily_percent"] == pytest.approx(0.3)
