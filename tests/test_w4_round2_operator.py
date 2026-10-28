"""Operator credentials stay in isolated process environments, never evidence."""
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from src.runtime import ROOT


@contextmanager
def operator_fixture():
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w4-r2-operator-", dir=parent) as folder:
        spec = importlib.util.spec_from_file_location("w4_r2_operator_fixture", ROOT / "scripts/w4_operator.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = Path(folder)
        yield module, module.ROOT / "docs/reports/evidence/W4/fixture.json"


@pytest.mark.parametrize("password", ["isolated operator fixture password", ""])
def test_environment_password_precedes_getpass_and_never_enters_evidence(password):
    with operator_fixture() as (operator, output), \
         patch.dict(os.environ, {"CONTRACT_REVIEW_DB_PASSWORD": password}, clear=True), \
         patch.object(sys, "argv", ["w4_operator.py", "prepare", "--evidence", str(output)]), \
         patch.object(operator.getpass, "getpass", side_effect=AssertionError("must not prompt")), \
         patch("src.persistence.database.Database.from_environment") as database, \
         patch("src.persistence.repository.Repository") as repository:
        db = database.return_value
        db.create_database.return_value = {"created_or_existing": True}
        db.migrate.return_value = {"schema_version": 1}
        db.health.return_value = {"status": "ready", "backend": "isolated_fixture"}
        repository.return_value.import_legacy.return_value = {"imported": 0, "files_modified": 0}
        operator.main()
        db.create_database.assert_called_once()
        assert db.migrate.call_count == 2
        assert repository.return_value.import_legacy.call_count == 2
        assert os.environ["CONTRACT_REVIEW_DB_PASSWORD"] == password
        content = output.read_text(encoding="utf-8")
        assert json.loads(content)["health"]["status"] == "ready"
        if password:
            assert password not in content
        assert "mysql+pymysql://" not in content


def test_noninteractive_missing_password_fails_with_readable_error_in_five_seconds():
    output = ROOT / "docs/reports/evidence/W4" / ("unused-r2-" + str(uuid4()) + ".json")
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"CONTRACT_REVIEW_DB_PASSWORD", "CONTRACT_REVIEW_DATABASE_URL"}}
    started = time.perf_counter()
    result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/w4_operator.py"), "prepare",
                             "--evidence", str(output)], input="", capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env={**environment, "PYTHONIOENCODING": "utf-8"},
                            cwd=ROOT, timeout=5)
    assert time.perf_counter() - started < 5
    assert result.returncode == 2
    assert "CONTRACT_REVIEW_DB_PASSWORD" in result.stderr
    assert "非交互环境" in result.stderr
    assert not output.exists()
