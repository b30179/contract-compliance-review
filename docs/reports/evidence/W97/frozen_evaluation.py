"""用固定法规快照对照两种检索，另跑 13 类可控路由验证。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from scripts import w28_retrieval_gate as gate
from scripts.w30_independent_eval import load_frozen
from scripts.w30_ranking_bench import block_network
from scripts.w84_rag_ablation import DEFAULT_CONSENSUS_CSV, _load_unique_15_groups
from src.agents.scenario import SCENARIO_UNRESOLVED, classify_scenario
from src.rag.citation import DEFAULT_CITATION_MAP, load_citation_map
from tests.test_scenario_labels_extension import NEW_SAMPLES, OLD_SAMPLES


def normalize_query(text):
    return sha256(re.sub(r"\s+", "", text).encode()).hexdigest()


def compare_cohort(retriever, rows, aliases, coverage, tune_fingerprints):
    details = []
    for identifier, query, expected in rows:
        if not expected:
            continue
        overlap = normalize_query(query) in tune_fingerprints
        hits = {name: retriever.search(query, 3, calibrate=calibrate)
                for name, calibrate in (("default", False), ("calibrated", True))}
        detail = {"id": identifier, "query_sha256": sha256(query.encode()).hexdigest(), "tuning_overlap": overlap,
                  "candidates": {key: [{field: row.get(field) for field in
                      ("record_id", "law_title", "article_number", "as_of", "version_date", "source")}
                      for row in value] for key, value in hits.items()}, "expected": []}
        for item in expected:
            key = gate.legal_key(item["law_title"], item["article_number"], aliases)
            detail["expected"].append({**item, "present_in_index_corpus": bool(coverage.get(key)),
                **{name + "_rank": gate.find_rank(item, candidates, aliases) for name, candidates in hits.items()}})
        details.append(detail)

    pairs = [item for detail in details for item in detail["expected"]]
    paired = [item for item in pairs if item["present_in_index_corpus"]]
    metrics = {}
    for name in ("default", "calibrated"):
        for label, population in (("all_expected_pairs", pairs), ("present_index_corpus_pairs", paired)):
            counts = Counter(row[name + "_rank"] for row in population)
            metrics.setdefault(name, {})[label] = {"denominator": len(population), "hit_at_1": counts[1],
                                                   "hit_at_3": counts[1] + counts[2] + counts[3]}
        metrics[name]["query_no_return"] = sum(not row["candidates"][name] for row in details)
    return {"query_rows": len(details), "queries_without_expected": len(rows) - len(details),
            "expected_pairs": len(pairs), "present_index_corpus": len(paired),
            "distinct_queries": len({normalize_query(query) for _, query, expected in rows if expected}),
            "exact_overlap_with_w84_tuning_queries": sum(row["tuning_overlap"] for row in details),
            "rank_worse_on_existing_candidate_pairs": sum(
                row["default_rank"] is not None and (row["calibrated_rank"] or 4) > row["default_rank"] for row in pairs),
            "metrics": metrics, "rows": details}


def route_proof():
    rows = []
    for expected, title, body in OLD_SAMPLES + NEW_SAMPLES:
        outcome = classify_scenario(title + "\n" + body, environment={})
        rows.append({"expected": expected, "observed": outcome["label"], "method": outcome["method"],
                     "policy": outcome["policy"]["label"], "fixture_count": 1})
    short = classify_scenario("第一条 付款\n甲方按照约定支付工程款。", environment={})
    return {"source": "tests/test_scenario_labels_extension.py", "fixtures": len(rows) + 1,
            "class_fixtures": rows, "correct_policy": sum(row["expected"] == row["policy"] for row in rows),
            "unresolved": sum(row["observed"] == SCENARIO_UNRESOLVED for row in rows) +
            int(short["label"] == SCENARIO_UNRESOLVED), "independent_accuracy": None}


def main():
    block_network()
    start = monotonic()
    root = ROOT / ".runtime/w34/narrow-20261114-v1"
    laws, indexes = root / "data/processed/laws.jsonl", root / "indexes"
    gold_path, case_path = gate.EVIDENCE / "gold.json", ROOT / "data/processed/cases.jsonl"
    frozen_path = ROOT / "docs/reports/evidence/W30/independent_20261112/freeze.json"
    tune = {normalize_query(group["clause_text"]) for group in _load_unique_15_groups(DEFAULT_CONSENSUS_CSV)}
    alias_path = gate.EVIDENCE / "alias_map.json"
    aliases, _ = gate.load_aliases(alias_path)
    citation_map, _ = load_citation_map(DEFAULT_CITATION_MAP)
    aliases = citation_map.article_aliases(aliases)
    gold = gate.validated_gold(gold_path)
    queries, _, _ = gate.materialize_gold(gold, case_path)
    cohort = [(row["id"], queries[row["id"]], row["expected"]) for row in gold["samples"]]
    independent, rows = load_frozen(frozen_path)
    holdout = [(row["id"], row["query"], [row["expected"]]) for row in rows]
    coverage, _, _, corpus = gate.load_corpus(laws, aliases, [])
    with gate.read_only_retriever(laws, indexes, gold["as_of"]) as (retriever, snapshot):
        comparison = {"w28_frozen_gold": compare_cohort(retriever, cohort, aliases, coverage, tune),
                      "w30_public_citation_holdout": compare_cohort(retriever, holdout, aliases, coverage, tune)}
    proof = {"as_of": gold["as_of"], "snapshot": snapshot, "corpus_sha256": corpus["sha256"],
             "inputs": {str(path.relative_to(ROOT)): gate.digest(path) for path in
                        (gold_path, case_path, frozen_path, DEFAULT_CONSENSUS_CSV, alias_path, DEFAULT_CITATION_MAP)},
             "cohorts": comparison, "holdout_human_reviewed": independent["human_reviewed"],
             "scenario_routing": route_proof(), "human_accuracy": None, "external_requests": 0,
             "default_policy_changed": False, "seconds": round(monotonic() - start, 2)}
    out = Path(sys.argv[1])
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"seconds": proof["seconds"], "index_count": snapshot["indexed_count"],
         "metrics": {name: cohort["metrics"] for name, cohort in comparison.items()}}, ensure_ascii=True))


if __name__ == "__main__":
    main()
