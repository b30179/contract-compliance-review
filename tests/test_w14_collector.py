"""Public-source collector boundaries using local fixtures, without network."""
import json
from pathlib import Path
import sys
from unittest.mock import patch
import tempfile
import unittest

from scripts import w12_contract_collector as collector


class CollectorExtensionTests(unittest.TestCase):
    def test_defaults_expand_keywords_and_window(self):
        self.assertEqual(collector.DEFAULT_KEYWORDS[0], "法律意见书")
        self.assertTrue({"担保", "承包合同"}.issubset(collector.DEFAULT_KEYWORDS))
        # 默认窗口＝14 天：实测 14 天窗口 54 次检索错误 2~3 条、唯一 PDF 246；
        # 30/90 天窗口错误升到 9~10 条（宽窗查询更易被限流），日常调度不需要那么宽。
        self.assertEqual(collector.DEFAULT_WINDOW_DAYS, 14)
        self.assertEqual(collector.DEFAULT_PAGES_PER_KEY, 3)
        self.assertEqual(collector.DEFAULT_MAX_DOWNLOADS, 150)
        # 只有「法律意见书」需要深翻（实测第 13 页仍有命中），其余关键词第 2~3 页即空。
        self.assertEqual(collector.DEFAULT_KEYWORD_PAGES["法律意见书"], 13)

    def test_cninfo_legal_opinion_entry_is_narrow_and_pdf_only(self):
        response = {"announcements": [
            {"announcementTitle": "甲公司法律意见书", "adjunctUrl": "a.PDF"},
            {"announcementTitle": "甲公司意见", "adjunctUrl": "b.PDF"},
            {"announcementTitle": "甲公司法律意见书", "adjunctUrl": "c.html"},
        ]}
        proc = type("Proc", (), {"stdout": json.dumps(response), "returncode": 0})()
        with patch.object(collector, "curl", return_value=proc) as mocked:
            rows = collector.cninfo_candidates(["法律意见书"], pages_per_key=1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["document_kind"], "legal_opinion")
        self.assertEqual(mocked.call_args.args[0][-1].split("&")[0], "pageNum=1")

    def test_cninfo_search_failure_is_reported(self):
        # 默认 search_retries=1：失败会退避重试一次，最终才记一条 error。
        errors = []
        requests = [0]
        retries = [0]
        proc = type("Proc", (), {"stdout": "not-json", "returncode": 0})()
        with patch.object(collector, "curl", return_value=proc),                 patch.object(collector.time, "sleep", lambda *_a, **_k: None):
            self.assertEqual(collector.cninfo_candidates(
                ["合同"], pages_per_key=1, errors=errors, request_counter=requests,
                search_retries=1, retry_counter=retries), [])
        self.assertEqual(errors[0]["stage"], "search")
        self.assertEqual(requests, [2])
        self.assertEqual(retries, [1])

    def test_cninfo_search_failure_without_retry(self):
        errors = []
        requests = [0]
        proc = type("Proc", (), {"stdout": "not-json", "returncode": 0})()
        with patch.object(collector, "curl", return_value=proc):
            self.assertEqual(collector.cninfo_candidates(
                ["合同"], pages_per_key=1, errors=errors, request_counter=requests,
                search_retries=0), [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(requests, [1])

    def test_historical_scored_documents_use_full_url_and_sha(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "run.json").write_text(json.dumps({"scanned_new": [{
                "url": "https://example.test/full/document.pdf", "sha256": "a" * 64,
            }]}), encoding="utf-8")
            self.assertEqual(collector.historical_scored_documents(root), {
                "https://example.test/full/document.pdf": "a" * 64,
            })

    def test_recent_scanned_summary_uses_available_latest_runs(self):
        self.assertEqual(collector.recent_scanned_summary([
            {"scanned_new": 1}, {"scanned_new": 0}, {"scanned_new": 2},
        ]), (3, 3))
        self.assertEqual(collector.recent_scanned_summary(
            [{"scanned_new": 1}] * 22), (20, 20))

    def test_main_separates_download_budget_and_records_partial_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_file = root / "seed.json"
            state_file.write_text(json.dumps({"known": {}, "runs": []}), encoding="utf-8")
            work_dir, evidence_dir = root / "work", root / "evidence"
            candidates = [
                {"url": "https://example.test/scored.pdf", "source": "cninfo", "title": "旧法律意见书"},
                {"url": "https://example.test/fails.pdf", "source": "cninfo", "title": "新合同"},
                {"url": "https://example.test/not-attempted.pdf", "source": "cninfo", "title": "另一个合同"},
            ]
            argv = ["collector", "--sources", "legacy", "--dry-run", "--no-notify",
                    "--max-downloads", "1", "--work-dir", str(work_dir),
                    "--state-file", str(state_file), "--evidence-dir", str(evidence_dir)]
            with patch.object(sys, "argv", argv), \
                    patch.object(collector, "ROOT", root / "repo"), \
                    patch.object(collector, "WORK", collector.WORK), \
                    patch.object(collector, "POOL", collector.POOL), \
                    patch.object(collector, "cninfo_candidates", return_value=candidates), \
                    patch.object(collector, "historical_scored_documents", return_value={
                        candidates[0]["url"]: "a" * 64,
                    }), \
                    patch.object(collector, "download", return_value=False) as download_mock, \
                    patch.object(collector, "POLICY_TERMS_URLS", root / "missing-policy-urls.txt"):
                self.assertEqual(collector.main(), 0)
            checks = json.loads((evidence_dir / "checks.json").read_text(encoding="utf-8"))
            run = json.loads((evidence_dir / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(download_mock.call_count, 1)
            self.assertEqual(checks["params"]["unique_urls"], 3)
            self.assertEqual(checks["params"]["download_attempts"], 1)
            self.assertEqual(checks["params"]["stop_reason"], "max_downloads_reached")
            self.assertEqual(checks["errors"], 1)
            self.assertEqual(checks["scanned_density"]["status"], "pending")
            self.assertEqual(checks["external_requests"], 1)
            self.assertEqual(checks["provider_response_calls"], 0)
            self.assertEqual(run["duplicate_docs"][0]["reason"], "historically_scored")

    def test_source_candidates_are_independent_copies_with_both_categories(self):
        rows = collector.public_candidates()
        self.assertEqual({row["category"] for row in rows}, {"insurance_terms", "government_procurement"})
        self.assertTrue(all(row["url"].startswith("https://") and row["method"] for row in rows))
        rows[0]["sha256"] = "fixture-only"
        self.assertNotIn("sha256", collector.public_candidates()[0])

    def test_existing_evidence_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            marker = path / "original.json"
            marker.write_text("{}", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                collector.new_evidence_directory(path)
            self.assertEqual(marker.read_text(encoding="utf-8"), "{}")

    def test_seed_state_is_reused_without_mutating_original(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            seed, output = root / "seed.json", root / "new/state.json"
            seed.write_text(json.dumps({"known": {"old-digest": {"kind": "text"}}, "runs": []}), encoding="utf-8")
            before = seed.read_bytes()
            state = collector.load_state(seed)
            state["known"]["new-digest"] = {"kind": "text"}
            collector.save_state(state, output)
            self.assertEqual(seed.read_bytes(), before)
            self.assertEqual(set(collector.load_state(output)["known"]), {"old-digest", "new-digest"})

    def test_blank_pdf_is_not_an_image_scan(self):
        import fitz
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "blank.pdf"
            document = fitz.open()
            document.new_page()
            document.save(path)
            document.close()
            self.assertEqual(collector.pdf_profile(path), (1, 0))
            self.assertFalse(collector.has_image_pages(path))

    def test_actual_image_layer_and_text_layer_are_distinguished(self):
        import fitz
        from PIL import Image
        import io
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pixels = io.BytesIO()
            Image.new("RGB", (30, 30), "white").save(pixels, format="PNG")
            document = fitz.open()
            page = document.new_page()
            page.insert_image(page.rect, stream=pixels.getvalue())
            image_path = root / "image.pdf"
            document.save(image_path)
            document.close()
            self.assertTrue(collector.has_image_pages(image_path))
            self.assertEqual(collector.pdf_profile(image_path), (1, 0))
            document = fitz.open()
            page = document.new_page()
            page.insert_textbox(page.rect, "synthetic fixture text " * 30)
            text_path = root / "text.pdf"
            document.save(text_path)
            document.close()
            self.assertGreaterEqual(collector.pdf_profile(text_path)[1], 50)
            self.assertFalse(collector.has_image_pages(text_path))


if __name__ == "__main__":
    unittest.main()
