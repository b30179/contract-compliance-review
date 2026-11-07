"""Read the quick reference and frozen evidence. Print a reproducible W13 audit.

口径说明：历史数值（5.75 秒 / 23,160 条复用、约 9 分 40 秒重建）已因缺少仓库归档
原始计时而从速查表与说明书中撤下。撤回项单列在 withdrawn 中，不计入 MATCH。
若重新写回而仓库仍无归档，仍计 MISMATCH。断言与归档的对应关系不放宽。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.w11_materials import parse_pytest

SHEET = "docs/reports/W9_答辩数字速查.md"
EVIDENCE = "docs/reports/evidence"
PYTEST = f"{EVIDENCE}/W12/W12_final_pytest_20261106"
CURRENT = f"{EVIDENCE}/W9/W10_latest_bench_20261105/degraded_scan.json"
HISTORICAL = f"{EVIDENCE}/W9/E_bench_20261101/degraded_scan.json"
SCAN = f"{EVIDENCE}/W12/W12_F_realscan_20261105"
INDEX = f"{EVIDENCE}/W12/index_build_20261106"
ASSETS = f"{EVIDENCE}/W12/doc_assets_20261105"
LIMITS = {
    "clean200": 4.5, "gray": 4.5, "jpeg30": 8, "noise05": 6, "noise10": 8,
    "rot1": 8, "rot2": 12, "rot2_dskx": 8, "rot2_dsk": None, "phone": 12,
    "phone_dsk": 8, "persp": None, "persp_phone": None, "shadow": 8,
}
SIGNATURE_FIELDS = {"营业执照号码", "开户银行", "账号", "税号", "邮政编码"}


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def find_claim(lines, pattern, convert):
    for number, line in lines:
        found = re.search(pattern, line)
        if found:
            return convert(*found.groups()), number
    return None, None


def chapter4_lines(path):
    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with ZipFile(path) as doc:
        document = ET.fromstring(doc.read("word/document.xml"))
    in_chapter = False
    for number, paragraph in enumerate(document.iter(word + "p"), 1):
        line = "".join(node.text or "" for node in paragraph.iter(word + "t")).strip()
        if re.match(r"^第\s*4\s*章\s*系统设计", line):
            in_chapter = True
        elif in_chapter and re.match(r"^第\s*[5-9]\s*章", line):
            break
        if in_chapter:
            yield number, line


def audit(chapter4=None):
    sheet = list(enumerate((ROOT / SHEET).read_text(encoding="utf-8").splitlines(), 1))
    rows = []

    def add(key, label, claim, observed, evidence, *, valid=True, reason="", source=SHEET):
        value, line = claim
        matches = value is not None and value == observed and valid
        command = f".venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric {key}"
        if source != SHEET and chapter4 is not None:
            command += f' --chapter4 "{chapter4.as_posix()}"'
        rows.append(dict(id=key, metric=label, claim=value, evidence_value=observed,
                         status="MATCH" if matches else "MISMATCH",
                         claim_path=source, claim_line=line, evidence_paths=evidence, command=command,
                         reason="" if matches else reason or ("速查表未列该数值" if line is None else "数值不同")))

    def quick(pattern, convert=int):
        return find_claim(sheet, pattern, convert)

    pytest_log = f"{PYTEST}/pytest.txt"
    pytest_receipt = f"{PYTEST}/checks.json"
    log = (ROOT / pytest_log).read_bytes()
    parsed = parse_pytest(log.decode("utf-8"))
    receipt = read_json(pytest_receipt)
    regression = {key: parsed[key] for key in ("passed", "subtests", "failed", "seconds")}
    add("pytest", "W12 E 独立全量复跑",
        quick(r"独立复跑复核.*?（(\d+) passed / (\d+) subtests / (\d+) failed，([\d.]+)s）",
              lambda p, s, f, t: dict(passed=int(p), subtests=int(s), failed=int(f), seconds=float(t))),
        regression, [pytest_log, pytest_receipt],
        valid=receipt["exit_code"] == 0 and receipt["log_sha256"] == hashlib.sha256(log).hexdigest()
        and receipt["summary"] == parsed["tail"].strip(),
        reason="检查原始日志与回执的数值、摘要、退出码及 SHA256")

    for path, scope in ((CURRENT, "当前"), (HISTORICAL, "历史")):
        variants = {row["variant"]: row for row in read_json(path)["variants"]}
        for variant, limit in LIMITS.items():
            pattern = rf"^\|{re.escape(variant)} raw CER ([\d.]+)% / (PASS|FAIL)\|" if scope == "当前" else (
                rf"^\|{re.escape(variant)}：raw CER ([\d.]+)%.*?；(PASS|FAIL)\|")
            value = variants.get(variant, {})
            cer = value.get("cer")
            gates = value.get("gates") or {}
            limit_pass = cer is not None and (limit is None or cer <= limit)
            signature = value.get("sig_field_duplicates")
            signature_pass = signature == dict.fromkeys(SIGNATURE_FIELDS, 2)
            expected_gate_keys = {"no_crash", "has_conclusions", "tables_ge2",
                                  "structure_preserved", "signature_fields_equal2",
                                  "heading_present_raw", "page_le90"}
            if limit is not None:
                expected_gate_keys.add("raw_CER_limit")
            if scope == "当前":
                expected_gate_keys.add("signature_regions_valid")
            gate_pass = expected_gate_keys <= gates.keys() and all(gate is True for gate in gates.values())
            observed = None if cer is None else {"cer_pct": f"{cer:.4f}", "gate": "PASS" if (
                limit_pass and signature_pass and gate_pass) else "FAIL"}
            add(f"{'cer' if scope == '当前' else 'history'}-{variant}", f"{scope} {variant} raw CER",
                quick(pattern, lambda cer, state: {"cer_pct": cer, "gate": state}),
                observed, [path], valid=cer is not None and gate_pass and signature_pass and limit_pass,
                reason=f"按原证据门槛核对。CER 上限 {limit if limit is not None else '不单列'}，签署五字段各为 2")
            rows[-1]["raw_cer_limit_pct"] = limit
            rows[-1]["signature_counts"] = signature
        if scope == "当前":
            add("variant-count", "当前不同图像 SHA 数",
                quick(r"(\d+)个PNG SHA不同"), len({v["image_sha256"] for v in variants.values()}), [path],
                valid=len(variants) == len(LIMITS))

    scan = read_json(f"{SCAN}/cer_metrics.json")
    run = read_json(f"{SCAN}/run_summary.json")
    add("real-scan", "公开合同扫描件与参考集",
        quick(r"OCR，(\d+)页参考集raw CER宏平均([\d.]+)%、alnum ([\d.]+)%，(\d+)页全跑零崩溃",
              lambda reference, cer, alnum, pages: dict(reference=int(reference), cer_pct=cer,
                                                        alnum_pct=alnum, pages=int(pages), crashed=0)),
        dict(reference=scan["sample_pages"], cer_pct=f"{scan['macro_cer']:.3f}",
             alnum_pct=f"{scan['macro_alnum_cer']:.3f}", pages=run["pages_total"], crashed=run["pages_failed"]),
        [f"{SCAN}/cer_metrics.json", f"{SCAN}/run_summary.json"],
        valid=scan["sample_pages"] == len(scan["pages"])
        and run["pages_total"] == sum(contract["pages"] for contract in scan["source_contracts"]))

    crossday = f"{INDEX}/crossday_result.json"
    cross = read_json(crossday)
    reuse = cross["runner_payload"]
    add("reuse-17", "跨日复用秒数",
        quick(r"跨日复用.*?([\d.]+)\s*秒、23,039\s*条", float),
        reuse["elapsed_s"], [crossday], valid=reuse["build_mode"] == "reused" and cross["runner_exit_code"] == 0)
    add("index-count", "日期筛选样本法条数",
        quick(r"10-31合格法条\s+([\d,]+)", lambda v: int(v.replace(",", ""))),
        reuse["indexed_count"], [crossday, f"{EVIDENCE}/W9/final-audit-v2/source_numbers.json"])
    # These archived observations are from two different runs. Neither is a
    # replacement for a 9m40s measurement of a third run.
    old_build = f"{EVIDENCE}/W9/final-audit-v2/index_preparation.json"
    cold_build = f"{EVIDENCE}/W4/round3-20261029/api-latency.json"
    old_state = read_json(old_build)["state"]
    cold_state = read_json(cold_build)["initial_health"]
    build_times = [old_state["preparation_seconds"], cold_state["preparation_seconds"]]
    archived_builds = [
        {"seconds": state["preparation_seconds"], "indexed_count": state["indexed_count"]}
        for state in (old_state, cold_state)
    ]
    build_pattern = (
        r"隔离根(?:全量)?重建\s*([\d.]+)\s*秒、([\d,]+)\s*条"
        r".*?资源受限.*?([\d.]+)\s*秒(?:、|，build_mode=fresh、)([\d,]+)\s*条"
    )

    def build_claim(first_seconds, first_count, second_seconds, second_count):
        return [
            {"seconds": float(first_seconds), "indexed_count": int(first_count.replace(",", ""))},
            {"seconds": float(second_seconds), "indexed_count": int(second_count.replace(",", ""))},
        ]

    add("archived-rebuilds", "两轮归档重建的耗时及各自法条数",
        quick(build_pattern, build_claim), archived_builds, [old_build, cold_build],
        valid=cold_state.get("build_mode") == "fresh")
    add("reuse-5", "另一轮跨日复用秒数",
        quick(r"跨日复用.*?([\d.]+)\s*秒、23,160\s*条", float), None,
        [crossday, f"{INDEX}/checks.json"],
        reason="指定归档只有 17.17 秒的原始计时，5.75 秒见外部答辩预案，缺同轮原始计时")
    add("rebuild", "约 9 分 40 秒的全量重建",
        quick(r"全量重建.*?(\d+)\s*分\s*(\d+)\s*秒", lambda m, s: int(m)*60+int(s)),
        build_times, [f"{INDEX}/checks.json", old_build, cold_build],
        reason="两次原始耗时分属不同条件，均无法确认所述约 580 秒")

    endpoints, counts_path = f"{ASSETS}/http_endpoints.csv", f"{ASSETS}/counts.json"
    with (ROOT / endpoints).open(encoding="utf-8-sig", newline="") as source:
        routes = list(csv.DictReader(source))
    counts = read_json(counts_path)
    split = dict(workspace=sum(r["deployment"] == "workspace" for r in routes),
                 legacy=sum(r["deployment"] == "legacy" for r in routes), total=len(routes))
    font = [r for r in routes if r["path"] == "/assets/design/fonts/{filename}"]
    split_valid = (split == dict(workspace=counts["workspace_custom_endpoints"],
                                 legacy=counts["legacy_custom_endpoints"], total=counts["all_source_custom_endpoints"])
                   and len(font) == 1 and font[0]["source"] == "src/ui/layout.py" and font[0]["line"] == "112")
    add("endpoints", "冻结 HTTP 端点统计",
        quick(r"端点\s*(\d+)\s*条（工作台\s*(\d+)\s*\+\s*遗留只读\s*(\d+)）",
              lambda t, w, l: dict(workspace=int(w), legacy=int(l), total=int(t))),
        split, [endpoints, counts_path], valid=split_valid)
    for key, label, pattern in (
        ("business_tables", "业务表", r"业务表\s*(\d+)\s*张"),
        ("authentication_tables", "认证表", r"认证表\s*(\d+)\s*张"),
        ("total_tables", "总表数", r"合计\s*(\d+)\s*张表"),
        ("table_fields", "表字段", r"表字段\s*(\d+)\s*个"),
        ("agent_nodes", "归档 Agent 节点", r"(\d+)\s*Agent 节点"),
        ("state_fields", "归档状态字段", r"(\d+)\s*状态字段"),
    ):
        add(key, label, quick(pattern), counts[key], [counts_path])

    if chapter4:
        chapter = list(chapter4_lines(chapter4))
        source = chapter4.as_posix()
        add("chapter4-endpoints", "说明书第 4 章源码端点总数",
            find_claim(chapter, r"源码中 HTTP 端点共\s*(\d+)\s*个", int),
            split["total"], [endpoints, counts_path], valid=split_valid, source=source)
        add("chapter4-reuse-17", "说明书第 4 章跨日复用秒数",
            find_claim(chapter, r"([\d.]+)\s*秒、23,039\s*条", float),
            reuse["elapsed_s"], [crossday], source=source)
        add("chapter4-archived-rebuilds", "说明书第 4 章两轮归档重建及法条数",
            find_claim(chapter, build_pattern, build_claim),
            archived_builds, [old_build, cold_build], source=source,
            valid=cold_state.get("build_mode") == "fresh")
        add("chapter4-reuse-5", "说明书第 4 章另一轮复用秒数",
            find_claim(chapter, r"跨日复用.*?([\d.]+)\s*秒、23,160\s*条", float),
            None, [crossday, f"{INDEX}/checks.json"], source=source,
            reason="指定归档缺 5.75 秒的同轮原始计时")
        add("chapter4-rebuild", "说明书第 4 章约 9 分 40 秒",
            find_claim(chapter, r"(\d+)\s*分\s*(\d+)\s*秒.{0,12}重建", lambda m,s: int(m)*60+int(s)),
            build_times, [old_build, cold_build], source=source,
            reason="仅有两个不同条件的归档计时")
    legacy_without_claim = {"reuse-5", "chapter4-reuse-5", "rebuild", "chapter4-rebuild"}
    for row in rows:
        if row["id"] in legacy_without_claim and row["claim"] is None:
            row["status"] = "WITHDRAWN"
            row["reason"] = ("手册与速查表已不再断言该数值（无待核断言）；"
                              "若重新写回该数字将恢复为 MISMATCH")
    return rows


def markdown(rows):
    def cell(value):
        if value is None:
            return "未列或未取证"
        return json.dumps(value, ensure_ascii=False).replace("|", "&#124;")

    mismatches = [row for row in rows if row["status"] == "MISMATCH"]
    lines = ["# W13 数字复核报告", "",
             f"共 {len(rows)} 项，MATCH {sum(r['status'] == 'MATCH' for r in rows)}，"
             f"无待核断言 {sum(r['status'] == 'WITHDRAWN' for r in rows)}，"
             f"MISMATCH {len(mismatches)}。"
             "核对 W13 指定指标与历史 CER 对照，读取现有证据。",
             "表与端点、Agent 节点及状态字段数字使用 W12 冻结快照。"
             "公开扫描件的参考为视觉转写，人工金标准仍待补。", "",
             "| 指标 | 速查表或说明书数值 | 证据数值 | 结论 | 取证命令 |",
             "| --- | --- | --- | --- | --- |"]
    for row in rows:
        lines.append(f"| {row['metric']} | {cell(row['claim'])} | {cell(row['evidence_value'])} "
                     f"| {row['status']} | `{row['command']}` |")
    if mismatches:
        lines += ["", "## 差异", ""]
        for row in mismatches:
            loc = f"{row['claim_path']}:{row['claim_line']}" if row["claim_line"] else row["claim_path"]
            paths = "、".join(row["evidence_paths"])
            lines.append(f"- {row['metric']}（{loc}）。{row['reason']}。证据 `{paths}`。")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("table", "json"), default="table")
    parser.add_argument("--metric", help="查看一项的来源和结果")
    parser.add_argument("--chapter4", type=Path, help="同时只读核对说明书 DOCX 第 4 章")
    args = parser.parse_args()
    rows = audit(args.chapter4)
    if args.metric:
        rows = [row for row in rows if row["id"] == args.metric]
        if not rows:
            parser.error("未知指标 ID")
    if args.format == "json" or args.metric:
        print(json.dumps({
            "matches": sum(row["status"] == "MATCH" for row in rows),
            "mismatches": sum(row["status"] == "MISMATCH" for row in rows),
            "withdrawn_count": sum(row["status"] == "WITHDRAWN" for row in rows),
            "withdrawn": [{key: value for key, value in row.items() if key != "status"}
                          for row in rows if row["status"] == "WITHDRAWN"],
            "checks": [row for row in rows if row["status"] != "WITHDRAWN"],
        }, ensure_ascii=False, indent=2))
    else:
        print(markdown(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
