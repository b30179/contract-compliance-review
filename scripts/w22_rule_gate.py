"""Read-only admission gate for the five product rules (W27 corpus: repaired sample + frozen defect list)."""
from __future__ import annotations

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import unicodedata

ROOT = Path(os.environ.get("W27_GATE_ROOT") or Path(__file__).resolve().parents[1])
CORPUS = ROOT / "docs/reports/evidence/W22/rule_gate_20261109"
SCOPE_CORPUS = ROOT / "docs/reports/evidence/W23/rule_gate_scope_20261109"
W27_CORPUS = ROOT / "docs/reports/evidence/W27/rule_gate_class_20261110"
RULE_SOURCE = ROOT / "src/agents/compliance_checker.py"
GATE_SOURCE = Path(__file__).resolve()
BASELINE_HEAD = "e6c770e32c5c12f9bbf13117d27a2352a84fc803"
BASELINE_RULE_SHA256 = "cb1f599274960935303d45ccd150e6e067ad98b8e8586411384676a3d4c61d08"
FROZEN_CORPUS_SHA256 = "be48b07d477393ed4ecc8d3e271e950ddd34a90bc6bd431950d1f2254b0ad725"
FROZEN_SCOPE_SHA256 = "11eeb706771f38f1f607199a506878f1693e29aabf54da72b9c8c9fb952e84d9"
W22_RECEIPT_SHA256 = "b2adb4896c897fe7f993a28a929de6d09f36da1afcad3805d3ce22b401201e93"
FROZEN_W27_CORPUS_SHA256 = "2dea97499b47956ab76ebf3244f4d5d0c0a259ef0375b2bccdd82da9ee1b5611"
PRE_CHANGE_GATE_SHA256 = "a9d3223eb48e7006f157373e46ddce0963c1c70a121c893a7897546ded51e4cc"
RS06R_RAW_SHA256 = "36759d113464ca13cacfc31f761f49dec4299e33059d485cd4e4d5759e18daa4"
RS06R_EXCERPT_SHA256 = "8289a5b2d2562c0cb4c6c756154de046e7c00ac1f796aab44f12e1152aa344b9"
MAX_IN_SCOPE_MISSES = 0
MAX_FALSE_POSITIVES = 0
MIN_NEW_CONTROLS = 16
MIN_STRICT_SAMPLES = 7
IN_SCOPE = "in_scope"
OUT_OF_SCOPE = "declared_out_of_scope"
CORPUS_DEFECT = "corpus_defect"
# The defect bucket is a ceiling, never a starting point: a sample that lands here must be fixed in the
# corpus or in the rules, and any change to this list has to touch this file, not the data file.
CORPUS_DEFECT_IDS = ("RS-06", "RS-10")
IN_SCOPE_IDS = ("RS-03", "RS-04", "RS-06R", "RS-07", "RS-09", "RS-12")
OUT_OF_SCOPE_IDS = ("RS-01", "RS-02", "RS-11", "RS-13", "RS-14", "RS-15")
REPAIRED_ID = "RS-06R"
STRICT_BASELINE = {"hits": 5, "samples": 7}
CLAUSE_ACTION_WORDS = ("不承担", "不予", "不负责", "免除", "不赔偿", "不予赔偿")
MARK_START = "=== CLAUSE_QUOTE_START ==="
MARK_END = "=== CLAUSE_QUOTE_END ==="
RETRIEVAL_MARK = "取回尝试"
CORPUS_FINGERPRINTS = {
    "w22": FROZEN_CORPUS_SHA256,
    "w23": FROZEN_SCOPE_SHA256,
    "w27": FROZEN_W27_CORPUS_SHA256,
}

sys.path.insert(0, str(ROOT))
from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES, CONTRAST
from src.agents.compliance_checker import RULES, evaluate_rules


def load_json(path: Path):
    return json.loads(path.read_bytes())


def normalized_excerpt(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKC", text)
                   if not char.isspace() and unicodedata.category(char)[0] != "P")


def clause_like(text: str) -> bool:
    """True when the text itself carries a responsibility-transfer action word."""
    return any(word in text for word in CLAUSE_ACTION_WORDS)


