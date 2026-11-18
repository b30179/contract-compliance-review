"""Replay W45 v2 pairs against the owner's immutable direction recordings."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import chdir
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.services.direction import FIELDS, DirectionConfig, canonical, digest

EVIDENCE = ROOT / "docs/reports/evidence/W45"
OUTPUT = EVIDENCE / "task3"
PAIRS = EVIDENCE / "paired_inputs_v2.json"
CACHE = ROOT / ".runtime/w45/recorded-direction-cache"
PASS_1 = "w45_replay_pass1.json"
PASS_2 = "w45_replay_pass2.json"
CHECKS = "w45_replay_checks.json"
RECORDED = "recorded_provider_response"


def cache_inventory():
    inventory = {}
    for path in sorted(CACHE.glob("*.json")):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Unexpected cache path: {path.name}")
        data = path.read_bytes()
        entry = json.loads(data)
        if entry.get("origin") != RECORDED:
            raise ValueError(f"Unexpected cache origin: {path.name}")
        model = entry["provider_response"].get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError(f"Missing provider_response.model: {path.name}")
        inventory[path.name] = {"sha256": digest(data), "origin": RECORDED, "model": model}
    if not inventory:
        raise ValueError("No recorded_provider_response entries in the W45 cache.")
    return inventory


def is_recorded(provenance):
    return (
        provenance.get("status") == "cached"
        and provenance.get("origin") == RECORDED
        and provenance.get("is_real_model_response") is True
    )


def replay_summary(replay, inventory):
    total_pairs = 0
    recorded_pairs = 0
    recorded_keys = set()
    reasons = Counter()
    statuses = Counter()
    determinate = Counter()
    recorded_determinate = Counter()
    for case in replay["cases"]:
        for item, provenance in zip(case["items"], case["provenance"], strict=True):
            total_pairs += 1
            status = provenance["status"]
            statuses[status] += 1
            recorded = is_recorded(provenance)
            if recorded:
                name = provenance["cache_key"] + ".json"
                entry = inventory.get(name)
                if (entry is None or entry["sha256"] != provenance["cache_sha256"]
                        or entry["model"] != provenance["model"]):
                    raise ValueError("Replay provenance does not match the read-only cache inventory.")
                recorded_keys.add(name)
                recorded_pairs += 1
            elif status == "fallback":
                reasons[provenance["reason"]] += 1
            for field in FIELDS:
                if item[field] != "不确定":
                    if not recorded:
                        raise ValueError("A determinate decision lacks recorded-response provenance.")
                    determinate[field] += 1
                    recorded_determinate[field] += 1
    return {
        "total_pairs": total_pairs,
        "recorded_pairs": recorded_pairs,
        "recorded_entries": len(inventory),
        "distinct_recorded_entries_used": len(recorded_keys),
        "unused_recordings": sorted(inventory.keys() - recorded_keys),
        "pair_status_counts": dict(statuses),
        "fallback": statuses["fallback"],
        "fallback_reasons": dict(reasons),
        "cache_binding_mismatch": reasons["cache_binding_mismatch"],
        "cache_miss": reasons["cache_miss"],
        "actual_model_pending": reasons["actual_model_pending"],
        "determinate": {
            field: {
                "all": {
                    "count": determinate[field], "denominator": total_pairs,
                    "rate": determinate[field] / total_pairs if total_pairs else None,
                },
                "recorded": {
                    "count": recorded_determinate[field], "denominator": recorded_pairs,
                    "rate": recorded_determinate[field] / recorded_pairs if recorded_pairs else None,
                },
            }
            for field in FIELDS
        },
    }


def run_directory(path):
    path = Path(path).resolve()
    if path == EVIDENCE or not path.is_relative_to(EVIDENCE):
        raise ValueError("Select a run subdirectory of the W45 evidence directory.")
    return path


def replay(output=OUTPUT):
    output = run_directory(output)
    pass_1, pass_2 = output / PASS_1, output / PASS_2
    input_bytes = PAIRS.read_bytes()
    input_sha = digest(input_bytes)
    pin = json.loads((EVIDENCE / "pairs_receipt.json").read_bytes())
    rows = json.loads(input_bytes)
    if input_sha != pin["output"]["sha256"] or len(rows) != pin["sample_count"]:
        raise ValueError("The pairs v2 input differs from its W45 receipt.")
    inventory = cache_inventory()
    models = {entry["model"] for entry in inventory.values()}
    if len(models) != 1:
        raise ValueError("W45 replay requires recordings for exactly one actual model.")
    (model,) = models
    config = DirectionConfig(model=model, model_alias=model, temperature=0.0, cache_root=CACHE)
    # The frozen bench imports settings for its retrieval entry points.
    # This entry point evaluates supplied rows and keeps .env out of import discovery.
    with tempfile.TemporaryDirectory(prefix="w45-replay-import-") as clean, chdir(clean):
        from scripts.w32_direction_bench import evaluate_rows, no_network

        with no_network() as network:
            first = evaluate_rows(rows, config)
            second = evaluate_rows(rows, config)

    hashes = {name: item["sha256"] for name, item in inventory.items()}
    if cache_inventory() != inventory or digest(PAIRS.read_bytes()) != input_sha:
        raise ValueError("Replay inputs changed during verification.")
    for result in (first, second):
        if result["cache_inventory"] != hashes:
            raise ValueError("The frozen evaluator observed a different cache inventory.")
        # The W32 wrapper reports a historical default in these summary fields.
        result.update(model=model, actual_model=model, status="offline_recorded_replay",
                      paired_inputs_sha256=input_sha)

    one, two = canonical(first), canonical(second)
    summary = replay_summary(first, inventory)
    checks = {
        "actual_model": model, "model_alias": config.model_alias, "temperature": config.temperature,
        "model_source": "provider_response.model",
        "prompt_version": first["prompt_version"], "prompt_sha256": first["prompt_sha256"],
        "paired_inputs": PAIRS.relative_to(ROOT).as_posix(), "paired_inputs_sha256": input_sha,
        "sample_count": len(rows), "cache_root": CACHE.relative_to(ROOT).as_posix(),
        "cache_inventory": inventory,
        "pass_1": {"path": pass_1.relative_to(ROOT).as_posix(), "sha256": digest(one)},
        "pass_2": {"path": pass_2.relative_to(ROOT).as_posix(), "sha256": digest(two)},
        "replay_bytes_equal": one == two, "schema_errors": len(first["schema_errors"]),
        "provider_response_calls": first["provider_response_calls"] + second["provider_response_calls"],
        **network, **summary,
    }
    checks["passed"] = (
        checks["replay_bytes_equal"] and checks["schema_errors"] == 0
        and first["rule_outputs_unchanged"] and first["location_outputs_unchanged"]
        and summary["total_pairs"] == pin["pair_count"] and not summary["unused_recordings"]
        and summary["recorded_pairs"] > 0
        and summary["recorded_pairs"] + summary["cache_miss"] == summary["total_pairs"]
        and summary["fallback"] == first["fallback_count"] == summary["cache_miss"]
        and checks["cache_binding_mismatch"] == checks["actual_model_pending"] == 0
        and checks["provider_response_calls"] == checks["external_requests"] == checks["blocked_external_attempts"] == 0
    )
    return {pass_1: one, pass_2: two, output / CHECKS: canonical(checks)}, checks


def write_or_verify(artifacts, verify):
    (output,) = {path.parent for path in artifacts}
    if run_directory(output) != output:
        raise ValueError("W45 output directory must not be redirected.")
    if verify:
        for path, data in artifacts.items():
            if path.read_bytes() != data:
                raise ValueError(f"Recomputed bytes differ from {path.name}.")
        return
    if any(path.exists() for path in artifacts):
        raise FileExistsError("Task 3 results already exist. Use --verify to compare.")
    output.mkdir(parents=True, exist_ok=True)
    for path, data in artifacts.items():
        with path.open("xb") as stream:
            stream.write(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUTPUT, help="Run subdirectory under the W45 evidence directory.")
    parser.add_argument("--verify", action="store_true", help="Recompute and compare with the saved bytes.")
    args = parser.parse_args(argv)
    artifacts, checks = replay(args.out_dir)
    write_or_verify(artifacts, args.verify)
    print(json.dumps({name: checks[name] for name in (
        "actual_model", "total_pairs", "recorded_pairs", "cache_miss", "cache_binding_mismatch",
        "fallback", "actual_model_pending", "replay_bytes_equal", "blocked_external_attempts", "passed",
    )}, ensure_ascii=False))
    return 0 if checks["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
