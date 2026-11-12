"""Freeze S0/S1/S2/S3 admission, then measure a pilot and an isolated law index.

S2 explicitly uses the frozen evaluation expectations for corpus admission.
The resulting gate is a regression check, not an independent quality estimate.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import ctypes
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w29_citation_map import PREDECESSOR, coverage, processed_catalog, source, title_counters
from scripts.w29_regulation_ingest import rank_losses
from src.rag import index as rag
from src.rag.citation import CITATION, family_key, load_citation_map, noise_reason

VERSION = "w29-narrow-20261111-v1"
WORK = ROOT / ".runtime/w29"
UPSTREAM = ROOT / "docs/reports/evidence/W29/regulation_ingest_20261110"
INPUT_ROOT = Path("D:/Yuki/projects/w29")
INPUT_NAMES = {"alias": "w29_alias_table_20261111_v3.json",
               "supersession": "w29_supersession_candidates_20261111_v3.json",
               "basis": "w29_legal_basis_additions_20261111.json"}


def meta(sources):
    return {"version": VERSION, "as_of": gate.AS_OF,
            "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
            "sources": sources}


def canonicalizer(legacy, aliases):
    table = {family_key(k): family_key(v) for k, v in legacy.items()}
    blocked = []
    for row in aliases["aliases"]:
        key, target = family_key(row["alias"]), family_key(row["canonical"])
        if key in PREDECESSOR or noise_reason(row["alias"]) or noise_reason(row["canonical"]):
            blocked.append(row["alias"])
            continue
        if table.setdefault(key, target) != target:
            raise ValueError("引用入库别名冲突：" + row["alias"])

    def canonical(title):
        current, seen = family_key(title), set()
        while current in table and table[current] != current:
            if current in seen:
                raise ValueError("引用别名循环")
            seen.add(current)
            current = table[current]
        return current
    return canonical, blocked


def reference_targets(cases, gold, canonical, supersession, bases):
    scopes = defaultdict(set)
    pairs, raw_titles = Counter(), set()
    empty_cases = count = noise = 0
    for _, row in gate.jsonl(cases):
        count += 1
        matches = list(CITATION.finditer(row["text"]))
        empty_cases += not matches
        for match in matches:
            title, number = match["title"], gate.article_key(match["number"])
            raw_titles.add(family_key(title))
            pairs[(family_key(title), number)] += 1
            if noise_reason(title):
                noise += 1
                continue
            scopes[(canonical(title), number)].add("S1")
    s1 = {pair for pair, groups in scopes.items() if "S1" in groups}
    expected = []
    for sample in gold["samples"]:
        for row in sample["expected"]:
            pair = canonical(row["law_title"]), gate.article_key(row["article_number"])
            scopes[pair].add("S2")
            expected.append(pair)
    for row in gold["probes"]:
        scopes[(canonical(row["law_title"]), gate.article_key(row["article_number"]))].add("S2_probe")
    new_titles = {canonical(row["new_law"]) for row in supersession["rows"]}
    for pair in s1:
        if pair[0] in new_titles:
            scopes[pair].add("S3_direct_new_law_citation")
    # These are the actual repeal-basis articles supplied with S3, not an old
    # article number moved to its successor. Pending successor rows stay out.
    for title, (_, number, _) in bases["legal_basis_additions"].items():
        if canonical(title) not in new_titles:
            raise ValueError("S3 废止依据不对应已确认的新法")
        scopes[(canonical(title), gate.article_key(number))].add("S3_repeal_basis")
    return scopes, {"cases": count, "cases_without_adjacent_citation": empty_cases,
                    "citation_occurrences": pairs.total(), "cited_title_families": len(raw_titles),
                    "unique_title_article_pairs": len(pairs), "noise_occurrences_excluded": noise,
                    "S2_expected_occurrences": len(expected), "S3_new_law_families": sorted(new_titles),
                    "method": CITATION.pattern}


def row_pair(row, canonical):
    ref = row["law_ref"][0]
    return canonical(ref["law_title"]), gate.article_key(ref["article_number"])


def with_neighbors(scopes, catalog):
    result = {pair: set(groups) for pair, groups in scopes.items()}
    for family, numbers in catalog.items():
        ordered = sorted(numbers)
        for index, number in enumerate(ordered):
            if "S1" in scopes.get((family, number), ()):
                for neighbor in ordered[max(0, index - 1):index + 2]:
                    if neighbor != number:
                        result.setdefault((family, neighbor), set()).add("S1_neighbor")
    return result


def prepare_candidate(base, cache, candidate, baseline_hashes, scopes, canonical, *, part_rows=20000):
    """Stream full records; retain only identity sets and article-order metadata."""
    catalog = defaultdict(set)
    first_pass = Counter()
    relevant_families = {pair[0] for pair in scopes}
    for _, row in gate.jsonl(cache):
        if row.get("source", {}).get("dataset") != "yuki-regulations":
            continue
        first_pass["collector_rows"] += 1
        allowed, reason = rag.eligible_law(row, gate.AS_OF)
        if allowed:
            family, number = row_pair(row, canonical)
            if isinstance(number, tuple) and family in relevant_families:
                catalog[family].add(number)
        else:
            first_pass["ineligible:" + reason] += 1
    admitted = with_neighbors(scopes, catalog)
    target_families = {pair[0] for pair in admitted}
    candidate.parent.mkdir(parents=True, exist_ok=False)
    parts = candidate.parent / "parts"
    parts.mkdir()
    exclusions, groups, baseline_pairs, seen_ids = Counter(), Counter(), set(), set()
    addition_pairs, additions, s0_hashes = set(), [], {}
    row_count, part_count = 0, 0
    part = None
    try:
        with candidate.open("xb") as output:
            def write(line):
                nonlocal row_count, part_count, part
                if row_count % part_rows == 0:
                    if part is not None:
                        part.close()
                    part_count += 1
                    part = (parts / f"part-{part_count:04d}.jsonl").open("xb")
                data = line if line.endswith(b"\n") else line + b"\n"
                output.write(data)
                part.write(data)
                row_count += 1

            with base.open("rb") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if row["record_id"] not in baseline_hashes:
                        continue
                    identity = hashlib.sha256(rag._json(row).encode("utf-8")).hexdigest()
                    if baseline_hashes[row["record_id"]] != identity or not rag.eligible_law(row, gate.AS_OF)[0]:
                        raise ValueError("S0 记录与冻结清单不一致")
                    if row["record_id"] in seen_ids:
                        raise ValueError("S0 记录重复")
                    s0_hashes[row["record_id"]] = identity
                    seen_ids.add(row["record_id"])
                    baseline_pairs.add(row_pair(row, canonical))
                    write(line)
            if s0_hashes != baseline_hashes:
                raise ValueError("未完整保留 S0 冻结记录")
            with cache.open("rb") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if row.get("source", {}).get("dataset") != "yuki-regulations":
                        continue
                    allowed, reason = rag.eligible_law(row, gate.AS_OF)
                    if not allowed:
                        exclusions[reason] += 1
                        continue
                    pair = row_pair(row, canonical)
                    if pair[0] not in target_families:
                        exclusions["title_not_in_scope"] += 1
                    elif pair not in admitted:
                        exclusions["article_not_cited_or_neighbor"] += 1
                    elif pair in baseline_pairs:
                        exclusions["S0_already_has_family_article"] += 1
                    elif pair in addition_pairs or row["record_id"] in seen_ids:
                        exclusions["duplicate_candidate_pair_or_id"] += 1
                    else:
                        addition_pairs.add(pair)
                        seen_ids.add(row["record_id"])
                        labels = sorted(admitted[pair])
                        groups.update(labels)
                        additions.append({"record_id": row["record_id"], "family": pair[0],
                                          "article": pair[1], "scopes": labels,
                                          "source": row["source"], "law_metadata": row["law_metadata"]})
                        write(line)
        assert len(additions) + sum(exclusions.values()) == first_pass["collector_rows"]
    finally:
        if part is not None:
            part.close()
    return {"candidate_rows": row_count, "S0_rows": len(s0_hashes), "S0_all_hashes_preserved": True,
            "collector_cache_rows": first_pass["collector_rows"], "added_rows": len(additions),
            "excluded_cache_rows": sum(exclusions.values()), "exclusions": dict(exclusions),
            "scope_memberships_nonexclusive": dict(groups), "admitted_additions": additions,
            "parts": part_count, "max_part_rows": min(part_rows, row_count),
            "memory_policy": "每次仅保留当前正文记录；仅缓存身份集合与目标标题条号元数据"}


def peak_memory():
    if sys.platform != "win32":
        return {"supported": False, "peak_working_set_bytes": None, "peak_commit_bytes": None}
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (key, ctypes.c_size_t) for key in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
            "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
            "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    current = ctypes.windll.kernel32.GetCurrentProcess
    current.restype = wintypes.HANDLE
    query = ctypes.windll.psapi.GetProcessMemoryInfo
    query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    if not query(current(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return {"supported": True, "method": "Windows GetProcessMemoryInfo / process lifetime OS peak",
            "peak_working_set_bytes": counters.PeakWorkingSetSize,
            "peak_commit_bytes": counters.PeakPagefileUsage}


def build_worker(args):
    started = perf_counter()
    built = rag.build_index(args.laws, args.index_root, gate.AS_OF, batch_size=64)
    profile = {**meta({"builder": source(ROOT / "src/rag/index.py"), "laws": source(args.laws)}),
               "wall_seconds": round(perf_counter() - started, 3), "memory": peak_memory(),
               "index": {k: built[k] for k in ("fingerprint", "indexed_count", "build_mode", "incremental_from",
                   "updated_record_count", "removed_record_count", "embedding_batch_size", "max_embedding_batch_count")}}
    gate.atomic_json(args.profile, profile)
    print(json.dumps(profile, ensure_ascii=False))
    return 0


def native_build(laws, index_root, evidence, label):
    command = [sys.executable, "-B", __file__, "build-worker", "--laws", laws.as_posix(),
               "--index-root", index_root.as_posix(), "--profile", (evidence / f"{label}_profile.json").as_posix()]
    started = perf_counter()
    log = evidence / f"{label}_native.log"
    with log.open("xb") as stream:
        completed = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    execution = {**meta({"generator": source(__file__), "log": source(log)}), "command": command,
                 "exit_code": completed.returncode, "wall_seconds": round(perf_counter() - started, 3)}
    gate.atomic_json(evidence / f"{label}_execution.json", execution)
    if completed.returncode:
        raise RuntimeError(f"{label} 原生工作进程退出 {completed.returncode}")
    return gate.json_file(evidence / f"{label}_profile.json")


def measure(laws, index_root, target, citation_map=None):
    command = ["--laws", str(laws), "--index-root", str(index_root), "--probe-laws", str(rag.DEFAULT_LAWS),
               "--out", str(target)]
    if citation_map:
        command.extend(["--citation-map", str(citation_map)])
    code = gate.main(command)
    if code == 2:
        raise ValueError(gate.json_file(target)["reason"])
    return code, gate.json_file(target)


def prepare(args):
    workspace, evidence = args.workspace.resolve(), args.evidence.resolve()
    if (workspace == WORK or evidence == WORK or not workspace.is_relative_to(WORK)
            or not evidence.is_relative_to(WORK) or workspace.is_relative_to(evidence)
            or evidence.is_relative_to(workspace)):
        raise ValueError("使用 .runtime/w29 下两个互不包含的新标签")
    if workspace.exists() or evidence.exists():
        raise ValueError("不覆盖既有工作区或收据")
    directory, spec = rag._snapshot(rag.DEFAULT_LAWS, rag.DEFAULT_INDEX, gate.AS_OF)
    baseline = gate.json_file(directory / "manifest.json")
    frozen = gate.json_file(gate.EVIDENCE / "baseline.json")
    if (spec["fingerprint"] != frozen["index_fingerprint"] or len(spec["record_hashes"]) != 23160):
        raise ValueError("S0 与冻结索引不一致")
    previous = gate.json_file(UPSTREAM / "checks.json")
    cache = ROOT / previous["candidate"]["laws"]
    if gate.digest(cache) != gate.json_file(UPSTREAM / "native-build.json")["sources"]["laws_sha256"]:
        raise ValueError("已核验规范语料缓存摘要不符")
    payloads = {key: gate.json_file(args.input_root / name) for key, name in INPUT_NAMES.items()}
    legacy, _ = gate.load_aliases(gate.EVIDENCE / "alias_map.json")
    canonical, blocked = canonicalizer(legacy, payloads["alias"])
    gold = gate.validated_gold(gate.EVIDENCE / "gold.json")
    scopes, stats = reference_targets(ROOT / "data/processed/cases.jsonl", gold, canonical,
                                      payloads["supersession"], payloads["basis"])
    workspace.mkdir()
    evidence.mkdir()
    candidate = workspace / "data/processed/laws.jsonl"
    result = prepare_candidate(rag.DEFAULT_LAWS, cache, candidate, baseline["record_hashes"], scopes, canonical)
    if result["candidate_rows"] >= 30000:
        raise ValueError("按冻结 S0/S1/S2/S3 口径候选不低于 30000 条；不得静默裁样")
    sources = {"generator": source(__file__), "S0_laws": source(rag.DEFAULT_LAWS),
               "S0_manifest": source(directory / "manifest.json"), "collector_cache": source(cache),
               "cache_validation": source(UPSTREAM / "checks.json"),
               "cases": source(ROOT / "data/processed/cases.jsonl"),
               "gold": source(gate.EVIDENCE / "gold.json"), "alias_map": source(gate.EVIDENCE / "alias_map.json"),
               **{key: source(args.input_root / name) for key, name in INPUT_NAMES.items()}}
    preexcluded = sum(sum(c["normalized"].values()) - sum(c["candidate_corpus"].values())
                      for c in previous["source_status_distribution"].values())
    result.update(meta(sources), workspace=workspace.relative_to(ROOT).as_posix(),
                  candidate=candidate.relative_to(ROOT).as_posix(), baseline_directory=directory.as_posix(),
                  case_reference_stats=stats, blocked_predecessor_aliases=blocked,
                  preexcluded_other_current_versions=preexcluded,
                  all_normalized_collector_rows=result["collector_cache_rows"] + preexcluded,
                  all_collector_excluded_rows=result["excluded_cache_rows"] + preexcluded,
                  S2_evaluation_leakage="S2 使用全部冻结期望决定入库；本门禁不能作为独立泛化质量估计。",
                  scope_policy="S0 全留；新增只收 S1±邻条、S2、S3 新法直接引文与所供废止依据；不跨继受法平移条号。",
                  version_limit="S0 冻结来源不改写；新增取上轮核验的最新合格版。同家族条号已有 S0 则不重复添加。",
                  controller_memory=peak_memory())
    gate.atomic_json(evidence / "selection.json", result)
    print(json.dumps({k: result[k] for k in ("candidate_rows", "S0_rows", "added_rows", "case_reference_stats")}, ensure_ascii=False))
    return 0


def run(args):
    evidence = args.evidence.resolve()
    plan = gate.json_file(evidence / "selection.json")
    workspace, laws = ROOT / plan["workspace"], ROOT / plan["candidate"]
    started = perf_counter()
    if (evidence / "checks.json").exists() or (workspace / "indexes").exists():
        raise ValueError("已有运行输出；请使用新标签，不重跑同一路径")
    pilot = workspace / "pilot/laws.jsonl"
    pilot.parent.mkdir()
    pilot_rows = 0
    with laws.open("rb") as stream, pilot.open("xb") as output:
        for line in stream:
            row = json.loads(line)
            if int(hashlib.sha256(row["record_id"].encode()).hexdigest()[:8], 16) % 4 == 0:
                output.write(line)
                pilot_rows += 1
    pilot_profile = native_build(pilot, workspace / "pilot/indexes", evidence, "pilot")
    pilot_code, pilot_gate = measure(pilot, workspace / "pilot/indexes", evidence / "pilot_retrieval_checks.json")
    # The pilot is deliberately a quarter corpus, not a qualified S0 delivery.
    # A measured metric exit 1 is retained; an input/native error stops the run.
    backup = workspace / "backup" / Path(plan["baseline_directory"]).name
    shutil.copytree(Path(plan["baseline_directory"]), backup)
    verified = []
    for path in sorted(backup.rglob("*")):
        if path.is_file():
            rel = path.relative_to(backup)
            sha = gate.digest(path)
            if gate.digest(Path(plan["baseline_directory"]) / rel) != sha:
                raise ValueError("S0 备份期间变化")
            verified.append({"path": rel.as_posix(), "sha256": sha})
    seed = workspace / "indexes" / backup.name
    shutil.copytree(backup, seed)
    manifest = gate.json_file(seed / "manifest.json")
    gate.atomic_json(seed / "manifest.json", {**manifest, "index_directory": str(seed), "laws_path": str(laws)})
    full_profile = native_build(laws, workspace / "indexes", evidence, "full")
    code, full = measure(laws, workspace / "indexes", evidence / "candidate_retrieval_checks.json")
    _, formal = measure(rag.DEFAULT_LAWS, rag.DEFAULT_INDEX, evidence / "formal_retrieval_checks.json")
    books, _ = title_counters(ROOT / "data/processed/cases.jsonl")
    cmap, _ = load_citation_map()
    p0, e0, _ = processed_catalog(rag.DEFAULT_LAWS)
    p1, e1, total = processed_catalog(laws)
    r3 = gate.json_file(UPSTREAM / "prior_checks.json")["citation_title_coverage"]["after"]
    metrics = gate.rates(full)
    admission = {"literal_coverage_0.8364": metrics["coverage"] >= 46 / 55,
                 "coverage_at_least_exact_46_of_55": metrics["coverage"] >= 46 / 55,
                 "no_frozen_regression": full["baseline"]["passed"],
                 "index_below_30000": full["index"]["indexed_count"] < 30000,
                 "hit_at_1_count": full["recall"]["hit_at_1"] >= 4,
                 "hit_at_3_count": full["recall"]["hit_at_3"] >= 5,
                 "hit_at_5_count": full["recall"]["hit_at_5"] >= 5,
                 "hit_at_10_count": full["recall"]["hit_at_10"] >= 5,
                 "recall_at_3": full["recall"]["recall_at_3"] >= 0.1613,
                 "mrr": full["recall"]["mrr"] >= 0.14516,
                 "production_hit_count": full["recall"]["production_hit_at_3"] >= 5,
                 "self_retrieval": full["self_retrieval"]["self_hit_at_1"] == 6}
    after = coverage(books, p1, e1, cmap)
    admission.update(eligibility_coverage=after["coverage_by_eligibility"] >= 0.2595,
                     presence_coverage=after["coverage_by_presence"] >= 0.2866,
                     truly_missing=after["gaps_after_alias"]["truly_missing"]["references"] <= 4301)
    result = {**meta({"generator": source(__file__), "selection": source(evidence / "selection.json")}),
              "activated": False, "status": "candidate_ready" if all(admission.values()) else "not_admitted",
              "candidate": {"laws": laws.relative_to(ROOT).as_posix(),
                            "index_root": (workspace / "indexes").relative_to(ROOT).as_posix()},
              "candidate_rows": total, "index": full["index"], "coverage": full["coverage"],
              "recall": full["recall"], "self_retrieval": full["self_retrieval"],
              "regressions": [key for key, row in full["baseline"]["comparison"].items() if not row["passed"]],
              "admission": admission, "candidate_gate_exit_code": code,
              "citation_title_coverage": {"before": coverage(books, p0, e0, cmap), "after": after, "r3_full": r3},
              "rank_losses": rank_losses(formal, full), "S0_backup_files": verified,
              "pilot": {"rows": pilot_rows, "gate_exit_code": pilot_code, "profile": pilot_profile,
                        "scope": "约四分之一的技术试跑，未保留全 S0，不作为最终候选合格收据。"},
              "full_profile": full_profile, "controller_memory": peak_memory(),
              "wall_seconds": round(perf_counter() - started, 3)}
    gate.atomic_json(evidence / "checks.json", result)
    print(json.dumps({"status": result["status"], "metrics": metrics, "regressions": result["regressions"]}, ensure_ascii=False))
    return 0 if all(admission.values()) else 1


def main():
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--workspace", type=Path, required=True)
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--input-root", type=Path, default=INPUT_ROOT)
    r = sub.add_parser("run")
    r.add_argument("--evidence", type=Path, required=True)
    b = sub.add_parser("build-worker")
    for name in ("laws", "index-root", "profile"):
        b.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        return {"prepare": prepare, "run": run, "build-worker": build_worker}[args.command](args)
    except Exception as error:
        print(f"narrow ingest error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
