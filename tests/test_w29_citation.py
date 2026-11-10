import pytest

from scripts import w28_retrieval_gate as gate
from src.rag.citation import CitationMap, VERSION, parse_citation


@pytest.fixture
def payload():
    return {"version": VERSION, "as_of": gate.AS_OF, "generated_at": "2026-11-10T00:00:00",
            "sources": {"fixture": "explicit"},
            "rules": {
                "alias": [{"citation": "征补条例", "canonical": "国有土地上房屋征收与补偿条例",
                           "refs_recovered": 1, "evidence": {"method": "short_form"}}],
                "supersession": [{"citation": "合同法", "canonical": "中华人民共和国民法典",
                                  "observed_refs": 1, "refs_recovered": 1,
                                  "evidence": {"effective_date": "2021-01-01", "provision": "第一千二百六十条",
                                               "url": "https://www.court.gov.cn/zixun/xiangqing/233181.html"}}],
                "version": [{"citation": "商标法", "canonical": "中华人民共和国商标法",
                             "refs_recovered": 0, "evidence": {"reason": "缺现行版正文"}}],
            }}


@pytest.mark.parametrize(("citation", "kind", "unresolved", "canonical"), [
    ("《处罚决定》第三条", None, "noise", None),
    ("《征补条例》第三条", "alias", None, "国有土地上房屋征收与补偿条例"),
    ("《合同法》第三条", "supersession", "supersession", "中华人民共和国民法典"),
    ("《商标法》第三条", "version", "version", "中华人民共和国商标法"),
    ("《未知文件》第三条", None, "truly_missing", None),
    ("《民法典》第三条", "direct", None, "民法典"),
])
def test_citation_resolves_with_distinct_gap_reasons(payload, citation, kind, unresolved, canonical):
    eligible = {"民法典", "国有土地上房屋征收与补偿条例"}
    result = parse_citation(citation, CitationMap(payload), present_titles=eligible | {"商标法"},
                            eligible_titles=eligible)
    assert (result["rule_applied"], result["unresolved"], result["canonical_law"]) == (kind, unresolved, canonical)
    assert result["article_number"] == "第三条"


def test_missing_target_is_not_an_eligible_successor(payload):
    result = parse_citation("《合同法》第三条", CitationMap(payload),
                            present_titles={"合同法", "民法典"}, eligible_titles=set())
    assert result["unresolved"] == "version"
    assert result["canonical_law"] == "合同法"


def test_noise_cannot_be_admitted_as_alias_and_unobserved_successor_is_refused(payload):
    rule = payload["rules"]["alias"][0]
    rule["citation"] = "会议纪要"
    with pytest.raises(ValueError, match="含噪声"):
        CitationMap(payload)
    rule["citation"] = "征补条例"
    payload["rules"]["supersession"][0]["observed_refs"] = 0
    with pytest.raises(ValueError, match="继受法条件不齐"):
        CitationMap(payload)


def test_gate_matches_same_document_alias_but_never_successor_article(payload):
    legacy = {"保险法": "中华人民共和国保险法"}
    aliases = CitationMap(payload).article_aliases(legacy)
    assert aliases["保险法"] == legacy["保险法"] and set(legacy) < set(aliases)
    alias = {"law_title": "征补条例", "article_number": "第三条"}
    alias_target = {"law_title": "国有土地上房屋征收与补偿条例", "article_number": "第3条"}
    assert gate.find_rank(alias, [alias_target], aliases) == 1
    predecessor = {"law_title": "合同法", "article_number": "第三条"}
    successor = {"law_title": "中华人民共和国民法典", "article_number": "第三条"}
    assert gate.find_rank(predecessor, [successor], aliases) is None


def test_gate_requires_citation_map_and_never_overwrites_it(tmp_path):
    missing = tmp_path / "missing-citation-map.json"
    output = tmp_path / "checks.json"
    assert gate.main(["--citation-map", str(missing), "--out", str(output)]) == 2
    receipt = gate.json_file(output)
    assert receipt["status"] == "input_error"
    assert missing.name in receipt["reason"]
    with pytest.raises(SystemExit) as error:
        gate.main(["--citation-map", str(output), "--out", str(output)])
    assert error.value.code == 2
    assert gate.json_file(output) == receipt
