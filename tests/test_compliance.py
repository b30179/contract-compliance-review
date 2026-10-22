"""Rule semantics and checker integration with a real tiny persistent index."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from src.agents.compliance_checker import compliance_checker, evaluate_rules
from tests.test_rag import ROOT, fixture_law


class ComplianceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(prefix="compliance-fixture-", dir=ROOT / ".runtime/tests")
        cls.directory = Path(cls.temporary.name)
        cls.laws = cls.directory / "laws.jsonl"
        cls.laws.write_text(json.dumps(fixture_law(), ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def state(self, texts):
        text = "\n".join(texts)
        clauses, offset = [], 0
        for clause in texts:
            clauses.append({"clause_type": "违约责任", "text": clause,
                            "start_offset": offset, "end_offset": offset + len(clause),
                            "confidence": 0.8})
            offset += len(clause) + 1
        return {"mode": "rule_based", "text": text, "clauses": clauses,
                "extraction_result": {"status": "success", "clauses": clauses},
                "review_date": "2026-10-21", "laws_path": str(self.laws),
                "rag_index_path": str(self.directory / "index"), "top_k": 3}

    def test_fixed_priorities_exact_evidence_and_max_not_sum(self):
        state = self.state(["根据《中华人民共和国合同法》，甲方不承担任何责任。", "金额：______元。"])
        original = copy.deepcopy(state)
        result = compliance_checker(state)["compliance_result"]
        self.assertEqual(state, original)
        self.assertEqual(result["risk_score"], 80)
        self.assertEqual(result["risk_distribution"], {"高": 1, "中": 0, "低": 1, "未判定": 0})
        self.assertNotIn("CCL", result["risk_score_scale"]["name"])
        for finding in result["findings"]:
            for rule in finding["matched_rules"]:
                self.assertEqual(state["text"][rule["start_offset"]:rule["end_offset"]], rule["matched_text"])

    def test_negative_phrases_do_not_raise_absolute_exemption_signal(self):
        for text in ("甲方不得约定不承担任何责任。", "不得免除其全部责任。"):
            with self.subTest(text=text):
                self.assertNotIn("R-ABSOLUTE-EXEMPTION", [item["rule_id"] for item in evaluate_rules(text)])
        self.assertIn("R-ABSOLUTE-EXEMPTION", [item["rule_id"] for item in evaluate_rules("甲方不承担任何责任。")])

    def test_labor_contract_law_is_not_old_contract_law(self):
        self.assertEqual(evaluate_rules("根据《中华人民共和国劳动合同法》执行。"), [])
        self.assertEqual(evaluate_rules("根据《中华人民共和国合同法》执行。")[0]["rule_id"], "R-OLD-CONTRACT-LAW")

    def test_daily_penalty_percent_permille_and_nonpenalty(self):
        self.assertEqual(evaluate_rules("逾期每日按金额0.1%支付违约金。"), [])
        hit = evaluate_rules("逾期每日按金额0.5%支付违约金。")[0]
        self.assertEqual(hit["daily_percent"], 0.5)
        self.assertFalse(hit["threshold_is_legal_limit"])
        self.assertEqual(evaluate_rules("逾期每日按金额1‰支付违约金。"), [])
        self.assertTrue(evaluate_rules("逾期每日按金额5‰支付违约金。"))
        self.assertEqual(evaluate_rules("基金每日收益率0.5%。"), [])

    def test_unilateral_discretion_and_negation(self):
        self.assertTrue(evaluate_rules("本合同最终解释权归甲方所有。"))
        self.assertTrue(evaluate_rules("甲方有权随时解除本合同。"))
        self.assertEqual(evaluate_rules("甲方不得保留最终解释权。"), [])

    def test_no_rule_is_unknown_and_retrieval_is_candidate_only(self):
        result = compliance_checker(self.state([
            "当事人应当按照约定全面履行自己的义务，违约责任按照合同约定处理。"
        ]))["compliance_result"]
        self.assertIsNone(result["risk_score"])
        self.assertEqual(result["findings"][0]["risk_level"], "未判定")
        self.assertTrue(result["law_ref"])
        self.assertTrue(all(item["candidate_only"] for item in result["law_ref"]))
        self.assertEqual(result["rag"]["queried_clause_count"], 1)
        self.assertEqual(result["rag"]["indexed_count"], 1)

    def test_missing_and_empty_extraction_do_not_get_success(self):
        state = self.state(["甲方不承担任何责任。"])
        state["extraction_result"]["status"] = "error"
        self.assertEqual(compliance_checker(state)["compliance_result"]["status"], "skipped")
        state["extraction_result"]["status"] = "empty"
        state["clauses"] = []
        result = compliance_checker(state)["compliance_result"]
        self.assertEqual(result["status"], "empty")
        self.assertIsNone(result["risk_score"])

    def test_invalid_original_offsets_raise_for_supervisor(self):
        state = self.state(["甲方不承担任何责任。"])
        state["clauses"][0]["start_offset"] = 1
        with self.assertRaisesRegex(ValueError, "偏移"):
            compliance_checker(state)

    def test_offline_stub_compatibility(self):
        result = compliance_checker({"text": "甲方不承担任何责任。"})
        self.assertEqual(result["compliance_result"]["status"], "stub")
        self.assertIsNone(result["compliance_result"]["risk_score"])
        self.assertEqual(result["compliance_result"]["law_ref"], [])


if __name__ == "__main__":
    unittest.main()
