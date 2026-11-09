"""W25 场景重点检查项展示层：报告显式列出重点检查项与本次命中（不改判定）。

覆盖口径：
- 报告「场景判定与审查政策」段落列出该场景的重点检查项与本次命中其中哪几项；
- 重点检查项只来自场景政策，不参与风险分、风险分布与规则命中；
- 每条检查项至少出现在一个场景的重点列表里，场景未确定桶也保留与场景无关的两项。
"""

import unittest

from src.agents.report_generator import report_generator
from src.agents.scenario import (
    DEFAULT_SCENARIO_LABELS,
    SCENARIO_UNRESOLVED,
    policy_for,
)

KNOWN_RULES = {
    "R-ABSOLUTE-EXEMPTION",
    "R-OLD-CONTRACT-LAW",
    "R-UNILATERAL-DISCRETION",
    "R-DAILY-PENALTY",
    "R-TEMPLATE-BLANK",
}


def _state(label, method="text_evidence_v1", confidence=0.9, focus=None):
    policy = policy_for(label)
    compliance = {
        "status": "empty",
        "findings": [],
        "law_ref": [],
        "risk_score": None,
        "risk_score_scale": {},
        "risk_distribution": {},
        "summary": "",
        "total_clauses": 0,
        "rag": {},
    }
    if focus is not None:
        compliance["scenario_focus"] = focus
    return {
        "type": "其他",
        "original_type": "其他",
        "text": "采购合同",
        "clauses": [],
        "review_date": "2026-11-09",
        "mode": "rule_based",
        "scenario": label,
        "scenario_method": method,
        "scenario_confidence": confidence,
        "scenario_evidence": [{"signal": "采购合同", "source": "标题", "weight": 4.0}],
        "scenario_reason": "标题命中「采购合同」，判定为「采购」场景。",
        "scenario_policy": policy,
        "compliance_result": compliance,
    }


class ScenarioFocusReportTests(unittest.TestCase):
    def test_report_lists_focus_rules_and_matches(self):
        markdown = report_generator(
            _state("采购", focus={"focus_rule_ids": ["R-OLD-CONTRACT-LAW", "R-TEMPLATE-BLANK"],
                                  "matched_focus_rule_ids": ["R-TEMPLATE-BLANK"]})
        )["report_result"]["markdown"]
        self.assertIn("本场景重点检查项", markdown)
        self.assertIn("R-OLD-CONTRACT-LAW", markdown)
        self.assertIn("本次命中其中：R-TEMPLATE-BLANK", markdown)

    def test_report_states_focus_does_not_change_scoring(self):
        markdown = report_generator(_state("采购"))["report_result"]["markdown"]
        self.assertIn("重点检查项说明", markdown)
        self.assertIn("命中与否与风险分不随场景改变", markdown)

    def test_unresolved_bucket_keeps_scenario_independent_items(self):
        markdown = report_generator(
            _state(SCENARIO_UNRESOLVED, method="unresolved", confidence=0.0)
        )["report_result"]["markdown"]
        self.assertIn("R-TEMPLATE-BLANK", markdown)
        self.assertIn("R-OLD-CONTRACT-LAW", markdown)
        self.assertIn("本次命中其中：无", markdown)

    def test_every_focus_list_only_uses_known_rules(self):
        for label in list(DEFAULT_SCENARIO_LABELS) + [SCENARIO_UNRESOLVED]:
            with self.subTest(label=label):
                focus = policy_for(label)["focus_rule_ids"]
                self.assertTrue(focus)
                self.assertTrue(set(focus) <= KNOWN_RULES)

    def test_each_rule_appears_in_at_least_one_scenario(self):
        covered = set()
        for label in list(DEFAULT_SCENARIO_LABELS) + [SCENARIO_UNRESOLVED]:
            covered.update(policy_for(label)["focus_rule_ids"])
        self.assertEqual(covered, KNOWN_RULES)

    def test_focus_text_falls_back_to_policy_when_compliance_has_no_focus(self):
        markdown = report_generator(_state("租赁"))["report_result"]["markdown"]
        self.assertIn("R-ABSOLUTE-EXEMPTION", markdown)
        self.assertIn("本次命中其中：无", markdown)


if __name__ == "__main__":
    unittest.main()
