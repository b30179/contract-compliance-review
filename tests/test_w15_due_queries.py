"""SQL window filtering preserves reminder boundaries, ownership and counters."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event

from src.notify.service import ReminderService, build_due_candidates
from src.persistence.database import Database
from src.persistence.repository import Principal, Repository
from src.services.workspace import WorkspaceFacade
from tests.test_w4_persistence import fixture_result


@pytest.fixture
def obligations():
    db = Database.for_sqlite_fixture(':memory:')
    db.migrate()
    repo = Repository(db)
    owner, other = Principal('anonymous', 'a' * 64), Principal('anonymous', 'b' * 64)
    contract = repo.save_review(fixture_result(), owner)['id']
    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    for days in [-5, 0, 30, 31, 60, 61, 90, 91] + list(range(100, 200)):
        repo.save_obligation(owner, contract, 'synthetic due ' + str(days), (today + timedelta(days=days)).isoformat(), 'test only')
    repo.save_obligation(owner, contract, 'completed fixture', today.isoformat(), 'test only', status='completed')
    other_contract = repo.save_review(fixture_result(b'other synthetic'), other)['id']
    repo.save_obligation(other, other_contract, 'other owner', today.isoformat(), 'test only')
    archived = repo.save_review(fixture_result(b'archived synthetic'), owner)['id']
    repo.save_obligation(owner, archived, 'archived fixture', today.isoformat(), 'test only')
    repo.archive(archived, owner)
    yield db, repo, owner, today
    db.dispose()


def test_sql_window_reduces_materialized_rows_and_preserves_all_candidates(obligations):
    db, repo, owner, today = obligations
    raw = repo.list_active_obligations(owner)
    sql = []
    capture = lambda _c, _cur, statement, *_args: sql.append(statement)
    event.listen(db.engine, 'before_cursor_execute', capture)
    try: window = repo.due_obligation_window(owner, today=today)
    finally: event.remove(db.engine, 'before_cursor_execute', capture)
    assert window['active_count'] == len(raw) == 108
    assert len(window['items']) == 7
    before = {x['obligation_id'] for x in build_due_candidates(raw, today=today)}
    after = {x['obligation_id'] for x in build_due_candidates(window['items'], today=today)}
    assert before == after
    assert any('count(' in value.lower() for value in sql)
    assert any('obligations.due_date <=' in value.lower() for value in sql)


def test_sql_metrics_match_cumulative_30_60_90_and_expired_boundaries(obligations):
    _, repo, owner, today = obligations
    assert repo.obligation_metrics(owner, today=today) == {'within_30': 2, 'within_60': 4, 'within_90': 6, 'expired': 1}
    assert repo.obligation_metrics(Principal('anonymous', 'c' * 64), today=today) == {
        'within_30': 0, 'within_60': 0, 'within_90': 0, 'expired': 0}


def test_reminders_use_sql_window_keep_checked_count_and_remain_idempotent(obligations):
    _, repo, owner, today = obligations
    mailer = SimpleNamespace(status=lambda: {'status': 'not_enabled'})
    service = ReminderService(repo, mailer=mailer)
    with patch.object(repo, 'list_active_obligations', side_effect=AssertionError('Do not materialize all active rows')):
        first = service.run_once(principal=owner, today=today)
        second = service.run_once(principal=owner, today=today)
    assert first['status'] == 'success'
    assert first['checked_count'] == 108 and first['candidate_count'] == 7
    assert first['outside_window_or_unconfirmed_count'] == 101
    assert first['created_count'] == 7
    assert second['created_count'] == 0 and second['duplicate_or_changed_count'] == 7
    assert len(repo.list_notifications(owner)) == 7


def test_workspace_cards_use_sql_metrics_without_hiding_the_full_obligation_list(obligations):
    db, repo, owner, today = obligations
    facade = WorkspaceFacade(SimpleNamespace(), db)
    with patch.object(facade, 'principal', return_value=owner):
        data = facade.obligations(None)
    assert data['metrics'] == repo.obligation_metrics(owner, today=today)
    assert len(data['items']) == 109  # UI list includes future rows and the completed fixture.
