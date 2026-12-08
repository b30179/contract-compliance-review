"""Cross-check normalized records against original files, without the loader."""

import collections
import hashlib
import json
import sqlite3
import re
import unicodedata
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/processed"
CCL = ROOT / "data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main"
REQUIRED = {"record_id", "record_kind", "contract_id", "type", "clauses",
            "risk_score", "law_ref", "source", "text"}


def rows(name):
    with (OUTPUT / name).open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


class DataIntegrityTests(unittest.TestCase):
    def test_schema_and_corpus_union(self):
        identifiers = set()
        counts = collections.Counter()
        for filename, kind in [("contracts.jsonl", "contract"),
                               ("clauses.jsonl", "contract_clause"),
                               ("laws.jsonl", "law"), ("cases.jsonl", "case")]:
            for row in rows(filename):
                self.assertTrue(REQUIRED <= row.keys())
                self.assertEqual(row["record_kind"], kind)
                self.assertIn(row["type"], {"采购", "销售", "劳务", "租赁", "其他"})
                self.assertIsInstance(row["clauses"], list)
                self.assertIsInstance(row["law_ref"], list)
                self.assertTrue(row["text"].strip())
                self.assertTrue((ROOT / row["source"]["path"]).is_file())
                self.assertNotIn(row["record_id"], identifiers)
                identifiers.add(row["record_id"])
                counts[kind] += 1
                if kind == "contract":
                    self.assertTrue(row["contract_id"])
                else:
                    self.assertIsNone(row["contract_id"])
                if kind != "contract_clause":
                    self.assertIsNone(row["risk_score"])
        corpus_ids = set()
        corpus_counts = collections.Counter()
        for row in rows("corpus.jsonl"):
            self.assertNotIn(row["record_id"], corpus_ids)
            corpus_ids.add(row["record_id"])
            corpus_counts[row["record_kind"]] += 1
        self.assertEqual(corpus_ids, identifiers)
        self.assertEqual(corpus_counts, counts)

    def test_cuad_text_annotations_and_splits(self):
        with zipfile.ZipFile(ROOT / "data/raw/cuad/data.zip") as archive:
            with archive.open("CUADv1.json") as stream:
                original = json.load(stream)["data"]
            with archive.open("test.json") as stream:
                test_titles = {row["title"] for row in json.load(stream)["data"]}
        normalized = [row for row in rows("contracts.jsonl") if row["source"]["dataset"] == "CUAD"]
        self.assertEqual(len(normalized), len(original))
        by_title = {row["source"]["record_id"]: row for row in normalized}
        self.assertEqual(set(by_title), {row["title"] for row in original})
        for contract in original:
            row = by_title[contract["title"]]
            self.assertEqual(row["source"]["split"],
                             "test" if contract["title"] in test_titles else "train")
            expected_text = "\n\n".join(p["context"] for p in contract["paragraphs"])
            self.assertEqual(row["text"], expected_text)
            expected_answers = collections.Counter(
                answer["text"] for paragraph in contract["paragraphs"]
                for qa in paragraph["qas"] for answer in qa["answers"])
            self.assertEqual(collections.Counter(c["text"] for c in row["clauses"]),
                             expected_answers)
            for clause in row["clauses"]:
                self.assertEqual(row["text"][clause["start"]:clause["end"]],
                                 clause["text"])

    def test_chinese_contracts_preserve_source_text_provenance_and_priority(self):
        approved = {
            "beijing-market-contracts": ("BeijingSAMR-NC-Attribution", "https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html"),
            "beijing-official-contracts": ("BeijingGov-NC-Attribution", "https://www.beijing.gov.cn/shouye/zdxx/202512/t20251226_4365275.html"),
        }
        original = {}
        for dataset in approved:
            path = ROOT / "data/raw/chinese_contracts" / dataset / "normalized_contracts.jsonl"
            if not path.is_file():
                continue
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    if line.strip():
                        item = json.loads(line)
                        self.assertEqual(item["source"]["dataset"], dataset)
                        self.assertNotIn(item["record_id"], original)
                        original[item["record_id"]] = item
        if not original:
            self.skipTest("Chinese source has not been collected yet")
        manifest = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8"))
        diagnostic = manifest["diagnostics"]["approved-chinese-contracts"]
        normalized = list(rows("contracts.jsonl"))
        chinese = [r for r in normalized if r["source"]["dataset"] in approved]
        aliases = diagnostic["deduplicated_aliases"]
        aliased_ids = {alias["record_id"] for alias in aliases}
        self.assertEqual(len(aliased_ids), len(aliases))
        self.assertEqual({r["record_id"] for r in chinese}, set(original) - aliased_ids)
        self.assertEqual(len(chinese), diagnostic["records"])
        self.assertEqual(len(original), diagnostic["source_records"])
        self.assertGreaterEqual(len(chinese), 50)
        self.assertEqual({r["type"] for r in chinese}, {"采购", "销售", "劳务", "租赁", "其他"})
        self.assertEqual(normalized[:len(chinese)], chinese)
        priority = {dataset: i for i, dataset in enumerate(approved)}
        self.assertEqual([priority[r["source"]["dataset"]] for r in chinese],
                         sorted(priority[r["source"]["dataset"]] for r in chinese))
        for row in chinese:
            expected = original[row["record_id"]]
            if row["record_id"] == "beijing-market-contracts-t20191129_740055":
                reason = "正文明确收购方/供货方、收购价格和收购款，属于农产品收购业务，与同源其他收购合同统一归采购。"
                expected = {**expected, "type": "采购", "type_method": "source_content_review_v1",
                            "type_reason": reason,
                            "classification_override": {
                                "source_type": "其他", "type": "采购", "reason": reason,
                                "review_method": "manual_source_content_review_v1",
                                "evidence": ["收购方", "供货方", "收购价格", "收购款"],
                                "source_type_method": expected["type_method"],
                                "source_type_reason": expected["type_reason"],
                            }}
            self.assertEqual(row, expected)
            self.assertEqual(row["language"], "zh")
            self.assertEqual(row["document_status"], "public_template")
            self.assertEqual(row["type_method"], expected["type_method"])
            self.assertIn(row["type"], {"采购", "销售", "劳务", "租赁", "其他"})
            self.assertEqual(row["source"]["license"], approved[row["source"]["dataset"]][0])
            self.assertEqual(row["source"]["license_url"], approved[row["source"]["dataset"]][1])
            for key in ("upstream_url", "original_url", "license_url", "license_note"):
                self.assertTrue(row["source"][key])
            provenance = row["source"]
            self.assertEqual(hashlib.sha256((ROOT / provenance["path"]).read_bytes()).hexdigest(), provenance["sha256"])
            extracted = (ROOT / provenance["extracted_text_path"]).read_bytes()
            self.assertEqual(hashlib.sha256(extracted).hexdigest(), provenance["text_sha256"])
            self.assertEqual(extracted.decode("utf-8"), row["text"])
            for attachment in provenance.get("attachments", []):
                relative = Path(attachment["path"])
                source_dir = Path("data/raw/chinese_contracts") / provenance["dataset"]
                if not relative.is_relative_to(source_dir):
                    relative = source_dir / relative
                self.assertEqual(hashlib.sha256((ROOT / relative).read_bytes()).hexdigest(), attachment["sha256"])
            self.assertIsNone(row["risk_score"])
            self.assertEqual(row["law_ref"], [])
        by_id = {row["record_id"]: row for row in chinese}
        for alias in aliases:
            original_alias = original[alias["record_id"]]
            retained = by_id[alias["retained_record_id"]]
            self.assertEqual(alias["source"], original_alias["source"])
            self.assertLess(priority[retained["source"]["dataset"]], priority[original_alias["source"]["dataset"]])
            compact = lambda text: re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))
            if compact(retained["text"]) != compact(original_alias["text"]):
                self.assertEqual(compact(retained["title"]), compact(original_alias["title"]))
                number, retained_number = alias["template_number"], alias["retained_template_number"]
                if number and retained_number:
                    self.assertEqual(number, retained_number)
                    for row in (retained, original_alias):
                        self.assertIn(number, re.sub(r"[—–－﹣-]+", "-", compact(row["text"])).upper())
                else:
                    self.assertIn("missing", alias["reason"])

    def test_dapeach_classification_override_has_actual_source_evidence_and_manifest_counts(self):
        path = ROOT / "data/raw/chinese_contracts/beijing-market-contracts/records/t20191129_740055.json"
        original_bytes = path.read_bytes()
        original = json.loads(original_bytes)
        self.assertEqual(original["type"], "其他")
        compact_text = re.sub(r"\s+", "", original["text"])
        for evidence in ("收购方", "供货方", "收购价格", "收购款"):
            self.assertIn(evidence, compact_text)
        actual = next(row for row in rows("contracts.jsonl")
                      if row["record_id"] == "beijing-market-contracts-t20191129_740055")
        self.assertEqual(actual["type"], "采购")
        self.assertEqual(actual["text"], original["text"])
        self.assertEqual(actual["source"], original["source"])
        self.assertEqual(actual["classification_override"]["source_type"], original["type"])
        self.assertEqual(actual["classification_override"]["review_method"], "manual_source_content_review_v1")
        manifest = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8"))
        derived = manifest["derived_outputs"]["chinese_classification"]
        self.assertEqual(derived["source_type_counts"], {"采购": 14, "销售": 8, "劳务": 9, "租赁": 3, "其他": 24})
        self.assertEqual(derived["type_counts"], {"采购": 15, "销售": 8, "劳务": 9, "租赁": 3, "其他": 23})
        self.assertFalse(derived["raw_records_modified"])
        self.assertEqual(derived["overrides"], [{"record_id": actual["record_id"], **actual["classification_override"]}])
        self.assertEqual(manifest["diagnostics"]["approved-chinese-contracts"]["type_counts"],
                         derived["source_type_counts"])
        self.assertEqual(path.read_bytes(), original_bytes)

    def test_ccl_derived_views_have_disjoint_exact_text_groups(self):
        path = OUTPUT / "ccl_split_manifest.json"
        if not path.is_file():
            self.skipTest("Derived CCL views have not been generated yet")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        source = {r["record_id"]: r for r in rows("clauses.jsonl")}
        seen_texts = set()
        retained = set()
        for split in ("train", "dev", "test"):
            texts = set()
            actual = list(rows(f"ccl_{split}_no_leakage.jsonl"))
            self.assertEqual(len(actual), manifest["views"][split]["records"])
            for row in actual:
                self.assertEqual(row, source[row["record_id"]])
                self.assertEqual(row["source"]["split"], split)
                texts.add(row["text"])
                retained.add(row["record_id"])
            self.assertTrue(seen_texts.isdisjoint(texts))
            seen_texts.update(texts)
        excluded = {r["record_id"] for r in manifest["excluded_from_lower_priority_views"]}
        self.assertEqual(retained | excluded, set(source))
        self.assertTrue(retained.isdisjoint(excluded))

    def test_ccl_preserves_source_labels_and_splits(self):
        expected = {}
        for split in ("train", "dev", "test"):
            for item in json.loads((CCL / f"{split}.json").read_text(encoding="utf-8")):
                key = (split, item["id"], item["variation_id"])
                self.assertNotIn(key, expected)
                expected[key] = item
        normalized = list(rows("clauses.jsonl"))
        self.assertEqual(len(normalized), len(expected))
        observed = set()
        for row in normalized:
            key = (row["source"]["split"], row["source"]["record_id"],
                   row["annotation"]["variation_id"])
            self.assertNotIn(key, observed)
            observed.add(key)
            item = expected[key]
            self.assertEqual(row["text"], item["contract_clause"])
            self.assertEqual(row["risk_score"], item["overall_score"])
            self.assertEqual(row["original_type"], item["contract_type"])
            self.assertEqual(row["law_ref"], [item["law_reference"]])
            self.assertEqual(row["annotation"]["analysis"], item["analysis"])
        self.assertEqual(observed, set(expected))

    def test_laws_keep_all_versions_without_importing_database_copy(self):
        db = ROOT / "data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db"
        with db.open("rb") as stream:
            self.assertEqual(stream.read(16), b"SQLite format 3\0")
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
            expected = dict(connection.execute("SELECT id, article_text FROM articles"))
        observed = {}
        ccl_observed = {}
        for row in rows("laws.jsonl"):
            source = row["source"]
            if source["path"].endswith("laws.db"):
                self.assertNotIn(source["record_id"], observed)
                observed[source["record_id"]] = row["text"]
            else:
                self.assertTrue(source["path"].endswith("candidate_law_4327.json"))
                self.assertNotIn(source["record_id"], ccl_observed)
                ccl_observed[source["record_id"]] = row["text"]
        self.assertEqual(observed, expected)
        candidates = json.loads((CCL / "candidate_law_4327.json").read_text(encoding="utf-8"))
        self.assertEqual(ccl_observed, {r["id"]: r["article_content"] for r in candidates})

    def test_original_raw_files_unchanged(self):
        baseline = json.loads((ROOT / "docs/reports/evidence/raw_inventory_before.json").read_text(encoding="utf-8"))
        for item in baseline["files"]:
            path = ROOT / item["path"]
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            self.assertEqual(actual, item["sha256"], item["path"])

    def test_cases_include_only_real_fulltext(self):
        path = ROOT / ("data/raw/chinese_contracts/xingzheng-susongfa-case-index/"
                       "xingzheng-susongfa-case-index-main/data/judgments.jsonl")
        with path.open(encoding="utf-8") as stream:
            expected = collections.Counter(
                item["fulltext"].strip() for item in map(json.loads, stream)
                if item.get("fulltext", "").strip())
        observed = collections.Counter(row["text"].strip() for row in rows("cases.jsonl"))
        self.assertEqual(observed, expected)


if __name__ == "__main__":
    unittest.main()
