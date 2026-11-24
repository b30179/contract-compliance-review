"""Exercise the audit's regressions without using business records or native models."""
from datetime import date, datetime, timedelta
from importlib.metadata import PackageNotFoundError
import json

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event, select

from scripts import launch_project, preflight_env
from src.agents.replay import replay_review, run_stepwise_state
from src.agents.rule_basis import enrich_findings
from src.api.workspace import create_workspace_app
from src.notify.service import SHANGHAI
from src.persistence import Database
from src.persistence.models import ObligationAudit
from src.services import human_review
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from src.ui.workspace import comparable_contracts, notification_table, ocr_tables_html, reminder_run_status
from tests.test_w4_persistence import fixture_result
from tests.test_w10_replay import checked, extracted, REVIEW_DATE, TEXT


@pytest.fixture
def workspace(tmp_path):
    database = Database.for_sqlite_fixture(":memory:")
    database.migrate()
    app = create_workspace_app(ReviewService(tmp_path), database=database, with_ui=False, prepare=False)
    owner, other = TestClient(app), TestClient(app)
    for client in (owner, other):
        client.get("/api/auth/me").raise_for_status()
    facade = app.state.workspace
    principal = facade.auth.anonymous_principal(owner.cookies.get(ANON_COOKIE))
    try:
        yield owner, other, facade, principal
    finally:
        owner.close()
        other.close()
        database.dispose()


def test_obligation_changes_keep_owner_history_and_only_open_items_eligible(workspace):
    owner, other, facade, principal = workspace
    contract = facade.repository.save_review(fixture_result(), principal)["id"]
    today = datetime.now(SHANGHAI).date()
    due = (today + timedelta(days=14)).isoformat()
    items = []
    for content in ("第一项验收", "第二项验收"):
        response = owner.post("/api/obligations", json={"contract_id": contract, "content": content,
            "due_date": due, "source_note": "测试夹具日期依据"})
        response.raise_for_status()
        items.append(response.json())
    urls = ["/api/obligations/" + item["id"] for item in items]
    metrics = owner.get("/api/dashboard").json()["metrics"]
    assert (metrics["due_within_90"], metrics["due_obligations_within_90"]) == (1, 2)
    assert owner.post("/api/reminders/run").json()["created_count"] == 2

    correction = {"action": "reschedule", "expected_revision": 1,
        "due_date": (today + timedelta(days=105)).isoformat(), "source_note": "更正日期的测试夹具依据"}
    assert other.patch(urls[0], json=correction).status_code == 404
    assert owner.patch(urls[0], json={**correction, "source_note": ""}).status_code == 422
    revised = owner.patch(urls[0], json=correction)
    assert revised.status_code == 200 and revised.json()["revision"] == 2
    assert revised.json()["due_date"] == correction["due_date"]
    assert owner.patch(urls[0], json={**correction, "expected_revision": 2}).json()["revision"] == 2
    assert owner.patch(urls[0], json={"action": "complete", "expected_revision": 1}).status_code == 409
    metrics = owner.get("/api/dashboard").json()["metrics"]
    assert (metrics["due_within_90"], metrics["due_obligations_within_90"]) == (1, 1)
    assert owner.patch(urls[0], json={"action": "complete", "expected_revision": 2}).json()["status"] == "completed"
    assert owner.patch(urls[1], json={"action": "cancel", "expected_revision": 1}).json()["status"] == "cancelled"
    assert owner.patch(urls[1], json={**correction, "expected_revision": 2}).status_code == 409
    assert owner.post("/api/reminders/run").json()["checked_count"] == 0
    notifications = owner.get("/api/obligations").json()["notifications"]
    assert len(notifications) == 2
    assert {row["due_date"] for row in notifications} == {due}
    assert notification_table(notifications, open_revisions={}).count("历史记录") == 2
    with facade.database.session() as session:
        revisions = list(session.scalars(select(ObligationAudit).where(
            ObligationAudit.obligation_id == items[0]["id"]).order_by(ObligationAudit.revision)))
        assert [row.revision for row in revisions] == [1, 2, 3]
        assert revisions[1].before_json["due_date"] == due
        assert revisions[1].after_json["source_note"] == correction["source_note"]


