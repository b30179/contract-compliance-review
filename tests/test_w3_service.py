"""Service/API security and persistence fixtures, never claimed business results."""

import copy
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.agents.clause_extractor import clause_extractor
from src.agents.report_generator import report_generator
from src.agents.supervisor import aggregate
from src.api.routes import create_router
from src.services.review import (
    MAX_DOCX_EXPANDED_BYTES, MAX_FILE_BYTES, ROOT, ReviewError, ReviewService, _display_result, _today,
)


TEXT = "第一条 付款\n甲方按照约定支付货款。\n第二条 交付\n乙方交付合同约定的货物。"


class FixtureAdviser:
    def __init__(self):
        self.calls = 0
        self.seen = None

    def advise(self, result, mode="auto"):
        self.calls += 1
        self.seen = copy.deepcopy(result)
        return {"status": "skipped", "model": None, "configured_model": None,
                "mode_label": "真实离线规则审查", "fallback_reason": "测试夹具：未授权模型调用",
                "attempted_calls": 0, "successful_calls": 0,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                "suggestions": [], "coverage": {}, "disclaimer": "建议，待人工确认。"}


class FixtureGraph:
    """Deterministic stage fixtures; extraction/rendering are genuine W2 functions."""

    def stream(self, state, stream_mode="updates"):
        assert stream_mode == "updates"
        current = copy.deepcopy(state)
        update = {"mode": "rule_based", "events": ["supervisor"]}
        current.update(update)
        yield {"supervisor": update}
        update = clause_extractor(current)
        current.update(update)
        yield {"clause_extractor": update}
        candidates = [
            {"record_id": "fixture-civil", "law_title": "中华人民共和国民法典", "text": "测试夹具，不是真实法条。",
             "article_number": "测试条", "similarity": .9, "source": {"dataset": "fixture-only"}, "candidate_only": True},
            {"record_id": "fixture-wetland", "law_title": "中华人民共和国湿地保护法", "text": "测试夹具，不是真实法条。",
             "article_number": "测试条", "similarity": .8, "source": {"dataset": "fixture-only"}, "candidate_only": True},
        ]
        findings = [{**clause, "clause_index": index, "risk_level": "未判定", "matched_rules": [],
                     "candidates": copy.deepcopy(candidates), "opinion": "测试夹具：未检出风险。 检索结果仅为候选依据，未确认适用。"}
                    for index, clause in enumerate(current["clauses"])]
        update = {"compliance_result": {"status": "success", "findings": findings, "risk_score": None,
                  "law_ref": candidates, "rag": {}, "message": "测试夹具"}, "events": ["compliance_checker"]}
        current.update(update)
        yield {"compliance_checker": update}
        update = aggregate(current)
        current.update(update)
        yield {"aggregate": update}
        update = report_generator(current)
        current.update(update)
        yield {"report_generator": update}
        yield {"finalize": {"events": ["finalize"]}}


