"""Product checks for the chosen W20 absolute exemption context."""
import pytest

from src.agents.compliance_checker import evaluate_rules


def exemption(text, offset=0):
    return [hit for hit in evaluate_rules(text, offset) if hit["rule_id"] == "R-ABSOLUTE-EXEMPTION"]


@pytest.mark.parametrize(("text", "quote"), [
    ("甲方不承担任何责任。", "不承担任何责任"),
    ("在承保的情形之外，其不承担保险责任。", "不承担保险责任"),
    ("第三条 一般约定：保险人不负责赔偿。", "不负责赔偿"),
    ("已作特别提示，保险公司不负责赔付。", "不负责赔付"),
    ("对交付损失，乙方不予承担赔偿责任。", "不予承担赔偿"),
    ("如实告知由双方确认。保险人不负责赔偿。", "不负责赔偿"),
])
def test_qualified_denial_returns_exact_original_span(text, quote):
    hit, = exemption(text, offset=11)
    assert hit["matched_text"] == quote
    assert text[hit["start_offset"] - 11:hit["end_offset"] - 11] == quote
    assert (hit["weight"], hit["risk_level"]) == (80, "高")


@pytest.mark.parametrize("text", [
    "责任免除条款、免赔额或者减轻保险人责任的条款",
    "甲方不得约定不承担任何责任。",
    "甲方不承担。乙方应支付赔偿款。",
    "甲方不承担。保险人负责赔偿。",
    "甲方不承担相应费用。",
    "犹豫期\\n在此期间发生事故，我们不承担保险责任。",
    "合同效力中止期间，保险人不承担保险责任。",
    "未及时通知造成的部分，保险人不承担保险责任。",
    "未如实告知时，保险人不承担保险责任。",
    "退换货产生的运费，甲方不承担任何赔偿责任。",
    "乙方不承担本项保险金的给付责任。",
])
def test_mention_negation_or_limited_context_is_excluded(text):
    assert exemption(text) == []


def test_one_known_insurance_control_remains_a_false_positive():
    # W19 cpic::合同成立与生. Keep the actual PDF-extraction line wrap.
    text = "自我们收到您解除合同的通知书时，本合同即被解除，合同解除前\\n发生的保险事故我们不承担保险责任。"
    hit, = exemption(text)
    assert hit["matched_text"] == "不承担保险责任"
    assert text[hit["start_offset"]:hit["end_offset"]] == "不承担保险责任"
