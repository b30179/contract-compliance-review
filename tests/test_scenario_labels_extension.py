"""W53 扩展标签集：新增 7 类合同类型的离线验证。

覆盖口径：
- 学院《题目》要求的五类 + 产品扩展类共 13 类，均可配置、可路由到对应审查政策；
- 扩展只增加识别能力，不改变既有 6 类的判定结果；
- 标题信号被更具体的信号包含时，泛化标签不参与竞争（「物业服务合同」不再被「服务合同」抢走）；
- LLM 解析层接受扩展后的候选标签，仍然拒绝不在候选集内的标签。
"""

import json
import unittest

from src.agents.scenario import (
    DEFAULT_SCENARIO_LABELS,
    ENV_SCENARIO_LABELS,
    FORBIDDEN_LABELS,
    SCENARIO_UNRESOLVED,
    allowed_scenario_labels,
    classify_scenario,
    policy_for,
)
from src.agents.scenario_llm import parse_classification


NL = chr(10)
NEW_LABELS = ("建设工程", "承揽", "技术开发", "委托代理", "运输物流", "物业服务", "借款融资")
KNOWN_RULES = {"R-ABSOLUTE-EXEMPTION", "R-OLD-CONTRACT-LAW", "R-UNILATERAL-DISCRETION",
               "R-DAILY-PENALTY", "R-TEMPLATE-BLANK"}

NEW_SAMPLES = (
    ("建设工程", "建设工程施工合同",
     "发包人与承包人就工程施工事项达成协议，工程款按进度支付，竣工验收合格后办理竣工结算，"
     "质量保修期按约定执行，双方对工程变更与签证手续另行确认。"),
    ("承揽", "定作承揽合同",
     "定作人与承揽人就工作成果的加工达成协议，承揽人按约定交付工作成果，定作人验收后支付报酬，"
     "原材料由定作人提供并按期交付，逾期交付按约定承担责任。"),
    ("技术开发", "技术开发合同",
     "委托方与研究开发方就技术指标与里程碑达成一致，研发失败的风险按约定分担，"
     "成果交付并验收后确认知识产权归属与后续使用范围，双方对技术秘密承担保密义务。"),
    ("委托代理", "委托代理合同",
     "委托人委托受托代理人办理具体事务，代理权限以书面载明为限，转委托需事先同意，"
     "佣金按事项完成情况结算，代理终止后的责任按约处理。"),
    ("运输物流", "货物运输合同",
     "托运人与承运人约定运输路线与时限，货损灭失责任由承运人承担，运费结算与签收单据作为依据，"
     "装卸费用与异常情形处理方式另有约定。"),
    ("物业服务", "物业服务合同",
     "物业服务人与业主约定服务项目与质量标准，物业费按月计收，公共收益与维修资金使用须经业主大会决定，"
     "解约与退出机制按合同约定办理。"),
    ("借款融资", "借款合同",
     "借款人向出借人借款，利率按约定执行，还款计划分三期履行，担保安排以书面签署的担保文件为准，"
     "用途限制与逾期责任在合同中列明。"),
)

OLD_SAMPLES = (
    ("销售", "销售合同", "甲方为出卖人，乙方为买受人，出卖人应当交付标的物，买受人支付价款。"),
    ("采购", "采购合同", "甲方为需方，通过招标投标方式采购货物，供应商交付货物后甲方验收并支付价款。"),
    ("服务", "服务合同", "甲方委托乙方提供技术服务，乙方提交服务成果并按约定收取服务费，甲方验收后支付报酬。"),
    ("雇佣", "劳动合同", "用人单位与劳动者订立劳动合同，约定试用期与社会保险事项，并按时足额支付劳动报酬。"),
    ("合作", "合作协议", "双方就共同出资开展合作项目，明确分工与收益分配，并约定退出机制与违约责任。"),
    ("租赁", "租赁合同", "出租人将房屋出租给承租人使用，承租人按期支付租金，并在租赁期满后返还押金。"),
)


