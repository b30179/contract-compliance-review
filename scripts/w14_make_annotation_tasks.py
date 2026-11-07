"""Create a metrics-only task list and keep whole-page texts outside the repository."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.w14_ocr_alignment_report import (HYPOTHESES, METRICS, REFERENCES, load_alignment, public_row, summarize)

FIELDS = ("page", "source", "reference_text_checked", "ocr_text_checked", "char_diff_count",
          "needs_manual_check", "note", "reviewer", "reviewed_at")


def tasks_for(hypotheses, reference_rows):
    known = {row["page"]: row for row in reference_rows}
    names = [row["page"] for row in hypotheses] if hypotheses else list(known)
    tasks = []
    for page in names:
        if not re.fullmatch(r"[A-Za-z0-9_-]+_p\d+\.png", page):
            raise ValueError("页标识不是允许的文件名。")
        row = known.get(page)
        if row:
            task = public_row(row)
            types = task.get("difference_types")
            task["top_difference_types"] = ([{"type": key, "count": value} for key, value in
                                            sorted(types.items(), key=lambda item: (-item[1], item[0])) if value][:3]
                                           if types is not None else None)
        else:
            task = {"page": page, "source": re.sub(r"_p\d+\.png$", ".pdf", page),
                    "page_number": int(re.search(r"_p(\d+)\.png$", page)[1]), "status": "NO_REFERENCE",
                    "cer": None, "alnum_cer": None, "char_diff_count": None,
                    "difference_types": None, "top_difference_types": None,
                    "needs_manual_check": True, "human_checked": False,
                    "reason": "不在视觉转写的十页参考集中，等待真人建立参考；不填推测指标。"}
        tasks.append(task)
    return tasks


def write_package(output: Path, local: Path, hypotheses, rows, sources):
    if local.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("整页文本输出必须在仓库外。")
    if output.exists() or local.exists():
        raise ValueError("输出目录已存在，请换新标签，不覆盖原件。")
    tasks = tasks_for(hypotheses, rows)
    raw = {row["page"]: row for row in hypotheses}
    by_page = {row["page"]: row for row in rows}
    local.mkdir(parents=True)
    for task in tasks:
        page = task["page"]
        if page in raw:
            (local / (page + ".ocr-full.txt")).write_text(raw[page]["text"], encoding="utf-8")
        row = by_page.get(page, {})
        if "_reference" in row:
            (local / (page + ".reference.txt")).write_text(row["_reference"], encoding="utf-8")
            (local / (page + ".ocr-scored.txt")).write_text(row["_hypothesis"], encoding="utf-8")
            (local / (page + ".alignment-local.json")).write_text(json.dumps(row["_edits"], ensure_ascii=False), encoding="utf-8")
    (local / "README.txt").write_text(
        "本目录是本机标注材料，禁止提交整页文字或第三方扫描图片。\n"
        "先对照合法持有的原件人工检查 reference.txt 与 ocr-full.txt；ocr-scored 是沿用历史裁剪后的评测片段。\n"
        "没有 reference.txt 的页尚无人建立参考。仓库模板中的 checked 字段、reviewer、reviewed_at 均留空，必须真人填写。\n"
        "视觉转写不是人工金标准，脚本没有代填人工结论。\n", encoding="utf-8")
    output.mkdir(parents=True)
    manifest = {"tasks": tasks, "task_pages": len(tasks), "alignment_summary": summarize(rows),
                "reference_nature": "视觉模型转写，不是人工金标准", "manual_checked_pages": 0,
                "hypotheses_available": bool(hypotheses), "local_text_directory": local.as_posix(),
                "sources": {path.as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                            for path in sources if path.is_file()}}
    with (output / "tasks.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
    with (output / "annotation_template.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for task in tasks:
            writer.writerow({"page": task["page"], "source": task["source"],
                             "char_diff_count": task["char_diff_count"], "needs_manual_check": "true"})
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=METRICS)
    parser.add_argument("--hypotheses", type=Path, default=HYPOTHESES)
    parser.add_argument("--references", type=Path, default=REFERENCES)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "docs/reports/evidence/W14/annotation_tasks_20261107")
    parser.add_argument("--local-dir", type=Path, default=Path("D:/Yuki/logs/w14_annotation_tasks") / datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    args = parser.parse_args(argv)
    try:
        _, hypotheses, rows = load_alignment(args.metrics, args.hypotheses, args.references)
        result = write_package(args.out_dir, args.local_dir, hypotheses, rows,
                               [args.metrics, args.hypotheses, args.references])
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps({"task_pages": result["task_pages"], "alignment_summary": result["alignment_summary"],
                      "output": args.out_dir.as_posix(), "local_text_directory": args.local_dir.as_posix()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
