"""Normalize W29 sources, select one eligible version, and verify an isolated index."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from functools import partial
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import w28_retrieval_gate as gate
from scripts.w28_regulation_ingest import stage_candidate
from scripts.w29_citation_map import coverage, dated, processed_catalog, source, title_counters
from src.data_loader.preprocess import load_regulations
from src.rag.citation import VERSION, family_key, load_citation_map
from src.rag.index import DEFAULT_INDEX, DEFAULT_LAWS, eligible_law
from src.rag import index as rag

WORK_ROOT = ROOT / ".runtime/w29"
CASES = ROOT / "data/processed/cases.jsonl"
REQUIRED_BATCHES = ("flk_20261110", "flk_laws_20261110", "gzk_20261110")


def isolated_build(laws, index_root, as_of, *, log_path):
    """Keep native process crashes observable by the ingestion controller."""
    directory, spec = rag._snapshot(laws, index_root, as_of)
    command = [sys.executable, "-B", "-m", "src.rag.index", "--laws", laws.as_posix(),
               "--index-root", index_root.as_posix(), "--as-of", as_of]
    started = perf_counter()
    with log_path.open("xb") as output:
        completed = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    execution = {"version": VERSION, "as_of": as_of,
                 "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
                 "sources": {"builder": source(ROOT / "src/rag/index.py"),
                             "laws_sha256": spec["source_sha256"]},
                 "command": command, "exit_code": completed.returncode,
                 "wall_seconds": round(perf_counter() - started, 3), "log": source(log_path)}
    gate.atomic_json(log_path.with_suffix(".json"), execution)
    if completed.returncode:
        raise RuntimeError(f"原生索引进程退出 {completed.returncode}；日志 {log_path.relative_to(ROOT).as_posix()}")
    manifest = gate.json_file(directory / "manifest.json")
    rag._validate_snapshot(directory, manifest, spec["fingerprint"])
    return manifest


def version_of(row, batch):
    meta = row.get("law_metadata", {})
    title = meta.get("law_name") or row["law_ref"][0]["law_title"]
    upstream = row.get("source", {})
    return {"title": title, "family": family_key(title), "batch": batch, "status": meta.get("status") or "未知",
            "publish_date": meta.get("publish_date"), "effective_date": meta.get("effective_date"),
            "version_date": meta.get("version_date"), "source_id": upstream.get("source_id"),
            "source_path": upstream.get("path"), "source_sha256": upstream.get("source_file_sha256") or upstream.get("raw_sha256")}


def version_key(version):
    return tuple(version[key] for key in ("family", "batch", "status", "publish_date",
                                          "effective_date", "version_date", "source_id"))


def batch_name(row):
    return Path(row["source"]["path"]).parts[3]


def choose_versions(existing, additions):
    """Keep all historical metadata and exactly one index-eligible version per title."""
    versions, annotated = {}, []
    for records, from_collector in ((existing, False), (additions, True)):
        for row in records:
            allowed, reason = eligible_law(row, gate.AS_OF)
            if not from_collector and not allowed:
                continue
            batch = batch_name(row) if from_collector else "formal_baseline"
            version = version_of(row, batch)
            key = version_key(version)
            entry = versions.setdefault(key, {**version, "rows": 0, "eligible_rows": 0, "filter": reason})
            entry["rows"] += 1
            entry["eligible_rows"] += allowed
            annotated.append((row, key, allowed, from_collector))

    def preference(entry):
        return (entry["publish_date"], entry["effective_date"], entry["version_date"],
                entry["batch"] != "formal_baseline", entry["eligible_rows"], entry["source_id"] or "", entry["batch"])

    winners = {}
    for key, entry in versions.items():
        if entry["eligible_rows"]:
            current = winners.get(entry["family"])
            if current is None or preference(entry) > preference(versions[current]):
                winners[entry["family"]] = key
    by_title = defaultdict(list)
    for key, entry in versions.items():
        entry["selected_for_index"] = winners.get(entry["family"]) == key
        by_title[entry["family"]].append(entry)
    kept, replaced = [], set()
    counts = defaultdict(lambda: {"normalized": Counter(), "candidate_corpus": Counter(), "indexed": Counter()})
    for row, key, allowed, from_collector in annotated:
        entry = versions[key]
        selected = entry["selected_for_index"]
        if from_collector:
            summary = counts[entry["batch"]]
            summary["normalized"][entry["status"]] += 1
            if not allowed or selected:
                kept.append(row)
                summary["candidate_corpus"][entry["status"]] += 1
            if allowed and selected:
                summary["indexed"][entry["status"]] += 1
        elif not selected:
            replaced.add(row["record_id"])
    return kept, replaced, dict(by_title), dict(counts)


def current_gap(manifests, by_title):
    original = defaultdict(list)
    for batch in REQUIRED_BATCHES[:2]:
        versions = defaultdict(list)
        for row in manifests[batch]["titles"]:
            versions[row["title"]].append(row)
        for title, rows in versions.items():
            if {row["sxx"] for row in rows} == {2}:
                original[title].extend({"batch": batch, **{k: row[k] for k in ("bbbs", "sxx", "gbrq", "sxrq")}}
                                       for row in rows)
    supplement_titles = {
        batch: {family_key(row["title"]) for row in manifest["titles"]
                if row["sxx"] == 3 and dated(row["gbrq"]) and dated(row["sxrq"])}
        for batch, manifest in manifests.items() if batch not in REQUIRED_BATCHES
    }
    rows = []
    for title, previous in sorted(original.items()):
        family = family_key(title)
        versions = by_title.get(family, [])
        selected = next((entry for entry in versions if entry["selected_for_index"]), None)
        supplements = [batch for batch, names in supplement_titles.items() if family in names]
        rows.append({"title": title, "old_only_in_original_flk_batch": previous, "supplement_batches": supplements,
                     "formal_before_eligible": any(entry["batch"] == "formal_baseline" and entry["eligible_rows"]
                                                   for entry in versions),
                     "selected": selected})
    return {"before": len(rows), "collected_current_titles": sum(bool(row["supplement_batches"]) for row in rows),
            "eligible_before_formal": sum(row["formal_before_eligible"] for row in rows),
            "remaining_after_selection": sum(row["selected"] is None for row in rows), "titles": rows}


def rank_losses(before, after):
    losses = []
    for previous, updated in zip(before["cases"], after["cases"]):
        for old, new in zip(previous["expected"], updated["expected"]):
            for field in ("hit_position", "production_hit_position"):
                if old[field] is not None and (new[field] is None or new[field] > old[field]):
                    ranking = "returned" if field == "hit_position" else "production_returned"
                    losses.append({"sample": previous["id"], "law_title": old["law_title"],
                                   "article_number": old["article_number"], "ranking": field,
                                   "old_rank": old[field], "new_rank": new[field],
                                   "old_returned": previous[ranking], "new_returned": updated[ranking]})
    return losses


def gate_snapshot(laws, index_root, receipt, *, freeze_probes=False):
    args = ["--laws", str(laws), "--index-root", str(index_root), "--cases", str(CASES), "--out", str(receipt)]
    if freeze_probes:
        args.extend(["--probe-laws", str(DEFAULT_LAWS)])
    exit_code = gate.main(args)
    if exit_code == 2:
        raise ValueError(gate.json_file(receipt)["reason"])
    return exit_code, gate.json_file(receipt)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--collector-root", type=Path, default=ROOT,
                        help="项目目录或 .runtime/w29 下带 data/raw/regulations 的采集检查点")
    parser.add_argument("--resume", action="store_true", help="逐字节核对既有候选语料后续建，收据使用新目录")
    args = parser.parse_args()
    workspace, evidence = args.workspace.resolve(), args.evidence.resolve()
    collector = args.collector_root.resolve()
    if (WORK_ROOT in {workspace, evidence} or not workspace.is_relative_to(WORK_ROOT)
            or not evidence.is_relative_to(WORK_ROOT) or workspace.is_relative_to(evidence)
            or evidence.is_relative_to(workspace) or workspace.exists() and not args.resume):
        parser.error("使用 .runtime/w29 下两个互不包含的全新目录")
    if collector != ROOT and (not collector.is_relative_to(WORK_ROOT)
                              or collector in {WORK_ROOT, workspace, evidence}
                              or workspace.is_relative_to(collector) or evidence.is_relative_to(collector)):
        parser.error("采集检查点须位于独立的 .runtime/w29 子目录")
    evidence.mkdir(parents=True, exist_ok=False)
    sources = {"generator": source(__file__), "laws": source(DEFAULT_LAWS), "cases": source(CASES)}
    meta = {"version": VERSION, "as_of": gate.AS_OF,
            "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"), "sources": sources}
    result = {**meta, "activated": False, "collector_root": collector.relative_to(ROOT).as_posix()}
    try:
        additions, inputs = load_regulations(collector)
        manifests = {}
        for item in inputs:
            filename = collector / item["path"]
            batch = filename.parent.name
            if gate.digest(filename) != item["sha256"]:
                raise ValueError(f"采集输入在读取期间变化：{batch}")
            sources[batch + ":articles"] = {"path": filename.relative_to(ROOT).as_posix(), "sha256": item["sha256"]}
            if "manifest_path" in item:
                manifest = collector / item["manifest_path"]
                if gate.digest(manifest) != item["manifest_sha256"]:
                    raise ValueError(f"采集清单在读取期间变化：{batch}")
                sources[batch + ":manifest"] = {"path": manifest.relative_to(ROOT).as_posix(),
                                               "sha256": item["manifest_sha256"]}
                manifests[batch] = gate.json_file(manifest)
        if any(batch + ":articles" not in sources for batch in REQUIRED_BATCHES):
            raise ValueError("三批原料不完整")
        print(f"normalized {len(additions)} source records", flush=True)
        code, before = gate_snapshot(DEFAULT_LAWS, DEFAULT_INDEX, evidence / "formal_retrieval_checks.json")
        if code != 0:
            raise ValueError("正式索引在冻结基线下已退化")
        result["inputs"] = inputs
        existing = [row for _, row in gate.jsonl(DEFAULT_LAWS)]
        kept, excluded, titles, counts = choose_versions(existing, additions)
        result["source_status_distribution"] = counts
        result["current_version_gap"] = current_gap(manifests, titles)
        gate.atomic_json(evidence / "title_versions.json", {**meta, "titles": titles,
                         "selection": "现行有效且公布、施行、版本日期均不晚于 as_of。依次按公布、施行、版本日期取最新。"
                                      "同日并列时优先可核验采集来源，再比较条文数与来源标识。"})
        print(f"building {len(kept)} collector rows; exclude {len(excluded)} unselected formal rows", flush=True)
        del existing, additions, titles, manifests
        candidate, new_root, result["index"] = stage_candidate(
            kept, DEFAULT_LAWS, DEFAULT_INDEX, gate.AS_OF, workspace,
            workspace_root=WORK_ROOT, excluded_existing=excluded, resume=args.resume,
            index_builder=partial(isolated_build, log_path=evidence / "native-build.log"))
        result["candidate"] = {"laws": candidate.relative_to(ROOT).as_posix(),
                               "index_root": new_root.relative_to(ROOT).as_posix()}
        del kept
        print("isolated index built", result["index"]["new_indexed_count"], flush=True)
        code, after = gate_snapshot(candidate, new_root, evidence / "candidate_retrieval_checks.json", freeze_probes=True)
        books, _ = title_counters(CASES)
        cmap, _ = load_citation_map()
        original, original_eligible, _ = processed_catalog(DEFAULT_LAWS)
        newer, newer_eligible, _ = processed_catalog(candidate)
        old_keys = {family_key(title) for title in original_eligible}
        new_keys = {family_key(title) for title in newer_eligible}
        result.update(status="candidate_ready" if code == 0 else "regressed",
                      before={"metrics": gate.rates(before), "coverage": before["coverage"], "recall": before["recall"]},
                      after={"metrics": gate.rates(after), "coverage": after["coverage"], "recall": after["recall"]},
                      regressions=[k for k, row in after["baseline"]["comparison"].items() if not row["passed"]],
                      rank_losses=rank_losses(before, after),
                      citation_title_coverage={
                          "before": coverage(books, original, original_eligible, cmap),
                          "after": coverage(books, newer, newer_eligible, cmap),
                          "added_eligible_titles": sorted(new_keys - old_keys),
                          "lost_eligible_titles": sorted(old_keys - new_keys),
                      },
                      limits=["本轮原料未含地方性法规与地方政府规章。",
                              "边界不明或缺条号的文书仅保留来源清单。",
                              "版本范围限于核验的来源状态与日期。提供候选法条依据，是否适用需人工确认。"])
        result["candidate_gate_exit_code"] = code
    except Exception as error:
        result.update(status="input_error", reason=str(error))
        print(f"regulation ingest error: {error}", file=sys.stderr)
        code = 2
    gate.atomic_json(evidence / "checks.json", result)
    print(result["status"])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
