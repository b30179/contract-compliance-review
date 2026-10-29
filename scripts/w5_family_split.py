"""Deterministic candidate-family splits; only new W5 evidence, no evaluations."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("train", "dev", "test")


@dataclass(frozen=True)
class Parameters:
    version: str = "w5-simhash-candidate-v1"
    seed: int = 20261029
    bits: int = 64
    shingle: int = 3
    max_hamming: int = 3
    bands: int = 4
    minimum_characters: int = 20
    ratio: tuple = (7, 1, 2)
    normalization: str = "NFKC then collapse Unicode whitespace; digits and punctuation retained"
    calibration: str = "exploratory uncalibrated candidate families; human validation required"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


def simhash(text: str, params: Parameters) -> int:
    features = Counter(text[i:i + params.shingle] for i in range(len(text) - params.shingle + 1))
    votes = [0] * params.bits
    for feature, weight in features.items():
        value = int.from_bytes(hashlib.blake2b(feature.encode("utf-8"), digest_size=8,
                    person=str(params.seed).encode("ascii")).digest(), "big")
        for bit in range(params.bits):
            votes[bit] += weight if value & (1 << bit) else -weight
    return sum(1 << bit for bit, vote in enumerate(votes) if vote >= 0)


class Components:
    def __init__(self, size):
        self.parent = list(range(size))

    def find(self, value):
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def join(self, left, right):
        left, right = self.find(left), self.find(right)
        if left != right:
            self.parent[max(left, right)] = min(left, right)


def cluster(rows: list[dict], params: Parameters):
    if (params.bits, params.bands, params.max_hamming) != (64, 4, 3):
        raise ValueError("This version fixes 64 bits / four 16-bit bands / distance <=3")
    by_sha = defaultdict(list)
    for row in rows:
        if not isinstance(row.get("text"), str) or not row["text"].strip():
            raise ValueError("Expected nonempty original text")
        by_sha[digest(row["text"].encode("utf-8"))].append(row)
    shas = sorted(by_sha)
    graph = Components(len(shas))
    buckets = defaultdict(list)
    hashes = {}
    pairs, comparisons, short = [], 0, 0
    contract_groups = defaultdict(list)
    for index, sha in enumerate(shas):
        for row in by_sha[sha]:
            if row.get("contract_id"):
                contract_groups[str(row["contract_id"])].append(index)
        text = normalize(by_sha[sha][0]["text"])
        if len(text) < params.minimum_characters:
            short += 1
            continue
        value = hashes[index] = simhash(text, params)
        keys = [(band, (value >> (band * 16)) & 0xffff) for band in range(params.bands)]
        candidates = set(other for key in keys for other in buckets[key])
        comparisons += len(candidates)
        for other in sorted(candidates):
            distance = (value ^ hashes[other]).bit_count()
            if distance <= params.max_hamming:
                graph.join(index, other)
                pairs.append({"left_text_sha256": shas[other], "right_text_sha256": sha,
                              "hamming_distance": distance, "human_confirmed": False})
        for key in keys:
            buckets[key].append(index)
    # Trusted non-null source contract IDs bind their clauses, independently of similarity.
    for members in contract_groups.values():
        for other in members[1:]:
            graph.join(members[0], other)
    groups = defaultdict(list)
    for index, sha in enumerate(shas):
        groups[graph.find(index)].extend(by_sha[sha])
    families = []
    for members in groups.values():
        identities = sorted((str(row["record_id"]), digest(row["text"].encode("utf-8"))) for row in members)
        identifier = "family-" + digest(json.dumps([params.version, identities], ensure_ascii=False,
                                                   separators=(",", ":")).encode("utf-8"))
        families.append({"family_id": identifier, "record_count": len(members),
                         "unique_texts": len({sha for _, sha in identities}),
                         "record_ids": [key for key, _ in identities],
                         "text_sha256": sorted({sha for _, sha in identities}),
                         "original_splits": dict(sorted(Counter(row["original_split"] for row in members).items())),
                         "source_types_not_gold": dict(sorted(Counter(str(row.get("type")) for row in members).items())),
                         "human_confirmed": False})
    return sorted(families, key=lambda f: f["family_id"]), pairs, {
        "input_rows": len(rows), "exact_unique_texts": len(shas),
        "exact_duplicate_rows": len(rows) - len(shas), "short_exact_only_texts": short,
        "candidate_pair_comparisons": comparisons, "accepted_similarity_edges": len(pairs),
        "nonnull_source_contract_ids": len(contract_groups)}


def allocate(families: list[dict], params: Parameters) -> dict:
    total = sum(f["record_count"] for f in families)
    denominator = sum(params.ratio)
    targets = {s: total * ratio // denominator for s, ratio in zip(SPLITS, params.ratio)}
    remainder_order = sorted(SPLITS, key=lambda s: (-(total * params.ratio[SPLITS.index(s)] % denominator), SPLITS.index(s)))
    for split in remainder_order[:total - sum(targets.values())]:
        targets[split] += 1
    counts = dict.fromkeys(SPLITS, 0)
    order = sorted(families, key=lambda f: (-f["record_count"], digest(f'{params.seed}|{f["family_id"]}'.encode())))
    for family in order:
        split = max(SPLITS, key=lambda s: (targets[s] - counts[s], -SPLITS.index(s)))
        family["split"] = split
        counts[split] += family["record_count"]
    return {"requested_ratio": dict(zip(SPLITS, params.ratio)), "target_rows": targets, "actual_rows": counts,
            "allocation": "descending family size, seed+family SHA tie order, largest remaining row deficit"}


def build(rows: list[dict], params: Parameters):
    ids = [row["record_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate record_id across input views")
    families, pairs, summary = cluster(rows, params)
    allocation = allocate(families, params)
    assignments, movements = [], Counter()
    family_by_id = {identity: family for family in families for identity in family["record_ids"]}
    for row in sorted(rows, key=lambda r: r["record_id"]):
        family = family_by_id[row["record_id"]]
        movements[(row["original_split"], family["split"])] += 1
        assignments.append({"record_id": row["record_id"], "contract_id": row.get("contract_id"),
            "source_path": row["source_path"], "source_line": row["source_line"],
            "original_split": row["original_split"], "split": family["split"], "family_id": family["family_id"],
            "original_text_sha256": digest(row["text"].encode("utf-8"))})
    summary.update(allocation)
    summary.update({"candidate_families": len(families),
        "family_size_histogram": dict(sorted(Counter(f["record_count"] for f in families).items())),
        "largest_family_rows": max((f["record_count"] for f in families), default=0),
        "original_cross_split_candidate_families": sum(len(f["original_splits"]) > 1 for f in families),
        "new_cross_split_families": 0,
        "split_family_counts": dict(Counter(f["split"] for f in families)),
        "split_unique_texts": {s: sum(f["unique_texts"] for f in families if f["split"] == s) for s in SPLITS},
        "moved_rows": sum(count for (old, new), count in movements.items() if old != new),
        "movement_matrix": {s: {t: movements[s, t] for t in SPLITS} for s in SPLITS},
        "source_type_counts_by_split_not_gold": {s: dict(Counter(str(row.get("type")) for row in rows
                            if family_by_id[row["record_id"]]["split"] == s)) for s in SPLITS}})
    assert len(assignments) == summary["input_rows"]
    assert all(len({a["split"] for a in assignments if a["family_id"] == f["family_id"]}) == 1 for f in families)
    return families, pairs, assignments, summary


def run(output: Path, params: Parameters):
    output = output.resolve()
    if not output.is_relative_to(ROOT / "docs/reports/evidence/W5") or output.exists():
        raise ValueError("Use a NEW directory inside docs/reports/evidence/W5; never overwrite")
    sources = [ROOT / "data/processed" / f"ccl_{s}_no_leakage.jsonl" for s in SPLITS]
    manifest = ROOT / "data/processed/ccl_split_manifest.json"
    fingerprints = {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in sources + [manifest]}
    rows = []
    for split, path in zip(SPLITS, sources):
        with path.open(encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                row = json.loads(line)
                rows.append({**row, "original_split": split, "source_path": path.relative_to(ROOT).as_posix(), "source_line": number})
    families, pairs, assignments, summary = build(rows, params)
    if fingerprints != {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in sources + [manifest]}:
        raise ValueError("Read-only source fingerprint changed")
    output.mkdir(parents=True)
    outputs = {"family_split_families.json": families, "family_split_pairs.json": pairs,
               "family_split_assignments.json": assignments}
    for split in SPLITS:
        outputs[f"family_split_{split}.json"] = [a for a in assignments if a["split"] == split]
    hashes = {}
    for name, payload in outputs.items():
        path = output / name
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        hashes[name] = digest(path.read_bytes())
    result = {"parameters": asdict(params), "source_sha256": fingerprints,
              "source_files_unchanged": True, "summary": summary, "outputs_sha256": hashes,
              "view_format": "assignment indices; join original text by source_path+source_line and verify original_text_sha256",
              "limitations": ["Uncalibrated candidate grouping, not human-proven semantic families or final evaluation split.",
                "NFKC/whitespace representation only affects similarity, never original SHA or text.",
                "Connected components may chain; inspect largest families and edges before freezing.",
                "No cross-language or template-fragment recall guarantee; all human judgments remain unfilled."],
              "evaluation_or_model_run": False}
    with (output / "family_split_manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261029)
    args = parser.parse_args()
    params = Parameters(seed=args.seed)
    print(json.dumps({"parameters": asdict(params)}, ensure_ascii=False), flush=True)
    try:
        result = run(args.output, params)
        print(json.dumps({"output": str(args.output), "summary": result["summary"],
                          "source_files_unchanged": True}, ensure_ascii=False), flush=True)
    except (ValueError, OSError, KeyError) as error:
        print(json.dumps({"error": str(error), "error_type": type(error).__name__}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
