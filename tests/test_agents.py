"""Verify actual fan-out concurrency, state merge, and honest stub outputs."""

import copy
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from src.agents.clause_extractor import clause_extractor
from src.agents.compliance_checker import compliance_checker
from src.agents.report_generator import report_generator
from src.agents.supervisor import build_graph


class AgentGraphTests(unittest.TestCase):
    def test_real_record_runs_all_stubs_without_mutation(self):
        root = Path(__file__).resolve().parents[1]
        with (root / "data/processed/contracts.jsonl").open(encoding="utf-8") as stream:
            contract = json.loads(next(stream))
        original = copy.deepcopy(contract)
        result = build_graph().invoke(contract)
        self.assertEqual(contract, original)
        self.assertEqual(result["mode"], "offline_stub")
        self.assertEqual(sorted(result["events"]),
                         ["clause_extractor", "compliance_checker", "report_generator", "supervisor"])
        for key in ("extraction_result", "compliance_result", "report_result"):
            self.assertEqual(result[key]["status"], "stub")
        self.assertEqual(result["extraction_result"]["clauses"], [])
        self.assertIsNone(result["compliance_result"]["risk_score"])
        self.assertEqual(result["compliance_result"]["law_ref"], [])
        self.assertIsNone(result["report_result"]["markdown"])

    def test_three_specialists_reach_a_barrier_concurrently(self):
        barrier = threading.Barrier(3, timeout=10)

        def synchronized(function):
            def node(state):
                barrier.wait()
                return function(state)
            return node

        with patch("src.agents.supervisor.clause_extractor", synchronized(clause_extractor)), \
             patch("src.agents.supervisor.compliance_checker", synchronized(compliance_checker)), \
             patch("src.agents.supervisor.report_generator", synchronized(report_generator)):
            result = build_graph().invoke({"text": "", "events": ["input"]})
        self.assertEqual(len(result["events"]), 5)
        self.assertEqual(result["events"][0], "input")

    def test_ascii_and_edges_describe_the_actual_graph(self):
        graph = build_graph().get_graph()
        names = {"clause_extractor", "compliance_checker", "report_generator"}
        expected = {("__start__", "supervisor")}
        expected.update(("supervisor", name) for name in names)
        expected.update((name, "__end__") for name in names)
        self.assertEqual({(e.source, e.target) for e in graph.edges}, expected)
        diagram = graph.draw_ascii()
        self.assertTrue(all(name in diagram for name in names | {"supervisor"}))


if __name__ == "__main__":
    unittest.main()
