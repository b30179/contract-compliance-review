"""P0-c: two rule patterns gain the forms measured by the recall audit.

R-TEMPLATE-BLANK also matches a clause whose body is left empty, and
R-UNILATERAL-DISCRETION also matches "the interpretation right belongs to X"
when X is not one of the four names written in the original pattern. Weights,
risk levels and every other rule stay untouched.
"""
from src.agents.compliance_checker import RULES, evaluate_rules


def ids(text):
    return [item["rule_id"] for item in evaluate_rules(text)]


def test_rule_weights_and_levels_are_unchanged():
    weights = {rule["rule_id"]: (rule["weight"], rule["risk_level"]) for rule in RULES}
    assert weights == {
        "R-OLD-CONTRACT-LAW": (50, "中"),
        "R-ABSOLUTE-EXEMPTION": (80, "高"),
        "R-UNILATERAL-DISCRETION": (50, "中"),
        "R-DAILY-PENALTY": (50, "中"),
        "R-TEMPLATE-BLANK": (20, "低"),
    }


def test_template_blank_matches_empty_clause_body():
    assert "R-TEMPLATE-BLANK" in ids("第二条 质量要求： 。")
    assert "R-TEMPLATE-BLANK" in ids("第三条　履行期限：。")


def test_template_blank_still_ignores_filled_clauses():
    assert ids("第二条 质量要求：见附件。") == []
    assert ids("第三条 履行期限：自合同生效之日起三十日内完成。") == []


def test_unilateral_discretion_matches_any_holder_of_the_interpretation_right():
    assert "R-UNILATERAL-DISCRETION" in ids("本合同最终解释权归活动方所有。")
    assert "R-UNILATERAL-DISCRETION" in ids("本合同最终解释权归甲方所有。")


def test_mutual_interpretation_right_is_not_a_signal():
    assert ids("本合同最终解释权归双方所有。") == []
    assert ids("本合同最终解释权归各方所有。") == []


def test_negation_guard_still_applies():
    assert ids("甲方不得保留最终解释权。") == []
