"""Small isolated ingestion tests; fixture files never enter the real raw corpus."""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.data_loader.chinese_contracts import (
    APPROVED_SOURCES, DATASET, NORMALIZED_PATH, SOURCE_DIR, extract_official_body,
    load_chinese_contracts, validate_chinese_record,
)
from src.data_loader.preprocess import (
    apply_chinese_classification_override, build_ccl_split_manifest,
    preprocess, write_ccl_split_views,
)


class ChinesePipelineTests(unittest.TestCase):
    def setUp(self):
        # Keep every temporary write within the authorized project test directory.
        temporary_root = Path(__file__).resolve().parents[1] / ".runtime/tests"
        temporary_root.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="chinese-unit-", dir=temporary_root)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def fixture(self, identifier="fixture-a", text="租赁合同\n甲方：出租方\n乙方：承租方\n第一条 租赁事项\n双方签章", dataset=DATASET):
        approved = APPROVED_SOURCES[dataset]
        folder = self.root / "data/raw/chinese_contracts" / dataset
        (folder / "pages").mkdir(parents=True, exist_ok=True)
        (folder / "texts").mkdir(exist_ok=True)
        original = folder / "pages" / f"{identifier}.html"
        extracted = folder / "texts" / f"{identifier}.txt"
        html = '<html><p>outside navigation</p><div class="' + approved["body_class"] + '">' + ''.join(f'<p>{line}</p>' for line in text.split('\n')) + '</div></html>'
        original.write_text(html, encoding="utf-8")
        extracted.write_bytes(text.encode("utf-8"))
        return {
            "record_id": identifier, "contract_id": identifier, "record_kind": "contract",
            "title": "单元测试租赁合同", "original_type": "单元测试租赁合同", "text": text,
            "type": "租赁", "type_method": "source_title_review_v1", "language": "zh",
            "document_status": "public_template", "clauses": [], "risk_score": None,
            "risk_score_scale": None, "law_ref": [], "type_reason": "unit fixture only",
            "fulltext_quality": {"complete_body": True},
            "source": {"dataset": dataset, "path": original.relative_to(self.root).as_posix(),
                       "record_id": identifier, "upstream_url": f"https://{approved['host']}/fixture/{identifier}",
                       "original_url": f"https://{approved['host']}/fixture/{identifier}",
                       "license": approved["license"], "license_url": approved["license_url"],
                       "license_note": "noncommercial attribution; unit fixture only",
                       "downloaded_at_utc": "2026-10-21T00:00:00+00:00",
                       "sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
                       "extracted_text_path": extracted.relative_to(self.root).as_posix(),
                       "text_sha256": hashlib.sha256(extracted.read_bytes()).hexdigest()},
        }

    def save(self, records):
        for dataset in {row["source"]["dataset"] for row in records}:
            path = self.root / "data/raw/chinese_contracts" / dataset / "normalized_contracts.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in records if row["source"]["dataset"] == dataset), encoding="utf-8")

    def test_html_extraction_ignores_navigation_scripts_and_preserves_entities(self):
        html = '<p>菜单</p><div class="text_box"><p> 甲方 &amp; 乙方 </p><script>fake</script><p> 签章 </p></div><div class="text_box">ignored second body</div>'
        self.assertEqual(extract_official_body(html), "甲方 & 乙方\n签章")

    def test_valid_record_keeps_every_source_field_and_original_text(self):
        record = self.fixture()
        before = copy.deepcopy(record)
        self.save([record])
        rows, diagnostics = load_chinese_contracts(self.root)
        self.assertEqual(rows, [before])
        self.assertEqual(record, before)
        self.assertEqual(diagnostics["records"], 1)
        self.assertEqual(len(diagnostics["input_paths"]), 3)

    def test_actual_dapeach_content_review_changes_only_derived_classification(self):
        project = Path(__file__).resolve().parents[1]
        path = project / "data/raw/chinese_contracts/beijing-market-contracts/records/t20191129_740055.json"
        original_bytes = path.read_bytes()
        record = json.loads(original_bytes)
        before = copy.deepcopy(record)
        self.assertEqual(record["record_id"], "beijing-market-contracts-t20191129_740055")
        self.assertEqual(record["type"], "其他")
        compact = ''.join(record["text"].split())
        for evidence in ("收购方", "供货方", "收购价格", "收购款"):
            self.assertIn(evidence, compact)
        derived = apply_chinese_classification_override(record)
        self.assertEqual(record, before)
        self.assertEqual(path.read_bytes(), original_bytes)
        self.assertEqual(derived["type"], "采购")
        self.assertEqual(derived["type_method"], "source_content_review_v1")
        self.assertEqual(derived["classification_override"]["source_type"], "其他")
        self.assertEqual(derived["classification_override"]["source_type_reason"], before["type_reason"])
        changed_fields = {key for key in set(derived) | set(before) if derived.get(key) != before.get(key)}
        self.assertEqual(changed_fields, {"type", "type_method", "type_reason", "classification_override"})

    def test_content_review_is_scoped_to_the_real_id_and_rejects_source_drift(self):
        unrelated = self.fixture(text="收购方 供货方 收购价格 收购款")
        self.assertEqual(apply_chinese_classification_override(unrelated), unrelated)
        reviewed = copy.deepcopy(unrelated)
        reviewed["record_id"] = "beijing-market-contracts-t20191129_740055"
        reviewed["source"]["dataset"] = "beijing-market-contracts"
        reviewed["type"] = "其他"
        for field, value in (("type", "销售"), ("text", "只有收购方，没有完整证据")):
            changed = copy.deepcopy(reviewed)
            changed[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "source or evidence changed"):
                apply_chinese_classification_override(changed)

    def test_missing_original_is_rejected(self):
        row = self.fixture()
        (self.root / row["source"]["path"]).unlink()
        with self.assertRaisesRegex(ValueError, "missing or outside"):
            validate_chinese_record(row, self.root)

    def test_generated_or_edited_text_fails_even_with_a_matching_text_sidecar(self):
        row = self.fixture()
        row["text"] += "\n新增伪造条款"
        path = self.root / row["source"]["extracted_text_path"]
        path.write_bytes(row["text"].encode("utf-8"))
        row["source"]["text_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "original official HTML body"):
            validate_chinese_record(row, self.root)

    def test_changed_original_hash_is_rejected(self):
        row = self.fixture()
        (self.root / row["source"]["path"]).write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            validate_chinese_record(row, self.root)

    def test_unsupported_license_external_url_and_path_traversal_are_rejected(self):
        original = self.fixture()
        for key, value in [("license", "MIT"), ("original_url", "https://beijing.gov.cn.evil.invalid/item"),
                           ("path", str(SOURCE_DIR / "../../outside.html"))]:
            row = copy.deepcopy(original)
            row["source"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_chinese_record(row, self.root)

    def test_duplicate_fulltext_is_not_counted_as_another_contract(self):
        self.save([self.fixture("a"), self.fixture("b")])
        with self.assertRaisesRegex(ValueError, "Duplicate Chinese contract"):
            load_chinese_contracts(self.root)

    def test_literal_unicode_line_separator_does_not_split_jsonl_records(self):
        record = self.fixture(text="租赁合同\n甲方：出租方\u2028乙方：承租方\n双方签章")
        self.save([record])
        rows, _ = load_chinese_contracts(self.root)
        self.assertEqual(rows[0]["text"], record["text"])

    def test_p0_gate_fails_before_opening_any_outputs(self):
        with patch("src.data_loader.preprocess.load_chinese_contracts", return_value=([], {})):
            with self.assertRaisesRegex(ValueError, "P0 requires"):
                preprocess(self.root, require_chinese=True)
        self.assertFalse((self.root / "data/processed").exists())

    def test_default_p0_gate_preserves_existing_outputs(self):
        folder = self.root / "data/processed"
        folder.mkdir(parents=True)
        existing = folder / "contracts.jsonl"
        existing.write_bytes(b"original processed evidence\n")
        with patch("src.data_loader.preprocess.load_chinese_contracts", return_value=([], {})):
            with self.assertRaisesRegex(ValueError, "P0 requires"):
                preprocess(self.root)
        self.assertEqual(existing.read_bytes(), b"original processed evidence\n")

    def test_p0_gate_cannot_be_disabled(self):
        with patch("src.data_loader.preprocess.load_chinese_contracts", return_value=([], {})):
            with self.assertRaisesRegex(ValueError, "cannot be disabled"):
                preprocess(self.root, require_chinese=False)
        self.assertFalse((self.root / "data/processed").exists())

    def test_count_of_fifty_does_not_replace_five_category_gate(self):
        fixtures = [{"type": "租赁"} for _ in range(50)]
        with patch("src.data_loader.preprocess.load_chinese_contracts", return_value=(fixtures, {})):
            with self.assertRaisesRegex(ValueError, "all five actual types"):
                preprocess(self.root)
        self.assertFalse((self.root / "data/processed").exists())

    def test_market_selector_and_license_are_checked_independently(self):
        row = self.fixture("market", dataset="beijing-market-contracts")
        self.save([row])
        records, manifest = load_chinese_contracts(self.root)
        self.assertEqual(records, [row])
        self.assertEqual(manifest["sources"]["beijing-market-contracts"]["retained_records"], 1)
        for key, value in [("license", APPROVED_SOURCES[DATASET]["license"]),
                           ("license_url", APPROVED_SOURCES[DATASET]["license_url"]),
                           ("original_url", "https://www.beijing.gov.cn/fixture/market")]:
            changed = copy.deepcopy(row)
            changed["source"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_chinese_record(changed, self.root)

    def test_unreviewed_government_license_url_is_rejected(self):
        row = self.fixture()
        row["source"]["license_url"] = "https://www.beijing.gov.cn/unreviewed-permission"
        with self.assertRaisesRegex(ValueError, "explicitly reviewed"):
            validate_chinese_record(row, self.root)

    def test_cross_source_duplicate_fulltext_keeps_market_with_alias_provenance(self):
        official = self.fixture("official")
        market = self.fixture("market", dataset="beijing-market-contracts")
        before = copy.deepcopy([official, market])
        self.save([official, market])
        records, manifest = load_chinese_contracts(self.root)
        self.assertEqual(records, [market])
        self.assertEqual([official, market], before)
        self.assertEqual(manifest["source_records"], 2)
        alias = manifest["deduplicated_aliases"][0]
        self.assertEqual(alias["record_id"], official["record_id"])
        self.assertEqual(alias["retained_record_id"], market["record_id"])
        self.assertEqual(alias["source"], official["source"])
        self.assertEqual(len(manifest["input_paths"]), 6)

    def test_same_title_and_explicit_template_number_deduplicate_different_formatting(self):
        official = self.fixture("official", text="BF——2020——0101\n租赁合同\n甲方乙方\n第一条 租赁事项\n双方签章")
        market = self.fixture("market", text="BF-2020-0101\n租赁合同\n甲方乙方\n第一条 租赁事项。\n双方签章", dataset="beijing-market-contracts")
        self.save([official, market])
        records, manifest = load_chinese_contracts(self.root)
        self.assertEqual(records, [market])
        self.assertEqual(manifest["deduplicated_aliases"][0]["template_number"], "BF-2020-0101")

    def test_same_title_with_missing_template_number_is_conservatively_counted_once(self):
        official = self.fixture("official", text="租赁合同\n甲方乙方\n第一条 租赁事项\n双方签章")
        market = self.fixture("market", text="BF——2009——0138\n租赁合同\n甲方乙方\n第一条 租赁事项。\n双方签章", dataset="beijing-market-contracts")
        self.save([official, market])
        records, manifest = load_chinese_contracts(self.root)
        self.assertEqual(records, [market])
        alias = manifest["deduplicated_aliases"][0]
        self.assertIn("missing", alias["reason"])
        self.assertIsNone(alias["template_number"])
        self.assertEqual(alias["retained_template_number"], "BF-2009-0138")

    def test_same_title_without_either_number_is_conservatively_counted_once(self):
        official = self.fixture("official", text="租赁合同\n甲方乙方\n第一条 原事项\n双方签章")
        market = self.fixture("market", text="租赁合同\n甲方乙方\n第一条 源事项。\n双方签章", dataset="beijing-market-contracts")
        self.save([official, market])
        records, manifest = load_chinese_contracts(self.root)
        self.assertEqual(records, [market])
        self.assertIn("missing", manifest["deduplicated_aliases"][0]["reason"])

    def test_same_title_different_template_number_is_not_silently_discarded(self):
        official = self.fixture("official", text="BF—2020—0101\n租赁合同\n甲方乙方\n第一条 租赁事项\n双方签章")
        market = self.fixture("market", text="BF-2021-0101\n租赁合同\n甲方乙方\n第一条 租赁事项\n双方签章", dataset="beijing-market-contracts")
        self.save([official, market])
        records, manifest = load_chinese_contracts(self.root)
        self.assertEqual(records, [market, official])
        self.assertEqual(manifest["deduplicated_aliases"], [])

    def test_attachment_hashes_and_dataset_scoping_are_checked(self):
        row = self.fixture()
        attachment = self.root / SOURCE_DIR / "originals/fixture.pdf"
        attachment.parent.mkdir()
        attachment.write_bytes(b"unit fixture attachment")
        row["source"]["attachments"] = [{"path": "originals/fixture.pdf",
                                          "url": "https://www.beijing.gov.cn/fixture.pdf",
                                          "sha256": hashlib.sha256(attachment.read_bytes()).hexdigest()}]
        self.assertIn(attachment.relative_to(self.root), validate_chinese_record(row, self.root))
        attachment.write_bytes(b"changed fixture")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            validate_chinese_record(row, self.root)

    def test_approved_dataset_cannot_read_the_other_dataset_original(self):
        row = self.fixture()
        market = self.fixture("market", dataset="beijing-market-contracts")
        row["source"]["path"] = market["source"]["path"]
        with self.assertRaisesRegex(ValueError, "missing or outside"):
            validate_chinese_record(row, self.root)

    def test_exact_text_views_respect_test_then_dev_without_mutating_source(self):
        rows = [
            {"record_id": str(i), "text": text, "source": {"split": split, "record_id": i},
             "annotation": {"variation_id": 1}, "risk_score": 0}
            for i, (split, text) in enumerate([("train", "相同原文"), ("dev", "相同原文"),
                                              ("test", "相同原文"), ("train", "独立训练文本"),
                                              ("dev", "验证同文"), ("dev", "验证同文")])
        ]
        original = copy.deepcopy(rows)
        manifest = build_ccl_split_manifest(rows)
        self.assertEqual(manifest["views"]["train"]["record_ids"], ["3"])
        self.assertEqual(manifest["views"]["test"]["record_ids"], ["2"])
        self.assertEqual(manifest["views"]["dev"]["record_ids"], ["4", "5"])
        self.assertEqual(len(manifest["excluded_from_lower_priority_views"]), 2)
        output = self.root / "data/processed"
        output.mkdir(parents=True)
        (output / "clauses.jsonl").write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding="utf-8")
        write_ccl_split_views(rows, output)
        seen = set()
        for split in ("train", "dev", "test"):
            with (output / f"ccl_{split}_no_leakage.jsonl").open(encoding="utf-8") as stream:
                actual = [json.loads(line) for line in stream]
            texts = {r["text"] for r in actual}
            self.assertTrue(seen.isdisjoint(texts))
            seen.update(texts)
            for record in actual:
                self.assertEqual(record, original[int(record["record_id"])])
        self.assertEqual(rows, original)


if __name__ == "__main__":
    unittest.main()
