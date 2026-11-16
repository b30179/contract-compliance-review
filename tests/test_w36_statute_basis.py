"""Statute clues remain separate, optional and idempotent; no benchmark answers."""
from copy import deepcopy
import json

import pytest

from src.agents import rule_statute_basis as basis


@pytest.fixture
def mapping(tmp_path, monkeypatch):
    statute = {"law_title": "合成条文甲", "article_number": "第三条",
               "law_ref_raw": "《合成条文甲》第三条", "article_head": "合成原文，仅用于接口行为验证。",
               "in_corpus": True, "corpus_key": ["合成条文甲", [3, 0]],
               "basis_kind": "statute_text", "note": "核对条件与原文。"}
    payload = {"version": 1, "as_of": "2026-11-01", "entries": [
        {"rule_id": "synthetic-a", "statutes": [statute]},
        {"rule_id": "synthetic-b", "statutes": [{**statute, "article_number": "第四条", "corpus_key": ["合成条文甲", [4, 0]]}]}]}
    path = tmp_path / "map.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(basis, "MAP_PATH", path)
    return path, payload


def test_requested_rules_keep_order_and_each_statute_group(mapping):
    entries = basis.statute_basis_for_rules(["synthetic-b", "unknown", "synthetic-a", "synthetic-b"])
    assert [row["rule_id"] for row in entries] == ["synthetic-b", "synthetic-a"]
    assert entries[0]["statutes"][0]["corpus_key"] == ["合成条文甲", [4, 0]]


def test_returned_values_do_not_share_mutable_map_data(mapping):
    first = basis.statute_basis_for_rules(["synthetic-a"])
    first[0]["statutes"][0]["corpus_key"][1][0] = 999
    assert basis.statute_basis_for_rules("synthetic-a")[0]["statutes"][0]["corpus_key"][1] == [3, 0]


def test_attach_returns_a_serializable_field_without_mutating_finding(mapping):
    finding = {"matched_rules": [{"rule_id": "synthetic-a"}, {"id": "synthetic-a"}],
               "candidates": [{"record_id": "retrieved-only"}], "law_ref": ["original-only"]}
    original = deepcopy(finding)
    attached = basis.attach_statute_basis(finding)
    assert finding == original and attached is not finding
    assert attached["version"] == 1 and attached["as_of"] == "2026-11-01"
    assert len(attached["entries"]) == 1
    assert json.loads(json.dumps(attached)) == attached


def test_existing_field_is_returned_by_identity_without_reading_map(mapping, monkeypatch):
    marker = {"historical": {"unchanged": True}}
    finding = {"matched_rules": [{"rule_id": "synthetic-a"}], "statute_basis": marker}
    monkeypatch.setattr(basis, "_load_map", lambda: pytest.fail("stored field must bypass lookup"))
    assert basis.attach_statute_basis(finding) is marker


@pytest.mark.parametrize("finding", [{}, {"risk_level": "高"}, {"matched_rules": []},
                                     {"matched_rules": [{"rule_id": "unknown"}]}, {"matched_rules": "synthetic-a"}])
def test_no_recorded_known_rule_has_no_statute_basis(mapping, finding):
    assert basis.attach_statute_basis(finding) == {}


@pytest.mark.parametrize("content", [None, "{bad", "[]", '{"version":2,"as_of":"2026-11-01","entries":[]}',
                                    '{"version":1,"as_of":"bad-date","entries":[]}'])
def test_missing_or_invalid_mapping_does_not_block_review(mapping, content):
    path, _ = mapping
    if content is None:
        path.unlink()
    else:
        path.write_text(content, encoding="utf-8")
    assert basis.statute_basis_for_rules(["synthetic-a"]) == []
    assert basis.attach_statute_basis({"matched_rules": [{"rule_id": "synthetic-a"}]}) == {}


def test_invalid_statute_is_skipped_without_losing_other_rule(mapping):
    path, payload = mapping
    payload["entries"][0]["statutes"][0]["corpus_key"] = ["合成条文甲", "第三条"]
    payload["entries"].append(None)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    entries = basis.statute_basis_for_rules(["synthetic-a", "synthetic-b"])
    assert [row["rule_id"] for row in entries] == ["synthetic-b"]


def test_outside_corpus_reference_keeps_null_identity_and_original_quote(mapping):
    path, payload = mapping
    item = payload["entries"][0]["statutes"][0]
    item.update(in_corpus=False, corpus_key=None, note="公开文书依据，窄库未收录，需人工核对原文。")
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    actual = basis.statute_basis_for_rules("synthetic-a")[0]["statutes"][0]
    assert actual == item and actual["corpus_key"] is None