class ExtendedLabelSetTests(unittest.TestCase):
    def test_default_label_set_contains_five_assignment_labels_plus_extensions(self):
        labels = allowed_scenario_labels({})
        self.assertEqual(labels, DEFAULT_SCENARIO_LABELS)
        for required in ("销售", "采购", "服务", "雇佣", "合作"):
            self.assertIn(required, labels)
        for added in NEW_LABELS:
            self.assertIn(added, labels)
        self.assertEqual(len(labels), 13)
        for forbidden in FORBIDDEN_LABELS:
            self.assertNotIn(forbidden, labels)

    def test_environment_can_narrow_the_label_set(self):
        narrowed = allowed_scenario_labels({ENV_SCENARIO_LABELS: "销售, 采购 , 建设工程"})
        self.assertEqual(narrowed, ("销售", "采购", "建设工程"))
        self.assertNotIn("服务", narrowed)

    def test_every_new_label_has_a_complete_review_policy(self):
        for label in NEW_LABELS:
            with self.subTest(label=label):
                policy = policy_for(label)
                for key in ("label", "retrieval_terms", "clause_keywords", "focus_rule_ids",
                            "prompt_focus", "review_focus", "basis"):
                    self.assertIn(key, policy)
                self.assertEqual(policy["label"], label)
                self.assertTrue(policy["retrieval_terms"])
                self.assertTrue(policy["clause_keywords"])
                self.assertTrue(set(policy["focus_rule_ids"]) <= KNOWN_RULES)
                self.assertNotIn("通用政策审查", policy["review_focus"])


class ExtendedClassifierTests(unittest.TestCase):
    def test_deterministic_layer_recognises_every_new_label(self):
        for label, title, body in NEW_SAMPLES:
            with self.subTest(label=label):
                decision = classify_scenario(title + NL + body)
                self.assertEqual(decision["label"], label)
                self.assertEqual(decision["method"], "text_evidence_v1")
                self.assertTrue(decision["evidence"])
                self.assertGreater(decision["confidence"], 0.0)
                self.assertEqual(decision["policy"]["label"], label)

    def test_extension_does_not_change_the_original_six_labels(self):
        for label, title, body in OLD_SAMPLES:
            with self.subTest(label=label):
                decision = classify_scenario(title + NL + body)
                self.assertEqual(decision["label"], label)

    def test_specific_title_signal_wins_over_the_generic_one(self):
        decision = classify_scenario(NEW_SAMPLES[5][1] + NL + NEW_SAMPLES[5][2])
        self.assertEqual(decision["label"], "物业服务")
        self.assertIn("更具体", decision["reason"])

    def test_technical_development_is_not_swallowed_by_cooperation(self):
        text = "技术合作协议" + NL + "双方就技术指标与里程碑达成一致，成果交付与知识产权归属按约定执行，收益分配与退出机制另行约定。"
        decision = classify_scenario(text)
        self.assertEqual(decision["label"], "技术开发")

    def test_short_text_is_still_refused(self):
        decision = classify_scenario("第一条 付款" + NL + "甲方按照约定支付工程款。")
        self.assertEqual(decision["label"], SCENARIO_UNRESOLVED)


class ExtendedLlmParsingTests(unittest.TestCase):
    def _answer(self, label, evidence, reason="标题与正文指向该类合同。", confidence=0.7):
        return json.dumps({"classification": {"label": label, "confidence": confidence,
                                             "evidence": evidence, "reason": reason}},
                          ensure_ascii=False)

    def test_parser_accepts_an_extended_label(self):
        labels = allowed_scenario_labels({})
        content = self._answer("建设工程", "建设工程施工合同")
        parsed = parse_classification(content, "建设工程施工合同" + NL + "正文内容。", labels)
        self.assertEqual(parsed["label"], "建设工程")
        self.assertEqual(parsed["evidence_match"], "exact")
        self.assertEqual(parsed["confidence"], 0.7)

    def test_parser_still_refuses_a_label_outside_the_candidate_set(self):
        labels = allowed_scenario_labels({ENV_SCENARIO_LABELS: "销售,采购"})
        content = self._answer("建设工程", "建设工程施工合同")
        with self.assertRaises(Exception) as caught:
            parse_classification(content, "建设工程施工合同", labels)
        self.assertIn("scenario_invalid_label", str(caught.exception))
