"""One rule review must carry the same meaning through all renderers."""
from copy import deepcopy

import pytest

from src.agents.report_generator import failure_markdown, report_generator
from src.agents.risk_state import risk_score_state_note
from src.services.analytics import build_analytics
from src.ui.app import collaboration_view, report_view
from src.ui.workspace import chart_html, risk_state_notice, template_blank_notice


def make_review(state):
    findings, score, errors = [], None, []
    extraction = {"status": "success", "clauses": []}
    compliance_status = "success"
    if state in ("checked_no_hit", "hit", "incomplete"):
        level = "未判定" if state == "checked_no_hit" else "高"
        findings = [{"clause_index": 0, "clause_type": "责任", "text": "合成测试片段。",
                     "risk_level": level, "matched_rules": [], "candidates": []}]
        extraction["clauses"] = [{"text": findings[0]["text"]}]
        score = None if state == "checked_no_hit" else 80
    if state == "no_clause":
        compliance_status = "empty"
        extraction["status"] = "empty"
    if state == "template_blank":
        compliance_status = "skipped"
        extraction["template_blank"] = {"is_mostly_blank": True}
    if state == "incomplete":
        errors = [{"stage": "report_generator", "error_type": "FixtureError", "message": "模拟故障"}]
    rule = {"mode": "rule_based", "extraction_result": extraction, "errors": errors,
            "compliance_result": {"status": compliance_status, "findings": findings, "risk_score": score}}
    rule.update(report_generator(rule))
    return {"review_id": "fixture-" + state, "rule_result": rule, "mode": "rule_based",
            "status": rule["report_result"]["status"], "created_at_utc": "2026-11-09T00:00:00Z",
            "report_markdown": rule["report_result"]["markdown"]}


@pytest.mark.parametrize(("state", "label"), [
    ("hit", "已命中规则信号"),
    ("checked_no_hit", "已检查，未命中规则信号"),
    ("no_clause", "未抽取到可校验条款"),
    ("incomplete", "审查未完成"),
    ("template_blank", "空白模板，已跳过实质审查"),
])
def test_report_and_ui_share_status_and_explanation(state, label):
    result = make_review(state)
    original = deepcopy(result)
    note = risk_score_state_note(state)
    for rendered in (result["report_markdown"], report_view(result).summary,
                     collaboration_view(result).compliance, risk_state_notice(result)):
        assert label in rendered
        assert note in rendered
        if state in {"checked_no_hit", "no_clause", "template_blank"}:
            assert "0 / 100" not in rendered and "0/100" not in rendered
    data = build_analytics([result])
    chart = data["charts"][1]
    if state == "incomplete":
        assert data["summary"]["review_count"] == 0
        assert not chart["risk_score_states"]
    else:
        assert chart["risk_score_states"] == [{"state": state, "label": label, "note": note}]
        assert label in chart_html(chart) and note in chart_html(chart)
    assert result == original


def test_display_candidate_filter_does_not_change_raw_risk_status():
    result = make_review("checked_no_hit")
    result["display_rule_result"] = deepcopy(result["rule_result"])
    result["display_rule_result"]["compliance_result"]["findings"] = []
    assert "未判定（已检查，未命中规则信号）" in report_view(result).summary
    assert "未判定（已检查，未命中规则信号）" in collaboration_view(result).compliance


def test_failure_report_keeps_the_existing_score_and_marks_incomplete():
    result = make_review("incomplete")
    assert "80/100" in result["report_markdown"]
    assert "80 / 100" in report_view(result).summary
    fallback = failure_markdown(result["rule_result"])
    assert "80/100" in fallback
    assert risk_score_state_note("incomplete") in fallback


def test_statistics_distinguish_completed_no_hit_from_no_records():
    empty_chart = build_analytics([])["charts"][1]
    checked_chart = build_analytics([make_review("checked_no_hit")])["charts"][1]
    assert empty_chart["denominator"] == checked_chart["denominator"] == 0
    assert "当前没有可统计的审查记录" in chart_html(empty_chart)
    assert "暂无命中条款" in chart_html(checked_chart)
    assert "已检查，未命中规则信号" in chart_html(checked_chart)


def test_input_notice_matches_across_the_blank_template_views():
    result = make_review("template_blank")
    title = "未填写模板，已跳过实质审查"
    assert title in result["report_markdown"]
    assert title in report_view(result).mode
    assert title in template_blank_notice(result)
