"""Checks for the W20 evidence-bound number audit."""
from scripts.w20_audit_numbers_in_ui import (
    Archive, COUNTS, Observed, ROOT, decision, extract, sheet_rows,
)


def bound(raw, metric, archive=None):
    claims = extract(raw)
    claim, = [item for item in claims if item.metric == metric]
    return (archive or Archive(ROOT)).bind(claim, raw, claims)


def test_archived_endpoint_count_matches_and_links_to_value_line():
    status, evidence = bound("冻结归档为 35 个 HTTP 端点。", "all_source_custom_endpoints")
    assert status == "MATCH"
    assert evidence == [Observed(35, COUNTS, 8)]


def test_disagreement_with_archived_total_is_mismatch():
    status, evidence = bound("HTTP 端点总数为 7。", "all_source_custom_endpoints")
    assert status == "MISMATCH"
    assert evidence[0].value == 35


def test_withdrawn_quick_reference_claims_are_not_mismatches():
    rows = sheet_rows(Archive(ROOT))
    withdrawn = [row for row in rows if row["status"] == "WITHDRAWN"]
    assert len(withdrawn) == 2
    assert all(row["status"] != "MISMATCH" for row in rows)


def test_unbound_number_is_reported_instead_of_dropped():
    status, evidence = bound("预计会再增加 42 条抽查项。", "unbound")
    assert status == "无归档"
    assert evidence == []


def test_rebuild_durations_and_counts_are_bound_per_scope():
    archive = Archive(ROOT)
    archive.rebuilds = [(Observed(426.276283, "a", 8), Observed(23160, "a", 6)),
                        (Observed(721.067674, "b", 19), Observed(23039, "b", 9))]
    raw = "全量重建（隔离根 426.276283 秒、资源受限 721.067674 秒，均 23,039 条）"
    status, evidence = bound(raw, "index_count", archive)
    assert status == "MISMATCH"
    assert [item.value for item in evidence] == [23160, 23039]


def test_unrelated_historical_rebuild_does_not_bind_crossday_reuse_count():
    archive = Archive(ROOT)
    archive.rebuilds = [(Observed(426.276283, "a", 8), Observed(23160, "a", 6))]
    raw = "隔离根全量重建 426.276283 秒；跨日复用 17.17 秒、23,039 条。"
    status, evidence = bound(raw, "index_count", archive)
    assert status == "MATCH"
    assert evidence[0].value == 23039
    assert "crossday_result.json" in evidence[0].path


def test_endpoint_breakdown_and_static_route_use_different_scopes():
    claims = extract("HTTP 端点 31+4。src/api/ 下 34 个业务端点，字体静态端点 1 个。")
    assert [(item.metric,item.value) for item in claims] == [
        ("all_source_custom_endpoints", 35), ("api_decorators", 34), ("font_static_endpoint", 1)
    ]


def test_section_ordinal_and_struck_value_are_not_claims():
    raw = "**表 4-4 工作台部署端点**，~~34 个 HTTP 端点~~，现有 35 个 HTTP 端点。"
    assert [(item.metric,item.value) for item in extract(raw)] == [("all_source_custom_endpoints",35)]


def test_equality_does_not_make_unbound_evidence_authoritative():
    status, evidence = decision(42, [Observed(41,"receipt.json",4)])
    assert status == "无归档"
    assert not evidence
