"""Pytest observation plugin for the model/data-unavailable CI profile.

The guard denies real local corpus/model reads; test-created fixtures remain
usable. A skip is reported as a skip, never converted into a passing result.
"""
from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path
import sys
import threading
import unittest

_installed = False
_local = threading.local()


def record(value):
    destination = os.environ.get("W14_CI_OBSERVATIONS")
    if not destination or getattr(_local, "writing", False):
        return
    _local.writing = True
    try:
        row = {"pid": os.getpid(), **value}
        if "nodeid" not in row:
            row["nodeid"] = os.environ.get("PYTEST_CURRENT_TEST", "collection").rsplit(" (", 1)[0]
        descriptor = os.open(destination, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(descriptor, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
        finally:
            os.close(descriptor)
    finally:
        _local.writing = False


def unavailable(kind, resource):
    reason = f"W14 {kind}: CI 不提供该资源：{resource}"
    record({"kind": "resource", "resource_kind": kind, "resource": resource, "reason": reason})
    raise unittest.SkipTest(reason)


def install_guard():
    global _installed
    if _installed or os.environ.get("W14_CI_MODE") != "1":
        return
    _installed = True
    root = Path(os.environ["W14_CI_ROOT"]).resolve()
    protected = [(root / name, kind) for name, kind in (
        ("data/raw", "requires_data"), ("data/processed", "requires_data"),
        (".runtime/ocr-models", "requires_model"), (".runtime/ocr-extras", "requires_optional_sdk"),
    )]

    def audit(event, args):
        if getattr(_local, "writing", False) or event not in {"open", "os.scandir", "os.listdir"}:
            return
        if not args or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        try:
            path = Path(os.fsdecode(args[0])).resolve()
        except (ValueError, OSError):
            return
        for directory, kind in protected:
            if path == directory or path.is_relative_to(directory):
                if kind == "requires_optional_sdk" and event in {"os.listdir", "os.scandir"}:
                    # Import finders must be able to continue to declared packages
                    # elsewhere on sys.path; scanning an absent optional directory
                    # does not mean that the requested package requires it.
                    raise FileNotFoundError("CI hides the optional SDK search directory")
                unavailable(kind, path.relative_to(root).as_posix())

    sys.addaudithook(audit)
    original_version = importlib.metadata.version

    def version(name):
        if str(name).lower().replace("_", "-") in {"paddleocr", "paddlex", "paddlepaddle"}:
            unavailable("requires_optional_sdk", str(name))
        return original_version(name)

    importlib.metadata.version = version


def pytest_sessionstart(session):
    install_guard()


def pytest_runtest_logreport(report):
    record({"kind": "report", "nodeid": report.nodeid, "when": report.when,
            "outcome": report.outcome, "seconds": report.duration,
            "reason": str(report.longrepr) if report.skipped else None})
