"""Native-page readiness tests use isolated stubs, never business files or a real index."""
from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import gradio as gr

from src.ui.workspace import PAGE_PATHS, build_workspace, index_notice


class FixtureService:
    def __init__(self):
        self.state = "preparing"
        self.requested_start = []

    def readiness(self, *, start_if_needed=True):
        self.requested_start.append(start_if_needed)
        return {"status": self.state, "message": "隔离测试夹具索引状态", "as_of": "2026-10-28"}


class FixtureFacade:
    def __init__(self):
        self.service = FixtureService()
        self.result = None
        self.failure = None
        self.calls = []

    def latest_review(self, request):
        self.calls.append("latest_review")
        if self.failure:
            raise self.failure
        return self.result

    def get_review(self, request, review_id):
        self.calls.append("get_review")
        if self.failure:
            raise self.failure
        return self.result

    def library(self, request, **filters):
        self.calls.append("library")
        return {"items": [{"id": "fixture-contract", "title": "隔离测试合同标题", "contract_type": "其他",
                           "latest_review_id": "fixture-review", "review_count": 1}],
                "message": "隔离测试资料库记录"}

    def obligations(self, request):
        self.calls.append("obligations")
        return {"items": [{"contract_title": "隔离测试合同标题", "description": "隔离测试履约事项",
                           "due_date": "2026-11-01", "source_kind": "manual", "source_note": "仅测试夹具",
                           "status": "open"}],
                "notifications": [], "contracts": [], "metrics": {"within_30": 1, "within_60": 1,
                                                                  "within_90": 1, "expired": 0},
                "message": "隔离测试履约记录"}


