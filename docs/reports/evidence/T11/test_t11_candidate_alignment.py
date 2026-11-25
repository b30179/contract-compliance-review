"""T-11 候选条文配准修复回归套件（全离线、零外网、零正式库写入）。"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag import index as rag  # noqa: E402
from src.rag.corpus_lookup import deduplicate_clause_units, load_candidate_texts  # noqa: E402
from src.rag.ranking import PRIOR_LEXICAL_RATIO_CAP, PriorRanking  # noqa: E402
from tests.test_w29_narrow_ingest import record, write  # noqa: E402


def _make_fake_retriever(rows: list[dict]):
    by_id = {r["record_id"]: r for r in rows}
    fake = SimpleNamespace(
        vectorizer=rag._vectorizer(),
        manifest={"as_of": "2026-11-01", "indexed_count": len(rows), "fingerprint": "f" * 64},
    )
    fake.collection = SimpleNamespace(
        get=lambda ids, include: {
            "ids": ids,
            "documents": [by_id[i]["text"] for i in ids],
            "metadatas": [
                {"provenance_json": json.dumps({k: by_id[i][k] for k in ("source", "raw_fields", "law_metadata", "law_ref")})}
                for i in ids
            ],
        }
    )
    return fake


def test_bounded_soft_prior_prevents_weak_lexical_from_overriding_strong_lexical(tmp_path):
    """验证软先验按 PRIOR_LEXICAL_RATIO_CAP * lexical 封顶，弱词法高先验不再反超强词法命中。"""
    # 法条 A：借用《保险法》+ 主题词凑齐领域与章节先验，同时保留弱词法重合（sim >= 0.12 且 ov >= 3）
    law_weak = record("weak-prior-high", "中华人民共和国保险法", 1)
    law_weak["text"] = "保险合同约定履行违约免责及理赔告知效力相关条款一般说明。"
    law_weak["raw_fields"].update(chapter="第一章 保险合同告知理赔", section="第二节 履行全部责任")

    # 法条 B：标题不含 DOMAINS 词（不触发 0.12 领域加分），但与查询正文词法高度重合
    law_strong = record("strong-lexical", "中标人履行示范规范", 60)
    law_strong["text"] = "中标人应当按照合同约定履行义务，完成中标项目。中标人不得向他人转让中标项目。"

    rows = [law_weak, law_strong]
    laws_path = tmp_path / "laws.jsonl"
    write(laws_path, rows)
    fake = _make_fake_retriever(rows)
    ranker = PriorRanking(fake, laws_path, law_priority=True)
    try:
        query = "保险项目招标中，中标人应当按照合同约定履行义务，完成中标项目，不得向他人转让中标项目。"
        results = ranker.search(fake, query, 2)
        assert [r["record_id"] for r in results] == ["strong-lexical", "weak-prior-high"]
        for item in results:
            ranking = item["ranking"]
            assert ranking["prior_lexical_cap_ratio"] == PRIOR_LEXICAL_RATIO_CAP == 0.35
            assert ranking["prior_bonus"] <= PRIOR_LEXICAL_RATIO_CAP * item["similarity"] + 1e-6
            assert ranking["prior_bonus_raw"] >= ranking["prior_bonus"]

        # 显式书名引用《》与 exact>=0.999 仍保持原有优先秩序
        cited_results = ranker.search(fake, "依据《中华人民共和国保险法》处理：" + query, 2)
        assert cited_results[0]["record_id"] == "weak-prior-high"
        exact_results = ranker.search(fake, law_strong["text"], 1)
        assert exact_results[0]["record_id"] == "strong-lexical"
    finally:
        ranker.close()


def test_candidate_lookup_covers_both_laws_jsonl_and_yuki_regulations():
    """验证 load_candidate_texts 能同时查回 laws.jsonl 与 yuki-regulation:* 候选项。"""
    specs = [
        {"record_id": "china-law:1958", "law_title": "中华人民共和国保险法", "article_number": "第十七条"},
        {
            "record_id": "yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50",
            "law_title": "最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二）",
            "article_number": "第九条",
        },
        {"record_id": "nonexistent:0000", "law_title": "不存在法", "article_number": "第一条"},
    ]
    found = load_candidate_texts(specs)
    assert found["china-law:1958"]["found"] is True
    assert "免除保险人责任的条款" in found["china-law:1958"]["text"]

    reg = found["yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50"]
    assert reg["found"] is True
    assert "免除或者减轻保险人责任的条款" in reg["text"]

    missing = found["nonexistent:0000"]
    assert missing["found"] is False and missing["text"] == ""


def test_deduplicate_clause_units_collapses_w58_20_rows_to_15_unique_texts():
    """验证 W58/W32 方向标尺 20 行输入精确去重为 15 条独立文本，并识别 5 组 B/D 同文本对。"""
    blind_csv = ROOT / "docs/reports/evidence/W58/dsh_方向判断标尺-盲标输入-20条-20261124.csv"
    with blind_csv.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    dedup = deduplicate_clause_units(rows)
    assert dedup["input_count"] == 20
    assert dedup["unique_count"] == 15
    assert dedup["duplicate_count"] == 5
    pairs = {tuple(sorted(g["group_sample_ids"])) for g in dedup["duplicate_groups"]}
    assert pairs == {
        ("B-RS-01", "D-001"),
        ("B-RS-02", "D-002"),
        ("B-RS-03", "D-003"),
        ("B-RS-04", "D-004"),
        ("B-RS-06", "D-005"),
    }


def test_deduplicate_clause_units_synthetic_order_and_immutability():
    """验证合成输入去重的保序性、原对象不可变性与空输入边界。"""
    original = [
        {"sample_id": "S1", "clause_text": "条款甲"},
        {"sample_id": "S2", "clause_text": "条款乙"},
        {"sample_id": "S3", "clause_text": "条款甲"},
    ]
    snapshot = [dict(item) for item in original]
    res = deduplicate_clause_units(original)
    assert original == snapshot
    assert [u["sample_id"] for u in res["units"]] == ["S1", "S2"]
    assert res["units"][0]["group_sample_ids"] == ["S1", "S3"]
    assert res["units"][1]["duplicate_count"] == 0
    assert deduplicate_clause_units([]) == {
        "input_count": 0,
        "unique_count": 0,
        "duplicate_count": 0,
        "units": [],
        "duplicate_groups": [],
    }
