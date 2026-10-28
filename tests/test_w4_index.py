"""Small isolated law-index fixtures; never rebuild or alter the production index."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from src.rag.index import LawRetriever, build_index
from src.services.review import ReviewService, ROOT
from tests.test_rag import fixture_law


class W4IndexTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".runtime/tests"
        base.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="w4-index-", dir=base)
        self.root = Path(self.temporary.name)
        self.laws = self.root / "data/processed/laws.jsonl"
        self.laws.parent.mkdir(parents=True)
        self.index = self.root / "data/indexes/laws-chroma"
        self.records = [fixture_law("fixture-" + str(number),
            f"测试夹具第{number}条：合同当事人应当按照约定全面履行付款义务，违约责任按照合同处理。")
            for number in range(3)]
        self.write()

    def tearDown(self):
        self.temporary.cleanup()

    def write(self):
        self.laws.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n"
                                    for row in self.records), encoding="utf-8")

    def test_cross_day_reuses_same_snapshot_and_keeps_current_audit_date(self):
        first = build_index(self.laws, self.index, "2026-10-27")
        path = Path(first["index_directory"]) / "manifest.json"
        before = path.read_bytes()
        same_started = time.perf_counter()
        same_day = build_index(self.laws, self.index, "2026-10-27")
        same_seconds = time.perf_counter() - same_started
        next_started = time.perf_counter()
        next_day = build_index(self.laws, self.index, "2026-10-28")
        next_seconds = time.perf_counter() - next_started
        self.assertEqual(same_day["build_mode"], "reused")
        self.assertEqual(next_day["index_directory"], first["index_directory"])
        self.assertEqual(next_day["fingerprint"], first["fingerprint"])
        self.assertEqual(next_day["as_of"], "2026-10-28")
        self.assertEqual(next_day["built_as_of"], "2026-10-27")
        self.assertEqual(before, path.read_bytes())
        print("isolated cross-day reuse: same_day_s=%.6f next_day_s=%.6f mode=%s same_directory=True built_as_of=%s as_of=%s" %
              (same_seconds, next_seconds, next_day["build_mode"], next_day["built_as_of"], next_day["as_of"]))
        with LawRetriever(self.laws, self.index, "2026-10-28") as retriever:
            self.assertEqual(retriever.search(self.records[0]["text"])[0]["as_of"], "2026-10-28")

    def test_equivalent_legacy_date_snapshot_is_reused_without_rewrite(self):
        import src.rag.index as index_module
        original_snapshot = index_module._snapshot

        def legacy_snapshot(laws_path, index_root, as_of):
            _, spec = original_snapshot(laws_path, index_root, as_of)
            spec.pop("fingerprint_version")
            legacy = {key: spec[key] for key in ("laws_path", "source_sha256", "as_of",
                      "vector_config", "filter_policy", "storage_policy")}
            fingerprint = hashlib.sha256(index_module._json(legacy).encode("utf-8")).hexdigest()
            spec["fingerprint"] = fingerprint
            return Path(index_root) / ("snapshot-" + fingerprint[:24]), spec

        with patch("src.rag.index._snapshot", side_effect=legacy_snapshot):
            first = build_index(self.laws, self.index, "2026-10-27")
        path = Path(first["index_directory"]) / "manifest.json"
        before = path.read_bytes()
        later = build_index(self.laws, self.index, "2026-10-28")
        self.assertEqual(later["build_mode"], "reused_legacy_snapshot")
        self.assertEqual(later["index_directory"], first["index_directory"])
        self.assertEqual(later["stored_fingerprint"], first["fingerprint"])
        self.assertEqual(later["built_as_of"], "2026-10-27")
        self.assertEqual(later["as_of"], "2026-10-28")
        self.assertEqual(before, path.read_bytes())

    def test_eligibility_boundary_adds_only_new_record_incrementally(self):
        future = fixture_law("fixture-future")
        future["law_metadata"]["effective_date"] = "2026-10-28"
        self.records.append(future)
        self.write()
        first = build_index(self.laws, self.index, "2026-10-27")
        later = build_index(self.laws, self.index, "2026-10-28")
        self.assertNotEqual(first["fingerprint"], later["fingerprint"])
        self.assertEqual(later["indexed_count"], 4)
        self.assertEqual(later["build_mode"], "incremental")
        self.assertEqual(later["updated_record_count"], 1)
        self.assertEqual(later["removed_record_count"], 0)
        self.assertEqual(later["incremental_from"], first["fingerprint"])

    def test_source_changes_update_metadata_and_delete_only_delta_rows(self):
        first = build_index(self.laws, self.index, "2026-10-27")
        old_manifest = Path(first["index_directory"]) / "manifest.json"
        before = old_manifest.read_bytes()
        self.records[0]["law_metadata"]["law_name"] = "更正后的测试夹具名称"
        self.records[0]["law_ref"][0]["law_title"] = "更正后的测试夹具名称"
        self.records.pop()
        self.records.append(fixture_law("fixture-replacement"))
        self.write()
        later = build_index(self.laws, self.index, "2026-10-27")
        self.assertEqual(later["updated_record_count"], 2)
        self.assertEqual(later["removed_record_count"], 1)
        self.assertEqual(later["indexed_count"], 3)
        self.assertEqual(before, old_manifest.read_bytes())
        with LawRetriever(self.laws, self.index, "2026-10-27") as retriever:
            record = retriever.collection.get(ids=["fixture-0"], include=["metadatas"])
            self.assertEqual(record["metadatas"][0]["law_title"], "更正后的测试夹具名称")
            self.assertEqual(retriever.collection.get(ids=["fixture-2"])["ids"], [])

    def test_excluded_only_source_change_refreshes_statistics_without_embedding(self):
        first = build_index(self.laws, self.index, "2026-10-27")
        excluded = fixture_law("fixture-excluded")
        excluded["source"]["dataset"] = "fixture-excluded-source"
        self.records.append(excluded)
        self.write()
        second = build_index(self.laws, self.index, "2026-10-28")
        self.assertEqual(second["fingerprint"], first["fingerprint"])
        self.assertEqual(second["build_mode"], "reused")
        self.assertNotEqual(second["source_sha256"], second["built_source_sha256"])
        self.assertEqual(second["input_count"], 4)
        self.assertEqual(second["excluded_count"], 1)

    def test_bad_manifest_fingerprint_and_count_still_rejected(self):
        first = build_index(self.laws, self.index, "2026-10-27")
        path = Path(first["index_directory"]) / "manifest.json"
        original = path.read_bytes()
        for key, value in (("fingerprint", "bad"), ("indexed_count", 200)):
            with self.subTest(key=key):
                broken = json.loads(original)
                broken[key] = value
                path.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
                with self.assertRaises(ValueError):
                    build_index(self.laws, self.index, "2026-10-28")
                path.write_bytes(original)

    def test_prepared_real_graph_never_calls_build_in_request(self):
        manifest = build_index(self.laws, self.index, "2026-10-28")
        service = ReviewService(self.root)
        service._index_manifest = manifest
        state = {"contract_id": "fixture", "title": "测试夹具合同", "type": "其他",
                 "text": "第一条 付款\n合同当事人应当按照约定全面履行付款义务。",
                 "review_date": "2026-10-28", "mode": "rule_based",
                 "laws_path": str(self.laws), "rag_index_path": str(self.index),
                 "events": [], "errors": [], "timings": []}
        with patch("src.rag.index.build_index", side_effect=AssertionError("请求禁止构建")):
            result = service._run_rules(state, lambda _: None)
        self.assertEqual(result["compliance_result"]["status"], "success")
        candidates = result["compliance_result"]["findings"][0]["candidates"]
        self.assertTrue(candidates)
        self.assertEqual(candidates[0]["as_of"], "2026-10-28")

    def test_interrupted_incremental_clone_recovers_and_removes_stale_rows(self):
        build_index(self.laws, self.index, "2026-10-27")
        self.records[0]["text"] += "变更后的测试夹具付款约定。"
        self.records.pop()
        self.write()
        with patch("src.rag.index._vectorizer") as vectorizer:
            vectorizer.return_value.transform.side_effect = RuntimeError("测试夹具：复制后中断")
            with self.assertRaisesRegex(RuntimeError, "复制后中断"):
                build_index(self.laws, self.index, "2026-10-28")
        recovered = build_index(self.laws, self.index, "2026-10-28")
        self.assertEqual(recovered["indexed_count"], 2)
        self.assertEqual(recovered["removed_record_count"], 1)
        with LawRetriever(self.laws, self.index, "2026-10-28") as retriever:
            self.assertEqual(retriever.collection.get(ids=["fixture-2"])["ids"], [])

    def test_bad_record_hash_map_cannot_skip_changed_delta(self):
        first = build_index(self.laws, self.index, "2026-10-27")
        path = Path(first["index_directory"]) / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["record_hashes"]["fixture-0"] = "wrong-fixture-hash"
        path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "记录摘要"):
            build_index(self.laws, self.index, "2026-10-28")

    def test_background_worker_has_distinct_pid_and_bounded_resources(self):
        service = ReviewService(self.root)
        try:
            with patch("src.services.review.build_index", side_effect=AssertionError("主进程禁止构建")), \
                 patch("src.services.review.LawRetriever", side_effect=AssertionError("主进程禁止验证查询")):
                service.start_preparation()
                deadline = time.monotonic() + 40
                states = []
                while time.monotonic() < deadline:
                    started = time.perf_counter()
                    state = service.readiness()
                    states.append(time.perf_counter() - started)
                    if state["status"] != "preparing":
                        break
                    time.sleep(0.05)
            self.assertEqual(state["status"], "ready", state)
            self.assertNotEqual(state["worker_pid"], os.getpid())
            self.assertEqual(state["resource_controls"]["logical_cpu_limit"], 1)
            self.assertLess(max(states), 1.0)
            self.assertEqual(state["indexed_count"], 3)
            print("isolated worker process: parent_pid=%d worker_pid=%d controls=%s preparation_s=%.6f status=%s" %
                  (os.getpid(), state["worker_pid"], json.dumps(state["resource_controls"], sort_keys=True),
                   state["preparation_seconds"], state["status"]))
        finally:
            service.stop_preparation()

    def test_readiness_without_start_does_not_launch_worker(self):
        service = ReviewService(self.root)
        with patch.object(service, "start_preparation") as start:
            self.assertEqual(service.readiness(start_if_needed=False)["status"], "preparing")
        start.assert_not_called()

    def test_shutdown_reaps_only_the_owned_preparation_worker(self):
        service = ReviewService(self.root)
        try:
            service.start_preparation()
            deadline = time.monotonic() + 5
            while service._prepare_process is None and time.monotonic() < deadline:
                time.sleep(0.01)
            process = service._prepare_process
            self.assertIsNotNone(process)
            service.stop_preparation()
            self.assertIsNotNone(process.poll())
            self.assertFalse(service._prepare_thread.is_alive())
            self.assertIsNone(service._prepare_process)
        finally:
            service.stop_preparation()

    def test_http_health_stays_responsive_during_real_cold_worker_build(self):
        from fastapi.testclient import TestClient
        from src.api.app import create_app
        self.records = [fixture_law("fixture-http-" + str(number),
            f"测试夹具第{number}条：合同当事人应当按照约定全面履行付款义务，违约责任按照合同处理。")
            for number in range(300)]
        self.write()
        service = ReviewService(self.root)
        samples, phases, ui_samples = [], set(), {}
        with TestClient(create_app(service, with_ui=True, prepare=True)) as client:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                started = time.perf_counter()
                response = client.get("/api/health")
                elapsed = time.perf_counter() - started
                self.assertEqual(response.status_code, 200)
                state = response.json()
                if state["status"] != "preparing":
                    break
                samples.append(elapsed)
                phases.add(state.get("preparation_phase"))
                if state.get("preparation_phase") == "building_index" and not ui_samples:
                    for path in ("/ui/01-dashboard/", "/ui/02-upload/gradio_api/info"):
                        ui_started = time.perf_counter()
                        ui_response = client.get(path)
                        ui_samples[path] = time.perf_counter() - ui_started
                        self.assertEqual(ui_response.status_code, 200, ui_response.text[:300])
                        self.assertLess(ui_samples[path], 2.0)
                time.sleep(0.05)
            self.assertEqual(state["status"], "ready", state)
            self.assertTrue(samples)
            self.assertIn("building_index", phases)
            self.assertEqual(len(ui_samples), 2)
            self.assertLess(max(samples), 2.0)
            self.assertEqual(state["indexed_count"], 300)
            print("isolated worker HTTP fixture: samples=%d max_latency_s=%.6f phases=%s" %
                  (len(samples), max(samples), sorted(str(item) for item in phases)))
            print("isolated worker UI HTTP latency_s=" + json.dumps(ui_samples, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
