"""Measure W47 offline from the fixed W45 pairs, cache, and owner exports."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import w45_direction_eval as w45
from src.services.direction import (
    FIELDS, PROMPT_VERSION, SYSTEM_PROMPT, DirectionError, EvidenceRejection, Pair,
    canonical, digest, validate_raw_with_match,
)
from src.services.llm import AdviceValidationError, _strict_json

EVIDENCE = ROOT / "docs/reports/evidence/W47"
HUMAN_CSV = ROOT / "docs/labels/direction_merged_with_human.csv"
DEFAULT_EXPORTS = Path("D:/Yuki/logs/direction_capture")
DEFAULT_QUIZ = Path("D:/Yuki/projects/方向判断代词指代人工小测-2026-11-18.md")
MATCHES = ("strict", "normalized", "truncated", "rejected")
REASONS = ("empty", "not_substring", "from_candidate_law", "whitespace_variant",
           "truncated_prefix", "truncated_suffix", "other")
QUESTIONS = (
    ("A-caixin-008-00", "china-law:1983", "我们", "我们不承担给付各项保险金的责任"),
    ("D-025", "china-law:1957", "您", "您可以在此期间提出解除本合同"),
    ("D-030", "china-law:1977", "我们", "我们仍会承担保险责任"),
    ("D-027", "china-law:1990", "我们", "由我们退还的那部分金额"),
)


def rate(count, denominator):
    return {"count": count, "denominator": denominator,
            "rate": count / denominator if denominator else None}


def match_counts(results):
    matches = Counter(proof["evidence_match"] for _, proof in results)
    reasons = Counter(proof["rejection_reason"] for _, proof in results
                      if proof["evidence_match"] == "rejected")
    return {
        "evidence_match": {kind: matches[kind] for kind in MATCHES},
        "rejection_reason": {reason: reasons[reason] for reason in REASONS},
    }


def population(results):
    recorded = [(item, proof) for item, proof in results if w45.is_recorded(proof)]
    misses = sum(proof.get("reason") == "cache_miss" for _, proof in results)
    counts = match_counts(results)
    rejected = counts["evidence_match"]["rejected"]
    if len(results) != len(recorded) + misses + rejected:
        raise ValueError("The replay contains an unaccounted status.")
    eligible = len(results) - rejected
    fields = {}
    for field in FIELDS:
        unsure = sum(item[field] == "不确定" for item, _ in recorded)
        fields[field] = {
            "determinate": rate(len(recorded) - unsure, eligible),
            "uncertain": rate(unsure + misses, eligible),
            "model_refusal": rate(unsure, len(recorded)),
            "cache_miss_uncertain": misses,
            "accuracy": None,
        }
    return {
        "denominator": len(results), "eligible_excluding_rejected": eligible,
        "recorded": len(recorded), "cache_miss": misses, "rejected": rate(rejected, len(results)),
        "recorded_empty_evidence": sum(not item["evidence"] for item, _ in recorded),
        "model_all_fields_uncertain": rate(
            sum(all(item[field] == "不确定" for field in FIELDS) for item, _ in recorded), len(recorded),
        ),
        **counts, "fields": fields,
    }


def replay_populations(cases, checks):
    all_pairs, hits, unique, changed = [], [], {}, []
    for sample, record, item, proof in cases:
        all_pairs.append((item, proof))
        if not w45.is_recorded(proof):
            continue
        hits.append((item, proof))
        key = proof["cache_key"]
        label = (item["evidence"], *(item[field] for field in FIELDS), proof["evidence_match"])
        prior = unique.setdefault(key, (item, proof, label))
        if label != prior[2]:
            raise ValueError("One recording returned different annotations.")
        if proof["evidence_match"] in ("normalized", "truncated"):
            changed.append({"sample_id": sample, "record_id": record, "cache_key": key,
                            "old_match": "rejected", "new_match": proof["evidence_match"]})
    if len(unique) != checks["recorded_entries"]:
        raise ValueError("The deduplicated denominator does not match the physical recordings.")
    return {
        "all_candidate_pairs": population(all_pairs),
        "recorded_candidate_pairs": population(hits),
        "distinct_recorded_files": population([(item, proof) for item, proof, _ in unique.values()]),
    }, changed


def pronoun_comparison(cases, quiz_path):
    source = HUMAN_CSV.read_bytes()
    quiz = quiz_path.read_bytes()
    quiz_text = quiz.decode("utf-8")
    with HUMAN_CSV.open(encoding="utf-8-sig", newline="") as stream:
        human = {(row["sample_id"], row["candidate_record_id"]): row
                 for row in csv.DictReader(stream) if row["human_obligor"]}
    rows = {row["id"]: row["review"]["rule_result"] for row in json.loads(w45.PAIRS.read_bytes())}
    results = {(sample, record): (item, proof) for sample, record, item, proof in cases}
    if set(human) != {(sample, record) for sample, record, _, _ in QUESTIONS}:
        raise ValueError("The human labels no longer cover the four pinned pronoun questions.")
    compared = []
    for number, (sample, record, pronoun, anchor) in enumerate(QUESTIONS, 1):
        label, state = human[sample, record], rows[sample]
        question = quiz_text.split(f"**Q{number}**", 1)[1].split("\n\n", 1)[0]
        if (label["human_label_source"] != "owner_pronoun_task_2026-11-18"
                or label["human_direction"] or label["human_condition"]
                or state["parties_source"] != "document"
                or anchor not in "".join(question.split()) or anchor not in "".join(state["text"].split())):
            raise ValueError("The quiz, human label, and frozen clause do not agree on the comparison scope.")
        item, proof = results[sample, record]
        answer = label["human_obligor"]
        resolved = state["parties"].get(pronoun)
        compared.append({
            "question": number, "sample_id": sample, "record_id": record, "pronoun": pronoun,
            "human_referent": answer, "parties_referent": resolved, "parties_agreed": resolved == answer,
            "model_whole_clause_obligor": item["obligor"] if w45.is_recorded(proof) else None,
        })
    with_model = [row for row in compared if row["model_whole_clause_obligor"] is not None]
    equal = sum(row["model_whole_clause_obligor"] == row["human_referent"] for row in with_model)
    return {
        "human_reviewed": len(compared), "human_csv_sha256": digest(source), "quiz_sha256": digest(quiz),
        "parties_source": "W45 frozen pairs, explicit document definitions",
        "pronoun_resolution_agreement": rate(sum(row["parties_agreed"] for row in compared), len(compared)),
        "whole_clause_obligor_cross_task": {
            "same_task": False, "compared": len(with_model), "equal_labels": equal,
            "different_labels": len(with_model) - equal, "accuracy": None,
        },
        "rows": compared,
    }


def read_json_lines(data):
    return [json.loads(line) for line in data.splitlines() if line.strip()]


def identity(row):
    return row["sample_id"], row["record_id"]


def classify_owner_attempt(root, ledger, manifest_row, requests):
    sample, record = identity(ledger)
    request = manifest_row["request_body"]
    request_sha = digest(canonical(request))
    if (request_sha != manifest_row["request_body_sha256"]
            or (sample, record, request_sha) not in requests
            or request["messages"][0]["content"] != SYSTEM_PROMPT):
        raise ValueError("The owner attempt does not bind to a frozen W45 request.")
    body = json.loads(request["messages"][1]["content"])
    text = body["clause"]["text"]
    candidate = {**body["candidate"], "candidate_only": True}
    pair = Pair(0, text, 0, len(text), candidate, body.get("parties", {}))
    if pair.clause_sha256 != manifest_row["clause_sha256"] or pair.candidate["record_id"] != record:
        raise ValueError("The owner manifest has a different clause or candidate.")
    basename = f'{sample}__{record.replace(":", "_")}.json'
    if Path(basename).name != basename or "\\" in basename:
        raise ValueError("Invalid owner capture identity.")
    status = ledger["status"]
    if status not in {"recorded", "invalid_response"}:
        raise ValueError(f"Owner ledger status has no raw-response comparison: {status}")
    category = "captures" if status == "recorded" else "failures"
    data = (root / category / basename).read_bytes()
    capture = json.loads(data)
    if identity(capture) != (sample, record):
        raise ValueError("Owner capture and ledger identities differ.")
    if status == "recorded":
        payload = capture["response"]
        if (capture["origin"] != w45.RECORDED or payload["model"] != ledger["model"]
                or capture["request_body"] != request or capture["request_body_sha256"] != request_sha
                or ledger["request_body_sha256"] != request_sha):
            raise ValueError("Owner capture and ledger request bindings differ.")
        _, match = validate_raw_with_match(_strict_json(payload["choices"][0]["message"]["content"]), pair)
    else:
        if capture["raw_content"] != ledger["raw_content"] or capture["failure_code"] != ledger["failure_code"]:
            raise ValueError("Owner failure payload and ledger differ.")
        try:
            _, match = validate_raw_with_match(_strict_json(capture["raw_content"]), pair)
        except EvidenceRejection as error:
            match = error.match
        except (DirectionError, AdviceValidationError):
            return {"sample_id": sample, "record_id": record, "old_status": status,
                    "old_failure_code": ledger["failure_code"], "evidence_match": "rejected",
                    "rejection_reason": "other", "response_file_sha256": digest(data)}
    return {
        "sample_id": sample, "record_id": record, "old_status": status,
        "old_failure_code": ledger.get("failure_code"), "evidence_match": match.kind,
        "rejection_reason": match.rejection_reason, "response_file_sha256": digest(data),
    }


def attempt_summary(ledger, rows):
    costs = sum(Decimal(str(row["cost_cny"])) for row in ledger)
    old_failures = sum(row["old_status"] != "recorded" for row in rows)
    counts = match_counts([(None, row) for row in rows])
    recovered = sum(row["old_status"] != "recorded" and row["evidence_match"] in {"normalized", "truncated"}
                    for row in rows)
    return {
        "attempts": len(ledger), "cost_cny": float(costs),
        "legacy_recorded": len(ledger) - old_failures, "legacy_discarded": rate(old_failures, len(ledger)),
        "strict_accepted": counts["evidence_match"]["strict"],
        "three_tier_accepted": len(ledger) - counts["evidence_match"]["rejected"],
        "rescued": rate(recovered, old_failures), **counts,
    }


def owner_batches(export_root, cases):
    legacy_data = (export_root / "w45/ledger.jsonl").read_bytes()
    legacy = read_json_lines(legacy_data)
    failed = [row for row in legacy if row["status"] != "recorded"]
    root = export_root / "w47"
    ledger_data = (root / "ledger.jsonl").read_bytes()
    manifest_data = (root / "manifest.jsonl").read_bytes()
    ledger = read_json_lines(ledger_data)
    manifest = {identity(row): row for row in read_json_lines(manifest_data)}
    requests = {(sample, record, proof["request_body_sha256"]) for sample, record, _, proof in cases}
    rows = [classify_owner_attempt(root, row, manifest[identity(row)], requests) for row in ledger]
    return {
        "w45_historical_ledger": {
            "sha256": digest(legacy_data), "attempts": len(legacy), "recorded": len(legacy) - len(failed),
            "discarded": rate(len(failed), len(legacy)),
            "failure_codes": dict(Counter(row["failure_code"] for row in failed)),
            "failed_rows_with_raw_content": sum(bool(row.get("raw_content")) for row in failed),
            "mean_cost_cny": float(sum(Decimal(str(row["cost_cny"])) for row in legacy) / len(legacy)),
        },
        "w47_export": {
            "ledger_sha256": digest(ledger_data), "manifest_sha256": digest(manifest_data),
            "initial_eight": attempt_summary(ledger[:8], rows[:8]),
            "complete_export": attempt_summary(ledger, rows), "attempt_rows": rows,
            "recorded_actual_models": sorted({row["model"] for row in ledger if row["status"] == "recorded"}),
            "authorized_attempt_limit": 10, "authorized_cost_limit_cny": 0.15,
        },
    }


def build_metrics(export_root, quiz_path):
    artifacts, checks = w45.replay()
    if not checks["passed"]:
        raise ValueError("The frozen W45 replay did not pass.")
    result = json.loads(next(data for path, data in artifacts.items() if path.name == w45.PASS_1))
    cases = [(case["id"], item["record_id"], item, proof) for case in result["cases"]
             for item, proof in zip(case["items"], case["provenance"], strict=True)]
    populations, changed = replay_populations(cases, checks)
    return {
        "prompt_version": PROMPT_VERSION, "prompt_sha256": digest(SYSTEM_PROMPT),
        "actual_model": checks["actual_model"], "paired_inputs_sha256": checks["paired_inputs_sha256"],
        "external_requests": checks["external_requests"],
        "provider_response_calls": checks["provider_response_calls"],
        "blocked_external_attempts": checks["blocked_external_attempts"],
        "codex_new_cost_cny": 0,
        "replay": {
            "passed": checks["passed"], "pass_1_sha256": checks["pass_1"]["sha256"],
            "pass_2_sha256": checks["pass_2"]["sha256"], "bytes_equal": checks["replay_bytes_equal"],
            "cache_binding_mismatch": checks["cache_binding_mismatch"],
            "actual_model_pending": checks["actual_model_pending"], "schema_errors": checks["schema_errors"],
        },
        "populations": populations, "changed_replay_classifications": changed,
        "human_comparison": pronoun_comparison(cases, quiz_path),
        "owner_recording": owner_batches(export_root, cases),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-root", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument("--pronoun-quiz", type=Path, default=DEFAULT_QUIZ)
    parser.add_argument("--output", type=Path, default=EVIDENCE / "direction_metrics.json")
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(EVIDENCE) or output.suffix != ".json":
        parser.error("Use a JSON file under docs/reports/evidence/W47.")
    metrics = build_metrics(args.export_root, args.pronoun_quiz)
    data = (json.dumps(metrics, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if output.exists():
        if output.read_bytes() != data:
            raise ValueError("The existing receipt differs. Select a fresh W47 output file.")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            stream.write(data)
    print(json.dumps({"output": str(output), "sha256": digest(data),
                      "denominators": {key: value["denominator"] for key, value in metrics["populations"].items()},
                      "external_requests": metrics["external_requests"],
                      "provider_response_calls": metrics["provider_response_calls"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