def fixture_result():
    return {"review_id": "fixture-review", "filename": "隔离测试合同标题.txt", "mode_label": "离线规则测试夹具",
            "rule_result": {"text": "隔离测试合同标题\n第一条 保留已保存的合同原文。",
                            "clauses": [{"text": "第一条 保留已保存的合同原文。"}],
                            "extraction_result": {"status": "success"},
                            "compliance_result": {"status": "success", "findings": []},
                            "report_result": {"status": "success"}},
            "llm_result": {"status": "skipped", "attempted_calls": 0, "successful_calls": 0,
                           "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}},
            "report_markdown": "# 隔离测试合同标题\n已有真实格式测试报告。"}


class W4ReadinessUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facade = FixtureFacade()
        cls.pages = build_workspace(cls.facade)

    def setUp(self):
        self.facade.service.state = "preparing"
        self.facade.result = None
        self.facade.failure = None
        self.facade.calls.clear()
        self.request = SimpleNamespace(query_params={})

    def callback(self, page_key, name):
        return next(fn.fn for fn in self.pages[PAGE_PATHS[page_key]].fns.values()
                    if fn.fn.__name__ == name)

    def test_all_nine_pages_render_actual_preparing_state_before_load(self):
        self.assertEqual(len(self.pages), 9)
        for path, page in self.pages.items():
            with self.subTest(path=path):
                components = page.config["components"]
                banners = [item for item in components if str(item["props"].get("elem_id", "")).endswith("-index-readiness")]
                self.assertEqual(len(banners), 1)
                self.assertIn("法规索引准备中", banners[0]["props"]["value"])
                self.assertIn('data-index-status="preparing"', banners[0]["props"]["value"])
                self.assertEqual(sum(item["type"] == "timer" for item in components), 1)
                self.assertFalse(any("<iframe" in str(item["props"].get("value", "")) for item in components))
        self.assertEqual(self.facade.calls, [])
        self.assertTrue(self.facade.service.requested_start)
        self.assertFalse(any(self.facade.service.requested_start[:9]))

    def test_status_polling_bypasses_the_business_queue_and_tracks_state(self):
        for path, page in self.pages.items():
            with self.subTest(path=path):
                status_functions = {index for index, fn in page.fns.items()
                                    if getattr(fn.fn, "__name__", None) == "refresh_index_status"}
                self.assertEqual(len(status_functions), 2)
                for dependency in page.config["dependencies"]:
                    if dependency["id"] in status_functions:
                        self.assertFalse(dependency["queue"])
                poll = next(fn.fn for fn in page.fns.values() if fn.fn.__name__ == "refresh_index_status")
                self.facade.service.state = "ready"
                self.assertIn("法规索引已就绪", poll())
                self.facade.service.state = "failed"
                self.assertIn("法规索引准备失败", poll())

    def test_missing_result_while_preparing_is_explicit_in_review_and_report(self):
        review = self.callback("review", "load_review")(self.request)
        report = self.callback("report", "load_report")(self.request)
        self.assertIn("法规索引准备中", review[0])
        self.assertIn("不能作为没有审查记录的结论", review[1])
        self.assertIn("法规索引准备中", report[0])
        self.assertNotIn("尚无当前身份可访问", report[0])

    def test_failed_index_does_not_become_an_empty_success(self):
        self.facade.service.state = "failed"
        review = self.callback("review", "load_review")(self.request)
        report = self.callback("report", "load_report")(self.request)
        self.assertIn("法规索引尚未就绪", review[0])
        self.assertIn("不能作为没有审查记录的结论", report[0])

    def test_existing_review_and_report_remain_readable_while_preparing(self):
        self.facade.result = fixture_result()
        review = self.callback("review", "load_review")(self.request)
        report = self.callback("report", "load_report")(self.request)
        self.assertIn("隔离测试合同标题", review[0])
        self.assertIn("保留已保存的合同原文", review[0])
        self.assertEqual(review[3], self.facade.result["rule_result"])
        self.assertIn("隔离测试合同标题", report[0])
        self.assertIn("已有真实格式测试报告", report[8])
        self.assertIn("法规索引准备中", index_notice(self.facade))

    def test_library_filters_and_manual_obligations_do_not_drop_saved_rows(self):
        library = self.callback("auth-library", "filter_library")("", "", "", "", self.request)
        obligations = self.callback("obligation", "load_obligations")(self.request)
        self.assertIn("隔离测试合同标题", library[1])
        self.assertIn("隔离测试履约事项", obligations[2])
        self.assertIn("2026-11-01", obligations[2])
        self.assertIn("法规索引准备中", index_notice(self.facade))

    def test_ready_without_a_review_and_unavailable_service_are_distinct(self):
        self.facade.service.state = "ready"
        result = self.callback("review", "load_review")(self.request)
        self.assertIn("暂无当前审查结果", result[0])
        self.assertIn("法规索引状态待确认", index_notice(SimpleNamespace()))

    def test_database_failure_is_visible_in_all_three_review_views(self):
        from src.persistence.database import StoreError
        self.facade.failure = StoreError(503, "database_unavailable", "隔离测试：数据库暂不可用")
        for page, callback in (("review", "load_review"), ("report", "load_report"),
                               ("collaboration", "load_collaboration")):
            with self.subTest(page=page):
                result = self.callback(page, callback)(self.request)
                self.assertIn("审查记录读取失败", result[0])
                self.assertIn("数据库暂不可用", result[0])
                self.assertNotIn("暂无", result[0])
                self.assertNotIn("尚无", result[0])

    def test_state_message_is_escaped(self):
        service = SimpleNamespace(readiness=lambda: {"status": "preparing", "message": "<script>bad()</script>"})
        content = index_notice(SimpleNamespace(service=service))
        self.assertNotIn("<script>", content)
        self.assertIn("&lt;script&gt;", content)

    def test_report_loads_exact_finding_and_advances_only_after_saving_current_note(self):
        result = fixture_result()
        rule = result['rule_result']
        fragment = rule['clauses'][0]['text']
        start = rule['text'].index(fragment)
        rule['clauses'][0].update(start_offset=start, end_offset=start + len(fragment))
        rule['compliance_result']['findings'] = [
            {'clause_index': 0, 'text': fragment, 'risk_level': '高', 'clause_type': '其他'},
        ]
        rows = [{"finding_id": 7, "clause_index": 0, "text": fragment, "origin": "rule",
                 "clause_type": "其他", "note": "", "status": "pending"},
                {"finding_id": 8, "clause_index": 0, "text": "合同原文", "origin": "llm",
                 "clause_type": "其他", "note": "", "status": "pending"}]
        self.facade.result = result
        review_id = result['review_id']
        self.request.query_params = {'review_id': review_id, 'tab': 'finding-review', 'finding_id': '7'}
        saved = {**rows[0], 'note': '隔离夹具意见', 'status': 'reviewed'}
        with patch.object(self.facade, 'finding_reviews', return_value={'items': rows}, create=True), \
                patch.object(self.facade, 'save_finding_review', return_value=saved, create=True) as save:
            load = self.callback('report', 'load_report')
            outputs = load(self.request)
            self.assertIn('finding_id=7', outputs[15])
            self.assertEqual(outputs[16].constructor_args['selected'], 'finding-review')
            self.assertIn('<mark ', outputs[19])
            self.assertEqual(outputs[-1], (review_id, '7'))
            submit = self.callback('report', 'save_and_continue')
            with self.assertRaisesRegex(gr.Error, '证据载入'):
                submit(review_id, '8', outputs[-1], '属于上一条的意见', True, self.request)
            save.assert_not_called()
            updated = submit(review_id, '7', outputs[-1], saved['note'], True, self.request)
            save.assert_called_once_with(self.request, review_id, 7, saved['note'], confirmed=True)
            self.assertEqual(updated[-2], (review_id, '8'))
            self.assertIn('待复核 1 项', updated[0])
            self.assertIn('查看人工意见', updated[-1])
            self.assertIn('已载入下一条', updated[-3])
            self.assertEqual(updated[4].constructor_args['value'], '')
            self.request.query_params['finding_id'] = '99'
            invalid = load(self.request)
            self.assertIsNone(invalid[-1])
            self.assertIn('不属于本次审查', invalid[-2])


if __name__ == "__main__":
    unittest.main()
