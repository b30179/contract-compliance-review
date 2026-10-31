"""W10 场景分类：标签集、文本证据分类、政策路由与「只追加不改分」的回归测试。

覆盖口径：
- 业务标签集合可配置，且「其他」「未确定」永远不会成为业务标签；
- 分类优先级为 人工指定 > 来源侧分类 > 文本证据，证据不足时拒判为「未确定」；
- 场景只选择审查政策（检索范围 / 规则侧重 / 提示词侧重），基础候选、法条清单、
  风险分与风险分布一律不被改写；
- 来源类别（type）不被场景预测覆盖。
"""

import inspect
import json
from pathlib import Path
import tempfile
import unittest

from src.agents.compliance_checker import compliance_checker
from src.agents.report_generator import report_generator
from src.agents.scenario import (
    DEFAULT_SCENARIO_LABELS,
    ENV_SCENARIO_LABELS,
    FORBIDDEN_LABELS,
    SCENARIO_UNRESOLVED,
    allowed_scenario_labels,
    classify_scenario,
    normalize_scenario_label,
    policy_for,
)
from src.agents.state import AgentState
from src.agents.supervisor import build_graph
from src.services.review import _display_result
from src.services.workspace import WorkspaceFacade
from tests.test_rag import ROOT


CLAUSE_PAYMENT = "甲方按照约定支付货款。"
CLAUSE_PENALTY = "乙方应当按合同总价每日支付5‰违约金。"
CLAUSE_GOODS = "需方对货物数量与包装应当核对确认。"

LAW_ROWS = [
    ("fixture-civil-code", "中华人民共和国民法典（测试夹具）", "第五百七十七条",
     "甲方按照约定支付货款。当事人应当按照约定全面履行自己的义务，违约责任按照合同约定处理。"),
    ("fixture-labour-law", "中华人民共和国劳动合同法（测试夹具）", "第十条",
     "用人单位应当与劳动者订立劳动合同，约定试用期与社会保险事项，并按时足额支付劳动报酬。"),
    ("fixture-bidding-law", "中华人民共和国招标投标法（测试夹具）", "第三条",
     "招标投标活动应当遵循公开、公平、公正和诚实信用的原则。采购合同应当明确验收结算方式与违约责任。"
     "甲方应依照采购清单备货并交付，在验收合格后支付相应价款。"),
]

SCENARIO_SAMPLES = [
    ("销售", "销售合同\n甲方为出卖人，乙方为买受人，出卖人应当交付标的物，买受人支付价款。"),
    ("采购", "采购合同\n甲方为需方，通过招标投标方式采购货物，供应商交付货物后甲方验收并支付价款。"),
    ("服务", "服务合同\n甲方委托乙方提供技术服务，乙方提交服务成果并按约定收取服务费，甲方验收后支付报酬。"),
    ("雇佣", "劳动合同\n用人单位与劳动者订立劳动合同，约定试用期与社会保险事项，并按时足额支付劳动报酬。"),
    ("合作", "合作协议\n双方就共同出资开展合作项目，明确分工与收益分配，并约定退出机制与违约责任。"),
    ("租赁", "租赁合同\n出租人将房屋出租给承租人使用，承租人按期支付租金，并在租赁期满后返还押金。"),
]


def law_record(record_id, title, article, text):
    """Explicit synthetic fixture, not a claimed real statute."""
    return {
        "record_id": record_id, "record_kind": "law", "text": text,
        "source": {"dataset": "china-law-mcp", "path": "tests/fixture-only-not-real-law",
                   "record_id": record_id, "license": "test-only"},
        "raw_fields": {"law_id": "fixture-only", "status": "现行有效"},
        "law_metadata": {"law_name": title, "status": "现行有效",
                         "publish_date": "2020-01-01", "effective_date": "2020-02-01",
                         "version_date": "2020-01-01"},
        "law_ref": [{"law_title": title, "article_number": article, "status": "现行有效"}],
    }


class ScenarioLabelTests(unittest.TestCase):
    def test_default_label_set_excludes_forbidden_labels(self):
        labels = allowed_scenario_labels({})
        self.assertEqual(labels, DEFAULT_SCENARIO_LABELS)
        for forbidden in FORBIDDEN_LABELS:
            self.assertNotIn(forbidden, labels)

    def test_label_set_is_configurable_by_environment(self):
        environment = {ENV_SCENARIO_LABELS: "销售, 采购 ,销售,,服务"}
        self.assertEqual(allowed_scenario_labels(environment), ("销售", "采购", "服务"))
        self.assertEqual(allowed_scenario_labels({ENV_SCENARIO_LABELS: "其他,未确定"}),
                         DEFAULT_SCENARIO_LABELS)
        self.assertEqual(allowed_scenario_labels({ENV_SCENARIO_LABELS: ""}),
                         DEFAULT_SCENARIO_LABELS)

    def test_normalize_maps_legacy_names_and_refuses_other(self):
        self.assertEqual(normalize_scenario_label("采购"), "采购")
        self.assertEqual(normalize_scenario_label("劳务"), "服务")
        self.assertIsNone(normalize_scenario_label("其他"))
        self.assertIsNone(normalize_scenario_label("外星人合同"))
        self.assertIsNone(normalize_scenario_label(""))


