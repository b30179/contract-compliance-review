"""Synthetic alignment and task-package safety; no real PDF or human labels."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import w14_make_annotation_tasks as tasks
from scripts.w14_ocr_alignment_report import align_pair, load_alignment, reference_items, summarize


class AnnotationTaskTests(unittest.TestCase):
    def test_character_types_and_cer_have_known_independent_values(self):
        result = align_pair("甲1,2", "乙3.2")
        self.assertEqual(result["char_diff_count"], 3)
        self.assertEqual(result["cer"], 75)
        self.assertEqual(result["alnum_cer"], 66.6667)
        self.assertEqual(result["difference_types"], {"digits": 1, "punctuation_symbols": 1, "chinese": 1, "latin_other": 0})
        self.assertIsNone(result["handwriting_edits"])
        self.assertIsNone(result["numeric_geometric_shift"])

    def test_decimal_and_thousands_are_observed_subtypes_not_extra_edits(self):
        result = align_pair("金额1,000.00元", "金额1000,00元")
        self.assertEqual(result["char_diff_count"], 2)
        self.assertEqual(result["decimal_point_edits"], 1)
        self.assertEqual(result["thousands_separator_candidates"], 1)
        self.assertEqual(sum(result["difference_types"].values()), 2)

    def test_literal_reference_extraction_does_not_execute_script(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "local.py"
            source.write_text("raise AssertionError('must never execute')\nREF='视觉参考'\n"
                              "PAGES=[{'page':'sample_p01.png','reference':REF,'cut_marker':None}]\n", encoding="utf-8")
            self.assertEqual(reference_items(source)["sample_p01.png"]["reference"], "视觉参考")

    def test_task_package_keeps_text_out_of_repository_and_human_fields_blank(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "repo"
            root.mkdir()
            output, local = root / "metrics", Path(folder) / "local"
            row = {"page": "sample_p01.png", "source": "sample.pdf", "page_number": 1,
                   "status": "MATCH", **align_pair("保密正文甲", "保密正文乙"),
                   "_reference": "保密正文甲", "_hypothesis": "保密正文乙", "_edits": [],
                   "human_checked": False, "needs_manual_check": True}
            hypotheses = [{"page": "sample_p01.png", "text": "保密正文乙"}, {"page": "sample_p02.png", "text": "另页保密正文"}]
            with patch.object(tasks, "ROOT", root):
                result = tasks.write_package(output, local, hypotheses, [row], [])
            self.assertEqual(result["task_pages"], 2)
            self.assertEqual(result["tasks"][1]["status"], "NO_REFERENCE")
            self.assertIsNone(result["tasks"][1]["cer"])
            self.assertNotIn("保密正文", (output / "tasks.json").read_text(encoding="utf-8"))
            with (output / "annotation_template.csv").open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(tuple(reader.fieldnames), tasks.FIELDS)
                for record in reader:
                    self.assertTrue(all(not record[key] for key in ("reference_text_checked", "ocr_text_checked", "reviewer", "reviewed_at")))
            self.assertEqual((local / "sample_p01.png.reference.txt").read_text(encoding="utf-8"), "保密正文甲")

    def test_missing_local_inputs_are_unavailable_not_fabricated_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "metrics.json"
            path.write_text(json.dumps({"pages": [{"page": "sample_p01.png", "cer": 1.2, "alnum_cer": .8}]}), encoding="utf-8")
            _, hypotheses, rows = load_alignment(path, root / "missing.json", root / "missing.py")
            self.assertEqual(hypotheses, [])
            self.assertEqual(rows[0]["status"], "UNAVAILABLE")
            self.assertIsNone(rows[0]["char_diff_count"])
            self.assertEqual(summarize(rows)["computed_pages"], 0)

    def test_repository_text_destination_and_existing_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(tasks, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "仓库外"):
                    tasks.write_package(root / "metrics", root / "text", [], [], [])
                (root / "metrics").mkdir()
                sentinel = root / "metrics/original.txt"
                sentinel.write_text("keep", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "已存在"):
                    tasks.write_package(root / "metrics", root.parent / "unused-local", [], [], [])
                self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
