"""Real tiny Chroma fixtures; these are never counted as business/law evidence."""

from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.rag.index import LawRetriever, build_index, eligible_law, main


ROOT = Path(__file__).resolve().parents[1]


def fixture_law(record_id="fixture-law-1", text=None):
    """Explicit synthetic test fixture, not a claimed real statute."""
    return {
        "record_id": record_id, "record_kind": "law",
        "text": text or "测试夹具：当事人应当按照约定全面履行自己的义务，违约责任按照合同约定处理。",
        "source": {"dataset": "china-law-mcp", "path": "tests/fixture-only-not-real-law",
                   "record_id": record_id, "license": "test-only"},
        "raw_fields": {"law_id": "fixture-only", "status": "现行有效"},
        "law_metadata": {"law_name": "测试夹具法（非真实法规）", "status": "现行有效",
                         "publish_date": "2020-01-01", "effective_date": "2020-02-01",
                         "version_date": "2020-01-01"},
        "law_ref": [{"law_title": "测试夹具法（非真实法规）", "article_number": "第一条",
                     "status": "现行有效"}],
    }


class RagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(prefix="rag-fixture-", dir=ROOT / ".runtime/tests")
        cls.directory = Path(cls.temporary.name)
        cls.laws = cls.directory / "laws.jsonl"
        eligible = fixture_law()
        second = fixture_law("fixture-law-2", "测试夹具：出租人应当依照合同约定交付租赁物，并保持租赁物符合约定的用途。")
        future = fixture_law("fixture-future")
        future["law_metadata"]["effective_date"] = "2027-01-01"
        unknown = fixture_law("fixture-unknown")
        unknown["source"]["dataset"] = "CCL-DRR"
        repealed = fixture_law("fixture-repealed")
        repealed["raw_fields"]["status"] = repealed["law_metadata"]["status"] = "已废止"
        mismatch = fixture_law("fixture-mismatch")
        mismatch["law_metadata"]["status"] = "已被修改"
        invalid = fixture_law("fixture-date-invalid")
        invalid["law_metadata"]["version_date"] = "unknown"
        cls.records = [eligible, second, future, unknown, repealed, mismatch, invalid]
        cls.laws.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in cls.records), encoding="utf-8")
        cls.index_root = cls.directory / "index"
        cls.manifest = build_index(cls.laws, cls.index_root, "2026-10-21")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_actual_persistent_count_and_exclusion_reasons(self):
        self.assertEqual(self.manifest["input_count"], 7)
        self.assertEqual(self.manifest["indexed_count"], 2)
        self.assertEqual(self.manifest["excluded_count"], 5)
        reasons = self.manifest["exclusion_counts"]
        for reason in ("future_date:effective_date", "unknown_validity_or_unsupported_source",
                       "noncurrent_status:已废止", "nested_status_mismatch", "missing_or_invalid_date:version_date"):
            self.assertEqual(reasons[reason], 1)
        self.assertTrue((Path(self.manifest["index_directory"]) / "chroma/chroma.sqlite3").is_file())

    def test_reopen_keeps_actual_nearest_and_provenance(self):
        for _ in range(2):
            with LawRetriever(self.laws, self.index_root, "2026-10-21") as retriever:
                candidates = retriever.search(self.records[0]["text"])
                self.assertEqual(candidates[0]["record_id"], "fixture-law-1")
                self.assertGreater(candidates[0]["similarity"], 0.99)
                self.assertTrue(candidates[0]["candidate_only"])
                self.assertEqual(candidates[0]["source"], self.records[0]["source"])
                self.assertEqual(candidates[0]["law_metadata"], self.records[0]["law_metadata"])
                self.assertEqual(candidates[0]["source_fingerprint"], self.manifest["fingerprint"])

    def test_no_match_is_empty_even_if_hash_dimensions_collide(self):
        with LawRetriever(self.laws, self.index_root, "2026-10-21") as retriever:
            self.assertEqual(retriever.search("zzzxxxqqqrrr"), [])
            self.assertEqual(retriever.search(""), [])
            self.assertEqual(retriever.search("a"), [])

    def test_explicit_vectors_do_not_call_default_model(self):
        with patch("chromadb.utils.embedding_functions.DefaultEmbeddingFunction.__call__",
                   side_effect=AssertionError("test forbids default model invocation")):
            with LawRetriever(self.laws, self.index_root, "2026-10-21") as retriever:
                self.assertIsNone(retriever.collection._embedding_function)
                self.assertTrue(retriever.search(self.records[0]["text"]))
        self.assertIsNone(self.manifest["embedding_function"])
        self.assertFalse(self.manifest["network_model_download"])

    def test_snapshot_date_change_rebuilds_distinct_index(self):
        later = build_index(self.laws, self.index_root, "2027-01-01")
        self.assertNotEqual(later["fingerprint"], self.manifest["fingerprint"])
        self.assertNotEqual(later["index_directory"], self.manifest["index_directory"])
        self.assertEqual(later["indexed_count"], 3)

    def test_nested_status_not_top_level_and_three_date_gate(self):
        for key in ("publish_date", "effective_date", "version_date"):
            with self.subTest(key=key):
                record = fixture_law()
                record["status"] = "现行有效"
                record["law_metadata"][key] = "2027-01-01"
                self.assertEqual(eligible_law(record, "2026-10-21"), (False, "future_date:" + key))
        record = fixture_law()
        record["status"] = "已废止"  # fictitious top-level field cannot override actual schema.
        self.assertTrue(eligible_law(record, "2026-10-21")[0])

    def test_top_k_validates_and_limits(self):
        with LawRetriever(self.laws, self.index_root, "2026-10-21") as retriever:
            self.assertLessEqual(len(retriever.search(self.records[0]["text"], top_k=1)), 1)
            for value in (0, -1, True, "3"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    retriever.search("合同约定全面履行", top_k=value)

    def test_build_does_not_mutate_source_rows(self):
        with self.laws.open(encoding="utf-8") as stream:
            self.assertEqual([json.loads(line) for line in stream], self.records)

    def test_raw_root_and_children_are_rejected_before_any_write(self):
        for index_root in (ROOT / "data/raw", ROOT / "data/raw/forbidden-rag-test"):
            with self.subTest(index_root=index_root), self.assertRaisesRegex(ValueError, "data/raw"):
                build_index(self.laws, index_root, "2026-10-21")
        self.assertFalse((ROOT / "data/raw/forbidden-rag-test").exists())

    def test_retriever_and_cli_defaults_use_current_utc_plus_eight_date(self):
        next_day = datetime(2026, 10, 22, 0, 10, tzinfo=timezone(timedelta(hours=8)))
        with patch("src.rag.index.datetime") as clock:
            clock.now.return_value = next_day
            with LawRetriever(self.laws, self.index_root) as retriever:
                self.assertEqual(retriever.manifest["as_of"], "2026-10-22")
            clock.now.assert_any_call(timezone(timedelta(hours=8)))
            with patch("src.rag.index.build_index", return_value={}) as build, \
                    patch("sys.argv", ["rag-index"]), redirect_stdout(StringIO()):
                main()
                self.assertEqual(build.call_args.args[2], "2026-10-22")
            with patch("src.rag.index.build_index", return_value={}) as build, \
                    patch("sys.argv", ["rag-index", "--as-of", "2026-10-21"]), redirect_stdout(StringIO()):
                main()
                self.assertEqual(build.call_args.args[2], "2026-10-21")

    def test_native_hnsw_persists_and_queries_in_fresh_process(self):
        # Small WAL-only collections do not exercise the native HNSW writer.
        # Exceed the default 1000-record sync threshold and use distinct processes.
        laws = self.directory / "crossprocess-laws.jsonl"
        with laws.open("w", encoding="utf-8") as stream:
            for number in range(1205):
                record = fixture_law("fixture-crossprocess-" + str(number),
                                     f"测试夹具第{number}条：当事人应当按照约定全面履行自己的义务。")
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        index_root = self.directory / "crossprocess-index"
        writer = (
            "import json,sys; from pathlib import Path; "
            "from src.rag.index import build_index; "
            "m=build_index(Path(sys.argv[1]),Path(sys.argv[2]),'2026-10-21'); "
            "print(json.dumps({'count':m['indexed_count'],'files':m['native_index_files']}))"
        )
        reader = (
            "import json,sys; from pathlib import Path; "
            "from src.rag.index import LawRetriever; "
            "r=LawRetriever(Path(sys.argv[1]),Path(sys.argv[2]),'2026-10-21'); "
            "c=r.search('当事人应当按照约定全面履行自己的义务'); "
            "print(json.dumps({'count':r.collection.count(),'candidates':len(c)})); r.close()"
        )
        outputs = []
        for code in (writer, reader):
            result = subprocess.run(
                [sys.executable, "-B", "-c", code, str(laws), str(index_root)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            outputs.append(json.loads(result.stdout))
        self.assertEqual(outputs[0]["count"], 1205)
        self.assertTrue(any(Path(item).name == "header.bin" for item in outputs[0]["files"]))
        self.assertEqual(outputs[1]["count"], 1205)
        self.assertGreater(outputs[1]["candidates"], 0)


if __name__ == "__main__":
    unittest.main()
