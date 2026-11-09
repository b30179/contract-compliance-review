"""Contract-local evidence and its path through the report and finding store."""
import pytest
from sqlalchemy import select

from src.agents.clause_extractor import clause_extractor
from src.agents.compliance_checker import evaluate_rules
from src.persistence.models import ReviewFinding
from src.ui.app import report_layers, report_view
from tests.test_w22_reuse_hint import service, upload, workspace


MAIN = "保险人对下列情形不予赔偿："
ITEM = "（一）被保险人的遗传性疾病、先天性畸形。"
ARTICLE = f"第六条 责任免除\n{MAIN}\n{ITEM}"


def _clauses(text):
    return clause_extractor({"mode": "rule_based", "text": text})["clauses"]


def _hits(text):
    return [
        hit for clause in _clauses(text)
        for hit in evaluate_rules(clause["text"], clause["start_offset"],
                                  article_parts=clause.get("article_parts", ()))
        if hit["rule_id"] == "R-ABSOLUTE-EXEMPTION"
    ]


def test_inline_items_link_to_one_main_and_preserve_the_top_level_clause():
    items = ("（一）被保险人的故意行为；", "（二）所列遗传性疾病。")
    text = "第六条 " + MAIN + "".join(items)
    clause, = _clauses(text)
    head, *parts = clause["article_parts"]
    assert clause["text"] == text
    assert head["parent_main_clause"]["text"] == head["text"] == MAIN
    assert head["parent_main_clause"]["start_offset"] == head["start_offset"]
    assert [part["text"] for part in parts] == list(items)
    assert all(part["parent_main_clause"] == head["parent_main_clause"] for part in parts)
    assert [hit["matched_text"] for hit in _hits(text)] == list(items)


def test_insurer_pronoun_resolves_in_the_same_main_sentence():
    text = "第六条 责任免除\n保险人承保本险，其对下列情形不予赔偿：\n" + ITEM
    hit, = _hits(text)
    assert hit["context_evidence"]["main_clause"]["text"].startswith("保险人承保本险")


def test_uses_the_main_predicate_after_an_exclusion_reference():
    prefix = "除主险规定保险人不予赔偿的事项外，对下列事项，"
    assert _hits(f"第五条 {prefix}保险人仍应赔偿：\n{ITEM}") == []
    hit, = _hits(f"第五条 {prefix}保险人也不予赔偿：\n{ITEM}")
    assert hit["matched_text"] == ITEM


def test_soft_line_wrap_preserves_both_original_spans():
    main = "对下列费用或\n情形，保险人也不予赔偿："
    item = "（一）被保险人的\n先天性畸形。"
    text = f"第六条 责任免除\n{main}\n{item}"
    hit, = _hits(text)
    assert [span["text"] for span in hit["context_evidence"].values()] == [main, item]
    for span in hit["context_evidence"].values():
        assert text[span["start_offset"]:span["end_offset"]] == span["text"]


@pytest.mark.parametrize("main", [
    "在本合同效力中止期间，保险人对下列情形不予赔偿：",
    "保险人须对下列免责条款履行提示说明义务：",
    "未依法提示时，下列免责条款不产生效力：",
    "本公司承担保险责任，不受下列免责限制：",
    "保险人在下列情形负责赔偿：",
    "甲方对下列情形不予赔偿：",
    "投保人提出申请，其对下列情形不予赔偿：",
    "保险人已承保，被保险人知悉，其对下列情形不予赔偿：",
    "被保险人咨询保险人，其对下列情形不予赔偿：",
    "保险人已承保。其对下列情形不予赔偿：",
])
def test_context_guards_require_own_insurance_denial(main):
    assert _hits(f"第六条 约定\n{main}\n{ITEM}") == []


def test_section_heading_keeps_process_guard():
    assert _hits(f"第六条 效力中止与恢复\n{MAIN}\n{ITEM}") == []


def test_rejects_disease_definition_even_after_a_denial_intro():
    definition = "（一）先天性畸形、变形和染色体异常（Q00-Q99）是一般优先分类章。"
    assert _hits(f"第六条 约定\n{MAIN}\n{definition}") == []
    assert _hits(definition) == []


def test_no_cross_article_or_separate_agreement_link():
    assert _hits(f"第一条 {MAIN}\n第二条 释义\n{ITEM}") == []
    item = "（一）被保险人的故意行为；"
    text = f"第一条 {MAIN}\n{item}\n特别约定如下：\n{ITEM}"
    hit, = _hits(text)
    assert hit["matched_text"] == item


def test_nested_intro_alone_does_not_count_as_an_exemption_object():
    text = f"第五条 {MAIN}\n（一）被保险人有下列情形之一者：\n1．故意行为。"
    assert _hits(text) == []


def test_context_uses_original_unicode_offsets_after_a_previous_article():
    text = "前言🙂\n第一条 合同生效。\n" + ARTICLE
    hit, = _hits(text)
    evidence = hit["context_evidence"]
    assert evidence["main_clause"]["text"] == MAIN
    assert evidence["exemption_clause"]["text"] == ITEM
    for span in evidence.values():
        assert text[span["start_offset"]:span["end_offset"]] == span["text"]
    assert hit["start_offset"] == text.index(ITEM)
    assert _hits(ITEM) == []
    assert evaluate_rules("甲方不承担任何责任。")[0]["rule_id"] == "R-ABSOLUTE-EXEMPTION"


def test_real_api_review_keeps_both_spans_in_json_markdown_and_ui(workspace):
    owner, _, _, db = workspace
    result = upload(owner, ARTICLE)
    compliance = result["rule_result"]["compliance_result"]
    finding, = compliance["findings"]
    assert compliance["risk_score"] == 80
    assert finding["basis"]["kind"] == "rule_match"
    pair, = finding["context_evidence"]
    with db.session() as session:
        saved, = list(session.scalars(select(ReviewFinding).where(
            ReviewFinding.review_id == result["review_id"], ReviewFinding.origin == "rule"
        )))
        assert saved.detail_json["basis"] == finding["basis"]
        assert saved.detail_json["context_evidence"] == [pair]
    download = owner.get(f"/api/review/{result['review_id']}/report")
    assert download.status_code == 200
    assert download.text == result["report_markdown"]
    shown = report_view(result).clause_rows[0][-1]
    raw = report_layers(result).raw_rows[0][-1]
    for label, span in (("拒赔主句", pair["main_clause"]), ("免责列举句", pair["exemption_clause"])):
        evidence = f"{label} [{span['start_offset']}, {span['end_offset']}) {span['text']}"
        assert all(evidence in value for value in (download.text, shown, raw))
