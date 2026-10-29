"""Export rule boundaries and unlabelled template candidates; never create gold labels."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.clause_extractor import clause_extractor


COLUMNS = (
    "gold_version,record_id,contract_id,source_dataset,split,clause_index,clause_text,"
    "clause_type,clause_type_alt,risk_level,risk_score_ref,law_record_ids,law_citation,"
    "evidence,opinion,annotator_a_type,annotator_a_risk,annotator_a_laws,annotator_b_type,"
    "annotator_b_risk,annotator_b_laws,agree_type,agree_risk,agree_laws,adjudicated,"
    "final_type,final_risk,final_laws,difficulty,notes"
).split(",")
IDENTITY_COLUMNS = {"record_id", "contract_id", "source_dataset", "clause_index", "clause_text", "notes"}
EMPTY_COLUMNS = set(COLUMNS) - IDENTITY_COLUMNS
STRATA = ("其他", "采购", "劳务", "销售", "租赁")
APPROVED_COUNTS = dict(zip(STRATA, (23, 15, 9, 8, 3)))
APPROVED_QUOTAS = dict(zip(STRATA, (95, 62, 37, 33, 13)))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_sha256(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    # str.splitlines() would split literal Unicode separators inside JSON strings.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def output_path(value: str | Path) -> Path:
    path = Path(value).resolve()
    if not path.is_relative_to(ROOT / "docs/reports"):
        raise ValueError("Outputs must stay inside project docs/reports")
    if path.exists():
        raise FileExistsError("Refusing to overwrite existing output: " + relative(path))
    return path


def write_json_new(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def write_csv_new(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def extract_record(record: dict) -> list[dict]:
    text = record["text"]
    if not isinstance(text, str):
        raise ValueError("Source text must be an original string")
    result = clause_extractor({"text": text, "mode": "rule_based"})
    clauses = result["clauses"]
    previous_end = 0
    for clause in clauses:
        start, end = clause["start_offset"], clause["end_offset"]
        if not (previous_end <= start < end <= len(text)) or text[start:end] != clause["text"]:
            raise ValueError("Extraction does not match original Unicode offsets")
        previous_end = end
    return clauses


def boundary_evidence(sources: list[Path]) -> dict:
    before = {relative(p): sha256_bytes(p.read_bytes()) for p in sources}
    records, source_counts = [], {}
    record_methods, clause_methods, rule_types = Counter(), Counter(), Counter()
    for source_path in sources:
        raw_records = read_jsonl(source_path)
        source_counts[relative(source_path)] = len(raw_records)
        for line_number, record in enumerate(raw_records, 1):
            clauses = extract_record(record)
            methods = {clause["segmentation_method"] for clause in clauses}
            record_methods.update(methods or {"empty"})
            clause_methods.update(clause["segmentation_method"] for clause in clauses)
            rule_types.update(clause["clause_type"] for clause in clauses)
            records.append({
                "record_id": record["record_id"], "contract_id": record["contract_id"],
                "source_path": relative(source_path), "source_line": line_number,
                "source_dataset": record["source"]["dataset"],
                "original_text_sha256": text_sha256(record["text"]),
                "text_characters": len(record["text"]),
                "boundary_human_confirmed": False,
                "clauses": [{"clause_index": index, **clause} for index, clause in enumerate(clauses)],
            })
    after = {relative(p): sha256_bytes(p.read_bytes()) for p in sources}
    if before != after:
        raise ValueError("Source fingerprint changed during read-only extraction")
    total = sum(len(record["clauses"]) for record in records)
    return {
        "schema_version": "w5-rule-boundaries-v1", "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "rule_based", "extractor_path": "src/agents/clause_extractor.py",
        "extractor_sha256": sha256_bytes((ROOT / "src/agents/clause_extractor.py").read_bytes()),
        "offset_unit": "original Unicode code points; [start_offset,end_offset)",
        "boundary_human_confirmed": False, "is_gold_standard": False,
        "source_sha256": before, "source_sha256_after": after, "source_files_unchanged": True,
        "summary": {"source_records": len(records), "source_record_counts": source_counts,
                    "candidate_clauses": total, "empty_records": sum(not r["clauses"] for r in records),
                    "record_segmentation_methods": dict(record_methods),
                    "clause_segmentation_methods": dict(clause_methods),
                    "rule_clause_types_not_human_labels": dict(rule_types),
                    "historical_candidate_clauses": 989, "delta_from_historical_989": total - 989},
        "meaning": "Machine rule boundaries only. All require human confirmation; rule types are not gold labels.",
        "records": records,
    }


def largest_remainder(counts: dict[str, int], total: int) -> dict[str, int]:
    denominator = sum(counts.values())
    if total < 1 or denominator < 1 or any(v < 0 for v in counts.values()):
        raise ValueError("Invalid sample size or stratum counts")
    shares = {key: Fraction(total * value, denominator) for key, value in counts.items()}
    quotas = {key: share.numerator // share.denominator for key, share in shares.items()}
    order = sorted(counts, key=lambda key: (-(shares[key] - quotas[key]), key))
    for key in order[:total - sum(quotas.values())]:
        quotas[key] += 1
    return quotas


def candidate_pool(contracts: list[dict], source: str, source_hash: str) -> list[dict[str, str]]:
    rows = []
    identities = set()
    for source_line, record in enumerate(contracts, 1):
        if record.get("language") != "zh":
            continue
        if record.get("document_status") != "public_template" or record["type"] not in STRATA:
            raise ValueError("Only approved Chinese public templates are allowed")
        if record["record_id"] in identities:
            raise ValueError("Duplicate source record_id")
        identities.add(record["record_id"])
        for index, clause in enumerate(extract_record(record)):
            row = dict.fromkeys(COLUMNS, "")
            row.update(record_id=record["record_id"], contract_id=record["contract_id"],
                       source_dataset=record["source"]["dataset"], clause_index=str(index),
                       clause_text=clause["text"])
            row["notes"] = json.dumps({
                "role": "unlabelled_candidate", "source_path": source, "source_sha256": source_hash,
                "source_line": source_line, "source_contract_type_stratum": record["type"],
                "document_status": record["document_status"], "title": record["title"],
                "source_url": record["source"].get("upstream_url"),
                "license": record["source"].get("license"),
                "original_text_sha256": text_sha256(record["text"]),
                "clause_text_sha256": text_sha256(clause["text"]),
                "start_offset": clause["start_offset"], "end_offset": clause["end_offset"],
                "segmentation_method": clause["segmentation_method"],
                "boundary_human_confirmed": False, "family_split_status": "pending_family_freeze",
            }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            rows.append(row)
    return rows


def sample_rows(pool: list[dict[str, str]], quotas: dict[str, int], seed: str) -> list[dict[str, str]]:
    chosen, seen = [], set()
    for stratum in STRATA:
        candidates = [row for row in pool if json.loads(row["notes"])["source_contract_type_stratum"] == stratum]
        candidates.sort(key=lambda row: text_sha256(f"{seed}|{stratum}|{row['record_id']}|{row['clause_index']}"))
        selected = []
        for row in candidates:
            digest = text_sha256(row["clause_text"])
            if digest not in seen:
                selected.append(row)
                seen.add(digest)
            if len(selected) == quotas[stratum]:
                break
        if len(selected) != quotas[stratum]:
            raise ValueError(f"Insufficient unique candidates for {stratum}: {len(selected)}/{quotas[stratum]}")
        chosen.extend(selected)
    return chosen


def validate_rows(rows: list[dict[str, str]], contracts: list[dict], source_hash: str) -> dict:
    source = {r["record_id"]: r for r in contracts if r.get("language") == "zh"}
    seen_identities, seen_text = set(), set()
    strata = Counter()
    extracted = {}
    for row in rows:
        if set(row) != set(COLUMNS) or any(row[key] != "" for key in EMPTY_COLUMNS):
            raise ValueError("Candidate must have exactly 30 columns and all human/gold/split fields blank")
        record = source.get(row["record_id"])
        if record is None or row["contract_id"] != record["contract_id"]:
            raise ValueError("Unknown or inconsistent source identity")
        if row["source_dataset"] != record["source"]["dataset"]:
            raise ValueError("Source dataset mismatch")
        index = int(row["clause_index"])
        identity = (row["record_id"], index)
        digest = text_sha256(row["clause_text"])
        if identity in seen_identities or digest in seen_text:
            raise ValueError("Duplicate candidate identity or exact original clause text")
        seen_identities.add(identity)
        seen_text.add(digest)
        note = json.loads(row["notes"])
        if row["record_id"] not in extracted:
            extracted[row["record_id"]] = extract_record(record)
        clauses = extracted[row["record_id"]]
        if not 0 <= index < len(clauses):
            raise ValueError("Invalid original clause index")
        expected = clauses[index]
        start, end = note["start_offset"], note["end_offset"]
        if (start != expected["start_offset"] or end != expected["end_offset"]
                or record["text"][start:end] != row["clause_text"] or expected["text"] != row["clause_text"]):
            raise ValueError("Candidate offsets/text do not match original extraction")
        if (note["source_sha256"] != source_hash or note["original_text_sha256"] != text_sha256(record["text"])
                or note["clause_text_sha256"] != digest or note["source_contract_type_stratum"] != record["type"]
                or note["boundary_human_confirmed"] is not False or note["role"] != "unlabelled_candidate"
                or note["family_split_status"] != "pending_family_freeze"):
            raise ValueError("Candidate provenance mismatch or fabricated confirmation")
        strata[note["source_contract_type_stratum"]] += 1
    return {"rows": len(rows), "columns": len(COLUMNS), "strata": dict(strata),
            "exact_source_offsets": True, "duplicate_identities": 0, "duplicate_clause_texts": 0,
            "human_fields_all_blank": True, "split_all_blank": True, "is_gold_standard": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    boundaries = commands.add_parser("boundaries", help="Only regenerate missing machine boundary evidence")
    boundaries.add_argument("--sources", nargs=2, type=Path, required=True)
    boundaries.add_argument("--output", type=Path, required=True)
    sample = commands.add_parser("sample", help="Export 240 unlabelled candidates and three real format rows")
    sample.add_argument("--contracts", type=Path, default=ROOT / "data/processed/contracts.jsonl")
    sample.add_argument("--boundaries", type=Path, required=True)
    sample.add_argument("--output", type=Path, required=True)
    sample.add_argument("--template", type=Path, required=True)
    sample.add_argument("--manifest", type=Path, required=True)
    sample.add_argument("--seed", default="20261029")
    check = commands.add_parser("validate", help="Validate unlabelled candidate CSV, not human annotations")
    check.add_argument("--contracts", type=Path, default=ROOT / "data/processed/contracts.jsonl")
    check.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "boundaries":
            output = output_path(args.output)
            sources = [p.resolve() for p in args.sources]
            if any(not p.is_relative_to(ROOT / "data/raw/chinese_contracts") for p in sources):
                raise ValueError("Boundary inputs must be original Chinese source records")
            payload = boundary_evidence(sources)
            if len(set(sources)) != 2 or payload["summary"]["source_records"] != 60:
                raise ValueError("Expected two distinct original source files with 60 records")
            write_json_new(output, payload)
            print(json.dumps({"output": relative(output), **payload["summary"],
                              "source_files_unchanged": True, "boundary_human_confirmed": False}, ensure_ascii=False))
        else:
            source_path = args.contracts.resolve()
            if source_path != ROOT / "data/processed/contracts.jsonl":
                raise ValueError("Use the existing processed/contracts.jsonl only")
            source_hash = sha256_bytes(source_path.read_bytes())
            contracts = read_jsonl(source_path)
            if args.command == "validate":
                with args.csv.open(encoding="utf-8-sig", newline="") as stream:
                    reader = csv.DictReader(stream)
                    if reader.fieldnames != COLUMNS:
                        raise ValueError("CSV header must exactly match the 30-column contract")
                    result = validate_rows(list(reader), contracts, source_hash)
                print(json.dumps(result, ensure_ascii=False))
                return 0
            targets = [output_path(p) for p in (args.output, args.template, args.manifest)]
            if len(set(targets)) != 3:
                raise ValueError("Output paths must be distinct")
            evidence = json.loads(args.boundaries.read_text(encoding="utf-8"))
            evidence_ids = {r["record_id"]: r["original_text_sha256"] for r in evidence["records"]}
            chinese = [r for r in contracts if r.get("language") == "zh"]
            counts = Counter(r["type"] for r in chinese)
            if dict(counts) != APPROVED_COUNTS:
                raise ValueError("Processed Chinese distribution differs from approved counts")
            if any(evidence_ids.get(r["record_id"]) != text_sha256(r["text"]) for r in chinese):
                raise ValueError("Processed Chinese text differs from original boundary evidence")
            quotas = largest_remainder(APPROVED_COUNTS, 240)
            if quotas != APPROVED_QUOTAS:
                raise ValueError("Largest-remainder quotas differ from user approval")
            pool = candidate_pool(contracts, relative(source_path), source_hash)
            chosen = sample_rows(pool, quotas, args.seed)
            result = validate_rows(chosen, contracts, source_hash)
            if sha256_bytes(source_path.read_bytes()) != source_hash:
                raise ValueError("Processed source changed during read-only sampling")
            template = [next(row for row in chosen if json.loads(row["notes"])["source_contract_type_stratum"] == k)
                        for k in STRATA[:3]]
            write_csv_new(targets[0], chosen)
            write_csv_new(targets[1], template)
            manifest = {"created_at_utc": datetime.now(timezone.utc).isoformat(),
                        "seed": args.seed, "sampling": "SHA256(seed|stratum|record_id|clause_index) ascending; exact-text unique globally",
                        "stratum_order": list(STRATA), "source_contract_counts": dict(counts), "quotas": quotas,
                        "source_path": relative(source_path), "source_sha256": source_hash,
                        "boundary_evidence_path": relative(args.boundaries),
                        "boundary_evidence_sha256": sha256_bytes(args.boundaries.read_bytes()),
                        "pool_clauses": len(pool), "pool_by_stratum": dict(Counter(json.loads(r["notes"])["source_contract_type_stratum"] for r in pool)),
                        "pool_exact_unique_texts": len({text_sha256(r["clause_text"]) for r in pool}),
                        "selected_contracts": len({r["record_id"] for r in chosen}),
                        "outputs": {relative(p): sha256_bytes(p.read_bytes()) for p in targets[:2]},
                        "validation": result, "source_files_unchanged": True}
            write_json_new(targets[2], manifest)
            print(json.dumps({"outputs": [relative(p) for p in targets], **manifest}, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, OSError) as error:
        print(json.dumps({"status": "error", "error_type": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
