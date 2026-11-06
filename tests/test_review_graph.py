"""Fault injection and dependency checks; fixtures are never business results."""
import copy
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from src.agents.report_generator import report_generator
from src.agents.scenario import classify_scenario
from src.agents.supervisor import build_graph, main


TEXT = "第一条 付款\n按约定支付报酬。"


def extracted(state):
    clauses = [{"text": state["text"], "clause_type": "付款", "start_offset": 0,
                "end_offset": len(state["text"]), "confidence": .8}]
    return {"clauses": clauses, "extraction_result": {"status": "success", "clauses": clauses,
            "message": "unit fixture"}, "events": ["clause_extractor"]}


def checked(state):
    assert state["extraction_result"]["status"] == "success"
    findings = [{**clause, "risk_level": "未判定", "matched_rules": [], "candidates": [],
                 "opinion": "unit fixture: 未检出规则风险，需人工复核。"} for clause in state["clauses"]]
    return {"compliance_result": {"status": "success", "findings": findings, "risk_score": None,
            "risk_score_scale": "rule_priority_max_v1_0_100", "law_ref": [], "message": "unit fixture"},
            "events": ["compliance_checker"]}


class ReviewGraphTests(unittest.TestCase):
    def invoke(self, state=None, extractor=extracted, checker=checked, reporter=report_generator):
        with patch("src.agents.supervisor.clause_extractor", extractor), \
             patch("src.agents.supervisor.compliance_checker", checker), \
             patch("src.agents.supervisor.report_generator", reporter):
            return build_graph("rule_based").invoke(state or {"text": TEXT, "contract_id": "unit-fixture", "events": []})

    def test_report_waits_for_extraction_checker_and_aggregation(self):
        def report(state):
            self.assertEqual(state["events"], ["supervisor", "clause_extractor", "compliance_checker", "aggregate"])
            self.assertEqual(state["review_summary"]["checked_clauses"], 1)
            return report_generator(state)
        result = self.invoke(reporter=report)
        self.assertEqual(result["events"], ["supervisor", "clause_extractor", "compliance_checker", "aggregate", "report_generator", "finalize"])
        self.assertEqual(result["report_result"]["status"], "success")
        self.assertEqual(len(result["timings"]), 3)
        self.assertTrue(all(t["elapsed_seconds"] >= 0 for t in result["timings"]))

    def test_parallel_route_and_extraction_overlap_before_checker(self):
        both_started = Barrier(2, timeout=5)

        def route(*args, **kwargs):
            both_started.wait()
            return classify_scenario(*args, **kwargs)

        def extract(state):
            both_started.wait()
            return extracted(state)

        def check(state):
            self.assertEqual(state["scenario"], "服务")
            self.assertEqual(set(state["events"]), {"supervisor", "scenario_router", "clause_extractor"})
            return checked(state)

        with patch("src.agents.supervisor.classify_scenario", route), \
             patch("src.agents.supervisor.clause_extractor", extract), \
             patch("src.agents.supervisor.compliance_checker", check):
            result = build_graph("rule_based", orchestration="parallel").invoke(
                {"text": TEXT, "scenario_override": "服务", "contract_id": "parallel-fixture"})
        self.assertEqual(result["orchestration"], "parallel")
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["review_summary"]["checked_clauses"], 1)
        self.assertEqual(result["report_result"]["status"], "success")

    def test_source_annotations_and_scores_are_not_reused_as_review_results(self):
        source = {"text": TEXT, "clauses": [{"text": "old annotation"}], "risk_score": 4,
                  "risk_score_scale": "CCL upstream 0-4", "law_ref": ["old label"], "events": ["input"]}
        original = copy.deepcopy(source)
        def extract(state):
            self.assertEqual(state["clauses"], [])
            self.assertIsNone(state["risk_score"])
            self.assertEqual(state["law_ref"], [])
            return extracted(state)
        result = self.invoke(source, extractor=extract)
        self.assertEqual(source, original)
        self.assertEqual(result["events"][0], "input")
        self.assertIsNone(result["risk_score"])

    def test_extractor_failure_skips_checker_and_is_visible_in_report(self):
        def broken(state):
            raise RuntimeError("unit extraction failure")
        def must_not_run(state):
            self.fail("checker ran after extraction failure")
        result = self.invoke(extractor=broken, checker=must_not_run)
        self.assertEqual(result["compliance_result"]["status"], "skipped")
        self.assertEqual(result["report_result"]["status"], "error")
        self.assertIn("unit extraction failure", result["report_result"]["markdown"])
        self.assertIsNone(result["risk_score"])

    def test_checker_failure_is_contained_in_a_readable_report(self):
        def broken(state):
            raise OSError("unit index failure")
        result = self.invoke(checker=broken)
        self.assertIn("unit index failure", result["report_result"]["markdown"])
        self.assertEqual(result["errors"][0]["stage"], "compliance_checker")
        self.assertEqual(len(result["errors"]), 1, "Rendering an upstream failure is not a second report-node crash")
        self.assertEqual(result["events"][-1], "finalize")

    def test_report_failure_has_independent_finalizer_fallback(self):
        def broken(state):
            raise ValueError("unit report failure")
        result = self.invoke(reporter=broken)
        self.assertEqual(result["report_result"]["status"], "error")
        self.assertIn("故障报告", result["report_result"]["markdown"])
        self.assertIn("unit report failure", result["report_result"]["markdown"])

    def test_invalid_offsets_fail_before_any_legal_review(self):
        def bad(state):
            update = extracted(state)
            update["extraction_result"]["clauses"][0]["text"] = "invented"
            return update
        result = self.invoke(extractor=bad)
        self.assertEqual(result["extraction_result"]["status"], "error")
        self.assertEqual(result["clauses"], [])
        self.assertIn("offsets", result["errors"][0]["message"])

    def test_partial_coverage_is_not_promoted_to_a_completed_review(self):
        def partial(state):
            update = checked(state)
            update["compliance_result"]["findings"] = []
            return update
        result = self.invoke(checker=partial)
        self.assertEqual(result["errors"][0]["error_type"], "IncompleteCoverage")
        self.assertEqual(result["review_summary"]["compliance_status"], "error")
        self.assertEqual(result["report_result"]["status"], "error")

    def test_empty_result_does_not_claim_no_risk(self):
        result = report_generator({"mode": "rule_based", "extraction_result": {"status": "empty", "clauses": []},
                                   "compliance_result": {"status": "empty", "findings": [], "risk_score": None}})
        self.assertIn("未抽取到", result["report_result"]["markdown"])
        self.assertIn("不表示合同无风险", result["report_result"]["markdown"])

    def test_no_rule_hit_and_no_law_match_are_honestly_labelled(self):
        result = self.invoke()
        markdown = result["report_result"]["markdown"]
        self.assertIn("未判定（null）", markdown)
        self.assertIn("不代表合同没有风险", markdown)
        self.assertIn("无匹配法条", markdown)
        self.assertNotIn("审查通过。", markdown)

    def test_untrusted_html_is_escaped_in_report_excerpts(self):
        result = self.invoke({"text": "<script>alert(1)</script>", "title": "<img src=x>", "events": []})
        markdown = result["report_result"]["markdown"]
        self.assertNotIn("<script>", markdown)
        self.assertIn("&lt;script&gt;", markdown)

    def test_cli_input_failure_writes_error_artifacts_and_exits_nonzero(self):
        runtime = Path(__file__).resolve().parents[1] / ".runtime/tests"
        runtime.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=runtime) as folder, redirect_stdout(io.StringIO()):
            exit_code = main(["--input", str(Path(folder) / "missing.txt"), "--output-dir", folder])
            outputs = list(Path(folder).glob("*.json"))
            self.assertEqual(exit_code, 1)
            self.assertEqual(len(outputs), 1)
            artifact = json.loads(outputs[0].read_text(encoding="utf-8"))
            self.assertEqual(artifact["report_result"]["status"], "error")
            self.assertTrue(list(Path(folder).glob("*.md")))

    def test_unsupported_mode_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported mode"):
            build_graph("fake-intelligence")


if __name__ == "__main__":
    unittest.main()
