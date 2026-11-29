"""W85 T-11 端到端闭环评测：隔离真实法规检索对照 + 真实 ReviewService 主链路开关验证。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w83_direction_ai_judge import (  # noqa: E402
    DEFAULT_LAWS_JSONL,
    DEFAULT_REGULATIONS_JSONL,
    load_statute_texts,
)
from scripts.w84_rag_ablation import DEFAULT_CONSENSUS_CSV, _load_unique_15_groups  # noqa: E402
from src.rag.index import LawRetriever, build_index, eligible_law, ranking_policy  # noqa: E402
from src.rag.reranker import load_regulation_articles, statute_topic_alignment  # noqa: E402
from src.services.review import ReviewService  # noqa: E402


DEFAULT_OUT = ROOT / "docs/reports/evidence/W85/t11_e2e_eval.json"


def _build_seed_laws_subset(dest: Path, needed_titles: set[str], *, as_of: str = "2026-11-29") -> int:
    contract_rows: list[str] = []
    title_rows: list[str] = []
    seen_ids: set[str] = set()
    general_kws = ("民法典", "合同", "违约", "买卖", "租赁", "仲裁")
    with DEFAULT_LAWS_JSONL.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            obj = json.loads(line)
            try:
                ok, _ = eligible_law(obj, as_of)
            except ValueError:
                continue
            if not ok:
                continue
            rid = str(obj.get("record_id") or "")
            if rid in seen_ids:
                continue
            law_name = str((obj.get("law_metadata") or {}).get("law_name") or "")
            text_body = str(obj.get("text") or "")
            if any(t in law_name or law_name in t for t in needed_titles if t) and len(title_rows) < 260:
                title_rows.append(json.dumps(obj, ensure_ascii=False))
                seen_ids.add(rid)
            elif any(kw in law_name or kw in text_body for kw in general_kws) and len(contract_rows) < 160:
                contract_rows.append(json.dumps(obj, ensure_ascii=False))
                seen_ids.add(rid)
            if len(title_rows) >= 260 and len(contract_rows) >= 160:
                break
    all_rows = contract_rows + title_rows
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(all_rows) + ("\n" if all_rows else ""), encoding="utf-8")
    return len(all_rows)


def run_t11_e2e_eval(out_path: Path = DEFAULT_OUT) -> dict[str, Any]:
    groups = _load_unique_15_groups(DEFAULT_CONSENSUS_CSV)
    reg_articles = load_regulation_articles(DEFAULT_REGULATIONS_JSONL)
    needed_titles = {str(g.get("baseline_law_title") or "").strip() for g in groups}
    needed_titles.update({"中华人民共和国保险法", "中华人民共和国民法典"})

    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="w85-t11-", dir=runtime_tests) as tmp_str:
        tmp = Path(tmp_str)
        app_root = tmp / "app"
        laws_path = app_root / "data/processed/laws.jsonl"
        seeded_count = _build_seed_laws_subset(laws_path, needed_titles)
        idx_dir = tmp / "index"
        manifest = build_index(laws_path, idx_dir, "2026-11-29")

        # 1. 隔离真实 Chroma 检索 A/B 对照（15 组去重基准条文）
        default_mismatch = 0
        default_aligned = 0
        calibrated_mismatch = 0
        calibrated_aligned = 0
        calibrated_returned = 0
        calibrated_reg_hits = 0
        per_group: list[dict[str, Any]] = []

        with LawRetriever(laws_path, idx_dir, "2026-11-29") as base_ret:
            for grp in groups:
                q = grp["clause_text"]
                base_hits = base_ret.search(q, top_k=3, calibrate=False)
                top_b = base_hits[0] if base_hits else None
                b_align = (
                    statute_topic_alignment(q, str(top_b.get("text") or ""), str(top_b.get("law_title") or ""))
                    if top_b
                    else {"alignment_status": "no_hit", "alignment_score": 0.0}
                )
                if b_align["alignment_status"] == "topic_mismatch":
                    default_mismatch += 1
                elif b_align["alignment_status"] in {"aligned", "weak_match"}:
                    default_aligned += 1

                per_group.append({
                    "sample_ids": grp["sample_ids"],
                    "default_top1": {
                        "record_id": top_b.get("record_id") if top_b else None,
                        "law_title": top_b.get("law_title") if top_b else None,
                        "alignment_status": b_align["alignment_status"],
                        "alignment_score": b_align["alignment_score"],
                    },
                })

        with ranking_policy("topic_calibrated"), LawRetriever(laws_path, idx_dir, "2026-11-29") as cal_ret:
            for idx_g, grp in enumerate(groups):
                q = grp["clause_text"]
                cal_hits = cal_ret.search(q, top_k=3)
                top_c = cal_hits[0] if cal_hits else None
                if top_c is not None:
                    calibrated_returned += 1
                    c_align = statute_topic_alignment(q, str(top_c.get("text") or ""), str(top_c.get("law_title") or ""))
                    if c_align["alignment_status"] == "topic_mismatch":
                        calibrated_mismatch += 1
                    else:
                        calibrated_aligned += 1
                    if any(str(h.get("source") or "") == "regulations" for h in cal_hits):
                        calibrated_reg_hits += 1
                per_group[idx_g]["calibrated_top1"] = {
                    "record_id": top_c.get("record_id") if top_c else None,
                    "law_title": top_c.get("law_title") if top_c else None,
                    "source": top_c.get("source") if top_c else None,
                    "alignment_status": top_c.get("alignment_status") if top_c else "filtered_empty",
                    "alignment_score": top_c.get("alignment_score") if top_c else 0.0,
                }

        # 2. 验证真实 ReviewService 主审查链路开关 rag_calibrate=False vs rag_calibrate=True
        service = ReviewService(root=app_root)
        service.prepare_index()
        try:
            contract_bytes = (
                "保险与服务合作协议\n"
                "第一条 免责条款：在本合同效力中止期间及任何情形下，本公司不承担保险责任，也不予赔偿任何间接损失。\n"
                "第二条 提示义务：本公司对免除责任条款已作出提示并明确说明。"
            ).encode("utf-8")
            res_default = service.review_bytes(contract_bytes, "t11_probe_default.txt", mode="rule_based", rag_calibrate=False)
            res_calibrated = service.review_bytes(contract_bytes, "t11_probe_calibrated.txt", mode="rule_based", rag_calibrate=True)
        finally:
            service.stop_preparation()

    default_top1_precision = round(default_aligned / max(1, len(groups)), 4)
    calibrated_returned_precision = round(calibrated_aligned / max(1, calibrated_returned), 4)
    report = {
        "task": "W85-T11-E2E-Eval",
        "seeded_laws_count": seeded_count,
        "indexed_laws_count": manifest["indexed_count"],
        "regulations_count": len(reg_articles),
        "total_groups": len(groups),
        "default_search": {
            "top1_aligned_count": default_aligned,
            "top1_mismatch_count": default_mismatch,
            "top1_alignment_precision": default_top1_precision,
        },
        "calibrated_search": {
            "returned_groups": calibrated_returned,
            "top1_aligned_count": calibrated_aligned,
            "top1_mismatch_count": calibrated_mismatch,
            "returned_top1_precision": calibrated_returned_precision,
            "regulations_hit_groups": calibrated_reg_hits,
        },
        "service_switch_check": {
            "default_rag_policy": res_default.get("rag_policy"),
            "calibrated_rag_policy": res_calibrated.get("rag_policy"),
            "passed": res_default.get("rag_policy") == "default" and res_calibrated.get("rag_policy") == "topic_calibrated",
        },
        "groups": per_group,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="W85 T-11 端到端闭环评测")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    res = run_t11_e2e_eval(args.out)
    print(json.dumps({
        "indexed_laws_count": res["indexed_laws_count"],
        "regulations_count": res["regulations_count"],
        "default_search": res["default_search"],
        "calibrated_search": res["calibrated_search"],
        "service_switch_check": res["service_switch_check"],
    }, ensure_ascii=False, indent=2))
    return 0 if res["service_switch_check"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
