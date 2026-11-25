"""履约调度启动与恢复测试，仅使用隔离 SQLite 和站内通知。"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from queue import Empty, Queue
from threading import Event
from time import monotonic, sleep

import pytest
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
from fastapi.testclient import TestClient

from src.api import workspace
from src.notify.service import DAILY_REMINDER_JOB_ID, SHANGHAI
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


def test_health_runtime_error_allows_clean_shutdown_and_recovers(reminder_app, monkeypatch):
    app, db, owner = reminder_app
    attempts = 0
    original_health = db.health

    def flaky_health():
        nonlocal attempts
        attempts += 1
        if attempts <= 2:
            raise RuntimeError("driver boom")
        return original_health()

    monkeypatch.setattr(db, "health", flaky_health)
    with TestClient(app) as client:
        _wait_for_scheduler(app)
        assert attempts >= 3
        assert _notification_count(app, owner) == 1
        assert client.get("/api/health").status_code == 200
    assert not app.state.reminders.status()["running"]


def test_persistent_health_runtime_error_does_not_crash_shutdown(reminder_app, monkeypatch):
    app, db, owner = reminder_app
    calls = 0

    def always_boom():
        nonlocal calls
        calls += 1
        raise RuntimeError("persistent driver boom")

    monkeypatch.setattr(db, "health", always_boom)

    async def exercise():
        async with app.router.lifespan_context(app):
            deadline = monotonic() + 3
            while calls < 2 and monotonic() < deadline:
                await asyncio.sleep(0.01)
            assert calls >= 2
        assert not app.state.reminders.status()["running"]
        assert _notification_count(app, owner) == 0

    asyncio.run(exercise())


def test_partial_status_uses_exponential_backoff_and_avoids_duplicate_inserts(reminder_app, monkeypatch):
    app, db, owner = reminder_app
    monkeypatch.setattr(workspace, "REMINDER_RETRY_SECONDS", 0.02, raising=False)
    monkeypatch.setattr(workspace, "REMINDER_PARTIAL_RETRY_SECONDS", 0.12, raising=False)
    monkeypatch.setattr(workspace, "REMINDER_PARTIAL_MAX_RETRY_SECONDS", 0.48, raising=False)

    # 1. monkeypatch run_once 返回 partial，验证不会按 0.02s 空转
    partial_calls = 0
    original_run_once = app.state.reminders.run_once

    def fake_partial_run_once(*args, **kwargs):
        nonlocal partial_calls
        partial_calls += 1
        return {"status": "partial", "actor": kwargs.get("actor", "startup_catchup"), "created_count": 1}

    monkeypatch.setattr(app.state.reminders, "run_once", fake_partial_run_once)
    with TestClient(app):
        sleep(0.28)
        assert partial_calls <= 3
        assert app.state.reminders.status()["consecutive_partial_runs"] == partial_calls

    # 2. 真实 SQLite 写入第一条成功、第二条失败触发 partial，再解除后验证不重复落库
    monkeypatch.setattr(app.state.reminders, "run_once", original_run_once)
    repo = app.state.workspace.repository
    now = datetime.now(SHANGHAI)
    first_ob = repo.list_active_obligations(owner)[0]
    first_id = first_ob["id"]
    second_id = repo.save_obligation(owner, first_ob["contract_id"], "隔离测试第二事项",
                                     (now.date() + timedelta(days=15)).isoformat(), "隔离测试第二日期依据")["id"]

    fail_second = Event()
    original_insert = repo.insert_notification_if_absent

    def partial_insert(obligation_id, revision, threshold, channel="in_app", message=None):
        if not fail_second.is_set() and obligation_id == second_id:
            raise StoreError(503, "partial_failure", "第二条写入失败")
        return original_insert(obligation_id, revision, threshold, channel=channel, message=message)

    monkeypatch.setattr(repo, "insert_notification_if_absent", partial_insert)
    with TestClient(app):
        assert app.state.reminders.status()["last_run"]["status"] == "partial"
        assert _notification_count(app, owner) == 1
        assert {row["obligation_id"] for row in repo.list_notifications(owner)} == {first_id}

        fail_second.set()
        _wait_for_scheduler(app)
        assert app.state.reminders.status()["last_run"]["status"] == "success"
        assert _notification_count(app, owner) == 2
        repeat = app.state.reminders.run_once(actor="scheduler")
        assert repeat["created_count"] == 0
        assert _notification_count(app, owner) == 2


def _scheduled_events(service):
    events = Queue()
    scheduler = service._scheduler
    scheduler.add_listener(events.put, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    return scheduler, events


def _bring_forward_daily_check(scheduler):
    scheduler.modify_job(DAILY_REMINDER_JOB_ID, next_run_time=datetime.now(timezone.utc) + timedelta(milliseconds=120))


def _scheduled_result(events):
    event = events.get(timeout=8)
    assert event.job_id == DAILY_REMINDER_JOB_ID and event.exception is None
    return event.retval


def test_running_daily_check_recovers_in_same_job_and_resumes_regular_time(reminder_app, monkeypatch):
    app, _, owner = reminder_app
    service = app.state.reminders
    repo = app.state.workspace.repository
    original_scan = repo.due_obligation_window
    recovered = Event()

    def scan(*args, **kwargs):
        if recovered.is_set():
            return original_scan(*args, **kwargs)
        raise StoreError(503, "database_unavailable", "隔离夹具中断")

    # 将真实重试加速到 1 秒，启动补检已先于故障执行。
    monkeypatch.setattr(service, "retry_delay_seconds", lambda **_: 1)
    with TestClient(app) as client:
        initial = repo.list_obligations(owner)[0]
        repo.save_obligation(owner, initial["contract_id"], "隔离测试新事项", initial["due_date"], "日期依据")
        scheduler, events = _scheduled_events(service)
        regular = scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time
        monkeypatch.setattr(repo, "due_obligation_window", scan)
        _bring_forward_daily_check(scheduler)
        assert _scheduled_result(events)["status"] == "unavailable"
        assert len(scheduler.get_jobs()) == 1
        assert scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time < regular

        recovered.set()
        result = _scheduled_result(events)
        assert result["actor"] == "scheduler" and result["status"] == "success"
        assert (result["created_count"], result["duplicate_or_changed_count"]) == (1, 1)
        assert _notification_count(app, owner) == 2
        assert client.get("/api/health").json()["scheduler"]["last_run"]["status"] == "success"
        assert scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time == regular


def test_daily_partial_uses_backoff_and_recovers_only_missing_rows(reminder_app, monkeypatch):
    app, _, owner = reminder_app
    service = app.state.reminders
    repo = app.state.workspace.repository
    original_insert = repo.insert_notification_if_absent
    with TestClient(app):
        initial = repo.list_obligations(owner)[0]
        today = datetime.now(SHANGHAI).date()
        repo.save_obligation(owner, initial["contract_id"], "隔离测试前序事项",
                             (today + timedelta(days=15)).isoformat(), "测试依据")
        last = repo.save_obligation(owner, initial["contract_id"], "隔离测试末尾事项",
                                    (today + timedelta(days=16)).isoformat(), "测试依据")

        def insert(obligation_id, *args, **kwargs):
            if obligation_id == last["id"]:
                raise StoreError(503, "database_unavailable", "隔离夹具写入中断")
            return original_insert(obligation_id, *args, **kwargs)

        monkeypatch.setattr(repo, "insert_notification_if_absent", insert)
        scheduler, events = _scheduled_events(service)
        _bring_forward_daily_check(scheduler)
        partial = _scheduled_result(events)
        assert (partial["status"], partial["created_count"]) == ("partial", 1)
        elapsed = (scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time
                   - datetime.fromisoformat(partial["completed_at_utc"])).total_seconds()
        assert 60 <= elapsed < 64
        assert _notification_count(app, owner) == 2

        _bring_forward_daily_check(scheduler)
        repeated = _scheduled_result(events)
        assert (repeated["status"], repeated["created_count"], repeated["duplicate_or_changed_count"]) == ("partial", 0, 2)
        elapsed = (scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time
                   - datetime.fromisoformat(repeated["completed_at_utc"])).total_seconds()
        assert 120 <= elapsed < 124
        assert _notification_count(app, owner) == 2

        monkeypatch.setattr(repo, "insert_notification_if_absent", original_insert)
        _bring_forward_daily_check(scheduler)
        result = _scheduled_result(events)
        assert (result["status"], result["created_count"], result["duplicate_or_changed_count"]) == ("success", 1, 2)
        assert _notification_count(app, owner) == 3


def test_shutdown_cancels_pending_daily_retry(reminder_app, monkeypatch):
    app, _, owner = reminder_app
    service = app.state.reminders
    repo = app.state.workspace.repository

    def unavailable(*args, **kwargs):
        raise StoreError(503, "database_unavailable", "隔离夹具中断")

    monkeypatch.setattr(service, "retry_delay_seconds", lambda **_: 1)
    original_scan = repo.due_obligation_window
    with TestClient(app):
        scheduler, events = _scheduled_events(service)
        regular = scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time
        monkeypatch.setattr(repo, "due_obligation_window", unavailable)
        _bring_forward_daily_check(scheduler)
        assert _scheduled_result(events)["status"] == "unavailable"
        retry_at = scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time
        assert retry_at < regular
    monkeypatch.setattr(repo, "due_obligation_window", original_scan)
    assert not scheduler.running and scheduler.get_jobs() == []
    remaining = max(0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    with pytest.raises(Empty):
        events.get(timeout=remaining + 0.25)
    assert _notification_count(app, owner) == 1


def test_shutdown_drains_inflight_daily_check(reminder_app, monkeypatch):
    app, _, owner = reminder_app
    service = app.state.reminders
    repo = app.state.workspace.repository
    ready, close_requested, closing, closed = Event(), Event(), Event(), Event()
    insert_started, allow_insert = Event(), Event()
    original_insert = repo.insert_notification_if_absent
    original_stop = service.stop

    def insert(*args, **kwargs):
        insert_started.set()
        if not allow_insert.wait(8):
            raise TimeoutError("测试未释放隔离通知写入")
        return original_insert(*args, **kwargs)

    def stop():
        closing.set()
        original_stop()

    def serve():
        with TestClient(app):
            ready.set()
            assert close_requested.wait(8)
        closed.set()

    with ThreadPoolExecutor(max_workers=1) as executor:
        serving = executor.submit(serve)
        try:
            assert ready.wait(8)
            first = repo.list_obligations(owner)[0]
            repo.save_obligation(owner, first["contract_id"], "关停时在途事项",
                                 first["due_date"], "测试日期依据")
            monkeypatch.setattr(repo, "insert_notification_if_absent", insert)
            monkeypatch.setattr(service, "stop", stop)
            scheduler, events = _scheduled_events(service)
            _bring_forward_daily_check(scheduler)
            assert insert_started.wait(8)
            close_requested.set()
            assert closing.wait(8)
            assert not closed.wait(0.35), "应用已关闭，但调度仍在等待写入通知"
        finally:
            allow_insert.set()
            close_requested.set()
        serving.result(timeout=8)
        assert closed.is_set()
        assert _scheduled_result(events)["created_count"] == 1
        assert not scheduler.running
        assert _notification_count(app, owner) == 2


def test_partial_backoff_stays_capped_during_prolonged_failure(reminder_app):
    app, _, _ = reminder_app
    service = app.state.reminders
    service._last_run = {"status": "partial"}
    service._consecutive_partial_runs = 10_000
    assert service.retry_delay_seconds(partial_base_seconds=60.0, partial_max_seconds=600.0) == 600
