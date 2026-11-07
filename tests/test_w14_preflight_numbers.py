"""Opt-in startup gating; database/application operations are disposable stubs."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import preflight_env

ROOT = Path(__file__).resolve().parents[1]


def payload():
    return {"matches": 41, "mismatches": 0, "withdrawn_count": 2,
            "checks": [{"id": str(i), "status": "MATCH"} for i in range(41)],
            "withdrawn": [{"id": "reuse-5"}, {"id": "rebuild"}]}


class PreflightNumbersTests(unittest.TestCase):
    def test_default_off_does_not_run_numbers(self):
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(io.StringIO()), \
                patch.object(preflight_env, "verify_numbers", side_effect=AssertionError("must stay off")):
            self.assertEqual(preflight_env.main([]), 0)

    def test_enabled_failure_stops_before_database_configuration(self):
        with patch.dict(os.environ, {"CONTRACT_REVIEW_VERIFY_NUMBERS": "1"}), \
                patch.object(preflight_env, "verify_numbers", return_value=False), \
                patch.object(preflight_env, "database_state", side_effect=AssertionError("must not continue")):
            self.assertEqual(preflight_env.main([]), 1)

    def test_mismatch_rejected_even_when_checker_returns_exit_zero(self):
        value = payload()
        value["checks"][0] = {"id": "fixture-count", "status": "MISMATCH", "claim": 1, "evidence_value": 2}
        capture = io.StringIO()
        with patch.object(preflight_env.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=json.dumps(value))), \
                redirect_stdout(capture):
            self.assertFalse(preflight_env.verify_numbers())
        self.assertIn("fixture-count", capture.getvalue())
        self.assertIn('"evidence_value": 2', capture.getvalue())

    def test_valid_payload_passes_and_malformed_output_fails_closed(self):
        with patch.object(preflight_env.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=json.dumps(payload()))), \
                redirect_stdout(io.StringIO()):
            self.assertTrue(preflight_env.verify_numbers())
        with patch.object(preflight_env.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="not-json")), \
                redirect_stdout(io.StringIO()):
            self.assertFalse(preflight_env.verify_numbers())

    @unittest.skipUnless(os.name == "nt", "Actual Windows batch error propagation")
    def test_batch_blocks_migration_and_server_only_when_guard_enabled(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "中文 启动夹具"
            (root / ".venv/Scripts").mkdir(parents=True)
            (root / ".venv/Scripts/python.exe").touch()
            (root / ".venv/Scripts/activate.bat").write_bytes(b"@exit /b 0\r\n")
            conda = root / "fixture-conda.bat"
            conda.write_bytes(b"@exit /b 0\r\n")
            (root / "scripts").mkdir()
            (root / "scripts/preflight_env.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
            (root / "scripts/prepare_database.py").write_text(
                "from pathlib import Path\nPath('migration-marker').touch()\n", encoding="utf-8")
            (root / "src/api").mkdir(parents=True)
            (root / "src/__init__.py").touch()
            (root / "src/api/__init__.py").touch()
            (root / "src/api/app.py").write_text(
                "from pathlib import Path\nPath('server-marker').touch()\n", encoding="utf-8")
            script = (ROOT / "start.bat").read_text(encoding="utf-8")
            script = script.replace('"%~dp0.venv\\Scripts\\python.exe"', '"' + sys.executable + '"')
            (root / "start.bat").write_bytes(script.replace("\n", "\r\n").encode("utf-8"))
            environment = {k: v for k, v in os.environ.items() if not k.startswith("CONTRACT_REVIEW_")}
            environment.update(CONDA_BAT=str(conda), PYTHONPATH=str(root), PYTHONUTF8="1")
            for enabled, expected in (("1", 1), ("0", 0)):
                environment["CONTRACT_REVIEW_VERIFY_NUMBERS"] = enabled
                result = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", r".\start.bat"],
                                        cwd=root, env=environment, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertEqual((root / "migration-marker").exists(), enabled == "0")
                self.assertEqual((root / "server-marker").exists(), enabled == "0")


if __name__ == "__main__":
    unittest.main()
