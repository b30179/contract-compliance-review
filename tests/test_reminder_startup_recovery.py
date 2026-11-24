"""履约调度启动与恢复测试，仅使用隔离 SQLite 和站内通知。"""
import asyncio
from datetime import datetime, timedelta
from threading import Event
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from src.api import workspace
from src.notify.service import SHANGHAI
from src.persistence.database import Database, StoreError
from src.persistence.repository import Principal
from src.services.review import ReviewService
from tests.test_w4_persistence import fixture_result


@pytest.fixture
def reminder_app(monkeypatch):
    monkeypatch.setenv("CONTRACT_REVIEW_SMTP_ENABLED", "0")
    monkeypatch.setattr(workspace, "REMINDER_RETRY_SECONDS", 0.02, raising=False)
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    service = ReviewService()
    monkeypatch.setattr(service, "readiness", lambda: {"status": "ready"})
    app = workspace.create_workspace_app(service, database=db, with_ui=False, prepare=False)
    now = datetime.now(SHANGHAI)
    # 将隔离用例的每日触发排在未来，避免与启动补检的断言竞态。
    app.state.reminders.hour = (now.hour + 2) % 24
    repo = app.state.workspace.repository
    owner = Principal("anonymous", "a" * 64)
    contract = repo.save_review(fixture_result(), owner)
    repo.save_obligation(owner, contract["id"], "隔离测试事项",
                         (now.date() + timedelta(days=12)).isoformat(), "隔离测试日期依据")
    try:
        yield app, db, owner
    finally:
        db.dispose()


def _notification_count(app, owner):
    return len(app.state.workspace.repository.list_notifications(owner))


def _wait_for_scheduler(app):
    deadline = monotonic() + 3
    while monotonic() < deadline:
        if app.state.reminders.status()["running"]:
            return
        sleep(0.01)
    pytest.fail("数据库恢复后，履约调度没有启动")


def test_healthy_startup_and_restart_share_persisted_deduplication(reminder_app):
    app, _, owner = reminder_app
    with TestClient(app) as client:
        status = client.get("/api/health").raise_for_status().json()["scheduler"]
        assert status["running"]
        assert status["last_run"]["actor"] == "startup_catchup"
        assert status["last_run"]["created_count"] == 1
        assert _notification_count(app, owner) == 1
    assert not app.state.reminders.status()["running"]

    with TestClient(app) as client:
        status = client.get("/api/health").raise_for_status().json()["scheduler"]
        assert status["running"]
        assert status["last_run"]["created_count"] == 0
        assert status["last_run"]["duplicate_or_changed_count"] == 1
        assert _notification_count(app, owner) == 1


def test_configured_database_recovers_without_app_restart(reminder_app, monkeypatch):
    app, db, owner = reminder_app
    available = Event()
    original_health = db.health

    def health():
        if available.is_set():
            return original_health()
        return {"status": "unavailable", "configured": True}

    monkeypatch.setattr(db, "health", health)
    with TestClient(app) as client:
        initial = client.get("/api/health").raise_for_status().json()
        assert initial["database"]["status"] == "unavailable"
        assert not initial["scheduler"]["running"]
        assert _notification_count(app, owner) == 0

        available.set()
        _wait_for_scheduler(app)
        recovered = client.get("/api/health").raise_for_status().json()
        assert recovered["database"]["status"] == "ready"
        assert recovered["scheduler"]["last_run"]["actor"] == "startup_catchup"
        assert recovered["scheduler"]["last_run"]["created_count"] == 1
        assert _notification_count(app, owner) == 1
        repeat = app.state.reminders.run_once(actor="scheduler")
        assert repeat["created_count"] == 0
        assert repeat["duplicate_or_changed_count"] == 1
        assert _notification_count(app, owner) == 1


def test_failed_startup_scan_retries_even_after_successful_health_probe(reminder_app, monkeypatch):
    app, _, owner = reminder_app
    available = Event()
    repo = app.state.workspace.repository
    original_scan = repo.due_obligation_window

    def scan(*args, **kwargs):
        if not available.is_set():
            raise StoreError(503, "database_unavailable", "隔离夹具中断")
        return original_scan(*args, **kwargs)

    monkeypatch.setattr(repo, "due_obligation_window", scan)
    with TestClient(app) as client:
        initial = client.get("/api/health").raise_for_status().json()
        assert initial["database"]["status"] == "ready"
        assert not initial["scheduler"]["running"]
        assert initial["scheduler"]["last_run"]["status"] == "unavailable"

        available.set()
        _wait_for_scheduler(app)
        assert _notification_count(app, owner) == 1
        assert app.state.reminders.status()["last_run"]["status"] == "success"


def test_shutdown_ends_pending_retries_before_database_recovers(reminder_app, monkeypatch):
    app, db, owner = reminder_app
    calls = 0
    available = False
    original_health = db.health

    def health():
        nonlocal calls
        calls += 1
        if available:
            return original_health()
        return {"status": "unavailable", "configured": True}

    monkeypatch.setattr(db, "health", health)

    async def exercise():
        nonlocal available
        async with app.router.lifespan_context(app):
            deadline = monotonic() + 3
            while calls < 2 and monotonic() < deadline:
                await asyncio.sleep(0.01)
            assert calls >= 2
        calls_at_shutdown = calls
        available = True
        await asyncio.sleep(0.08)
        assert calls == calls_at_shutdown
        assert not app.state.reminders.status()["running"]
        assert _notification_count(app, owner) == 0

    asyncio.run(exercise())
