import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from scripts import w29_narrow_ingest as narrow
from src.rag import index as rag


def record(ident, family, number, *, status="现行有效", date="2025-01-01", dataset="yuki-regulations"):
    return {"record_id": ident, "text": f"第{number}条　{family}公开测试条文。",
            "source": {"dataset": dataset, "path": "data/raw/regulations/fixture/articles.jsonl",
                       "source_id": ident, "source_file_sha256": "f" * 64},
            "law_ref": [{"law_title": family, "article_number": f"第{number}条"}],
            "law_metadata": {"law_name": family, "status": status, "publish_date": date,
                             "effective_date": date, "version_date": date}, "raw_fields": {"status": status}}


def write(path, rows):
    data = b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8") for row in rows)
    path.write_bytes(data)
    return data


def test_selection_aliases_preserve_legacy_and_do_not_map_predecessors():
    legacy = {"同法": "同一法律"}
    original = dict(legacy)
    canonical, blocked = narrow.canonicalizer(legacy, {"aliases": [
        {"alias": "城市规划法", "canonical": "城乡规划法"},
        {"alias": "通知", "canonical": "同一法律"},
        {"alias": "简称", "canonical": "同一法律"}]})
    assert legacy == original
    assert canonical("中华人民共和国简称") == "同一法律"
    assert canonical("城市规划法") == "城市规划法"
    assert blocked == ["城市规划法", "通知"]


def test_case_scope_keeps_all_occurrences_but_never_moves_old_article_to_successor(tmp_path):
    cases = tmp_path / "cases.jsonl"
    write(cases, [{"text": "依《旧办法》第五十六条、《新条例》第三条；再引《新条例》第三条。"},
                  {"text": "本案没有明确书名号条号引用。"}])
    gold = {"samples": [{"expected": [{"law_title": "门禁法", "article_number": "第九条"}]}], "probes": []}
    scopes, stats = narrow.reference_targets(cases, gold, lambda x: x, {"rows": [
        {"new_law": "新条例", "old_keyword": "旧办法"}]},
        {"legal_basis_additions": {"新条例": ["2020-01-01", "第四十条", "https://example.invalid/law"]}})
    assert stats["citation_occurrences"] == 3 and stats["unique_title_article_pairs"] == 2
    assert stats["cases_without_adjacent_citation"] == 1
    assert "S1" in scopes[("旧办法", (56, 0))]
    assert "S3_direct_new_law_citation" in scopes[("新条例", (3, 0))]
    assert "S3_repeal_basis" in scopes[("新条例", (40, 0))]
    assert ("新条例", (56, 0)) not in scopes
    assert scopes[("门禁法", (9, 0))] == {"S2"}


def test_neighbors_follow_actual_article_order_and_do_not_expand_S2():
    scopes = {("甲法", (6, 0)): {"S1"}, ("乙法", (2, 0)): {"S2"}}
    expanded = narrow.with_neighbors(scopes, {"甲法": {(5, 0), (6, 0), (6, 1), (7, 0)},
                                             "乙法": {(1, 0), (2, 0), (3, 0)}})
    assert expanded[("甲法", (5, 0))] == {"S1_neighbor"}
    assert expanded[("甲法", (6, 1))] == {"S1_neighbor"}
    assert ("甲法", (7, 0)) not in expanded and ("乙法", (1, 0)) not in expanded


def test_streamed_candidate_preserves_S0_bytes_filters_history_and_explains_every_row(tmp_path):
    base, cache = tmp_path / "base.jsonl", tmp_path / "cache.jsonl"
    initial = [record("s0a", "基线法", 1, dataset="china-law-mcp"),
               record("s0b", "基线法", 2, dataset="china-law-mcp")]
    before = write(base, initial)
    extra = [record("same-pair", "基线法", 1), *[record(f"n{i}", "新增法", i) for i in range(1, 5)],
             record("outside", "无关法", 1), record("modified", "新增法", 2, status="已修改"),
             record("future", "新增法", 2, date="2027-01-01"), record("duplicate", "新增法", 2)]
    cache_before = write(cache, extra)
    hashes = {row["record_id"]: hashlib.sha256(rag._json(row).encode("utf-8")).hexdigest() for row in initial}
    result = narrow.prepare_candidate(base, cache, tmp_path / "out/laws.jsonl", hashes,
        {("新增法", (2, 0)): {"S1"}, ("基线法", (1, 0)): {"S2"}}, lambda x: x, part_rows=2)
    output = (tmp_path / "out/laws.jsonl").read_bytes()
    assert output.startswith(before) and base.read_bytes() == before and cache.read_bytes() == cache_before
    assert result["candidate_rows"] == 5 and result["S0_rows"] == 2 and result["added_rows"] == 3
    assert result["excluded_cache_rows"] == 6
    assert result["exclusions"] == {"S0_already_has_family_article": 1, "article_not_cited_or_neighbor": 1,
        "title_not_in_scope": 1, "noncurrent_status:已修改": 1, "future_date:publish_date": 1,
        "duplicate_candidate_pair_or_id": 1}
    parts = sorted((tmp_path / "out/parts").glob("*.jsonl"))
    assert len(parts) == 3 and max(len(p.read_bytes().splitlines()) for p in parts) <= 2
    assert b"".join(p.read_bytes() for p in parts) == output


