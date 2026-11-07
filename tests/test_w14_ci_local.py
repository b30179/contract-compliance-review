"""Fast fixture checks for the four CI groups; no real data or native models."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import ci_local
from scripts.w14_audit_refs import audit as audit_refs
from scripts.w14_check_docx_tables import audit as audit_docx, check


class CiLocalTests(unittest.TestCase):
    def test_numbers_rejects_nonzero_mismatches_even_if_process_exits_zero(self):
        payload = {"matches": 41, "mismatches": 0, "withdrawn_count": 2,
                   "checks": [{"id": str(i), "status": "MATCH"} for i in range(41)],
                   "withdrawn": [{"id": "reuse-5"}, {"id": "rebuild"}]}
        self.assertEqual(ci_local.evaluate_numbers(payload)["status"], "PASS")
        payload["checks"][0]["status"] = "MISMATCH"
        self.assertEqual(ci_local.evaluate_numbers(payload)["status"], "FAIL")
        self.assertEqual(ci_local.evaluate_numbers(payload, 1)["status"], "FAIL")

    def test_observed_skips_are_not_counted_as_passing_tests(self):
        events = [{"kind": "resource", "nodeid": "model", "resource_kind": "requires_model", "reason": "weights denied"},
                  {"kind": "report", "nodeid": "model", "when": "setup", "outcome": "skipped", "reason": "weights denied"},
                  {"kind": "report", "nodeid": "ordinary", "when": "call", "outcome": "passed"},
                  {"kind": "report", "nodeid": "bad", "when": "call", "outcome": "failed"}]
        result = ci_local.classify_reports(events)
        self.assertEqual(result["passed_nodeids"], ["ordinary"])
        self.assertEqual(result["skipped_requires_model"][0]["nodeid"], "model")
        self.assertEqual(result["failed"], [{"nodeid": "bad", "when": "call"}])

    def test_references_distinguish_missing_and_out_of_range(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "src").mkdir()
            (root / "src/app.py").write_text("pass\n", encoding="utf-8")
            (root / "README.md").write_text("`src/missing.py`、`src/app.py:85/:93`\n", encoding="utf-8")
            result = audit_refs(root)
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(len(result["missing_file"]), 1)
            self.assertEqual(result["line_out_of_range"][0]["referenced_lines"], [85, 93])

    def test_retained_historical_reference_is_still_listed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "README.md").write_text("<!-- w14-retained-ref: scripts/old.py -->\n历史未入库脚本 `scripts/old.py`。", encoding="utf-8")
            result = audit_refs(root)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["historical_issues"][0]["reference"], "scripts/old.py")

    def test_longer_source_suffixes_are_not_truncated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs").mkdir()
            (root / "docs/probe.py.txt").write_text("pass\n", encoding="utf-8")
            (root / "docs/variants.jsonl").write_text("{}\n", encoding="utf-8")
            (root / "README.md").write_text("`docs/probe.py.txt` `docs/variants.jsonl`", encoding="utf-8")
            result = audit_refs(root)
            self.assertEqual(result["checked_references"], 2)
            self.assertEqual(result["active_errors"], [])

    def test_relative_and_absolute_markdown_source_links_check_line_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "中文 空格"
            (root / "docs/reports").mkdir(parents=True)
            (root / "src").mkdir()
            source = root / "src/app.py"
            source.write_text("pass\n", encoding="utf-8")
            (root / "docs/reports/current.md").write_text(
                "[relative](../../src/app.py#L99) [absolute](<" + source.as_posix() + ":2>)", encoding="utf-8")
            result = audit_refs(root)
            self.assertEqual(len(result["line_out_of_range"]), 2)
            self.assertEqual(sorted(row["referenced_lines"][0] for row in result["line_out_of_range"]), [2, 99])

    def test_chinese_prose_immediately_after_suffix_does_not_hide_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "README.md").write_text("docs/missing.md仍未入库。", encoding="utf-8")
            self.assertEqual(audit_refs(root)["active_errors"][0]["reference"], "docs/missing.md")

    def test_retained_old_line_does_not_allow_new_invalid_line(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "src").mkdir()
            (root / "src/app.py").write_text("pass\n", encoding="utf-8")
            (root / "README.md").write_text("<!-- w14-retained-ref: src/app.py:85 -->\n"
                                          "旧位置 src/app.py:85，新的错误 src/app.py:99。", encoding="utf-8")
            result = audit_refs(root)
            self.assertEqual(result["historical_issues"][0]["referenced_lines"], [85])
            self.assertEqual(result["active_errors"][0]["referenced_lines"], [99])

    def test_docx_detects_unequal_rows_without_returning_cell_body(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.docx"
            xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:tbl>'
            for cells in (2, 2, 3):
                xml += "<w:tr>" + '<w:tc><w:p><w:r><w:t>private fixture body</w:t></w:r></w:p></w:tc>' * cells + "</w:tr>"
            xml += "</w:tbl></w:body></w:document>"
            with ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", xml)
            result = check(path)
            self.assertEqual(result["problems"], [{"table": 1, "row": 3, "cells": 3, "expected_cells": 2}])
            self.assertNotIn("private fixture body", json.dumps(result))

    def test_no_docx_is_not_reported_as_checked_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            result = audit_docx(Path(folder))
            self.assertEqual(result["status"], "NOT_APPLICABLE")
            self.assertEqual(result["file_count"], 0)

    def test_stale_resource_exclusion_cannot_hide_a_changed_test(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs/ci").mkdir(parents=True)
            (root / "tests").mkdir()
            (root / "tests/test_fixture.py").write_text("def test_sample(): assert False\n", encoding="utf-8")
            nodeid = "tests/test_fixture.py::test_sample"
            (root / "docs/ci/resource_profile.json").write_text(json.dumps({"excluded": [
                {"nodeid": nodeid, "source_sha256": "outdated", "resource_kind": "requires_data"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "清单已过期"):
                ci_local.resource_profile(root, [nodeid])

    def test_resource_profile_survives_windows_checkout_line_endings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs/ci").mkdir(parents=True)
            (root / "tests").mkdir()
            lf = b"def test_sample():\n    pass\n"
            (root / "tests/test_fixture.py").write_bytes(lf.replace(b"\n", b"\r\n"))
            nodeid = "tests/test_fixture.py::test_sample"
            (root / "docs/ci/resource_profile.json").write_text(json.dumps({"excluded": [
                {"nodeid": nodeid, "source_sha256": hashlib.sha256(lf).hexdigest(), "resource_kind": "requires_data"}]}), encoding="utf-8")
            self.assertEqual(ci_local.resource_profile(root, [nodeid])[0]["nodeid"], nodeid)

    def test_only_numbers_does_not_collect_or_run_tests(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "new"
            with patch.object(ci_local, "numbers_group", return_value={"status": "PASS", "exit_code": 0, "seconds": 0}), \
                    patch.object(ci_local, "regression_group", side_effect=AssertionError("not requested")):
                self.assertEqual(ci_local.main(["--only", "numbers", "--out-dir", str(output)]), 0)
            self.assertEqual(list(json.loads((output / "checks.json").read_text(encoding="utf-8"))["groups"]), ["numbers"])

    def test_resource_guard_is_only_enabled_in_an_isolated_child(self):
        with tempfile.TemporaryDirectory() as folder:
            environment = dict(os.environ, W14_CI_MODE="1", W14_CI_ROOT=folder,
                               W14_CI_OBSERVATIONS=str(Path(folder) / "events.jsonl"))
            code = ("from scripts.w14_ci_probe import install_guard; install_guard(); "
                    "from pathlib import Path; import os; "
                    "(Path(os.environ['W14_CI_ROOT'])/'data/raw/missing.txt').read_text()")
            result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ci_local.ROOT, env=environment,
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires_data", result.stderr)
            self.assertEqual(json.loads((Path(folder) / "events.jsonl").read_text(encoding="utf-8"))["resource_kind"], "requires_data")


if __name__ == "__main__":
    unittest.main()
