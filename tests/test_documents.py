"""Read real fixture files using installed DOCX/PDF parsers, without OCR."""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from src.data_loader.documents import load_contract
from src.data_loader.preprocess import apply_chinese_classification_override


class DocumentLoaderTests(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).resolve().parents[1] / ".runtime/tests"
        folder.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="documents-", dir=folder)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.root_patch = patch("src.data_loader.documents.ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def pdf(self, filename, text=None, blank_extra=False, password=None):
        path = self.root / filename
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        if text is not None:
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                     NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
            content = DecodedStreamObject()
            content.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = writer._add_object(content)
        if blank_extra:
            writer.add_blank_page(width=612, height=792)
        if password:
            writer.encrypt(password)
        with path.open("wb") as stream:
            writer.write(stream)
        return path

    def archived(self, text):
        folder = self.root / "data/raw/chinese_contracts/beijing-market-contracts"
        (folder / "pages").mkdir(parents=True)
        (folder / "texts").mkdir()
        original = folder / "pages/fixture.html"
        original.write_text('<div class="view">' + ''.join('<p>' + line + '</p>' for line in text.split('\n')) + '</div>', encoding="utf-8")
        txt = folder / "texts/fixture.txt"
        txt.write_bytes(text.encode("utf-8"))
        row = {"record_id": "archived-fixture", "contract_id": "archived-fixture", "record_kind": "contract",
               "text": text, "title": "归档样本租赁合同", "original_type": "归档样本租赁合同", "type": "租赁",
               "type_reason": "unit fixture only", "type_method": "source_title_review_v1", "language": "zh",
               "document_status": "public_template", "clauses": [], "risk_score": None, "risk_score_scale": None,
               "law_ref": [], "fulltext_quality": {"complete_body": True},
               "source": {"dataset": "beijing-market-contracts", "record_id": "fixture",
                          "path": original.relative_to(self.root).as_posix(), "sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
                          "extracted_text_path": txt.relative_to(self.root).as_posix(), "text_sha256": hashlib.sha256(txt.read_bytes()).hexdigest(),
                          "upstream_url": "https://scjgj.beijing.gov.cn/fixture", "original_url": "https://scjgj.beijing.gov.cn/fixture",
                          "license": "BeijingSAMR-NC-Attribution", "license_url": "https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html",
                          "license_note": "unit fixture only", "downloaded_at_utc": "2026-10-21T00:00:00+00:00"}}
        processed = self.root / "data/processed/contracts.jsonl"
        processed.parent.mkdir(parents=True)
        processed.write_text(json.dumps(row, ensure_ascii=False) + '\n', encoding="utf-8")
        return txt, row

    def test_utf8_bom_and_crlf_are_preserved_as_loaded_text(self):
        path = self.root / "原文.txt"
        path.write_bytes(b"\xef\xbb\xbf" + "合同\r\n第一条 付款\r\n".encode("utf-8"))
        result = load_contract(path)
        self.assertEqual(result["text"], "合同\r\n第一条 付款\r\n")
        self.assertEqual(result["input_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(result["clauses"], [])
        self.assertIsNone(result["risk_score"])

    def test_invalid_encoding_and_empty_text_are_explicit_errors(self):
        path = self.root / "input.txt"
        path.write_bytes(b"\xff\xfe")
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            load_contract(path)
        path.write_text(" \r\n\t", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "为空"):
            load_contract(path)

    def test_docx_body_and_table_order_is_real_document_order(self):
        path = self.root / "合同.docx"
        document = Document()
        document.add_paragraph("首段甲方")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "商品"
        table.cell(0, 1).text = "价款"
        document.add_paragraph("末段签章")
        document.save(path)
        result = load_contract(path)
        self.assertEqual(result["text"], "首段甲方\n商品\t价款\n末段签章")
        self.assertIn("页眉页脚", result["input_warnings"][0])

    def test_docx_nested_table_limitation_is_reported(self):
        path = self.root / "nested.docx"
        document = Document()
        table = document.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "外层正文"
        table.cell(0, 0).add_table(rows=1, cols=1).cell(0, 0).text = "嵌套内容"
        document.save(path)
        result = load_contract(path)
        self.assertIn("外层正文", result["text"])
        self.assertTrue(any("嵌套表格" in warning for warning in result["input_warnings"]))

    def test_text_pdf_is_actually_extracted_and_blank_pages_reported(self):
        path = self.pdf("text.pdf", "Contract payment clause.", blank_extra=True)
        result = load_contract(path)
        self.assertIn("Contract payment clause.", result["text"])
        self.assertTrue(any("2" in warning for warning in result["input_warnings"]))

    def test_blank_or_scanned_pdf_cannot_succeed_with_empty_text(self):
        with self.assertRaisesRegex(ValueError, "W2 不做 OCR"):
            load_contract(self.pdf("blank.pdf"))

    def test_encrypted_pdf_fails_without_attempting_passwords(self):
        with self.assertRaisesRegex(ValueError, "已加密"):
            load_contract(self.pdf("encrypted.pdf", "Contract", password="fixture-password"))

    def test_json_single_contract_clears_untrusted_previous_labels(self):
        path = self.root / "contract.json"
        path.write_text(json.dumps({"text": "第一条 付款。", "clauses": [{"text": "旧标注"}],
                                    "risk_score": 99, "law_ref": ["未核实法条"]}, ensure_ascii=False), encoding="utf-8")
        result = load_contract(path)
        self.assertEqual(result["text"], "第一条 付款。")
        self.assertEqual(result["clauses"], [])
        self.assertEqual(result["law_ref"], [])
        self.assertIsNone(result["risk_score"])

    def test_json_array_jsonl_and_clause_record_are_rejected(self):
        path = self.root / "input.json"
        for payload in ('[{"text":"甲"}]', '{"text":"甲"}\n{"text":"乙"}',
                        '{"text":"甲","record_kind":"contract_clause"}'):
            path.write_text(payload, encoding="utf-8")
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                load_contract(path)
        path = self.root / "input.jsonl"
        path.write_text('{"text":"甲"}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JSONL"):
            load_contract(path)

    def test_same_text_with_verified_archive_recovers_real_template_metadata(self):
        path, original = self.archived("第一条 租赁事项\n甲乙双方签章")
        result = load_contract(path)
        self.assertEqual(result["title"], original["title"])
        self.assertEqual(result["source"], original["source"])
        self.assertEqual(result["type"], "租赁")
        self.assertEqual(result["document_status"], "public_template")
        self.assertEqual(result["clauses"], [])

    def test_archived_single_json_preserves_source_and_removes_runtime_state(self):
        _, original = self.archived("第一条 租赁事项\n甲乙双方签章")
        path = self.root / "archived.json"
        source_copy = dict(original, events=["previous-run"], mode="offline_stub")
        path.write_text(json.dumps(source_copy, ensure_ascii=False), encoding="utf-8")
        result = load_contract(path)
        self.assertEqual(result["source"], original["source"])
        self.assertEqual(result["contract_id"], original["contract_id"])
        self.assertNotIn("events", result)
        self.assertNotIn("mode", result)

    def test_same_text_with_corrupt_archive_evidence_stays_local_input(self):
        path, original = self.archived("第一条 租赁事项\n甲乙双方签章")
        (self.root / original["source"]["path"]).write_text("changed raw fixture", encoding="utf-8")
        result = load_contract(path)
        self.assertEqual(result["source"]["dataset"], "local-user-input")
        self.assertTrue(any("原件证据核验失败" in warning for warning in result["input_warnings"]))

    def reviewed_fixture(self, *, use_records_fallback=False):
        path, raw = self.archived("第一条 收购方与供货方\n第二条 收购价格和收购款\n甲乙双方签章")
        raw.update(record_id="beijing-market-contracts-t20191129_740055",
                   contract_id="beijing-market-contracts-t20191129_740055", type="其他")
        folder = self.root / "data/raw/chinese_contracts/beijing-market-contracts"
        if use_records_fallback:
            records = folder / "records"
            records.mkdir()
            raw_path = records / (raw["source"]["record_id"] + ".json")
            raw_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        else:
            raw_path = folder / "normalized_contracts.jsonl"
            raw_path.write_text(json.dumps(raw, ensure_ascii=False) + '\n', encoding="utf-8")
        derived = apply_chinese_classification_override(raw)
        (self.root / "data/processed/contracts.jsonl").write_text(json.dumps(derived, ensure_ascii=False) + '\n', encoding="utf-8")
        return path, raw, derived, raw_path

    def test_reviewed_classification_validates_real_raw_record_before_preserving_derivative(self):
        path, raw, derived, raw_path = self.reviewed_fixture()
        before = raw_path.read_bytes()
        result = load_contract(path)
        self.assertEqual(raw["type"], "其他")
        self.assertEqual(result["type"], "采购")
        self.assertEqual(result["type_method"], "source_content_review_v1")
        self.assertEqual(result["classification_override"], derived["classification_override"])
        self.assertEqual(result["source"], raw["source"])
        self.assertEqual(raw_path.read_bytes(), before)
        self.assertEqual(result["clauses"], [])
        self.assertIsNone(result["risk_score"])

    def test_forged_override_or_source_evidence_cannot_bypass_raw_validation(self):
        path, _, derived, _ = self.reviewed_fixture()
        variants = []
        changed = copy.deepcopy(derived)
        changed["type"] = "销售"
        variants.append(changed)
        changed = copy.deepcopy(derived)
        changed["classification_override"]["source_type"] = "租赁"
        variants.append(changed)
        changed = copy.deepcopy(derived)
        changed["source"]["original_url"] = "https://scjgj.beijing.gov.cn/forged-origin"
        variants.append(changed)
        processed = self.root / "data/processed/contracts.jsonl"
        for changed in variants:
            processed.write_text(json.dumps(changed, ensure_ascii=False) + '\n', encoding="utf-8")
            with self.subTest(changed=changed):
                result = load_contract(path)
                self.assertEqual(result["source"]["dataset"], "local-user-input")
                self.assertNotIn("classification_override", result)
                self.assertTrue(any("原件证据核验失败" in warning for warning in result["input_warnings"]))

    def test_reviewed_classification_can_use_retained_individual_raw_record(self):
        path, raw, _, _ = self.reviewed_fixture(use_records_fallback=True)
        result = load_contract(path)
        self.assertEqual(result["type"], "采购")
        self.assertEqual(result["source"], raw["source"])

    def test_reviewed_classification_without_retained_raw_record_is_not_trusted(self):
        path, _, _, raw_path = self.reviewed_fixture()
        raw_path.unlink()
        result = load_contract(path)
        self.assertEqual(result["source"]["dataset"], "local-user-input")
        self.assertNotIn("classification_override", result)

    def test_changed_text_at_a_known_source_path_does_not_inherit_false_provenance(self):
        path, original = self.archived("第一条 租赁事项\n甲乙双方签章")
        path.write_text("另一个合同正文", encoding="utf-8")
        result = load_contract(path)
        self.assertEqual(result["source"]["dataset"], "local-user-input")
        self.assertEqual(result["type_method"], "unclassified_input")
        self.assertTrue(any("全文不一致" in warning for warning in result["input_warnings"]))
        self.assertNotEqual(result["title"], original["title"])

    def test_missing_input_fails_before_any_loader_or_output(self):
        with self.assertRaises(FileNotFoundError):
            load_contract(self.root / "missing.txt")


if __name__ == "__main__":
    unittest.main()