def test_changed_S0_body_is_rejected_before_any_collector_admission(tmp_path):
    base, cache = tmp_path / "base.jsonl", tmp_path / "cache.jsonl"
    write(base, [record("s0", "基线法", 1, dataset="china-law-mcp")])
    cache.write_bytes(b"")
    with pytest.raises(ValueError, match="S0 记录与冻结清单不一致"):
        narrow.prepare_candidate(base, cache, tmp_path / "out/laws.jsonl", {"s0": "0" * 64}, {}, lambda x: x)


def test_real_native_builder_caps_new_embedding_batches_at_64():
    scratch = rag.ROOT / ".runtime"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="w29-narrow-batch-", dir=scratch) as temporary:
        work = Path(temporary)
        laws = work / "laws.jsonl"
        write(laws, [record(f"row-{i}", "批量测试法", i + 1) for i in range(65)])
        built = rag.build_index(laws, work / "indexes", "2026-11-01", batch_size=64)
        assert built["indexed_count"] == built["updated_record_count"] == 65
        assert built["embedding_batch_size"] == built["max_embedding_batch_count"] == 64
        assert built["record_read_mode"] == "jsonl_line_stream" and built["build_query_verified"]


@pytest.mark.parametrize("size", [0, 129, True])
def test_invalid_embedding_batch_fails_before_opening_inputs(tmp_path, size):
    with pytest.raises(ValueError, match="写入批量"):
        rag.build_index(tmp_path / "absent.jsonl", tmp_path / "indexes", "2026-11-01", batch_size=size)
    assert not (tmp_path / "indexes").exists()


@pytest.mark.parametrize("covered,ready", [(46, True), (45, False)])
def test_actual_run_admits_exact_fraction_and_rejects_one_missing_article(tmp_path, monkeypatch, covered, ready):
    """Exercise the real admission/output path; isolate expensive native build and corpus I/O."""
    from types import SimpleNamespace

    workspace, evidence, baseline, upstream = [tmp_path / p for p in ("work", "evidence", "base", "upstream")]
    for path in (workspace, evidence, baseline, upstream):
        path.mkdir()
    laws = workspace / "laws.jsonl"
    write(laws, [record("one", "测试法", 1)])
    (baseline / "manifest.json").write_bytes(b"{}")
    plan = {"workspace": "work", "candidate": "work/laws.jsonl", "baseline_directory": str(baseline)}
    (evidence / "selection.json").write_bytes(json.dumps(plan).encode())
    (upstream / "prior_checks.json").write_bytes(b'{"citation_title_coverage":{"after":{}}}')
    measured = {"index": {"indexed_count": 23784},
        "coverage": {"coverage_rate": covered / 55},
        "recall": {**{f"hit_at_{k}": n for k, n in ((1, 6), (3, 8), (5, 8), (10, 9))},
                   **{f"recall_at_{k}": n / 46 for k, n in ((1, 6), (3, 8), (5, 8), (10, 9))},
                   "mrr": 0.151268115942029, "production_hit_at_3": 8,
                   "production_recall_at_3": 8 / 46},
        "self_retrieval": {"probes": 6, "self_hit_at_1": 6},
        "baseline": {"passed": True, "comparison": {}}}
    monkeypatch.setattr(narrow, "ROOT", tmp_path)
    monkeypatch.setattr(narrow, "UPSTREAM", upstream)
    monkeypatch.setattr(narrow, "native_build", lambda *a: {})
    monkeypatch.setattr(narrow, "measure", lambda *a: (0, measured))
    monkeypatch.setattr(narrow, "title_counters", lambda *a: ({}, {}))
    monkeypatch.setattr(narrow, "load_citation_map", lambda: ({}, {}))
    monkeypatch.setattr(narrow, "processed_catalog", lambda *a: (set(), set(), 23784))
    monkeypatch.setattr(narrow, "coverage", lambda *a: {"coverage_by_eligibility": 0.3454,
        "coverage_by_presence": 0.3454, "gaps_after_alias": {"truly_missing": {"references": 4265}}})
    monkeypatch.setattr(narrow, "rank_losses", lambda *a: [])
    monkeypatch.setattr(narrow, "meta", lambda *a: {})
    monkeypatch.setattr(narrow, "source", lambda *a: {})
    monkeypatch.setattr(narrow, "peak_memory", lambda: {})
    assert narrow.run(SimpleNamespace(evidence=evidence)) == (0 if ready else 1)
    result = json.loads((evidence / "checks.json").read_bytes())
    assert result["admission"]["literal_coverage_0.8364"] is ready
    assert result["admission"]["coverage_at_least_exact_46_of_55"] is ready
    assert result["status"] == ("candidate_ready" if ready else "not_admitted")
    assert result["activated"] is False
