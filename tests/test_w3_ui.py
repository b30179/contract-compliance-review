"""UI conversion tests use explicit fixtures, never fake live review evidence."""
from pathlib import Path
import unittest

from src.ui.app import build_ui, readiness_markdown, report_view, review_events


def result_fixture():
    return {"review_id": "fixture-review", "filename": "fixture.txt", "mode": "rule_based",
            "mode_label": "离线规则", "fallback_reason": "未配置专用 key", "elapsed_seconds": 1.25,
            "rule_result": {"text": "第一条 原文。", "clauses": [{"text": "第一条 原文。"}],
                            "compliance_result": {"status": "success", "risk_score": None,
                                "findings": [{"clause_index": 0, "clause_type": "其他", "text": "第一条 原文。",
                                              "risk_level": "未判定", "matched_rules": [], "opinion": "人工复核"}]}},
            "llm_result": {"status": "skipped", "model": None, "attempted_calls": 0, "successful_calls": 0,
                           "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}, "suggestions": []},
            "report_markdown": "# 结果测试夹具\n尚需人工复核。"}


class FixtureService:
    def __init__(self, state="ready", failure=None):
        self.state, self.failure, self.calls = state, failure, []

    def readiness(self):
        return {"status": self.state, "message": "fixture readiness", "as_of": "2026-10-21"}

    def review_path(self, path, *, mode, on_progress):
        self.calls.append((path, mode))
        on_progress({"stage": "parsed", "message": "已解析测试夹具", "text": "原文"})
        if self.failure:
            raise self.failure
        on_progress({"stage": "rules", "message": "规则阶段已返回"})
        return result_fixture()

    def report_path(self, review_id):
        return Path(".runtime") / "fixture-report.md"


class W3ViewTests(unittest.TestCase):
    def test_unknown_rule_score_and_unjudged_count_are_not_safe_zero(self):
        view = report_view(result_fixture())
        self.assertIn("未判定", view.summary)
        self.assertNotIn("0 / 100", view.summary)
        self.assertEqual(view.risk_rows, [["高", 0], ["中", 0], ["低", 0], ["未判定", 1]])
        self.assertEqual(view.clause_rows[0][3], "未判定")

    def test_display_result_is_used_without_changing_original(self):
        result = result_fixture()
        result["display_rule_result"] = {"text": "供展示的原文", "compliance_result": {"status": "error"}}
        view = report_view(result)
        self.assertEqual(view.preview, "供展示的原文")
        self.assertEqual(view.risk_rows, [])
        self.assertEqual(result["rule_result"]["text"], "第一条 原文。")

    def test_no_model_call_is_zero_and_does_not_use_configured_model(self):
        result = result_fixture()
        result["llm_result"]["configured_model"] = "not-actually-called"
        view = report_view(result)
        self.assertIn("实际模型：未调用", view.llm_metadata)
        self.assertIn("调用尝试：0 次", view.llm_metadata)
        self.assertIn("总计 0", view.llm_metadata)
        self.assertNotIn("not-actually-called", view.llm_metadata)
        self.assertIn("降级说明", view.mode)

    def test_attempted_call_with_missing_usage_is_unknown(self):
        result = result_fixture()
        result["llm_result"].update(attempted_calls=1, successful_calls=0, usage={})
        view = report_view(result)
        self.assertIn("总计 未知", view.llm_metadata)
        self.assertIn("未作估算", view.llm_metadata)

    def test_actual_usage_and_suggestions_are_separate_from_rule_table(self):
        result = result_fixture()
        result["llm_result"].update(model="fixture-response-model", attempted_calls=1, successful_calls=1,
            usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            suggestions=[{"clause_index": 0, "suggested_type": "付款条件", "risk_level": "中",
                          "evidence": "原文", "opinion": "建议复核", "law_record_ids": ["law-fixture"]}])
        view = report_view(result)
        self.assertIn("fixture-response-model", view.llm_metadata)
        self.assertIn("总计 120", view.llm_metadata)
        self.assertEqual(view.llm_rows[0], [1, "付款条件", "中", "原文", "建议复核", "law-fixture"])
        self.assertEqual(view.clause_rows[0][3], "未判定")

    def test_untrusted_html_links_and_images_are_not_active_markdown(self):
        result = result_fixture()
        result["filename"] = "![track](https://invalid.example/pixel)<script>alert(1)</script>"
        result["report_markdown"] = "# 报告\n![track](https://invalid.example/pixel)\n<script>alert(1)</script>"
        view = report_view(result)
        self.assertNotIn("<script>", view.summary + view.markdown)
        self.assertNotIn("![track]", view.summary + view.markdown)
        self.assertIn("# 报告", view.markdown)

    def test_input_warnings_and_incomplete_stages_are_prominent(self):
        result = result_fixture()
        result["rule_result"]["input_warnings"] = ["第二页没有文字，需要人工核对原件。"]
        result["rule_result"]["errors"] = [{"stage": "test"}]
        view = report_view(result)
        self.assertIn("输入完整性提示", view.mode)
        self.assertIn("第二页没有文字", view.mode)
        self.assertIn("未完成阶段", view.mode)

    def test_readiness_and_missing_file_do_not_start_review(self):
        service = FixtureService(state="preparing")
        self.assertIn("准备中", readiness_markdown(service.readiness()))
        self.assertEqual(list(review_events(service, "fixture.txt"))[0]["kind"], "error")
        self.assertEqual(list(review_events(service, None))[0]["kind"], "error")
        self.assertEqual(service.calls, [])

    def test_progress_is_actual_callback_order_then_completion(self):
        service = FixtureService()
        events = list(review_events(service, "fixture.txt", "rule_based"))
        self.assertEqual([item["kind"] for item in events], ["progress", "progress", "complete"])
        self.assertEqual(events[0]["preview"], "原文")
        self.assertEqual(service.calls, [("fixture.txt", "rule_based")])

    def test_failure_is_not_replaced_by_old_or_fake_report(self):
        events = list(review_events(FixtureService(failure=ValueError("格式失败")), "fixture.txt"))
        self.assertEqual(events[-1], {"kind": "error", "message": "格式失败"})
        self.assertFalse(any(item["kind"] == "complete" for item in events))

    def test_ui_has_three_business_tabs_and_does_not_run_review(self):
        service = FixtureService()
        app = build_ui(service)
        kinds = [item["type"] for item in app.config["components"]]
        self.assertEqual(kinds.count("tabitem"), 3)
        self.assertNotIn("plot", kinds)
        self.assertEqual(service.calls, [])
        self.assertFalse(getattr(app, "is_running", False))


if __name__ == "__main__":
    unittest.main()
