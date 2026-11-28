"""W84 T-11 RAG 主题门控重排器与司法解释库补强 A/B 消融实验脚本。"""
from __future__ import annotations

import argparse
from collections import OrderedDict
import csv
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w83_direction_ai_judge import (  # noqa: E402
    DEFAULT_LAWS_JSONL,
    DEFAULT_REGULATIONS_JSONL,
    load_statute_texts,
)
from src.rag.index import LawRetriever  # noqa: E402
from src.rag.reranker import (  # noqa: E402
    load_regulation_articles,
    rerank_and_gate_candidates,
    statute_topic_alignment,
)


DEFAULT_CONSENSUS_CSV = ROOT / "docs/reports/evidence/W83/ai_judge_consensus_20rows.csv"
DEFAULT_OUT_JSON = ROOT / "docs/reports/evidence/W84/rag_ablation.json"


def _load_unique_15_groups(csv_path: Path) -> list[dict[str, Any]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    groups: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
    for r in rows:
        key = (r["clause_text"], r["candidate_record_id"])
        if key not in groups:
            groups[key] = {
                "sample_ids": [r["sample_id"]],
                "clause_text": r["clause_text"],
                "baseline_record_id": r["candidate_record_id"],
                "baseline_law_title": r["law_title"],
                "baseline_article": r["article_number"],
                "consensus_condition": r["ai_consensus_condition"],
            }
        else:
            groups[key]["sample_ids"].append(r["sample_id"])
    return list(groups.values())


def run_ablation(
    *,
    consensus_csv: Path = DEFAULT_CONSENSUS_CSV,
    laws_path: Path = DEFAULT_LAWS_JSONL,
    regulations_path: Path = DEFAULT_REGULATIONS_JSONL,
    out_path: Path | None = None,
) -> dict[str, Any]:
    groups = _load_unique_15_groups(consensus_csv)
    statutes = load_statute_texts(
        [
            {
                "candidate_record_id": g["baseline_record_id"],
                "law_title": g["baseline_law_title"],
                "article_number": g["baseline_article"],
            }
            for g in groups
        ],
        laws_path=laws_path,
        regulations_path=regulations_path,
    )
    reg_articles = load_regulation_articles(regulations_path)

    # 尝试使用本机已准备的 Chroma 索引执行真实检索重排
    retriever = None
    index_root = ROOT / "data/indexes/laws_chroma"
    manifest_ok = False
    if (index_root / "manifest.json").is_file() and laws_path.is_file():
        try:
            retriever = LawRetriever(index_root=index_root)
            manifest_ok = retriever.collection.count() > 0
        except Exception:
            retriever = None

    baseline_condition_holds = 0
    baseline_mismatched = 0
    calibrated_kept_aligned = 0
    calibrated_blocked_off_topic = 0
    calibrated_clean_precision_num = 0
    calibrated_clean_precision_den = 0
    regulations_new_hits = 0
    per_group: list[dict[str, Any]] = []

    try:
        for grp in groups:
            clause = grp["clause_text"]
            base_rid = grp["baseline_record_id"]
            base_statute = statutes.get(base_rid) or {}
            base_align = statute_topic_alignment(
                clause,
                str(base_statute.get("text") or grp["baseline_article"]),
                grp["baseline_law_title"],
            )
            is_base_holds = grp["consensus_condition"] == "成立"
            if is_base_holds:
                baseline_condition_holds += 1
            else:
                baseline_mismatched += 1

            raw_candidates: list[dict[str, Any]] = []
            if retriever is not None and manifest_ok:
                raw_candidates = retriever._lexical_search(clause, 10)
            if base_rid not in {c.get("record_id") for c in raw_candidates}:
                raw_candidates.insert(0, {
                    "record_id": base_rid,
                    "law_title": grp["baseline_law_title"],
                    "article_number": grp["baseline_article"],
                    "text": str(base_statute.get("text") or ""),
                    "similarity": 0.35,
                    "candidate_only": True,
                })

            gated = rerank_and_gate_candidates(
                clause,
                raw_candidates,
                regulations_articles=reg_articles,
                top_k=3,
            )
            kept = gated["candidates"]
            top1 = kept[0] if kept else None

            if not is_base_holds and (not kept or not any(c.get("record_id") == base_rid for c in kept)):
                calibrated_blocked_off_topic += 1

            if kept:
                calibrated_clean_precision_den += 1
                if top1 and top1.get("alignment_status") in {"aligned", "weak_match"}:
                    calibrated_clean_precision_num += 1
                if any(c.get("source") == "regulations" for c in kept):
                    regulations_new_hits += 1
                if any(c.get("alignment_status") == "aligned" for c in kept):
                    calibrated_kept_aligned += 1

            per_group.append({
                "sample_ids": grp["sample_ids"],
                "consensus_condition": grp["consensus_condition"],
                "baseline": {
                    "record_id": base_rid,
                    "law_title": grp["baseline_law_title"],
                    "article_number": grp["baseline_article"],
                    "alignment_status": base_align["alignment_status"],
                    "alignment_score": base_align["alignment_score"],
                    "mismatch_reason": base_align["mismatch_reason"],
                },
                "calibrated": {
                    "kept_count": len(kept),
                    "filtered_out_count": gated["dropped_count"],
                    "top1": (
                        {
                            "record_id": top1["record_id"],
                            "law_title": top1["law_title"],
                            "article_number": top1["article_number"],
                            "source": top1.get("source", "laws"),
                            "alignment_status": top1["alignment_status"],
                            "alignment_score": top1["alignment_score"],
                            "calibrated_score": top1["calibrated_score"],
                        }
                        if top1
                        else None
                    ),
                },
            })
    finally:
        if retriever is not None:
            retriever.close()

    total = len(groups)
    result = {
        "task": "W84-T11-RAG-Ablation",
        "total_unique_groups": total,
        "used_local_chroma_index": manifest_ok,
        "regulations_loaded_count": len(reg_articles),
        "metrics": {
            "baseline_condition_holds_rate": round(baseline_condition_holds / max(1, total), 4),
            "baseline_condition_holds_count": baseline_condition_holds,
            "baseline_off_topic_rate": round(baseline_mismatched / max(1, total), 4),
            "baseline_off_topic_count": baseline_mismatched,
            "calibrated_off_topic_blocked_rate": round(
                calibrated_blocked_off_topic / max(1, baseline_mismatched), 4
            ),
            "calibrated_off_topic_blocked_count": calibrated_blocked_off_topic,
            "calibrated_returned_top1_precision": round(
                calibrated_clean_precision_num / max(1, calibrated_clean_precision_den), 4
            ),
            "calibrated_returned_groups": calibrated_clean_precision_den,
            "calibrated_aligned_groups": calibrated_kept_aligned,
            "regulations_new_hits": regulations_new_hits,
        },
        "groups": per_group,
    }

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="W84 T-11 RAG 主题门控重排消融实验")
    parser.add_argument("--consensus-csv", type=Path, default=DEFAULT_CONSENSUS_CSV)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_JSON)
    args = parser.parse_args()
    res = run_ablation(consensus_csv=args.consensus_csv, out_path=args.out)
    print(json.dumps({
        "used_local_chroma_index": res["used_local_chroma_index"],
        "regulations_loaded_count": res["regulations_loaded_count"],
        "metrics": res["metrics"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