def test_notification_dates_follow_revisions_and_missing_history_is_unknown(workspace):
    owner, other, facade, principal = workspace
    repo = facade.repository
    contract = repo.save_review(fixture_result(), principal)["id"]
    row = repo.save_obligation(principal, contract, "隔离夹具验收", "2031-01-02", "原日期依据")
    assert repo.insert_notification_if_absent(row["id"], 1, 30)
    repo.change_obligation(principal, row["id"], action="reschedule", expected_revision=1,
                           due_date="2031-02-03", source_note="改期依据")
    assert repo.insert_notification_if_absent(row["id"], 2, 30)
    url = "/api/obligations"
    def dates():
        return {note["revision"]: note["due_date"] for note in owner.get(url).json()["notifications"]}
    assert dates() == {1: "2031-01-02", 2: "2031-02-03"}
    assert other.get(url).json()["notifications"] == []
    with facade.database.session() as session:
        audit = session.scalars(select(ObligationAudit).where(
            ObligationAudit.obligation_id == row["id"], ObligationAudit.revision == 1)).one()
        audit.after_json = {}
    assert dates() == {1: None, 2: "2031-02-03"}
    assert "日期待核" in notification_table(owner.get(url).json()["notifications"], open_revisions={row["id"]: 2})


def test_manual_check_refresh_is_private_and_does_not_replace_automatic_status(workspace):
    owner, other, facade, principal = workspace
    today = datetime.now(SHANGHAI).date()
    contract = facade.repository.save_review(fixture_result(), principal)["id"]
    item = facade.repository.save_obligation(principal, contract, "隔离履约事项", today.isoformat(), "测试依据")
    automatic = facade.reminders.run_once(actor="startup_catchup", today=today)
    assert automatic["created_obligation_ids"] == [item["id"]]
    auto_summary = other.get("/api/health").json()["scheduler"]["last_run"]
    assert auto_summary["actor"] == "startup_catchup"
    assert "created_obligation_ids" not in auto_summary

    manual = owner.post("/api/reminders/run").raise_for_status().json()
    assert manual["actor"] == "manual" and manual["duplicate_or_changed_count"] == 1
    owner_data = owner.get("/api/obligations").raise_for_status().json()
    assert owner_data["last_manual_run"]["completed_at_utc"] == manual["completed_at_utc"]
    assert "created_obligation_ids" not in owner_data["last_manual_run"]
    assert owner_data["scheduler"]["last_run"] == auto_summary
    stranger = other.get("/api/obligations").raise_for_status().json()
    assert stranger["last_manual_run"] is None and stranger["notifications"] == []
    assert other.get("/api/health").json()["scheduler"]["last_run"] == auto_summary
    assert "最近启动补检" in reminder_run_status(owner_data)
    assert "最近手动检查" in reminder_run_status(owner_data)
    assert "暂无当前身份的手动检查记录" in reminder_run_status(stranger)


def test_automatic_reminders_across_calendar_windows_do_not_duplicate(workspace):
    _, _, facade, principal = workspace
    repo = facade.repository
    contract = repo.save_review(fixture_result(), principal)["id"]
    due = date(2031, 5, 7)
    repo.save_obligation(principal, contract, "隔离跨日事项", due.isoformat(), "测试依据")
    day_offsets = (91, 90, 61, 60, 31, 30, 0, -1, -2)
    results = [
        facade.reminders.run_once(today=due - timedelta(days=days), actor="scheduler")
        for days in day_offsets
    ]
    assert [run["created_count"] for run in results] == [0, 1, 0, 1, 0, 1, 0, 1, 0]
    notices = repo.list_notifications(principal)
    assert len(notices) == 4 and {notice["threshold"] for notice in notices} == {90, 60, 30, -1}
    assert {notice["due_date"] for notice in notices} == {due.isoformat()}


def test_comparison_scope_and_input_responses(workspace):
    owner, other, facade, principal = workspace
    old, new, separate = [fixture_result(value.encode()) for value in ("第一条 支付十元", "第一条 支付二十元", "另一份合同")]
    cid = facade.repository.save_review(old, principal)["id"]
    facade.repository.save_review(new, principal, contract_id=cid)
    facade.repository.save_review(separate, principal)
    group = comparable_contracts(owner.get("/api/contracts").json())
    assert list(group) == [cid]
    assert {review_id for _, review_id in group[cid][1]} == {old["review_id"], new["review_id"]}
    pair = {"left_id": old["review_id"], "right_id": new["review_id"]}
    assert owner.post("/api/compare", json=pair).status_code == 200
    assert other.post("/api/compare", json=pair).status_code == 404
    for value in (separate["review_id"], old["review_id"], [], ""):
        result = owner.post("/api/compare", json={**pair, "right_id": value})
        assert result.status_code == 422, result.text


