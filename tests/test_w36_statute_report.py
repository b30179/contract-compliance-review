"""Rule statute quotes append to the report without changing the input or candidates."""
from copy import deepcopy

import pytest

from src.agents import report_generator as report
from src.agents import rule_statute_basis as basis
from src.agents.compliance_checker import evaluate_rules


def state(text="每逾期一天，甲方按逾期金额的千分之三支付违约金。"):
    hits = evaluate_rules(text)
    return {"mode": "rule_based", "source": {"dataset": "synthetic-w36-render"},
            "extraction_result": {"status": "success", "clauses": []},
            "compliance_result": {"status": "success", "risk_score": max((r["weight"] for r in hits), default=None),
                "findings": [{"text": text, "start_offset": 0, "end_offset": len(text), "matched_rules": hits,
                    "risk_level": hits[0]["risk_level"] if hits else "未判定",
                    "candidates": [{"record_id": "synthetic-retrieved-only", "law_title": "合成检索候选", "article_number": "第二条"}]}]}}


def test_rule_statutes_and_retrieval_candidates_have_separate_sections():
    value = state()
    before = deepcopy(value)
    markdown = report.report_generator(value)["report_result"]["markdown"]
    assert report.CANDIDATE_LAW_NOTICE in markdown and "合成检索候选" in markdown
    assert "## 规则对应依据法条（复核线索，非违法认定）" in markdown
    assert "中华人民共和国民法典 / 第五百八十五条" in markdown
    assert markdown.count(report.LAW_CURRENCY_NOTICE) == 2
    assert value == before and "statute_basis" not in value["compliance_result"]["findings"][0]


def test_verbatim_statute_judgment_words_stay_inside_labelled_quotes():
    value = state("甲方不承担任何责任。")
    markdown = report.report_generator(value)["report_result"]["markdown"]
    section = markdown.split("## 规则对应依据法条（复核线索，非违法认定）", 1)[1]
    assert "> 合同中的下列免责条款无效：" in section
    prose = "\n".join(line for line in section.splitlines()
                      if not line.startswith(">") and line != report.LAW_CURRENCY_NOTICE)
    assert not any(word in prose for word in ("违法", "无效", "应承担", "风险等级", "不予支持"))


def test_stored_basis_remains_renderable_when_map_is_missing(tmp_path, monkeypatch):
    value = state()
    finding = value["compliance_result"]["findings"][0]
    finding["statute_basis"] = basis.attach_statute_basis(finding)
    original = deepcopy(value)
    monkeypatch.setattr(basis, "MAP_PATH", tmp_path / "absent.json")
    assert "中华人民共和国民法典 / 第五百八十五条" in report.report_generator(value)["report_result"]["markdown"]
    assert value == original


@pytest.mark.parametrize("stored", [None, {}, {"entries": "bad"}, {"entries": [None, {"rule_id": "bad", "statutes": [None]}]}])
def test_malformed_historical_field_does_not_break_report(stored):
    value = state()
    value["compliance_result"]["findings"][0]["statute_basis"] = stored
    result = report.report_generator(value)["report_result"]
    assert result["status"] == "success" and "规则对应依据法条" not in result["markdown"]


def test_absent_map_does_not_add_an_empty_statute_section(tmp_path, monkeypatch):
    monkeypatch.setattr(basis, "MAP_PATH", tmp_path / "absent.json")
    assert "规则对应依据法条" not in report.report_generator(state())["report_result"]["markdown"]


def test_new_rendering_escapes_source_html():
    value = state()
    finding = value["compliance_result"]["findings"][0]
    finding["statute_basis"] = basis.attach_statute_basis(finding)
    finding["statute_basis"]["entries"][0]["statutes"][0]["article_head"] = "<script>synthetic</script>"
    markdown = report.report_generator(value)["report_result"]["markdown"]
    assert "<script>" not in markdown and "&lt;script&gt;synthetic&lt;/script&gt;" in markdown
