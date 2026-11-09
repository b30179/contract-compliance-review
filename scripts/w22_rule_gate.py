"""Read-only admission gate for the five product rules and the W23 scope."""
from __future__ import annotations

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "docs/reports/evidence/W22/rule_gate_20261109"
SCOPE_CORPUS = ROOT / "docs/reports/evidence/W23/rule_gate_scope_20261109"
RULE_SOURCE = ROOT / "src/agents/compliance_checker.py"
BASELINE_HEAD = "e6c770e32c5c12f9bbf13117d27a2352a84fc803"
BASELINE_RULE_SHA256 = "cb1f599274960935303d45ccd150e6e067ad98b8e8586411384676a3d4c61d08"
FROZEN_CORPUS_SHA256 = "be48b07d477393ed4ecc8d3e271e950ddd34a90bc6bd431950d1f2254b0ad725"
FROZEN_SCOPE_SHA256 = "11eeb706771f38f1f607199a506878f1693e29aabf54da72b9c8c9fb952e84d9"
W22_RECEIPT_SHA256 = "b2adb4896c897fe7f993a28a929de6d09f36da1afcad3805d3ce22b401201e93"
MAX_IN_SCOPE_MISSES = 0
MAX_FALSE_POSITIVES = 0
MIN_NEW_CONTROLS = 16
IN_SCOPE = "in_scope"
OUT_OF_SCOPE = "declared_out_of_scope"

sys.path.insert(0, str(ROOT))
from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES, CONTRAST
from src.agents.compliance_checker import RULES, evaluate_rules


def load_json(path: Path):
    return json.loads(path.read_bytes())


def normalized_excerpt(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKC", text)
                   if not char.isspace() and unicodedata.category(char)[0] != "P")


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


def run_gate() -> dict:
    samples, controls = load_corpus()
    corpus_sha = sha256(json.dumps([samples, controls], sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")).hexdigest()
    if corpus_sha != FROZEN_SCOPE_SHA256:
        raise ValueError("W23 固定样本或对照指纹变化")
    rule_ids = [rule["rule_id"] for rule in RULES]
    cases = []
    for sample in samples + controls:
        rule_hits = set(hit["rule_id"] for hit in evaluate_rules(sample["text"]))
        hit_ids = [rule_id for rule_id in rule_ids if rule_id in rule_hits]
        if sample["label"] == "positive":
            outcome = "TP" if hit_ids else "FN"
        else:
            outcome = "FP" if hit_ids else "TN"
        cases.append({
            "id": sample["id"], "label": sample["label"], "outcome": outcome,
            "rule_ids": hit_ids, "text_sha256": sha256(sample["text"].encode("utf-8")).hexdigest(),
        })
        if sample["label"] == "positive":
            cases[-1]["scope"] = sample["scope"]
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


def ci_receipt_status(result: dict, saved: dict) -> tuple[int, str]:
    expected_corpus_sha = FROZEN_SCOPE_SHA256 if "scope_counts" in result else FROZEN_CORPUS_SHA256
    if result["corpus_sha256"] != expected_corpus_sha:
        return 2, "固定样本指纹变化"
    if saved != result:
        return 2, "收据与当前逐条实测不符"
    if result["accepted"]:
        return 0, "准入通过，收据与实测一致"
    if result["rule_source_sha256"] == BASELINE_RULE_SHA256:
        return 0, "规则基线未改，收据可复现。严格准入仍未达标"
    return 1, "规则源已变更，严格准入未达标"


def load_ci_receipt(path: Path) -> dict:
    if path.resolve() == (CORPUS / "checks.json").resolve():
        # The existing CI workflow still supplies the archived W22 path.
        if sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != W22_RECEIPT_SHA256:
            raise ValueError("W22 历史收据字节变化")
        path = SCOPE_CORPUS / "checks.json"
    return load_json(path)


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="write a new JSON receipt (including a failed admission)")
    parser.add_argument("--ci-receipt", type=Path, help="verify checked-in evidence before admitting any rule-source change")
    args = parser.parse_args(argv)
    try:
        result = run_gate()
        if args.out:
            with args.out.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        for row in result["cases"]:
            print(row["id"], row.get("scope", "control"), row["outcome"], ",".join(row["rule_ids"]) or "-")
        print("in_scope", " ".join(f"{key}={value}" for key, value in result["in_scope_recall"].items()))
        print("out_of_scope_misses (记录)", *(row["id"] for row in result["out_of_scope_misses"]))
        print("controls", f"FP={result['counts']['FP']}", f"TN={result['counts']['TN']}")
        print("strict_admission", "PASS" if result["accepted"] else "FAIL", *result["violations"])
        if args.ci_receipt:
            status, message = ci_receipt_status(result, load_ci_receipt(args.ci_receipt))
            print(message)
            return status
        return 0 if result["accepted"] else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"rule gate input error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
