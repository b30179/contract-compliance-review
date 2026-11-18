"""Evaluate W45 replay with an explicitly sourced human adjudication table."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w37_direction_human_eval import (
    ADJUDICATED_MAP, DOMAINS, HUMAN_MAP, KEY_COLUMNS, R1_MAP, R2_MAP, UNCERTAIN, key_from_row, model_index,
)
from scripts.w45_direction_eval import CHECKS, OUTPUT, PAIRS, PASS_1, is_recorded, run_directory, write_or_verify
from src.services.direction import FIELDS, canonical, digest

SAMPLES = ROOT / "docs/reports/evidence/W32/direction_20261113_r3/samples.json"
LABELS = ROOT / "docs/labels"
MERGED_MODELS = LABELS / "direction_merged_r1_r2.csv"
MERGED_HUMAN = LABELS / "direction_merged_with_human.csv"
RESULT = "w45_human_eval.json"
MATRICES = "w45_confusion_matrices.json"


def label_table(path, mappings, predictions, *, human_source=False):
    payload = path.read_bytes()
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
    columns = reader.fieldnames or []
    human_columns = ADJUDICATED_MAP
    if human_source and set(HUMAN_MAP.values()).intersection(columns):
        # Actual human answers may accompany the unchanged dual-model merge columns.
        human_columns = HUMAN_MAP
        mappings = (*mappings, human_columns)
    required = set(KEY_COLUMNS) | {column for mapping in mappings for column in mapping.values()}
    if len(set(columns)) != len(columns) or not required <= set(columns):
        raise ValueError(f"{path.name}: missing or duplicate label columns")
    values = {}
    for row in reader:
        key = key_from_row(row)
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{path.name}:{reader.line_num}: wrong column count")
        if key in values or len(predictions.get(key, [])) != 1:
            raise ValueError(f"{path.name}:{reader.line_num}: label does not bind uniquely")
        candidate = predictions[key][0]
        for field, expected in {
            "dataset": candidate["dataset"], "clause_text": candidate["clause_text"],
            "law_title": candidate["item"]["law_title"], "article_number": candidate["item"]["article_number"],
        }.items():
            if field in row and row[field] != expected:
                raise ValueError(f"{path.name}:{reader.line_num}: {field} differs from the frozen pair")
        for mapping in mappings:
            for field, column in mapping.items():
                row[column] = row[column].strip()
                if row[column] and row[column] not in DOMAINS[field]:
                    raise ValueError(f"{path.name}:{reader.line_num}: {column} is outside the field enum")
        values[key] = row
    source = {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(payload), "rows": len(values)}
    if human_source:
        source["human_columns"] = human_columns
    return values, source


def agreement_audit(rows):
    result = {}
    for field in FIELDS:
        r1, r2, merged = R1_MAP[field], R2_MAP[field], ADJUDICATED_MAP[field]
        both = same = auto_matches = 0
        for row in rows.values():
            a, b = row[r1], row[r2]
            both += bool(a and b)
            same += bool(a and b and a == b)
            if a == b:
                auto = a
            elif a == UNCERTAIN and b:
                auto = b
            elif b == UNCERTAIN and a:
                auto = a
            else:
                auto = ""
            auto_matches += auto == row[merged]
        result[field] = {
            "matches": same, "denominator": both, "agreement": same / both if both else None,
            "adjudicated_nonempty": sum(bool(row[merged]) for row in rows.values()),
            "rows_explained_by_model_merge": auto_matches,
        }
    return result


def compare_human(rows, predictions, recorded_keys, human_columns=ADJUDICATED_MAP):
    metrics, matrices = {}, {}
    for field, column in human_columns.items():
        domain = DOMAINS[field]
        all_matrix = {value: dict.fromkeys(domain, 0) for value in domain}
        recorded_matrix = {value: dict.fromkeys(domain, 0) for value in domain}
        judged = correct = recorded_judged = recorded_correct = 0
        for key, row in rows.items():
            truth = row[column]
            if not truth:
                continue
            prediction = predictions[key][0]["item"][field]
            judged += 1
            correct += truth == prediction
            all_matrix[truth][prediction] += 1
            if key in recorded_keys:
                recorded_judged += 1
                recorded_correct += truth == prediction
                recorded_matrix[truth][prediction] += 1
        metrics[field] = {
            "judged_pairs": judged, "correct_pairs": correct,
            "human_labelled_fallbacks": judged - recorded_judged,
            "accuracy": correct / judged if judged else None,
            "accuracy_status": "measured" if judged else "pending_human_labels",
            "recorded_only": {
                "judged_pairs": recorded_judged, "correct_pairs": recorded_correct,
                "accuracy": recorded_correct / recorded_judged if recorded_judged else None,
                "accuracy_status": ("measured" if recorded_judged
                                    else "pending_recorded_human_overlap" if judged
                                    else "pending_human_labels"),
            },
        }
        matrices[field] = {
            "enum_values": list(domain), "all_replay_pairs": all_matrix, "recorded_only": recorded_matrix,
        }
    return metrics, matrices


def evaluate(output=OUTPUT):
    output = run_directory(output)
    replay_bytes = (output / PASS_1).read_bytes()
    checks_bytes = (output / CHECKS).read_bytes()
    replay_checks = json.loads(checks_bytes)
    inputs = PAIRS.read_bytes()
    if (not replay_checks["passed"] or digest(replay_bytes) != replay_checks["pass_1"]["sha256"]
            or digest(inputs) != replay_checks["paired_inputs_sha256"]):
        raise ValueError("Human evaluation requires the verified W45 replay and its bound inputs.")
    replay = json.loads(replay_bytes)
    samples = SAMPLES.read_bytes()
    _, predictions, _ = model_index(json.loads(samples), json.loads(inputs), replay)
    recorded_keys = {
        (case["id"], item["clause_index"], item["record_id"])
        for case in replay["cases"]
        for item, meta in zip(case["items"], case["provenance"], strict=True)
        if is_recorded(meta)
    }
    model_rows, model_source = label_table(MERGED_MODELS, (R1_MAP, R2_MAP, ADJUDICATED_MAP), predictions)
    agreement = agreement_audit(model_rows)
    human_present = MERGED_HUMAN.is_file()
    human_columns = ADJUDICATED_MAP
    if human_present:
        selected, selected_source = label_table(MERGED_HUMAN, (ADJUDICATED_MAP,), predictions, human_source=True)
        human_columns = selected_source["human_columns"]
        human_rows = {key: row for key, row in selected.items() if any(row[c] for c in human_columns.values())}
    else:
        selected, selected_source = model_rows, model_source
        human_rows = {}

    prefill_nonempty = {f: sum(bool(row[c]) for row in selected.values()) for f, c in ADJUDICATED_MAP.items()}
    human_reviewed = len(human_rows)
    if len(recorded_keys) != replay_checks["recorded_pairs"]:
        raise ValueError("Recorded predictions do not have unique label join keys.")
    metrics, matrices = compare_human(human_rows, predictions, recorded_keys, human_columns)
    accuracy_status = "measured" if human_reviewed else "pending_human_labels"
    result = {
        "human_reviewed": human_reviewed,
        "accuracy": {field: row["accuracy"] for field, row in metrics.items()} if human_reviewed else None,
        "accuracy_status": accuracy_status, "fields": metrics,
        "agreement": agreement, "agreement_source": model_source,
        **{f"agreement_{field}": row["agreement"] for field, row in agreement.items()},
        "selected_label_source": selected_source, "human_adjudication_file_present": human_present,
        "selected_adjudicated_nonempty": prefill_nonempty,
        "recorded_model_pairs": len(recorded_keys), "all_replay_pairs": replay_checks["total_pairs"],
        "actual_model": replay_checks["actual_model"], "provider_response_calls": 0, "external_requests": 0,
        "inputs": {"pairs_sha256": digest(inputs), "replay_sha256": digest(replay_bytes),
                   "replay_checks_sha256": digest(checks_bytes), "samples_sha256": digest(samples)},
        "confusion_matrix_path": (output / MATRICES).relative_to(ROOT).as_posix(),
        "human_scope": "Only adjudicated_* in direction_merged_with_human.csv count as human decisions.",
        "agreement_scope": "Equal nonempty r1/r2 fields, including shared uncertainty.",
        "accuracy_scope": "Each field uses nonempty human judgments. Recorded-only accuracy restricts that denominator to cache hits.",
    }
    if human_present:
        if human_columns == HUMAN_MAP:
            result["human_scope"] = "The explicit human_* columns are the human decisions; adjudicated_* are audited separately."
        result["human_labelled_pairs"] = [
            {
                "sample_id": key[0], "clause_index": key[1], "record_id": key[2],
                "label_source": row.get("human_label_source") or None,
                "human": {field: row[col] or None for field, col in human_columns.items()},
                "prediction": {field: predictions[key][0]["item"][field] for field in FIELDS},
                "recorded_hit": key in recorded_keys,
            }
            for key, row in human_rows.items()
        ]
    matrix_result = {
        "human_reviewed": human_reviewed, "accuracy_status": accuracy_status,
        "axes": {"rows": "human", "columns": "replay_prediction"}, "fields": matrices,
    }
    return {output / RESULT: canonical(result), output / MATRICES: canonical(matrix_result)}, result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUTPUT, help="Run subdirectory under the W45 evidence directory.")
    parser.add_argument("--verify", action="store_true", help="Recompute and compare with the saved bytes.")
    args = parser.parse_args(argv)
    artifacts, result = evaluate(args.out_dir)
    write_or_verify(artifacts, args.verify)
    print(json.dumps({key: result[key] for key in (
        "human_reviewed", "accuracy", "accuracy_status", "agreement_obligor",
        "agreement_direction", "agreement_condition", "confusion_matrix_path",
    )}, ensure_ascii=False))


if __name__ == "__main__":
    main()