class ScenarioClassifierTests(unittest.TestCase):
    def test_text_evidence_classifies_every_business_scenario(self):
        for label, text in SCENARIO_SAMPLES:
            with self.subTest(label=label):
                decision = classify_scenario(text)
                self.assertEqual(decision["label"], label)
                self.assertEqual(decision["method"], "text_evidence_v1")
                self.assertTrue(decision["evidence"])
                self.assertGreater(decision["confidence"], 0.0)
                self.assertEqual(decision["policy"]["label"], label)

    def test_ambiguous_stance_is_refused_instead_of_guessed(self):
        text = ("合同\n"
                "甲方为采购方需方，乙方为出卖人，双方就货物买卖事宜协商，"
                "采购货物与销售货物的数量、价款与交付期限等条款由双方另行确认。")
        decision = classify_scenario(text)
        self.assertEqual(decision["label"], SCENARIO_UNRESOLVED)
        self.assertEqual(decision["method"], "unresolved")
        self.assertIn("立场", decision["reason"])

    def test_short_text_is_refused(self):
        decision = classify_scenario("第一条 付款\n甲方按照约定支付货款。")
        self.assertEqual(decision["label"], SCENARIO_UNRESOLVED)
        self.assertTrue(decision["reason"])
        self.assertLessEqual(decision["confidence"], 0.3)

    def test_manual_selection_wins_and_invalid_manual_value_is_ignored(self):
        manual = classify_scenario(SCENARIO_SAMPLES[0][1], override="服务")
        self.assertEqual(manual["label"], "服务")
        self.assertEqual(manual["method"], "manual_selection")
        ignored = classify_scenario(SCENARIO_SAMPLES[0][1], override="外星人合同")
        self.assertNotEqual(ignored["method"], "manual_selection")
        self.assertEqual(ignored["label"], "销售")

    def test_source_side_override_is_used_before_text_evidence(self):
        decision = classify_scenario(SCENARIO_SAMPLES[0][1], source_override="采购")
        self.assertEqual(decision["label"], "采购")
        self.assertEqual(decision["method"], "source_classification_override")

    def test_classification_is_deterministic(self):
        text = SCENARIO_SAMPLES[1][1]
        self.assertEqual(classify_scenario(text), classify_scenario(text))

    def test_every_policy_declares_the_required_sections(self):
        known_rules = {"R-ABSOLUTE-EXEMPTION", "R-OLD-CONTRACT-LAW", "R-UNILATERAL-DISCRETION",
                       "R-DAILY-PENALTY", "R-TEMPLATE-BLANK"}
        for label in DEFAULT_SCENARIO_LABELS:
            with self.subTest(label=label):
                policy = policy_for(label)
                for key in ("label", "retrieval_terms", "clause_keywords", "focus_rule_ids",
                            "prompt_focus", "review_focus", "basis"):
                    self.assertIn(key, policy)
                self.assertTrue(policy["retrieval_terms"])
                self.assertTrue(set(policy["focus_rule_ids"]) <= known_rules)

    def test_unknown_label_falls_back_to_generic_policy(self):
        policy = policy_for("外星人合同")
        self.assertEqual(policy["label"], "外星人合同")
        self.assertEqual(policy["retrieval_terms"], [])


class ScenarioComplianceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(prefix="w10-scenario-", dir=ROOT / ".runtime/tests")
        cls.directory = Path(cls.temporary.name)
        cls.laws = cls.directory / "laws.jsonl"
        records = [law_record(*row) for row in LAW_ROWS]
        cls.laws.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records),
                            encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def state(self, texts):
        text = "\n".join(texts)
        clauses, offset = [], 0
        for clause in texts:
            clauses.append({"clause_type": "其他", "text": clause,
                            "start_offset": offset, "end_offset": offset + len(clause),
                            "confidence": 0.8})
            offset += len(clause) + 1
        return {
            "mode": "rule_based", "text": text, "clauses": clauses,
            "extraction_result": {"status": "success", "clauses": clauses},
            "review_date": "2026-10-31", "laws_path": str(self.laws),
            "rag_index_path": str(self.directory / "index"), "top_k": 3,
            "type": "其他", "original_type": "其他",
        }

    def scoped_state(self):
        state = self.state([CLAUSE_PAYMENT, CLAUSE_PENALTY, CLAUSE_GOODS])
        decision = classify_scenario("采购合同\n" + state["text"])
        state.update({
            "scenario": decision["label"], "scenario_method": decision["method"],
            "scenario_confidence": decision["confidence"], "scenario_evidence": decision["evidence"],
            "scenario_reason": decision["reason"], "scenario_policy": decision["policy"],
        })
        return state

    def test_scenario_policy_only_appends_and_never_rewrites_scores(self):
        plain = compliance_checker(self.state([CLAUSE_PAYMENT, CLAUSE_PENALTY, CLAUSE_GOODS]))
        scoped = compliance_checker(self.scoped_state())
        plain_result = plain["compliance_result"]
        scoped_result = scoped["compliance_result"]
        self.assertEqual(plain_result["risk_score"], scoped_result["risk_score"])
        self.assertEqual(plain_result["risk_distribution"], scoped_result["risk_distribution"])
        self.assertEqual(plain_result["law_ref"], scoped_result["law_ref"])
        self.assertEqual(plain_result["rag"]["candidate_count"], scoped_result["rag"]["candidate_count"])
        self.assertEqual(plain_result["rag"]["unique_candidate_count"],
                         scoped_result["rag"]["unique_candidate_count"])
        focus = scoped_result["scenario_focus"]
        self.assertEqual(focus["label"], "采购")
        self.assertIn("extra_retrieval_terms", focus)
        self.assertIn("matched_focus_rule_ids", focus)
        self.assertGreaterEqual(focus["extra_candidate_count"], 1)
        extras = []
        for finding in scoped_result["findings"]:
            for candidate in finding["candidates"]:
                if candidate.get("scenario_extra"):
                    extras.append(candidate)
        self.assertTrue(extras)
        for candidate in extras:
            self.assertTrue(candidate["candidate_only"])
        law_ref_ids = {item["record_id"] for item in scoped_result["law_ref"]}
        for candidate in extras:
            self.assertNotIn(candidate["record_id"], law_ref_ids)

    def test_source_category_is_never_overwritten_by_scenario(self):
        state = self.scoped_state()
        compliance_checker(state)
        self.assertEqual(state["type"], "其他")
        self.assertEqual(state["original_type"], "其他")
        markdown = report_generator(state)["report_result"]["markdown"]
        self.assertIn("- 类型：其他", markdown)
        self.assertIn("- 场景：采购", markdown)

    def test_agent_state_declares_the_scenario_fields(self):
        for field in ("scenario", "scenario_method", "scenario_confidence", "scenario_evidence",
                      "scenario_policy", "scenario_override"):
            self.assertIn(field, AgentState.__annotations__)


class ScenarioReportTests(unittest.TestCase):
    def state(self, label, method="text_evidence_v1", confidence=0.9):
        return {
            "type": "其他", "original_type": "其他", "text": "采购合同",
            "clauses": [], "review_date": "2026-10-31", "mode": "rule_based",
            "scenario": label, "scenario_method": method, "scenario_confidence": confidence,
            "scenario_evidence": [{"signal": "采购合同", "source": "标题", "weight": 4.0}],
            "scenario_reason": "标题命中「采购合同」，判定为「采购」场景。",
            "scenario_policy": policy_for(label),
            "compliance_result": {"status": "empty", "findings": [], "law_ref": [],
                                  "risk_score": None, "risk_score_scale": {},
                                  "risk_distribution": {}, "summary": "", "total_clauses": 0,
                                  "rag": {}},
        }

    def test_report_contains_both_source_type_and_scenario(self):
        markdown = report_generator(self.state("采购"))["report_result"]["markdown"]
        self.assertIn("- 类型：", markdown)
        self.assertIn("- 场景：采购", markdown)
        self.assertIn("## 场景判定与审查政策", markdown)
        self.assertNotIn("审查通过。", markdown)

    def test_unresolved_scenario_is_labelled_honestly(self):
        markdown = report_generator(self.state(SCENARIO_UNRESOLVED, method="unresolved",
                                               confidence=0.0))["report_result"]["markdown"]
        self.assertIn("- 场景：未确定", markdown)
        self.assertIn("未确定", markdown)


