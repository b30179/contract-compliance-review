"""P0-b: a null rule-priority index must say why it is undetermined.

The index itself is unchanged (null when no rule matched). What is added is the
meaning of that null: checked and nothing matched, no clause to check, review
unfinished, or a blank template that was skipped.
"""
from src.agents.report_generator import report_generator
from src.agents.risk_state import (RISK_SCORE_STATES, risk_score_state,
                                   risk_score_state_label, risk_score_state_note)
from src.ui.app import report_view


def compliance(**kwargs):
    base = {"status": "success", "findings": [], "risk_score": None}
    base.update(kwargs)
    return base


def finding(level="未判定"):
    return {"clause_index": 0, "clause_type": "其他", "text": "第一条 原文。",
            "risk_level": level, "matched_rules": [], "candidates": [],
            "opinion": "人工复核"}


def test_checked_without_hit_differs_from_no_clause():
    checked = risk_score_state(compliance(findings=[finding()]))
    assert checked == "checked_no_hit"
    assert risk_score_state(compliance(status="empty")) == "no_clause"
    assert checked != risk_score_state(compliance(status="empty"))


def test_hit_incomplete_and_blank_template_states():
    assert risk_score_state(compliance(risk_score=80, findings=[finding("高")])) == "hit"
    assert risk_score_state(compliance(status="partial")) == "incomplete"
    assert risk_score_state(compliance(), errors=[{"stage": "x", "error_type": "E", "message": "m"}]) == "incomplete"
    blank = risk_score_state(compliance(), extraction={"template_blank": {"is_mostly_blank": True}})
    assert blank == "template_blank"


def test_every_state_has_a_human_label_and_a_note():
    for state_id in RISK_SCORE_STATES:
        assert risk_score_state_label(state_id)
        assert risk_score_state_note(state_id)
        assert state_id not in risk_score_state_label(state_id)


def test_report_explains_why_the_index_is_undetermined():
    state = {"mode": "rule_based", "title": "夹具", "contract_id": "fixture-1",
             "compliance_result": compliance(findings=[finding()]),
             "extraction_result": {"status": "success", "clauses": [{"text": "第一条 原文。"}]},
             "errors": []}
    markdown = report_generator(state)["report_result"]["markdown"]
    assert "未判定（null）" in markdown
    assert "已检查，未命中规则信号" in markdown
    assert "不是违法概率" in markdown


def test_report_keeps_blank_template_wording():
    state = {"mode": "rule_based", "title": "夹具", "contract_id": "fixture-2",
             "compliance_result": compliance(),
             "extraction_result": {"status": "success", "clauses": [],
                                   "template_blank": {"is_mostly_blank": True}},
             "errors": []}
    markdown = report_generator(state)["report_result"]["markdown"]
    assert "未判定（null）" in markdown
    assert "空白模板，已跳过实质审查" in markdown


def test_ui_score_line_states_the_reason_and_keeps_rows():
    result = {"review_id": "fixture-review", "filename": "fixture.txt", "mode": "rule_based",
              "mode_label": "离线规则", "elapsed_seconds": 1.25,
              "rule_result": {"text": "第一条 原文。", "clauses": [{"text": "第一条 原文。"}],
                              "compliance_result": compliance(findings=[finding()])},
              "llm_result": {"status": "skipped", "model": None, "attempted_calls": 0,
                             "successful_calls": 0, "usage": {}},
              "report_markdown": "# 结果测试夹具"}
    view = report_view(result)
    assert "未判定（已检查，未命中规则信号）" in view.summary
    assert "未命中不等于合同没有风险" in view.summary
    assert "0 / 100" not in view.summary
    assert view.risk_rows == [["高", 0], ["中", 0], ["低", 0], ["未判定", 1]]


def test_ui_score_line_states_other_reasons():
    result = {"review_id": "fixture-review", "filename": "fixture.txt", "mode": "rule_based",
              "mode_label": "离线规则", "elapsed_seconds": 1.25,
              "rule_result": {"text": "第一条 原文。", "clauses": [],
                              "compliance_result": compliance(status="empty")},
              "llm_result": {"status": "skipped", "model": None, "attempted_calls": 0,
                             "successful_calls": 0, "usage": {}},
              "report_markdown": "# 结果测试夹具"}
    view = report_view(result)
    assert "未判定（未抽取到可校验条款）" in view.summary