class W3ServiceTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".runtime/tests"
        base.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="w3-service-", dir=base)
        self.root = Path(self.temporary.name)
        self.adviser = FixtureAdviser()
        self.service = ReviewService(self.root, adviser=self.adviser)
        self.service._state = {"status": "ready", "message": "测试夹具索引就绪", "as_of": _today()}
        self.graph_patch = patch("src.services.review.build_graph", return_value=FixtureGraph())
        self.graph = self.graph_patch.start()

    def tearDown(self):
        self.graph_patch.stop()
        thread = self.service._prepare_thread
        if thread is not None:
            thread.join(timeout=3)
        self.temporary.cleanup()

    def review(self, **kwargs):
        return self.service.review_bytes(TEXT.encode("utf-8"), "真实输入测试夹具.txt", **kwargs)

    def assert_service_error(self, code, status, function):
        with self.assertRaises(ReviewError) as caught:
            function()
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(caught.exception.status_code, status)

    def client(self):
        app = FastAPI()
        app.include_router(create_router(self.service))
        return TestClient(app)

    def test_supported_upload_retains_w2_and_filters_only_display(self):
        result = self.review()
        raw = result["rule_result"]["compliance_result"]["findings"]
        shown = result["display_rule_result"]["compliance_result"]["findings"]
        self.assertEqual(len(raw[0]["candidates"]), 2)
        self.assertEqual([item["record_id"] for item in shown[0]["candidates"]], ["fixture-civil"])
        self.assertEqual(result["rule_result"]["risk_score"], result["display_rule_result"]["risk_score"])
        self.assertEqual(self.adviser.seen, result["display_rule_result"])
        self.assertEqual(result["mode"], "rule_based")
        self.assertIn("测试夹具", result["fallback_reason"])
        self.assertEqual(result["llm_result"]["attempted_calls"], 0)

    def test_progress_callbacks_follow_actual_graph_updates(self):
        calls = []
        result = self.review(on_progress=calls.append)
        self.assertEqual(calls, result["progress"])
        self.assertLess(calls.index("条款抽取阶段完成"), calls.index("规则校验与候选法条检索阶段完成"))
        self.assertLess(calls.index("规则结果汇聚完成"), calls.index("规则报告生成阶段完成"))
        self.graph.assert_called_once_with("rule_based")

    def test_all_irrelevant_candidates_can_be_empty_without_changing_w2(self):
        result = self.review()
        raw = copy.deepcopy(result["rule_result"])
        for finding in raw["compliance_result"]["findings"]:
            finding["candidates"] = [finding["candidates"][1]]
        original = copy.deepcopy(raw)
        shown, policy = _display_result(raw)
        self.assertEqual(raw, original)
        self.assertEqual(shown["law_ref"], [])
        self.assertEqual(shown["compliance_result"]["law_ref"], [])
        self.assertEqual(policy["kept_candidate_count"], 0)
        self.assertIn("筛选后无可展示候选", shown["compliance_result"]["findings"][0]["opinion"])

    def test_report_escapes_uploaded_title_and_evidence(self):
        result = self.service.review_bytes((TEXT + "\n<script>alert(1)</script>").encode(), "<img onerror=bad>.txt")
        self.assertNotIn("<script>", result["report_markdown"])
        self.assertNotIn("<img ", result["report_markdown"])
        self.assertIn("&lt;script&gt;", result["report_markdown"])

    def test_disconnected_progress_consumer_does_not_destroy_result(self):
        def broken(_message):
            raise RuntimeError("fixture disconnected consumer")
        self.assertEqual(self.review(on_progress=broken)["status"], "success")

    def test_input_report_and_json_are_saved_under_uuid_and_survive_restart(self):
        result = self.review()
        folder = self.root / "data/reviews" / result["review_id"]
        self.assertEqual((folder / "input.txt").read_bytes(), TEXT.encode("utf-8"))
        self.assertEqual((folder / "report.md").read_text(encoding="utf-8"), result["report_markdown"])
        fresh = ReviewService(self.root, adviser=FixtureAdviser())
        self.assertEqual(fresh.get(result["review_id"]), result)
        self.assertEqual(fresh.report_path(result["review_id"]), folder / "report.md")

    def test_uploaded_filename_cannot_choose_storage_path(self):
        result = self.service.review_bytes(TEXT.encode(), "../../合同.txt")
        self.assertEqual(result["filename"], "合同.txt")
        folder = self.root / "data/reviews" / result["review_id"]
        self.assertTrue((folder / "input.txt").is_file())
        self.assertFalse((self.root / "合同.txt").exists())

    def test_invalid_and_unknown_review_identifiers_are_404(self):
        for identifier in ("../result", "not-a-uuid", str(uuid4())):
            with self.subTest(identifier=identifier):
                self.assert_service_error("review_not_found", 404, lambda: self.service.get(identifier))

    def test_changed_saved_identifier_is_not_trusted(self):
        result = self.review()
        path = self.root / "data/reviews" / result["review_id"] / "result.json"
        path.write_text(json.dumps({"review_id": str(uuid4())}), encoding="utf-8")
        self.assert_service_error("review_not_found", 404, lambda: self.service.get(result["review_id"]))

    def test_missing_saved_report_is_explicit(self):
        identifier = str(uuid4())
        folder = self.root / "data/reviews" / identifier
        folder.mkdir(parents=True)
        (folder / "result.json").write_text(json.dumps({"review_id": identifier}), encoding="utf-8")
        self.assert_service_error("report_not_found", 404, lambda: self.service.report_path(identifier))

    def test_unsupported_empty_invalid_encoding_and_binary_text_are_rejected(self):
        examples = [(b"x", "old.doc", "unsupported_format", 415),
                    (b"", "empty.txt", "empty_file", 422),
                    (b"\xff\xfe", "broken.txt", "invalid_text_encoding", 422),
                    (b"a\x00b", "binary.txt", "invalid_text", 422),
                    (b" \r\n", "blank.txt", "empty_text", 422)]
        for data, name, code, status in examples:
            with self.subTest(name=name):
                self.assert_service_error(code, status, lambda: self.service.review_bytes(data, name))
        self.graph.assert_not_called()
        self.assertEqual(self.adviser.calls, 0)

    def test_file_size_and_text_length_limits_are_real(self):
        self.assert_service_error("file_too_large", 413,
                                  lambda: self.service.review_bytes(b"a" * (MAX_FILE_BYTES + 1), "huge.txt"))
        self.assert_service_error("text_too_long", 413,
                                  lambda: self.service.review_bytes(("字" * 60001).encode(), "long.txt"))

    def test_twelve_thousand_fixture_segments_are_rejected_before_retrieval(self):
        text = "字。\n" * 12000  # Synthetic stress fixture, never a real-contract result.
        self.assertLess(len(text), 60000)
        with patch.object(self.service, "_run_rules") as run_rules:
            self.assert_service_error("too_many_clauses", 413,
                                      lambda: self.service.review_bytes(text.encode(), "stress-fixture.txt"))
        run_rules.assert_not_called()
        self.graph.assert_not_called()
        self.assertEqual(self.adviser.calls, 0)

    def test_docx_signature_and_archive_expansion_limits(self):
        self.assert_service_error("invalid_docx", 422,
                                  lambda: self.service.review_bytes(b"not-a-zip", "false.docx"))
        output = BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "fixture")
            archive.writestr("word/document.xml", b"x" * (MAX_DOCX_EXPANDED_BYTES + 1))
        self.assert_service_error("docx_expansion_too_large", 413,
                                  lambda: self.service.review_bytes(output.getvalue(), "expansion.docx"))

    def test_actual_docx_paragraphs_are_loaded_into_rule_graph(self):
        from docx import Document
        output = BytesIO()
        document = Document()
        document.add_paragraph("第一条 付款")
        document.add_paragraph("甲方按照约定支付货款。")
        document.save(output)
        result = self.service.review_bytes(output.getvalue(), "fixture.docx")
        self.assertIn("支付货款", result["rule_result"]["text"])
        self.assertTrue(result["display_rule_result"]["input_warnings"])

    def test_fake_pdf_and_actual_overlong_pdf_are_rejected(self):
        from pypdf import PdfWriter
        self.assert_service_error("invalid_pdf", 422,
                                  lambda: self.service.review_bytes(b"fake", "false.pdf"))
        output = BytesIO()
        writer = PdfWriter()
        for _ in range(101):
            writer.add_blank_page(width=72, height=72)
        writer.write(output)
        self.assert_service_error("pdf_too_many_pages", 413,
                                  lambda: self.service.review_bytes(output.getvalue(), "many.pdf"))

    def test_actual_blank_pdf_is_not_reported_as_reviewed(self):
        from pypdf import PdfWriter
        output = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.write(output)
        self.assert_service_error("document_parse_failed", 422,
                                  lambda: self.service.review_bytes(output.getvalue(), "scanned.pdf"))
        self.graph.assert_not_called()

    def test_not_ready_is_503_without_running_graph_or_adviser(self):
        self.service._state = {"status": "failed", "as_of": _today(), "message": "测试索引不可用"}
        self.assert_service_error("index_not_ready", 503, self.review)
        self.graph.assert_not_called()
        self.assertEqual(self.adviser.calls, 0)

    def test_busy_is_429_without_second_review(self):
        self.service._review_lock.acquire()
        try:
            self.assert_service_error("review_busy", 429, self.review)
        finally:
            self.service._review_lock.release()
        self.graph.assert_not_called()

    def test_invalid_mode_and_external_upload_path_are_rejected(self):
        self.assert_service_error("invalid_mode", 422, lambda: self.review(mode="invented"))
        self.assert_service_error("invalid_upload_path", 422, lambda: self.service.review_path(ROOT / "README.md"))

    def test_local_upload_path_is_copied_not_used_as_result_storage(self):
        path = self.root / "upload.txt"
        path.write_bytes(TEXT.encode())
        result = self.service.review_path(path)
        self.assertEqual(path.read_bytes(), TEXT.encode())
        self.assertNotEqual(Path(result["rule_result"]["input_path"]), path)

    def test_adviser_failure_still_saves_rule_report_without_secret_error(self):
        self.adviser.advise = MagicMock(side_effect=RuntimeError("SECRET-fixture-must-not-be-shown"))
        result = self.review()
        self.assertEqual(result["mode"], "rule_based")
        self.assertIsNone(result["llm_result"]["usage"]["total_tokens"])
        self.assertNotIn("SECRET", json.dumps(result, ensure_ascii=False))
        self.assertEqual(self.service.get(result["review_id"]), result)

    def test_slow_rule_processing_skips_adviser_and_saves_real_rule_report(self):
        self.adviser.advise = MagicMock(side_effect=AssertionError("no adviser call after time gate"))
        with patch("src.services.review.time.perf_counter", side_effect=[100.0, 119.0, 119.2]), \
             patch("src.services.llm.LLMAdviser") as constructor:
            result = self.review(mode="auto")
        self.adviser.advise.assert_not_called()
        constructor.assert_not_called()
        self.assertEqual(result["mode"], "rule_based")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["llm_result"]["status"], "skipped")
        self.assertEqual(result["llm_result"]["attempted_calls"], 0)
        self.assertEqual(result["llm_result"]["usage"]["total_tokens"], 0)
        self.assertIn("未发起LLM辅助复核", result["fallback_reason"])
        self.assertEqual(self.service.get(result["review_id"]), result)
        self.assertTrue(self.service.report_path(result["review_id"]).is_file())

    def test_graph_failure_releases_business_lock(self):
        self.graph.return_value.stream = MagicMock(side_effect=RuntimeError("fixture graph failure"))
        self.assert_service_error("review_failed", 500, self.review)
        self.assertFalse(self.service._review_lock.locked())

    def test_preparation_checks_actual_query_and_saves_ready_state(self):
        self.service.laws_path.parent.mkdir(parents=True)
        self.service.laws_path.write_text("fixture only", encoding="utf-8")
        manifest = {"indexed_count": 1, "fingerprint": "fixture-fingerprint", "index_directory": str(self.root / "fixture-index")}
        fake = MagicMock()
        fake.collection.get.return_value = {"documents": ["测试夹具原文"]}
        fake.search.return_value = [{"record_id": "fixture-law"}]
        with patch("src.services.review.build_index", return_value=manifest), \
             patch("src.services.review.LawRetriever") as retriever:
            retriever.return_value.__enter__.return_value = fake
            result = self.service.prepare_index()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["indexed_count"], 1)
        fake.search.assert_called_once_with("测试夹具原文", top_k=1)

    def test_preparation_query_failure_is_failed_not_ready(self):
        fake = MagicMock()
        fake.collection.get.return_value = {"documents": []}
        with patch("src.services.review.build_index", return_value={}), \
             patch("src.services.review.LawRetriever") as retriever:
            retriever.return_value.__enter__.return_value = fake
            result = self.service.prepare_index()
        self.assertEqual(result["status"], "failed")
        self.assertIn("实际查询", result["message"])

    def test_background_preparation_is_single_task(self):
        entered, release = threading.Event(), threading.Event()
        self.service._state = {"status": "preparing", "as_of": _today(), "message": "fixture"}
        def prepare():
            entered.set()
            release.wait(timeout=3)
        with patch.object(self.service, "prepare_index", side_effect=prepare) as preparation:
            try:
                self.service.start_preparation()
                self.assertTrue(entered.wait(timeout=2))
                self.service.start_preparation()
                self.assertEqual(preparation.call_count, 1)
            finally:
                release.set()
                self.service._prepare_thread.join(timeout=3)

    def test_date_change_never_reuses_old_ready_date(self):
        with patch("src.services.review._today", return_value="2099-01-02"), \
             patch.object(self.service, "start_preparation") as start:
            state = self.service.readiness()
        self.assertEqual(state["status"], "preparing")
        self.assertEqual(state["as_of"], "2099-01-02")
        start.assert_called_once()

    def test_source_change_or_deleted_index_is_503_before_graph(self):
        self.service.laws_path.parent.mkdir(parents=True)
        self.service.laws_path.write_text("fixture", encoding="utf-8")
        self.service._source_stamp = (-1, -1)
        self.service._index_manifest = {"index_directory": str(self.root / "missing-index")}
        with patch.object(self.service, "start_preparation") as start:
            self.assert_service_error("index_not_ready", 503, self.review)
        start.assert_called_once()
        self.graph.assert_not_called()

    def test_http_real_upload_get_and_report_download(self):
        with self.client() as client:
            response = client.post("/api/review", files={"file": ("合同.txt", TEXT.encode(), "text/plain")}, data={"mode": "auto"})
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            fetched = client.get("/api/review/" + result["review_id"])
            self.assertEqual(fetched.json(), result)
            report = client.get("/api/review/" + result["review_id"] + "/report")
            self.assertEqual(report.status_code, 200)
            self.assertEqual(report.text, result["report_markdown"])
            self.assertIn(result["review_id"], report.headers["content-disposition"])

    def test_http_reports_415_413_422_404_and_health_status(self):
        with self.client() as client:
            for data, name, status in ((b"x", "bad.exe", 415), (b"", "empty.txt", 422),
                                       (b"x" * (MAX_FILE_BYTES + 1), "huge.txt", 413)):
                with self.subTest(status=status):
                    response = client.post("/api/review", files={"file": (name, data)})
                    self.assertEqual(response.status_code, status, response.text)
                    self.assertIn("message", response.json()["detail"])
            self.assertEqual(client.get("/api/review/not-a-uuid").status_code, 404)
            health = client.get("/api/health").json()
            self.assertEqual(health["status"], "ready")
            self.assertIn("mode_label", health)


if __name__ == "__main__":
    unittest.main()
