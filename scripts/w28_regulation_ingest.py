"""Stage the local regulations batch, back up the active snapshot, and compare retrieval."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import w28_retrieval_gate as gate
from src.data_loader.preprocess import REGULATIONS, load_regulations
from src.rag import index as rag

WORK_ROOT = ROOT / ".runtime/w28"


def stage_candidate(records, laws, index_root, as_of, workspace, *, workspace_root=WORK_ROOT,
                    excluded_existing=frozenset(), resume=False, index_builder=None):
    """Write an isolated candidate only after the active snapshot is backed up."""
    workspace = workspace.resolve()
    workspace_root = workspace_root.resolve()
    if workspace == workspace_root or not workspace.is_relative_to(workspace_root):
        raise ValueError(f"候选目录须是 {workspace_root.as_posix()} 下一个尚未使用的目录")
    previous, spec = rag._snapshot(laws, index_root, as_of)
    manifest = gate.json_file(previous / "manifest.json")
    if (manifest["fingerprint"] != spec["fingerprint"]
            or rag._stored_fingerprint(manifest) != spec["fingerprint"]):
        raise ValueError("现有快照和原语料指纹不一致")
    if not (previous / "chroma/chroma.sqlite3").is_file():
        raise ValueError("现有索引文件不完整")

    if resume and not workspace.is_dir():
        raise ValueError("续建需要已有隔离工作区")
    workspace.mkdir(parents=True, exist_ok=resume)
    backup = workspace / "backup" / previous.name
    if not resume:
        shutil.copytree(previous, backup)
    files = [path.relative_to(previous) for path in previous.rglob("*") if path.is_file()]
    if any(gate.digest(previous / path) != gate.digest(backup / path) for path in files):
        raise ValueError("索引复制期间发生变化，拒绝继续构建")
    candidate = workspace / "data/processed/laws.jsonl"
    candidate.parent.mkdir(parents=True, exist_ok=resume)
    pending = {row["record_id"]: row for row in records}
    expected_hash = sha256()
    with laws.open("rb") as original, (nullcontext(None) if resume else candidate.open("xb")) as output:
        previous_line = b""
        for line in original:
            if line.strip():
                stored = json.loads(line)
                if stored["record_id"] in excluded_existing:
                    continue
                row = pending.pop(stored["record_id"], None)
                if row is not None and stored != row:
                    raise ValueError("同一版本条文已存在但内容或来源不符")
            expected_hash.update(line)
            if output is not None:
                output.write(line)
            previous_line = line
        if previous_line and not previous_line.endswith(b"\n"):
            expected_hash.update(b"\n")
            if output is not None:
                output.write(b"\n")
        for row in pending.values():
            line = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            expected_hash.update(line)
            if output is not None:
                output.write(line)
    if resume and gate.digest(candidate) != expected_hash.hexdigest():
        raise ValueError("已有候选语料与本次来源、版本选择或规范记录不一致")
    if gate.digest(laws) != spec["source_sha256"]:
        raise ValueError("原语料在复制期间变化")
    new_root = workspace / "indexes"
    if manifest.get("fingerprint_version") == "eligible-records-v2" and not resume:
        seed = new_root / previous.name
        shutil.copytree(backup, seed)
        gate.atomic_json(seed / "manifest.json", {**manifest, "index_directory": str(seed),
                                                   "laws_path": str(candidate)})
    built = (index_builder or rag.build_index)(candidate, new_root, as_of)
    return candidate, new_root, {
        "build_mode": "reused" if built["fingerprint"] == manifest["fingerprint"] else "rebuilt",
        "native_build_mode": built["build_mode"],
        "verified_resumed_record_count": built.get("verified_resumed_record_count", 0),
        "old_fingerprint": manifest["fingerprint"], "new_fingerprint": built["fingerprint"],
        "old_indexed_count": manifest["indexed_count"], "new_indexed_count": built["indexed_count"],
        "backup_directory": backup.relative_to(ROOT).as_posix(), "backup_verified_files": len(files),
        "rows_added": len(pending), "rows_already_present": len(records) - len(pending),
        "unselected_formal_current_rows": len(excluded_existing),
        "newly_indexed_collector_rows": sum(row["record_id"] in built["record_hashes"] for row in pending.values()),
    }


def _lost_positions(before, after):
    losses = []
    for old, new in zip(before["cases"], after["cases"]):
        for first, second in zip(old["expected"], new["expected"]):
            left, right = first["production_hit_position"], second["production_hit_position"]
            if left is not None and (right is None or right > left):
                losses.append({"id": old["id"], "law_title": first["law_title"],
                               "article_number": first["article_number"], "old_rank": left, "new_rank": right,
                               "old_top3": old["production_returned"], "new_top3": new["production_returned"]})
    return losses


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="new directory within .runtime/w28")
    parser.add_argument("--out", type=Path, required=True, help="receipt within .runtime/w28")
    parser.add_argument("--collector-root", type=Path, default=ROOT,
                        help="project or frozen .runtime/w28 collector root with data/raw/regulations")
    parser.add_argument("--before-receipt", type=Path, help="live baseline receipt within .runtime/w28")
    parser.add_argument("--laws", type=Path, default=rag.DEFAULT_LAWS)
    parser.add_argument("--index-root", type=Path, default=rag.DEFAULT_INDEX)
    parser.add_argument("--cases", type=Path, default=ROOT / "data/processed/cases.jsonl")
    args = parser.parse_args(argv)
    collector_root = args.collector_root.resolve()
    if collector_root != ROOT and not collector_root.is_relative_to(WORK_ROOT):
        parser.error("--collector-root 须为项目或 .runtime/w28 下的冻结采集检查点")
    receipt_paths = [path.resolve() for path in (args.out, args.before_receipt) if path]
    protected = [args.index_root.resolve(), args.workspace.resolve(), collector_root / REGULATIONS]
    if (len(set(receipt_paths)) != len(receipt_paths)
            or any(not path.is_relative_to(WORK_ROOT) or path in {args.laws.resolve(), args.cases.resolve()}
                   or any(path.is_relative_to(parent) for parent in protected) for path in receipt_paths)):
        parser.error("收据须在 .runtime/w28 下，且独立于输入、索引和候选目录")
    result = {"source_directory": REGULATIONS.as_posix(), "rows": 0, "source_distribution": {},
              "before": None, "after": None, "index": None}
    try:
        rows, inputs = load_regulations(collector_root)
        if not rows:
            result.update(status="awaiting_source", reason="缺少 data/raw/regulations 采集产物")
            gate.atomic_json(args.out, result)
            print(result["reason"], file=sys.stderr)
            return 2

        gold_path, aliases_path, baseline_path = (gate.EVIDENCE / name for name in
                                                   ("gold.json", "alias_map.json", "baseline.json"))
        gold = gate.validated_gold(gold_path)
        aliases, alias_info = gate.load_aliases(aliases_path)
        frozen = gate.json_file(baseline_path)
        identity = {"as_of": gold["as_of"], "gold_sha256": gate.digest(gold_path), "alias_table": alias_info}
        before = gate.run_gate(gold, aliases, args.laws, args.index_root, args.cases)
        before.update(identity, code_sha256=gate.code_identity())
        before["baseline"] = gate.compare(before, frozen, identity, gate.digest(baseline_path))
        if args.before_receipt:
            gate.atomic_json(args.before_receipt, before)
        result["before"] = {key: before[key] for key in ("index", "corpus", "coverage", "recall", "self_retrieval")}
        result["collector_root"] = collector_root.relative_to(ROOT).as_posix() or "."
        if not before["baseline"]["passed"]:
            raise ValueError("现有快照已低于冻结基线，暂停候选构建")
        result.update(rows=len(rows), inputs=inputs,
                      source_distribution=dict(Counter(row["source"]["upstream_dataset"] for row in rows)),
                      kind_distribution=dict(Counter(row["law_metadata"]["document_kind"] for row in rows)),
                      law_titles=dict(Counter(row["law_ref"][0]["law_title"] for row in rows)))
        candidate, index, result["index"] = stage_candidate(
            rows, args.laws, args.index_root, gold["as_of"], args.workspace)
        after = gate.run_gate(gold, aliases, candidate, index, args.cases)
        result["after"] = {key: after[key] for key in ("index", "corpus", "coverage", "recall", "self_retrieval")}
        result["candidate_laws"] = candidate.relative_to(ROOT).as_posix()
        result["candidate_index_root"] = index.relative_to(ROOT).as_posix()
        result["against_frozen"] = gate.compare(after, frozen, identity, gate.digest(baseline_path))
        result["against_before"] = gate.compare(after, {"identity": identity, "metrics": gate.rates(before)},
                                                identity, before["corpus"]["sha256"])
        result["lost_production_positions"] = _lost_positions(before, after)
        accepted = result["against_frozen"]["passed"] and result["against_before"]["passed"]
        result.update(status="candidate_ready" if accepted else "regressed", activated=False)
        gate.atomic_json(args.out, result)
        print(result["status"])
        return 0 if accepted else 1
    except Exception as error:
        result.update(status="input_error", reason=str(error), activated=False)
        gate.atomic_json(args.out, result)
        print(f"regulation ingest error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
