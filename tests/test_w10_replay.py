"""单步调试与状态回放的证据用例；夹具不是业务结果。"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.agents.replay import (NODE_ORDER, compare_states, load_review_state, render_trace,
                               replay_review, run_stepwise, run_stepwise_state)

TEXT = "第一条 付款\n按约定支付报酬。"
REVIEW_DATE = "2026-11-04"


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


def boom(state):
    raise RuntimeError("unit fixture: 抽取节点故障")


class ReplayTests(unittest.TestCase):
    def invoke(self, extractor=extracted, checker=checked):
        with patch("src.agents.supervisor.clause_extractor", extractor), \
             patch("src.agents.supervisor.compliance_checker", checker):
            return run_stepwise_state({"text": TEXT, "mode": "rule_based", "contract_id": "unit-fixture",
                                       "type": "采购", "original_type": "公开采购合同", "type_method": "fixture",
                                       "review_date": REVIEW_DATE, "events": []})

    def test_stepwise_visits_every_node_in_order(self):
        steps, state = self.invoke()
        self.assertEqual([step["node"] for step in steps], list(NODE_ORDER))
        self.assertEqual(state["events"], ["supervisor", "clause_extractor", "compliance_checker",
                                           "aggregate", "report_generator", "finalize"])
        self.assertTrue(all(step["status"] == "ok" for step in steps))
        self.assertTrue(all(step["elapsed_seconds"] >= 0 for step in steps))
        self.assertEqual(state["review_summary"]["checked_clauses"], 1)

    def test_each_step_records_what_changed(self):
        steps, _ = self.invoke()
        extractor_step = next(step for step in steps if step["node"] == "clause_extractor")
        self.assertIn("clauses", extractor_step["changed_keys"])
        self.assertIn("extraction_result", extractor_step["changed_keys"])
        aggregate_step = next(step for step in steps if step["node"] == "aggregate")
        self.assertIn("review_summary", aggregate_step["changed_keys"])
        table = render_trace(steps)
        self.assertIn("clause_extractor", table)
        self.assertIn("compliance_checker", table)

    def test_failing_node_degrades_without_stopping_the_chain(self):
        steps, state = self.invoke(extractor=boom)
        self.assertEqual([step["node"] for step in steps], list(NODE_ORDER))
        self.assertTrue(state["errors"], "失败节点必须留下错误记录，不能静默成功。")
        self.assertEqual(state["errors"][0]["stage"], "clause_extractor")
        self.assertEqual(state["extraction_result"]["status"], "error")
        self.assertEqual(state["compliance_result"]["status"], "skipped")
        self.assertIn("errors", next(step for step in steps if step["node"] == "clause_extractor")["changed_keys"])

    def test_same_input_replays_to_the_same_state(self):
        steps_a, state_a = self.invoke()
        steps_b, state_b = self.invoke()
        rows = compare_states(state_a, state_b, ("scenario", "scenario_method", "clauses",
                                                  "extraction_result", "compliance_result",
                                                  "review_summary", "risk_score"))
        self.assertTrue(all(row["equal"] for row in rows), [row for row in rows if not row["equal"]])
        self.assertEqual(len(steps_a), len(steps_b))

    def test_replay_review_compares_archive_with_replayed_run(self):
        _, state = self.invoke()
        archive = {"review_id": "unit-archive", "mode": "rule_based", "rule_result": dict(state)}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "result.json"
            path.write_text(json.dumps(archive, ensure_ascii=False), encoding="utf-8")
            loaded = load_review_state(path)
            self.assertEqual(loaded["state"]["text"], TEXT)
            self.assertEqual(loaded["state"]["type"], "采购")
            self.assertNotIn("compliance_result", loaded["state"])
            with patch("src.agents.supervisor.clause_extractor", extracted), \
                 patch("src.agents.supervisor.compliance_checker", checked):
                result = replay_review(path)
        mismatch = [row for row in result["comparison"] if not row["equal"]]
        self.assertEqual([row["key"] for row in mismatch], [],
                         [row["diff_lines"] for row in mismatch])
        self.assertEqual(len(result["steps"]), len(NODE_ORDER))
        self.assertIn("单步调试轨迹", result["trace_text"])

    def test_only_measurement_lines_may_differ_in_the_report(self):
        _, state = self.invoke()
        stored = dict(state)
        replayed = dict(state)
        noisy = json.loads(json.dumps(stored["report_result"]))
        noisy["markdown"] = noisy["markdown"] + "\n耗时明细（秒，perf_counter）：0.123"
        stored["report_result"] = noisy
        rows = compare_states(stored, replayed, ("report_result",))
        self.assertTrue(rows[0]["equal"], rows[0]["diff_lines"])
        changed = json.loads(json.dumps(replayed["report_result"]))
        changed["markdown"] = changed["markdown"].replace("合同", "协议")
        replayed["report_result"] = changed
        rows = compare_states(stored, replayed, ("report_result",))
        self.assertFalse(rows[0]["equal"])
        self.assertTrue(rows[0]["diff_lines"])


if __name__ == "__main__":
    unittest.main()
