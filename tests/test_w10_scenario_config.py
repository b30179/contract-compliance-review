"""W10 场景标签配置真正约束分类输出（D06）+ 场景分类异常不留静默（D07）。

背景：W10 交叉审核报告指出两点——
- D06：CONTRACT_REVIEW_SCENARIO_LABELS 只在 normalize_scenario_label 生效，
  文本打分仍在六个标签里选优，配置成「采购,销售」时租赁文本仍被判「租赁」。
- D07：场景分类异常时 supervisor 直接返回初始 update，没有 scenario_method/reason，
  失败被静默吞掉。

本文件锁住这两条修复：配置的允许集合是硬约束，分类异常必须留痕。
"""

import unittest

from src.agents import supervisor as supervisor_module
from src.agents.scenario import (
    DEFAULT_SCENARIO_LABELS,
    ENV_SCENARIO_LABELS,
    SCENARIO_UNRESOLVED,
    allowed_scenario_labels,
    classify_scenario,
)
from src.agents.supervisor import _real_supervisor


LEASE_TEXT = ("租赁合同\n出租人将房屋出租给承租人使用，承租人按期支付租金，"
              "并在租赁期满后返还押金。租赁物为房屋，租金按月支付，租赁期限一年。")
PURCHASE_TEXT = ("采购合同\n甲方为需方，通过招标投标方式采购货物，供应商交付货物后"
                  "甲方验收并支付价款。采购清单与验收标准在附件中约定。")


class ScenarioAllowListTests(unittest.TestCase):
    def test_default_allow_list_is_six_labels(self):
        self.assertEqual(allowed_scenario_labels({}), DEFAULT_SCENARIO_LABELS)

    def test_narrowed_allow_list_rejects_label_outside_set(self):
        environment = {ENV_SCENARIO_LABELS: "采购,销售"}
        decision = classify_scenario(LEASE_TEXT, environment=environment)
        self.assertEqual(decision["label"], SCENARIO_UNRESOLVED)
        self.assertNotIn(decision["label"], {"租赁", "采购", "销售"})
        self.assertIn("租赁", decision["reason"])

    def test_narrowed_allow_list_still_classifies_allowed_label(self):
        environment = {ENV_SCENARIO_LABELS: "采购,销售"}
        decision = classify_scenario(PURCHASE_TEXT, environment=environment)
        self.assertEqual(decision["label"], "采购")
        self.assertEqual(decision["method"], "text_evidence_v1")

    def test_default_allow_list_still_classifies_lease(self):
        decision = classify_scenario(LEASE_TEXT, environment={})
        self.assertEqual(decision["label"], "租赁")


class SupervisorClassificationErrorTests(unittest.TestCase):
    def test_classification_error_is_recorded_not_swallowed(self):
        original = supervisor_module.classify_scenario

        def boom(*args, **kwargs):
            raise ValueError("scenario probe failure")

        supervisor_module.classify_scenario = boom
        try:
            update = _real_supervisor({"text": PURCHASE_TEXT})
        finally:
            supervisor_module.classify_scenario = original
        self.assertEqual(update["scenario"], SCENARIO_UNRESOLVED)
        self.assertEqual(update["scenario_method"], "classification_error")
        self.assertEqual(update["scenario_confidence"], 0.0)
        self.assertIn("场景分类异常", update["scenario_reason"])
        self.assertTrue(update["errors"])
        self.assertEqual(update["errors"][0]["stage"], "supervisor")
        self.assertIn("场景分类失败", update["errors"][0]["message"])
        self.assertEqual(update["scenario_policy"]["label"], SCENARIO_UNRESOLVED)


if __name__ == "__main__":
    unittest.main()
