from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json

import pytest

from scripts import w29_citation_map as generator
from src.rag.citation import family_key


def basis_payload():
    return {"as_of": "2026-11-01", "legal_basis_additions": {
        key: list(generator.LEGAL_BASIS[key]) for key in generator.ADDED_BASIS_KEYS}}


def test_two_supplied_bases_are_checked_without_adding_pending_rules():
    before = deepcopy(generator.LEGAL_BASIS)
    generator.validate_basis_additions(basis_payload())
    assert generator.LEGAL_BASIS == before
    assert "道路交通事故处理程序规定" not in generator.LEGAL_BASIS


@pytest.mark.parametrize("corruption", ["extra_key", "date", "url"])
def test_basis_input_cannot_silently_change_scope_or_evidence(corruption):
    payload = basis_payload()
    key = sorted(generator.ADDED_BASIS_KEYS)[0]
    if corruption == "extra_key":
        payload["legal_basis_additions"]["未经核验的继受规则"] = ["2020-01-01", "第一条", "https://example.invalid"]
    elif corruption == "date":
        payload["legal_basis_additions"][key][0] = "2027-01-01"
    else:
        payload["legal_basis_additions"][key][2] = "http://example.invalid/unverified"
    with pytest.raises(ValueError, match="废止依据"):
        generator.validate_basis_additions(payload)


def test_supersession_requires_selected_eligible_target_and_uses_book_denominator():
    new = "最高人民法院关于适用〈中华人民共和国行政诉讼法〉的解释"
    inputs = {"alias_input": {"aliases": [], "rejected": []},
              "supersession_input": {"rows": [{"old_keyword": "旧司法解释", "new_law": new, "matched_refs": 2}]},
              "version_input": {"rows": []}}
    books = Counter({"旧司法解释": 1})
    rules, rejected = generator.build_rules(inputs, books, {new}, set(), {new}, {new}, defaultdict(list))
    assert not rules["supersession"] and "选定 eligible" in rejected[0]["rejected_reason"]
    rules, rejected = generator.build_rules(inputs, books, {new}, {new}, {new}, {new}, defaultdict(list))
    rule, = rules["supersession"]
    assert not rejected
    assert rule["observed_refs"] == rule["refs_recovered"] == 1
    assert rule["source_reported_refs"] == 2
    assert rule["evidence"]["provision"] == "第一百六十三条"


def test_cli_reads_explicit_candidate_and_keeps_formal_and_version_input_untouched(tmp_path, monkeypatch):
    new = "最高人民法院关于适用〈中华人民共和国行政诉讼法〉的解释"
    data = tmp_path / "data/processed"
    data.mkdir(parents=True)
    formal = data / "laws.jsonl"
    formal.write_bytes(b"FORMAL_SOURCE_MUST_NOT_BE_READ_OR_CHANGED\n")
    (data / "cases.jsonl").write_bytes((json.dumps({"text": "依《旧司法解释》第八条和《解释简称》第八条。"},
                                                     ensure_ascii=False) + "\n").encode("utf-8"))
    candidate = tmp_path / "candidate.jsonl"
    record = {"record_id": "fixture", "text": "第一百六十三条　公开测试条文。",
              "source": {"dataset": "yuki-regulations"}, "raw_fields": {"status": "现行有效"},
              "law_ref": [{"law_title": new, "article_number": "第一百六十三条"}],
              "law_metadata": {"law_name": new, "status": "现行有效", "publish_date": "2018-02-06",
                               "effective_date": "2018-02-08", "version_date": "2018-02-06"}}
    candidate.write_bytes((json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))
    payloads = {"alias_input": {"aliases": [{"alias": "解释简称", "canonical": new,
                 "rule": "short_form", "from": "test fixture", "references": 1}], "rejected": []},
                "supersession_input": {"rows": [{"old_keyword": "旧司法解释", "new_law": new, "matched_refs": 2}]},
                "version_input": {"rows": []}, "legal_basis_input": basis_payload(),
                "upstream_gap": {}, "upstream_legal_delta": {}, "upstream_title_scope": {}}
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for key, value in payloads.items():
        (inputs / (key + ".json")).write_bytes(json.dumps(value, ensure_ascii=False).encode("utf-8"))
    monkeypatch.setattr(generator, "ROOT", tmp_path)
    monkeypatch.setattr(generator, "INPUTS", {key: (key + ".json", None) for key in payloads})
    monkeypatch.setattr(generator, "raw_catalog", lambda _: ({new}, {new}, defaultdict(list), {}))
    output = tmp_path / "new-map"
    generator.main(["--laws", str(candidate), "--inputs", str(inputs), "--out-dir", str(output)])
    report = json.loads((output / "coverage_report.json").read_bytes())
    mapping = json.loads((output / "citation_map.json").read_bytes())
    assert formal.read_bytes() == b"FORMAL_SOURCE_MUST_NOT_BE_READ_OR_CHANGED\n"
    assert report["selected_corpus_records"] == 1 and report["formal_records"] is None
    assert report["corpus_scope"]["kind"] == "candidate_only" and not report["corpus_scope"]["activated"]
    assert report["sources"]["laws"]["sha256"] == hashlib.sha256(candidate.read_bytes()).hexdigest()
    assert report["sources"]["version_input"]["path"].endswith("version_input.json")
    assert mapping["rules"]["supersession"][0]["canonical"] == new
    assert mapping["rules"]["alias"][0]["refs_recovered"] == 1
    assert family_key(new) in generator.ADDED_BASIS_KEYS
