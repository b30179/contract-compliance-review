"""Basis follows rule facts into storage and the report views."""
from copy import deepcopy
import json

import pytest
from sqlalchemy import select

from src.agents.compliance_checker import RISK_SCALE, evaluate_rules
from src.agents.report_generator import report_generator
from src.agents.rule_basis import basis_text, finding_basis
from src.persistence import Principal
from src.persistence.models import ReviewFinding
from src.runtime import ROOT
from src.ui.app import report_layers, report_view
from tests.test_w22_reuse_hint import service, upload, workspace
from tests.test_w4_persistence import fixture_result


@pytest.mark.parametrize(("text", "rule_id"), [
    ("双方约定适用《中华人民共和国合同法》。", "R-OLD-CONTRACT-LAW"),
    ("甲方不承担任何责任。", "R-ABSOLUTE-EXEMPTION"),
    ("本合同最终解释权归活动方所有。", "R-UNILATERAL-DISCRETION"),
    ("每逾期一天，乙方按逾期金额的千分之三支付违约金。", "R-DAILY-PENALTY"),
    ("第二条 质量要求： 。", "R-TEMPLATE-BLANK"),
])
def test_each_rule_basis_has_real_definition_and_verified_sample(text, rule_id):
    hits = evaluate_rules(text, start_offset=11)
    hit, = [item for item in hits if item["rule_id"] == rule_id]
    finding = {"matched_rules": [hit], "risk_level": hit["risk_level"]}
    original = deepcopy(finding)
    basis = finding_basis(finding)
    entry, = basis["rules"]
    assert basis["kind"] == "rule_match"
    assert entry["rule_id"] == entry["definition"]["symbol"] == rule_id
    assert rule_id in (ROOT / entry["definition"]["path"]).read_text(encoding="utf-8")
    assert entry["category"] in basis_text(basis)
    for reference in entry["sample_refs"]:
        sample, = [item for item in json.loads((ROOT / reference["path"]).read_bytes())
                   if item["id"] == reference["id"]]
        assert any(item["rule_id"] == rule_id for item in evaluate_rules(sample["text"]))
    assert finding == original
    assert text[hit["start_offset"] - 11:hit["end_offset"] - 11] == hit["matched_text"]


def test_two_rules_keep_both_bases_in_markdown_and_views():
    text = "根据《合同法》，甲方不承担任何责任。"
    result = fixture_result(text.encode())
    rule = result["rule_result"]
    rule["mode"] = "rule_based"
    compliance = rule["compliance_result"]
    hits = evaluate_rules(text)
    compliance.update(status="success", risk_score=80, risk_score_scale=RISK_SCALE)
    finding = compliance["findings"][0]
    finding.update(matched_rules=hits, risk_level="高")
    original = deepcopy(rule)
    report = report_generator(rule)["report_result"]["markdown"]
    assert "判定口径依据" in report and "依据法条：无匹配法条" in report
    basis = report_view(result).clause_rows[0][-1]
    assert basis == report_layers(result).raw_rows[0][-1]
    for rule_id in ("R-OLD-CONTRACT-LAW", "R-ABSOLUTE-EXEMPTION"):
        assert rule_id in basis and rule_id in report
    assert "80/100" in report and rule == original


def test_storage_marks_unmatched_rule_and_model_advisory_separately(workspace):
    _, _, facade, db = workspace
    result = fixture_result("甲方按约交货。".encode())
    result["llm_result"]["suggestions"] = [{"clause_index": 0, "risk_level": "中",
                                          "evidence": "甲方按约交货。", "opinion": "合成建议"}]
    original = deepcopy(result)
    facade.repository.save_review(result, Principal("anonymous", "w22-basis-fixture"))
    with db.session() as session:
        found = {row.origin: row.detail_json for row in session.scalars(select(ReviewFinding).where(
            ReviewFinding.review_id == result["review_id"]))}
    assert found["rule"]["basis"]["kind"] == "checked_no_hit"
    assert found["llm"]["basis"]["kind"] == "model_advisory"
    assert found["llm"]["basis"]["rules"] == []
    assert (ROOT / found["llm"]["basis"]["source"]["path"]).is_file()
    assert "模型建议出处" in report_view(result).llm_metadata
    assert result == original


def test_actual_review_exposes_and_persists_the_same_basis(workspace):
    owner, _, _, db = workspace
    result = upload(owner)
    assert result["rule_result"]["compliance_result"]["risk_score"] == 80
    findings = result["rule_result"]["compliance_result"]["findings"]
    assert findings and all("basis" in finding for finding in findings)
    shown = result["display_rule_result"]["compliance_result"]["findings"]
    assert [row["basis"] for row in findings] == [row["basis"] for row in shown]
    with db.session() as session:
        rows = list(session.scalars(select(ReviewFinding).where(
            ReviewFinding.review_id == result["review_id"], ReviewFinding.origin == "rule"
        ).order_by(ReviewFinding.clause_index)))
        assert [row.detail_json["basis"] for row in rows] == [row["basis"] for row in findings]
        assert [row.start_offset for row in rows] == [row["start_offset"] for row in findings]
        assert [row.end_offset for row in rows] == [row["end_offset"] for row in findings]
    downloaded = owner.get("/api/review/" + result["review_id"] + "/report")
    assert downloaded.text == result["report_markdown"]
    assert "判定口径依据" in downloaded.text and "验证样本 RS-03" in downloaded.text


def test_legacy_missing_record_is_not_promoted_to_a_rule_hit():
    assert finding_basis({"risk_level": "高", "matched_rules": []})["kind"] == "unrecorded"
    historical = finding_basis({"matched_rules": [{"rule_id": "historical-id"}]})
    assert historical["rules"][0]["definition"] is None
    assert "历史规则定义未定位" in basis_text(historical)
