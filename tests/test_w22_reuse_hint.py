"""Exercise history through the owner-scoped workspace and a tiny local index."""
from datetime import datetime, timedelta
from html import unescape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from src.agents.risk_state import review_risk_score_state
from src.api.workspace import create_workspace_app
from src.persistence import Database, Principal, StoreError
from src.persistence.models import Review
from src.runtime import ROOT
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from src.ui.workspace import comparison_prefill, history_notice_html
from tests.test_rag import fixture_law
from tests.test_w4_persistence import fixture_result


TEXT = "第一条 责任\n甲方不承担任何责任。\n第二条 交付\n乙方在合同生效后七日内交付。"


@pytest.fixture(scope="module")
def service():
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="w22-history-", dir=parent) as directory:
        instance = ReviewService(Path(directory))
        instance.laws_path.parent.mkdir(parents=True)
        instance.laws_path.write_text(json.dumps(fixture_law(), ensure_ascii=False) + "\n", encoding="utf-8")
        assert instance.prepare_index()["status"] == "ready"
        yield instance


@pytest.fixture
def workspace(service):
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    app = create_workspace_app(service, database=db, with_ui=False, prepare=False)
    try:
        with TestClient(app) as owner, TestClient(app) as other:
            assert owner.get("/api/auth/me").status_code == 200
            assert other.get("/api/auth/me").status_code == 200
            yield owner, other, app.state.workspace, db
    finally:
        db.dispose()


def upload(client, content=TEXT, contract_id=""):
    response = client.post("/api/review", data={"mode": "rule_based", "contract_id": contract_id},
                           files={"file": ("w22-isolated-fixture.txt", content.encode("utf-8"), "text/plain")})
    assert response.status_code == 200, response.text
    return response.json()


def principal_for(client, facade):
    return facade.auth.anonymous_principal(client.cookies.get(ANON_COOKIE))


def test_same_bytes_reaudit_report_and_version_entry(workspace, service):
    owner, other, facade, db = workspace
    with patch.object(service, "_run_rules", wraps=service._run_rules) as runs:
        first = upload(owner)
        second = upload(owner)
    assert runs.call_count == 2
    assert "same_content_history" not in first
    assert first["review_id"] != second["review_id"]
    assert first["input_sha256"] == second["input_sha256"]
    assert review_risk_score_state(second) == ("hit", 80)
    with db.session() as session:
        old = session.get(Review, first["review_id"])
        new = session.get(Review, second["review_id"])
        expected = {"review_id": old.id, "created_at_utc": old.created_at_utc,
                    "result_sha256_prefix": old.result_sha256[:12]}
        assert old.contract_id == new.contract_id and new.review_sequence == 2
        assert old.result_json["report_markdown"] == first["report_markdown"]
        assert new.result_json["same_content_history"] == expected
    assert second["same_content_history"] == expected
    html = unescape(history_notice_html(second))
    assert expected["result_sha256_prefix"] in html
    assert f'left_id={first["review_id"]}&right_id={second["review_id"]}' in html
    downloaded = owner.get("/api/review/" + second["review_id"] + "/report")
    assert downloaded.text == second["report_markdown"]
    start = downloaded.text.splitlines()
    assert start[0].startswith("# ") and "本内容此前于" in start[2]
    assert expected["result_sha256_prefix"] in start[2] and "+08:00" in start[2]
    compared = owner.post("/api/compare", json={"left_id": first["review_id"], "right_id": second["review_id"]})
    assert compared.status_code == 200
    assert compared.json()["counts"]["modified"] == 0
    assert other.get("/api/review/" + second["review_id"]).status_code == 404
    metrics = facade.analytics(type("Request", (), {"cookies": dict(owner.cookies)})())["summary"]
    assert metrics["review_count"] == 2 and metrics["reviewed_contracts"] == 1


def test_other_bytes_in_explicit_group_have_no_hint(workspace):
    owner, _, facade, _ = workspace
    first = upload(owner)
    entity = facade.repository.list(principal_for(owner, facade))[0]["id"]
    second = upload(owner, TEXT.replace("七日", "八日"), contract_id=entity)
    assert first["input_sha256"] != second["input_sha256"]
    assert "same_content_history" not in second and not history_notice_html(second)


def test_other_owner_does_not_get_a_same_digest_hint(workspace):
    owner, other, _, _ = workspace
    first, second = upload(owner), upload(other)
    assert first["input_sha256"] == second["input_sha256"]
    assert "same_content_history" not in second


def test_prior_lookup_skips_failed_and_parse_only_results(workspace):
    owner, _, facade, _ = workspace
    repo = facade.repository
    principal = principal_for(owner, facade)
    start = datetime.fromisoformat("2026-10-28T00:00:00+00:00")
    candidates = []
    for index, (status, assessment) in enumerate((
            ("success", "completed"), ("success", "completed"),
            ("error", "incomplete"), ("success", "attachment_context_only"))):
        record = fixture_result(TEXT.encode())
        record.update(status=status, assessment_status=assessment,
                      created_at_utc=(start + timedelta(seconds=index)).isoformat())
        candidates.append(record)
        repo.save_review(record, principal)
    observed = repo.previous_same_content(principal, candidates[0]["input_sha256"])
    assert observed["review_id"] == candidates[1]["review_id"]
    assert repo.previous_same_content(Principal("user", principal.id), candidates[0]["input_sha256"]) is None


def test_archived_history_is_not_used_for_the_hint(workspace):
    owner, _, facade, _ = workspace
    repo = facade.repository
    principal = principal_for(owner, facade)
    first = fixture_result(TEXT.encode())
    saved = repo.save_review(first, principal)
    repo.archive(saved["id"], principal)
    assert repo.previous_same_content(principal, first["input_sha256"]) is None


def test_optional_history_query_failure_preserves_review(workspace):
    owner, _, facade, _ = workspace
    with patch.object(facade.repository, "previous_same_content",
                      side_effect=StoreError(503, "fixture_lookup_failed", "隔离夹具")):
        result = upload(owner)
    assert "same_content_history" not in result and result["status"] == "success"
    assert owner.get("/api/review/" + result["review_id"]).status_code == 200


def test_version_prefill_checks_both_scoped_choices():
    choices = [("旧", "old"), ("新", "new")]
    assert comparison_prefill(choices, {"left_id": "old", "right_id": "new"}) == ("old", "new")
    assert comparison_prefill(choices, {"left_id": "other", "right_id": "new"}) == (None, None)
    assert comparison_prefill(choices, {"left_id": "old", "right_id": "old"}) == (None, None)
