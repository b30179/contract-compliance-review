"""Candidate provenance/blank-label invariants; fixtures are only test strings."""

import copy
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import w5_gold_tools as tools


class W5GoldToolTests(unittest.TestCase):
    def records(self):
        records = []
        for kind, count in tools.APPROVED_COUNTS.items():
            for number in range(count):
                identity = f"fixture-{kind}-{number}"
                text = "\r\n".join(f"第{i}条 测试占位😀\u2028{identity}-{i}" for i in range(1, 9))
                records.append({"record_id": identity, "contract_id": identity, "text": text,
                                "language": "zh", "document_status": "public_template", "type": kind,
                                "title": "测试占位", "source": {"dataset": "test-fixture"}})
        return records

    def pool(self):
        records = self.records()
        return records, tools.candidate_pool(records, "fixture.jsonl", "fixture-hash")

    def test_original_unicode_offsets_include_crlf_emoji_and_separator(self):
        record = self.records()[0]
        clauses = tools.extract_record(record)
        self.assertEqual(len(clauses), 8)
        for clause in clauses:
            self.assertEqual(record["text"][clause["start_offset"]:clause["end_offset"]], clause["text"])
        self.assertIn("😀\u2028", clauses[0]["text"])

    def test_jsonl_reader_does_not_split_literal_unicode_separator(self):
        record = {"text": "前\u2028后\u0085末"}
        with tempfile.TemporaryDirectory(dir=tools.ROOT) as folder:
            path = Path(folder) / "fixture.jsonl"
            path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
            self.assertEqual(tools.read_jsonl(path), [record])

    def test_largest_remainder_matches_approved_proportions(self):
        self.assertEqual(tools.largest_remainder(tools.APPROVED_COUNTS, 240), tools.APPROVED_QUOTAS)

    def test_sampling_is_reproducible_exact_unique_and_human_labels_blank(self):
        records, pool = self.pool()
        selected = tools.sample_rows(pool, tools.APPROVED_QUOTAS, "fixed")
        self.assertEqual(selected, tools.sample_rows(list(reversed(pool)), tools.APPROVED_QUOTAS, "fixed"))
        result = tools.validate_rows(selected, records, "fixture-hash")
        self.assertEqual(result["rows"], 240)
        self.assertEqual(result["strata"], tools.APPROVED_QUOTAS)
        self.assertTrue(result["human_fields_all_blank"])
        self.assertEqual(len({r["clause_text"] for r in selected}), 240)

    def test_validation_rejects_duplicate_source_identity_or_text(self):
        records, pool = self.pool()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            tools.validate_rows([pool[0], pool[0]], records, "fixture-hash")

    def test_validation_rejects_human_label_prepopulation(self):
        records, pool = self.pool()
        for field in tools.EMPTY_COLUMNS:
            row = copy.deepcopy(pool[0])
            row[field] = "unexpected"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "blank"):
                tools.validate_rows([row], records, "fixture-hash")

    def test_validation_rejects_tampered_offsets_and_unknown_identity(self):
        records, pool = self.pool()
        row = copy.deepcopy(pool[0])
        note = json.loads(row["notes"])
        note["start_offset"] += 1
        row["notes"] = json.dumps(note)
        with self.assertRaisesRegex(ValueError, "offsets"):
            tools.validate_rows([row], records, "fixture-hash")
        row = copy.deepcopy(pool[0])
        row["record_id"] = "unknown"
        with self.assertRaisesRegex(ValueError, "identity"):
            tools.validate_rows([row], records, "fixture-hash")

    def test_sampling_fails_instead_of_filling_insufficient_stratum(self):
        _, pool = self.pool()
        pool = [r for r in pool if json.loads(r["notes"])["source_contract_type_stratum"] != "租赁"]
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            tools.sample_rows(pool, tools.APPROVED_QUOTAS, "fixed")

    def test_csv_roundtrip_preserves_thirty_columns_and_multiline_text(self):
        records, pool = self.pool()
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=tools.COLUMNS)
        writer.writeheader()
        writer.writerow(pool[0])
        buffer.seek(0)
        reader = csv.DictReader(buffer)
        self.assertEqual(len(reader.fieldnames), 30)
        self.assertEqual(tools.validate_rows(list(reader), records, "fixture-hash")["rows"], 1)

    def test_existing_boundary_output_is_rejected_before_extraction(self):
        with self.assertRaises(FileExistsError):
            tools.output_path(tools.ROOT / "docs/reports/W5_experiment_protocol.md")
        with self.assertRaisesRegex(ValueError, "docs/reports"):
            tools.output_path(tools.ROOT / "data/raw/never-write.json")


if __name__ == "__main__":
    unittest.main()
