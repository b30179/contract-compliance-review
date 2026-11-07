"""Audit DOCX row cell counts without editing files or exposing cell text."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def check(path: Path) -> dict:
    with ZipFile(path) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
    tables, problems = 0, []
    for index, table in enumerate(document.iter(W + "tbl"), 1):
        tables += 1
        counts = [len(row.findall(W + "tc")) for row in table.findall(W + "tr")]
        if not counts:
            continue
        common = Counter(counts).most_common(1)[0][0]
        for row, cells in enumerate(counts, 1):
            if cells != common:
                problems.append({"table": index, "row": row, "cells": cells, "expected_cells": common})
    return {"file": path.as_posix(), "tables": tables, "problems": problems,
            "status": "FAIL" if problems else "PASS"}


def audit(directory: Path) -> dict:
    files = []
    for path in sorted(directory.rglob("*.docx")):
        try:
            files.append(check(path))
        except (OSError, BadZipFile, KeyError, ET.ParseError) as error:
            files.append({"file": path.as_posix(), "status": "FAIL", "error_type": type(error).__name__})
    return {"status": ("FAIL" if any(row["status"] != "PASS" for row in files) else "PASS") if files else "NOT_APPLICABLE",
            "file_count": len(files), "files": files,
            "reason": "docs 目录没有 DOCX，未宣称检查过说明书外部原件" if not files else "直接统计每行单元格，不把嵌套表单元格计入父行"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "docs")
    args = parser.parse_args(argv)
    result = audit(args.directory)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