def read_source_quote(path: Path) -> str:
    raw = path.read_text(encoding="utf-8")
    if MARK_START not in raw or MARK_END not in raw:
        raise ValueError("来源原文缺少标记块")
    return raw.split(MARK_START, 1)[1].split(MARK_END, 1)[0].strip("\n")


def load_corpus() -> tuple[list[dict], list[dict]]:
    samples = load_json(SCOPE_CORPUS / "samples.json")
    original_samples = load_json(CORPUS / "samples.json")
    controls = load_json(CORPUS / "controls.json")
    if [{key: value for key, value in row.items() if key not in {"scope", "scope_reason"}}
            for row in samples] != original_samples:
        raise ValueError("分域样本除 scope 和 scope_reason 外必须沿用 W22 原值")
    if any(row.get("scope") not in {IN_SCOPE, OUT_OF_SCOPE} or not row.get("scope_reason", "").strip()
           for row in samples):
        raise ValueError("分域样本缺少有效范围或理由")
    expected_positive = [(row["id"], row["clause_quote"]) for row in A_SAMPLES + B_SAMPLES
                         if not row.get("exclude_from_detection")]
    expected_contrast = [(row["id"], row["text"]) for row in CONTRAST]
    if [(row["id"], row["text"]) for row in samples] != expected_positive:
        raise ValueError("W12 认定样本原文或顺序变化")
    if [(row["id"], row["text"]) for row in controls[:len(CONTRAST)]] != expected_contrast:
        raise ValueError("W12 对照片段变化")
    if any(row.get("label") != "positive" for row in samples) or any(
            row.get("label") != "negative" for row in controls):
        raise ValueError("样本标签与文件分组不一致")
    combined = samples + controls
    if len({row["id"] for row in combined}) != len(combined) or len({
            normalized_excerpt(row["text"]) for row in combined}) != len(combined):
        raise ValueError("编号或片段重复")
    additions = controls[len(CONTRAST):]
    if len({row["source_url"] for row in additions}) != len(additions):
        raise ValueError("新增对照的出处重复")
    return samples, controls