def test_same_content_history_does_not_sort_review_json_in_the_database(workspace):
    _, _, facade, principal = workspace
    old, newer, attachment = [fixture_result(b"same-content history regression") for _ in range(3)]
    older_time = "2026-11-18T09:00:00+00:00"
    newer_time = "2026-11-18T10:00:00+00:00"
    old["created_at_utc"] = older_time
    newer["created_at_utc"] = attachment["created_at_utc"] = newer_time
    attachment["assessment_status"] = "attachment_context_only"
    for result in (old, newer, attachment):
        facade.repository.save_review(result, principal)
    statements = []

    def capture(_connection, _cursor, statement, *_args):
        statements.append(statement.upper())

    engine = facade.database.engine
    event.listen(engine, "before_cursor_execute", capture)
    try:
        hit = facade.repository.previous_same_content(principal, old["input_sha256"])
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert hit["review_id"] == newer["review_id"]
    scans = [statement for statement in statements if "JSON_EXTRACT" in statement]
    assert len(scans) == 1 and "ORDER BY" not in scans[0]


@pytest.mark.parametrize("include_basis,include_statute", [(False, False), (True, False), (True, True)])
def test_replay_matches_archives_with_their_original_provenance_schema(tmp_path, monkeypatch, include_basis, include_statute):
    from src.agents import supervisor

    monkeypatch.setattr(supervisor, "clause_extractor", extracted)
    monkeypatch.setattr(supervisor, "compliance_checker", checked)
    _, state = run_stepwise_state({"text": TEXT, "mode": "rule_based", "review_date": REVIEW_DATE})
    enrich_findings(state, include_basis=include_basis, include_statute_basis=include_statute)
    archive = tmp_path / "result.json"
    archive.write_text(json.dumps({"mode": "rule_based", "rule_result": state}), encoding="utf-8")
    before = archive.read_bytes()
    result = replay_review(archive)
    assert result["identical"], result["comparison"]
    assert archive.read_bytes() == before


def test_ocr_table_display_preserves_spans_and_treats_labels_as_plain_text():
    result = ocr_tables_html({"input_ocr_tables": [{"page": 7, "rows": [["<b>标签"], ["原文值"]],
        "cells": [{"row": 0, "text": "<b>标签", "rowspan": 1, "colspan": 2},
                  {"row": 1, "text": "原文值", "rowspan": 1, "colspan": 1}]}]})
    assert "识别表格（待复核）" in result and "第 7 页" in result
    assert 'colspan="2">&lt;b&gt;标签' in result


def test_missing_optional_data_leaves_the_workspace_available(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(human_review, "DATASET", tmp_path / "absent.json")
    laws = tmp_path / "data/processed/laws.jsonl"
    laws.parent.mkdir(parents=True)
    assert preflight_env.check_runtime_files(tmp_path) is False
    laws.write_text("{}\n", encoding="utf-8")
    assert preflight_env.check_runtime_files(tmp_path) is True
    assert "复核台账不可用" in capsys.readouterr().out
    database = Database.for_sqlite_fixture(":memory:")
    try:
        app = create_workspace_app(ReviewService(tmp_path), database=database, prepare=False)
        with TestClient(app) as client:
            assert client.get("/ui/01-dashboard/").status_code == 200
            assert client.get("/ui/10-human-review/").status_code == 200
    finally:
        database.dispose()


def test_launcher_only_prefers_environment_after_verification(tmp_path):
    preferred = tmp_path / ".runtime/venv/Scripts/python.exe"
    preferred.parent.mkdir(parents=True)
    preferred.touch()
    assert launch_project.project_python(tmp_path) == tmp_path / ".venv/Scripts/python.exe"
    (preferred.parents[1] / ".contract-review-ready").touch()
    assert launch_project.project_python(tmp_path) == preferred


def test_configured_ocr_with_missing_sdk_reports_unavailable(monkeypatch, capsys):
    from src.data_loader import ocr_tables

    def no_sdk():
        raise PackageNotFoundError("paddleocr")

    monkeypatch.setenv("CONTRACT_REVIEW_OCR_ENABLED", "1")
    monkeypatch.setattr(ocr_tables, "validate_sdk", no_sdk)
    assert preflight_env.check_ocr() is False
    assert "SDK 不齐" in capsys.readouterr().out
