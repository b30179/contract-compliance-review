"""HTTP and SQLite fixtures verify additive statute metadata and unchanged candidates."""
from copy import deepcopy
from unittest.mock import patch

from sqlalchemy import select

from src.agents import rule_statute_basis as basis
from src.persistence.models import ReviewFinding
from tests.test_w22_reuse_hint import service, workspace, upload


def test_api_persistence_keeps_statutes_separate_from_retrieved_candidates(workspace, service):
    owner, _, _, database = workspace
    captured = {}
    run = service._run_rules

    def record(*args, **kwargs):
        result = run(*args, **kwargs)
        captured["before"] = deepcopy(result)
        return result

    with patch.object(service, "_run_rules", side_effect=record):
        result = upload(owner)
    before = captured["before"]["compliance_result"]
    raw = result["rule_result"]["compliance_result"]
    displayed = result["display_rule_result"]["compliance_result"]
    assert raw["law_ref"] == before["law_ref"]
    assert raw["risk_score"] == before["risk_score"]
    for old, finding, shown in zip(before["findings"], raw["findings"], displayed["findings"]):
        assert finding["matched_rules"] == old["matched_rules"]
        assert finding["candidates"] == old["candidates"]
        assert finding["statute_basis"] == shown["statute_basis"]
    first = raw["findings"][0]["statute_basis"]
    assert first["entries"][0]["rule_id"] == "R-ABSOLUTE-EXEMPTION"
    assert len(first["entries"][0]["statutes"]) == 9
    with database.session() as session:
        saved = list(session.scalars(select(ReviewFinding).where(
            ReviewFinding.review_id == result["review_id"], ReviewFinding.origin == "rule"
        ).order_by(ReviewFinding.clause_index)))
        assert [row.detail_json["statute_basis"] for row in saved] == [row["statute_basis"] for row in raw["findings"]]
    loaded = owner.get("/api/review/" + result["review_id"])
    assert loaded.status_code == 200
    assert loaded.json()["rule_result"]["compliance_result"]["findings"][0]["statute_basis"] == first


def test_missing_map_keeps_http_review_and_report_available(workspace, tmp_path, monkeypatch):
    owner, _, _, _ = workspace
    monkeypatch.setattr(basis, "MAP_PATH", tmp_path / "absent-map.json")
    result = upload(owner)
    assert result["status"] == "success"
    assert all(finding["statute_basis"] == {} for finding in result["rule_result"]["compliance_result"]["findings"])
    assert "规则对应依据法条" not in result["report_markdown"]
    assert owner.get("/api/review/" + result["review_id"] + "/report").status_code == 200


def test_no_rule_hit_does_not_promote_retrieval_into_statute_basis(workspace):
    owner, _, _, _ = workspace
    result = upload(owner, content="第一条 交付\n乙方按约交付货物。")
    findings = result["rule_result"]["compliance_result"]["findings"]
    assert findings and all(not finding["matched_rules"] for finding in findings)
    assert all(finding["statute_basis"] == {} for finding in findings)