def validate_w27_corpus(samples: list[dict], controls: list[dict], legacy_samples: list[dict],
                         quote: str) -> list[str]:
    """Pure classification check: no I/O, no fingerprint, no rule evaluation."""
    violations: list[str] = []

    def add(name: str) -> None:
        if name not in violations:
            violations.append(name)

    bench_positive = {row["id"]: row["clause_quote"] for row in A_SAMPLES + B_SAMPLES
                      if not row.get("exclude_from_detection")}
    if len(samples) != len(legacy_samples) + 1:
        add("corpus_row_count_mismatch")
        return violations
    head = samples[:len(legacy_samples)]
    if [{key: value for key, value in row.items() if key not in {"scope", "scope_reason"}}
            for row in head] != [{key: value for key, value in row.items()
                                  if key not in {"scope", "scope_reason"}} for row in legacy_samples]:
        add("legacy_samples_mutated")
    if [(row["id"], row["text"]) for row in head] != [
            (row["id"], row["clause_quote"]) for row in A_SAMPLES + B_SAMPLES
            if not row.get("exclude_from_detection")]:
        add("legacy_sample_text_changed")
    sample_ids = [row["id"] for row in samples]
    if sorted(sample_ids) != sorted(list(bench_positive) + [REPAIRED_ID]):
        add("sample_id_set_drift")
    if len(set(sample_ids)) != len(sample_ids):
        add("duplicate_row_id")
    repaired = samples[-1]
    if repaired.get("id") != REPAIRED_ID or repaired.get("label") != "positive":
        add("repaired_sample_missing")
    elif repaired.get("scope") != IN_SCOPE:
        add("repaired_sample_not_in_scope")
    elif repaired.get("text") != quote:
        add("repaired_sample_source_mismatch")
    if not str(repaired.get("source_url", "")).strip():
        add("repaired_sample_without_source_url")
    provenance = repaired.get("source") or {}
    if provenance.get("raw_sha256") != RS06R_RAW_SHA256:
        add("repaired_sample_raw_sha_mismatch")
    if provenance.get("excerpt_sha256") != RS06R_EXCERPT_SHA256:
        add("repaired_sample_excerpt_sha_mismatch")
    for row in samples:
        if row.get("scope") not in {IN_SCOPE, OUT_OF_SCOPE, CORPUS_DEFECT}:
            add("unknown_scope")
        if not str(row.get("scope_reason", "")).strip():
            add("missing_scope_reason")
    defect_rows = [row for row in samples if row.get("scope") == CORPUS_DEFECT]
    if tuple(sorted(row["id"] for row in defect_rows)) != tuple(sorted(CORPUS_DEFECT_IDS)):
        add("corpus_defect_allowlist_drift")
    for row in defect_rows:
        if clause_like(row["text"]):
            add("defect_row_looks_like_clause")
        if row["text"] != bench_positive.get(row["id"]):
            add("defect_row_text_not_bench_original")
        if RETRIEVAL_MARK not in str(row.get("scope_reason", "")):
            add("defect_row_without_retrieval_record")
    if tuple(sorted(row["id"] for row in samples if row.get("scope") == IN_SCOPE)) != tuple(sorted(IN_SCOPE_IDS)):
        add("in_scope_set_drift")
    if tuple(sorted(row["id"] for row in samples if row.get("scope") == OUT_OF_SCOPE)) != tuple(
            sorted(OUT_OF_SCOPE_IDS)):
        add("out_of_scope_set_drift")
    expected_contrast = [(row["id"], row["text"]) for row in CONTRAST]
    if [(row["id"], row["text"]) for row in controls[:len(CONTRAST)]] != expected_contrast:
        add("control_text_changed")
    if any(row.get("label") != "negative" for row in controls):
        add("control_label_changed")
    combined = samples + controls
    if len({normalized_excerpt(row["text"]) for row in combined}) != len(combined):
        add("duplicate_row_text")
    additions = controls[len(CONTRAST):]
    if len({row["source_url"] for row in additions}) != len(additions):
        add("duplicate_control_source")
    return violations


def load_w27_corpus(scope_file: Path) -> tuple[list[dict], list[dict], list[str]]:
    samples = load_json(scope_file)
    legacy_samples = load_json(SCOPE_CORPUS / "samples.json")
    controls = load_json(scope_file.parent / "controls.json")
    quote = read_source_quote(scope_file.parent / "rs06r_source.txt")
    violations = validate_w27_corpus(samples, controls, legacy_samples, quote)
    return samples, controls, violations


def _evaluate(samples: list[dict], controls: list[dict]) -> tuple[list[str], list[dict]]:
    rule_ids = [rule["rule_id"] for rule in RULES]
    cases = []
    for sample in samples + controls:
        rule_hits = set(hit["rule_id"] for hit in evaluate_rules(sample["text"]))
        hit_ids = [rule_id for rule_id in rule_ids if rule_id in rule_hits]
        if sample["label"] == "positive":
            outcome = "TP" if hit_ids else "FN"
        else:
            outcome = "FP" if hit_ids else "TN"
        case = {"id": sample["id"], "label": sample["label"], "outcome": outcome,
                "rule_ids": hit_ids,
                "text_sha256": sha256(sample["text"].encode("utf-8")).hexdigest()}
        if "scope" in sample:
            case["scope"] = sample["scope"]
        cases.append(case)
    return rule_ids, cases


