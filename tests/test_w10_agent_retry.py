"""Node-level retry: a transient failure is retried, an exhausted retry degrades explicitly."""
import os
import unittest
from unittest.mock import patch

from src.agents import supervisor as supervisor_module
from src.agents.supervisor import _guard, build_graph


TEXT = "第一条 付款\n按约定支付报酬。"


def extracted(state):
    clauses = [{"text": state["text"], "clause_type": "付款", "start_offset": 0,
                "end_offset": len(state["text"]), "confidence": .8}]
    return {"clauses": clauses, "extraction_result": {"status": "success", "clauses": clauses,
            "message": "unit fixture"}, "events": ["clause_extractor"]}


def checked(state):
    findings = [{**clause, "risk_level": "未判定", "matched_rules": [], "candidates": [],
                 "opinion": "unit fixture: 未检出规则风险，需人工复核。"} for clause in state["clauses"]]
    return {"compliance_result": {"status": "success", "findings": findings, "risk_score": None,
            "risk_score_scale": "rule_priority_max_v1_0_100", "law_ref": [], "message": "unit fixture"},
            "events": ["compliance_checker"]}


class AgentRetryTests(unittest.TestCase):
    def test_transient_failure_is_retried_and_then_succeeds(self):
        calls = {"n": 0}

        def flaky(state):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("临时抖动")
            return extracted(state)

        with patch.dict(os.environ, {"CONTRACT_REVIEW_AGENT_RETRY_ATTEMPTS": "2",
                                     "CONTRACT_REVIEW_AGENT_RETRY_BACKOFF_SECONDS": "0"}):
            update = _guard("clause_extractor", flaky)({"text": TEXT})
        self.assertEqual(calls["n"], 2)
        self.assertEqual(update["extraction_result"]["status"], "success")
        self.assertEqual(update.get("errors", []), [])
        self.assertEqual(len(update["retry_events"]), 1)
        self.assertEqual(update["retry_events"][0]["stage"], "clause_extractor")
        self.assertEqual(update["retry_events"][0]["error_type"], "RuntimeError")

    def test_exhausted_retries_degrade_explicitly(self):
        calls = {"n": 0}

        def always_fail(state):
            calls["n"] += 1
            raise ValueError("永久失败")

        with patch.dict(os.environ, {"CONTRACT_REVIEW_AGENT_RETRY_ATTEMPTS": "3",
                                     "CONTRACT_REVIEW_AGENT_RETRY_BACKOFF_SECONDS": "0"}):
            update = _guard("clause_extractor", always_fail)({"text": TEXT})
        self.assertEqual(calls["n"], 3)
        self.assertEqual(update["extraction_result"]["status"], "error")
        self.assertEqual(update["errors"][0]["stage"], "clause_extractor")
        self.assertEqual(len(update["retry_events"]), 2)

    def test_single_attempt_disables_retry(self):
        calls = {"n": 0}

        def always_fail(state):
            calls["n"] += 1
            raise ValueError("永久失败")

        with patch.dict(os.environ, {"CONTRACT_REVIEW_AGENT_RETRY_ATTEMPTS": "1"}):
            update = _guard("clause_extractor", always_fail)({"text": TEXT})
        self.assertEqual(calls["n"], 1)
        self.assertNotIn("retry_events", update)
        self.assertEqual(update["errors"][0]["stage"], "clause_extractor")

    def test_graph_review_still_succeeds_after_a_retried_stage(self):
        calls = {"n": 0}

        def flaky(state):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("临时抖动")
            return extracted(state)

        with patch.dict(os.environ, {"CONTRACT_REVIEW_AGENT_RETRY_ATTEMPTS": "2",
                                     "CONTRACT_REVIEW_AGENT_RETRY_BACKOFF_SECONDS": "0"}):
            with patch.object(supervisor_module, "clause_extractor", flaky), \
                 patch.object(supervisor_module, "compliance_checker", checked):
                result = build_graph("rule_based").invoke({"text": TEXT, "contract_id": "retry-fixture",
                                                           "events": []})
        self.assertEqual(calls["n"], 2)
        self.assertEqual(result["extraction_result"]["status"], "success")
        self.assertEqual(result.get("errors", []), [])
        self.assertEqual(len(result["retry_events"]), 1)
        self.assertEqual(result["retry_events"][0]["error_type"], "RuntimeError")


if __name__ == "__main__":
    unittest.main()