class ScenarioServiceLayerTests(unittest.TestCase):
    def finding(self, candidates):
        return {
            "clause_index": 0, "clause_type": "其他", "text": "需方对货物数量与包装应当核对确认。",
            "start_offset": 0, "end_offset": 19, "risk_level": "未判定", "matched_rules": [],
            "candidates": candidates, "opinion": " 检索结果仅为候选依据，未确认适用。",
        }

    def base_candidate(self, record_id, title):
        return {"record_id": record_id, "law_title": title, "article_number": "第一条",
                "text": "候选法条正文", "similarity": 0.5, "candidate_only": True}

    def test_display_result_keeps_scenario_extra_out_of_law_ref(self):
        business = self.base_candidate("law-business", "中华人民共和国民法典")
        off_topic = self.base_candidate("law-other", "某地方性法规（非商务主题）")
        extra = dict(business)
        extra.update({"record_id": "law-extra", "scenario_extra": True, "scenario_label": "采购"})
        rule_result = {
            "type": "其他", "text": "采购合同",
            "compliance_result": {"status": "success", "findings": [self.finding([business, off_topic, extra])],
                                  "law_ref": [], "rag": {"candidate_count": 0, "unique_candidate_count": 0}},
        }
        displayed, policy = _display_result(rule_result)
        compliance = displayed["compliance_result"]
        self.assertEqual([item["record_id"] for item in compliance["law_ref"]], ["law-business"])
        self.assertEqual(policy["kept_candidate_count"], 1)
        self.assertEqual(policy["removed_candidate_count"], 1)
        self.assertEqual(compliance["rag"]["candidate_count"], 1)
        self.assertEqual(compliance["rag"]["unique_candidate_count"], 1)
        kept = [item["record_id"] for item in compliance["findings"][0]["candidates"]]
        self.assertEqual(kept, ["law-business", "law-extra"])

    def test_display_result_without_scenario_extra_is_unchanged(self):
        business = self.base_candidate("law-business", "中华人民共和国民法典")
        rule_result = {
            "type": "其他", "text": "采购合同",
            "compliance_result": {"status": "success", "findings": [self.finding([business])],
                                  "law_ref": [], "rag": {"candidate_count": 0, "unique_candidate_count": 0}},
        }
        displayed, policy = _display_result(rule_result)
        compliance = displayed["compliance_result"]
        self.assertEqual([item["record_id"] for item in compliance["law_ref"]], ["law-business"])
        self.assertEqual(policy["kept_candidate_count"], 1)
        self.assertEqual(policy["removed_candidate_count"], 0)
        self.assertIn("商务法律主题筛选后仍仅为候选依据，未确认适用。",
                      compliance["findings"][0]["opinion"])


class ScenarioGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(prefix="w10-scenario-graph-", dir=ROOT / ".runtime/tests")
        cls.directory = Path(cls.temporary.name)
        cls.laws = cls.directory / "laws.jsonl"
        records = [law_record(*row) for row in LAW_ROWS]
        cls.laws.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records),
                            encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_graph_keeps_event_order_and_reports_the_scenario(self):
        text = "\n".join(["采购合同", CLAUSE_PAYMENT, CLAUSE_PENALTY, CLAUSE_GOODS])
        state = {
            "mode": "rule_based", "text": text, "type": "其他", "original_type": "其他",
            "review_date": "2026-10-31", "laws_path": str(self.laws),
            "rag_index_path": str(self.directory / "index"), "top_k": 3,
            "events": [], "errors": [], "timings": [],
        }
        result = build_graph("rule_based").invoke(state)
        self.assertEqual(result["events"], ["supervisor", "clause_extractor", "compliance_checker",
                                            "aggregate", "report_generator", "finalize"])
        self.assertEqual(result["scenario"], "采购")
        self.assertEqual(result["scenario_method"], "text_evidence_v1")
        self.assertTrue(result["scenario_evidence"])
        self.assertEqual(result["scenario_policy"]["label"], "采购")
        self.assertEqual(result["type"], "其他")
        markdown = result["report_result"]["markdown"]
        self.assertIn("- 场景：采购", markdown)
        self.assertIn("## 场景判定与审查政策", markdown)
        self.assertIn("- 类型：", markdown)
        self.assertNotIn("审查通过。", markdown)


class ScenarioWiringTests(unittest.TestCase):
    def test_api_and_facade_accept_a_manual_scenario(self):
        from src.api.workspace import create_workspace_app
        source = inspect.getsource(create_workspace_app)
        self.assertIn('scenario: str = Form("")', source)
        self.assertIn("scenario_override=scenario", source)
        self.assertIn("scenario_override", inspect.signature(WorkspaceFacade.review_bytes).parameters)
        self.assertIn("scenario_override", inspect.signature(WorkspaceFacade.upload).parameters)


if __name__ == "__main__":
    unittest.main()