def run_gate() -> dict:
    samples, controls = load_corpus()
    corpus_sha = sha256(json.dumps([samples, controls], sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")).hexdigest()
    if corpus_sha != FROZEN_SCOPE_SHA256:
        raise ValueError("W23 固定样本或对照指纹变化")
    rule_ids, cases = _evaluate(samples, controls)
    counts = {key: sum(row["outcome"] == key for row in cases) for key in ("TP", "FN", "FP", "TN")}
    scope_counts = {scope: sum(row["scope"] == scope for row in samples)
                    for scope in (IN_SCOPE, OUT_OF_SCOPE)}
    missed = {row["id"] for row in cases if row["outcome"] == "FN"}
    open_gaps = [row["id"] for row in samples if row["scope"] == IN_SCOPE and row["id"] in missed]
    out_of_scope_misses = [
        {"id": row["id"], "risk_types": row["basis"]["recognized_categories"],
         "scope_reason": row["scope_reason"]}
        for row in samples if row["scope"] == OUT_OF_SCOPE and row["id"] in missed
    ]
    in_scope_recall = {"hits": scope_counts[IN_SCOPE] - len(open_gaps),
                       "misses": len(open_gaps), "samples": scope_counts[IN_SCOPE]}
    added = len(controls) - len(CONTRAST)
    violations = []
    if in_scope_recall["misses"] > MAX_IN_SCOPE_MISSES:
        violations.append("in_scope_miss_limit")
    if counts["FP"] > MAX_FALSE_POSITIVES:
        violations.append("false_positive_limit")
    if added < MIN_NEW_CONTROLS:
        violations.append("new_control_floor")
    return {
        "baseline_head": BASELINE_HEAD, "rule_source_sha256": sha256(
            RULE_SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "corpus_sha256": corpus_sha,
        "rule_ids": rule_ids,
        "thresholds": {"max_in_scope_misses": MAX_IN_SCOPE_MISSES,
                       "max_false_positives": MAX_FALSE_POSITIVES, "min_new_controls": MIN_NEW_CONTROLS},
        "samples": len(samples), "controls": len(controls), "new_controls": added,
        "scope_counts": scope_counts, "in_scope_recall": in_scope_recall,
        "out_of_scope_misses": out_of_scope_misses, "open_gaps": open_gaps,
        "counts": counts, "cases": cases, "accepted": not violations, "violations": violations,
    }


def run_w27_gate(scope_file: Path) -> dict:
    samples, controls, input_violations = load_w27_corpus(scope_file)
    corpus_sha = sha256(json.dumps([samples, controls], sort_keys=True, ensure_ascii=False,
                                   separators=(",", ":")).encode("utf-8")).hexdigest()
    if corpus_sha != FROZEN_W27_CORPUS_SHA256:
        input_violations.append("corpus_fingerprint_mismatch")
    rule_ids, cases = _evaluate(samples, controls)
    counts = {key: sum(row["outcome"] == key for row in cases) for key in ("TP", "FN", "FP", "TN")}
    scope_counts = {scope: sum(row.get("scope") == scope for row in samples)
                    for scope in (IN_SCOPE, OUT_OF_SCOPE, CORPUS_DEFECT)}
    defect_rows = [row for row in samples if row.get("scope") == CORPUS_DEFECT]
    missed = {row["id"] for row in cases if row["outcome"] == "FN"}
    open_gaps = [row["id"] for row in samples if row.get("scope") == IN_SCOPE and row["id"] in missed]
    out_of_scope_misses = [
        {"id": row["id"], "risk_types": row["basis"]["recognized_categories"],
         "scope_reason": row["scope_reason"]}
        for row in samples if row.get("scope") == OUT_OF_SCOPE and row["id"] in missed]
    corpus_defect_misses = [
        {"id": row["id"], "scope_reason": row["scope_reason"], "owner": None, "status": "pending",
         "recall_measured": False,
         "text_sha256": sha256(row["text"].encode("utf-8")).hexdigest()}
        for row in defect_rows if row["id"] in missed]
    defect_with_hit = [row["id"] for row in defect_rows if row["id"] not in missed]
    if defect_with_hit:
        input_violations.append("defect_row_has_rule_hit")
    in_scope_recall = {"hits": scope_counts[IN_SCOPE] - len(open_gaps),
                       "misses": len(open_gaps), "samples": scope_counts[IN_SCOPE]}
    strict_rows = [row for row in samples if row.get("scope") in {IN_SCOPE, CORPUS_DEFECT}]
    strict_hits = sum(1 for row in strict_rows if row["id"] not in missed)
    strict_recall = {"hits": strict_hits, "samples": len(strict_rows)}
    legacy_samples, legacy_controls = load_corpus()
    _, legacy_cases = _evaluate(legacy_samples, legacy_controls)
    legacy_missed = {row["id"] for row in legacy_cases if row["outcome"] == "FN"}
    legacy_in_scope = [row for row in legacy_samples if row["scope"] == IN_SCOPE]
    in_scope_recall_legacy = {
        "hits": sum(1 for row in legacy_in_scope if row["id"] not in legacy_missed),
        "misses": sum(1 for row in legacy_in_scope if row["id"] in legacy_missed),
        "samples": len(legacy_in_scope)}
    added = len(controls) - len(CONTRAST)
    violations = []
    if in_scope_recall["misses"] > MAX_IN_SCOPE_MISSES:
        violations.append("in_scope_miss_limit")
    if counts["FP"] > MAX_FALSE_POSITIVES:
        violations.append("false_positive_limit")
    if added < MIN_NEW_CONTROLS:
        violations.append("new_control_floor")
    if strict_recall["samples"] < MIN_STRICT_SAMPLES:
        violations.append("strict_samples_floor")
    if (strict_hits < STRICT_BASELINE["hits"]
            or strict_hits * STRICT_BASELINE["samples"]
            < STRICT_BASELINE["hits"] * strict_recall["samples"]):
        violations.append("strict_regression")
    pass_criteria = {
        "in_scope_misses": {"expected": MAX_IN_SCOPE_MISSES, "actual": in_scope_recall["misses"]},
        "false_positives": {"expected": MAX_FALSE_POSITIVES, "actual": counts["FP"]},
        "new_controls": {"expected": MIN_NEW_CONTROLS, "actual": added},
        "strict_samples_floor": {"expected": MIN_STRICT_SAMPLES, "actual": strict_recall["samples"]},
        "strict_not_below_baseline": {"expected": STRICT_BASELINE, "actual": strict_recall},
    }
    accepted = not violations and not input_violations
    repaired = samples[-1] if samples and samples[-1].get("id") == REPAIRED_ID else {}
    provenance = repaired.get("source") or {}
    return {
        "corpus_id": "w27",
        "baseline_head": BASELINE_HEAD,
        "gate_source_sha256": sha256(GATE_SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "pre_change_gate_sha256": PRE_CHANGE_GATE_SHA256,
        "rule_source_sha256": sha256(
            RULE_SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "corpus_sha256": corpus_sha,
        "rule_ids": rule_ids,
        "thresholds": {"max_in_scope_misses": MAX_IN_SCOPE_MISSES,
                       "max_false_positives": MAX_FALSE_POSITIVES, "min_new_controls": MIN_NEW_CONTROLS,
                       "min_strict_samples": MIN_STRICT_SAMPLES},
        "samples": len(samples), "controls": len(controls), "new_controls": added,
        "scope_counts": scope_counts, "corpus_defect_count": len(defect_rows),
        "corpus_defect_ids": list(CORPUS_DEFECT_IDS),
        "in_scope_recall": in_scope_recall, "in_scope_recall_legacy": in_scope_recall_legacy,
        "strict_recall": strict_recall, "strict_baseline": STRICT_BASELINE,
        "strict_is_backstop_only": True,
        "pass_criteria": pass_criteria,
        "source_provenance": {
            "url": provenance.get("url"), "fetched_at": provenance.get("fetched_at"),
            "raw_sha256": provenance.get("raw_sha256"), "excerpt_sha256": provenance.get("excerpt_sha256"),
            "extraction": provenance.get("extraction"),
            "raw_bytes_local": provenance.get("raw_bytes_local")},
        "corpus_defect_misses": corpus_defect_misses,
        "out_of_scope_misses": out_of_scope_misses, "open_gaps": open_gaps,
        "counts": counts, "cases": cases,
        "input_violations": input_violations,
        "accepted": accepted, "violations": violations,
    }


def detect_corpus_id(result: dict, saved: dict) -> str | None:
    """识别一次门禁运行所用的语料口径。

    历史收据（W22/W23）没有 corpus_id 字段，只能按 corpus_sha256 反查；
    指纹是脚本常量，反查命中即视为该口径，命中不了返回 None（拒绝准入）。
    """
    for candidate in (result.get("corpus_id"), saved.get("corpus_id")):
        if candidate in CORPUS_FINGERPRINTS:
            return candidate
    for candidate in (result.get("corpus_sha256"), saved.get("corpus_sha256")):
        for name, digest in CORPUS_FINGERPRINTS.items():
            if candidate == digest:
                return name
    return None


def ci_receipt_status(result: dict, saved: dict) -> tuple[int, str]:
    corpus_id = detect_corpus_id(result, saved)
    expected_corpus_sha = CORPUS_FINGERPRINTS.get(corpus_id)
    if expected_corpus_sha is None:
        return 2, f"未知语料口径 {corpus_id}"
    if result["corpus_sha256"] != expected_corpus_sha:
        return 2, "固定样本指纹变化"
    if saved != result:
        return 2, "收据与当前逐条实测不符"
    if result["accepted"]:
        return 0, "准入通过，收据与实测一致"
    return 1, "硬指标未达标：收据可复现，但准入不通过"


def load_ci_receipt(path: Path, active: str = "w27") -> dict:
    if path.resolve() == (CORPUS / "checks.json").resolve():
        # The W22 receipt is archived history; the live admission receipt moved to the W27 folder.
        if sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != W22_RECEIPT_SHA256:
            raise ValueError("W22 历史收据字节变化")
        if active == "w27":
            raise ValueError("CI 收据路径已迁移到 W27 证据目录，请更新工作流")
        path = SCOPE_CORPUS / "checks.json"
    return load_json(path)


def print_result(result: dict) -> None:
    print("mode", result.get("corpus_id") or detect_corpus_id(result, result),
          "corpus_sha256", result["corpus_sha256"])
    print("thresholds", result["thresholds"])
    for row in result["cases"]:
        print(row["id"], row.get("scope", "control"), row["outcome"], ",".join(row["rule_ids"]) or "-")
    print("in_scope", " ".join(f"{key}={value}" for key, value in result["in_scope_recall"].items()))
    if "in_scope_recall_legacy" in result:
        print("in_scope_legacy", " ".join(
            f"{key}={value}" for key, value in result["in_scope_recall_legacy"].items()))
    if "strict_recall" in result:
        print("strict", " ".join(f"{key}={value}" for key, value in result["strict_recall"].items()),
              "baseline", result["strict_baseline"], "(兜底，非安全机制)")
        print("corpus_defect (记录, owner=null, status=pending, recall_measured=false)",
              *(row["id"] for row in result["corpus_defect_misses"]) or "-")
    print("out_of_scope_misses (记录)", *(row["id"] for row in result["out_of_scope_misses"]))
    print("controls", f"FP={result['counts']['FP']}", f"TN={result['counts']['TN']}",
          f"new_controls={result['new_controls']}")
    print("input_violations", *(result.get("input_violations") or []) or "-")
    print("strict_admission", "PASS" if result["accepted"] else "FAIL", *result["violations"])


def write_receipt(path: Path, result: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(path)


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write the JSON receipt (overwritten atomically)")
    parser.add_argument("--ci-receipt", type=Path, help="verify the checked-in receipt before admitting a rule-source change")
    parser.add_argument("--scope-file", type=Path, help="W27 samples.json (default: the W27 evidence folder)")
    parser.add_argument("--legacy-strict", action="store_true", help="reproduce the pre-W27 W23 gate and its exit code")
    args = parser.parse_args(argv)
    try:
        if args.legacy_strict:
            result = run_gate()
            active = "w23"
        else:
            scope_file = args.scope_file or (W27_CORPUS / "samples.json")
            result = run_w27_gate(scope_file)
            active = "w27"
        if args.out:
            write_receipt(args.out, result)
        print_result(result)
        if result.get("input_violations"):
            print("语料分类非法：拒绝准入（报告已写）", file=sys.stderr)
            return 2
        if args.ci_receipt:
            status, message = ci_receipt_status(result, load_ci_receipt(args.ci_receipt, active))
            print(message)
            return status
        return 0 if result["accepted"] else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"rule gate input error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
