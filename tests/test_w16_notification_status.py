"""隔离SQLite＋模拟SMTP，绝不发送邮件或修改真库。"""
from contextlib import contextmanager
from datetime import date
import json
import os
from pathlib import Path
import secrets
import smtplib
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, select

from src.auth.models import AuthUserState
from src.auth.security import migrate_auth_v2
from src.auth.service import AuthService
from src.notify.mail import SMTPMailer, safe_mail_failure_reason
from src.notify.service import ReminderService
from src.persistence import Database, Principal, Repository
from src.persistence.models import SchemaMigration
from src.runtime import ROOT
from src.ui.workspace import notification_table
from tests.test_w4_persistence import fixture_result


class FixtureMailer:
    def __init__(self, outcome):
        self.outcome, self.attempts = outcome, 0

    def status(self):
        return {'status': 'ready'}

    def send(self, recipient, subject, body):
        self.attempts += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@contextmanager
def notification_fixture(outcome):
    secret, password = secrets.token_hex(48), secrets.token_hex(20)
    environment = {key: value for key, value in os.environ.items() if not key.startswith('CONTRACT_REVIEW_')}
    environment['CONTRACT_REVIEW_JWT_SECRET'] = secret
    with patch.dict('os.environ', environment, clear=True):
        database = Database.for_sqlite_fixture(':memory:')
        database.migrate()
        migrate_auth_v2(database)
        repository = Repository(database)
        auth = AuthService(database, jwt_secret=secret)
        email = 'synthetic.w16@example.invalid'
        created = auth.register(email, password)
        principal = Principal('user', created['user']['id'])
        with database.session() as session:
            state = session.get(AuthUserState, principal.id)
            state.verified_email = email
            state.email_verified_at_utc = '2026-11-08T00:00:00+00:00'
        contract = repository.save_review(fixture_result(b'W16 synthetic notification fixture'), principal)
        obligation = repository.save_obligation(principal, contract['id'], '合成通知验收事项', '2026-11-20',
                                                 '合成夹具日期，非业务事实，禁止导入真库')
        mailer = FixtureMailer(outcome)
        runner = ReminderService(repository, mailer=mailer)
        fixture = {'database': database, 'repository': repository, 'principal': principal,
                   'runner': runner, 'mailer': mailer, 'obligation': obligation,
                   'email': email, 'password': password}
        try:
            yield fixture
        finally:
            database.dispose()


def run(fixture):
    return fixture['runner'].run_once(principal=fixture['principal'], today=date(2026, 11, 8), actor='synthetic_test')


def notes(fixture):
    return fixture['repository'].list_notifications(fixture['principal'])


def test_exception_records_failure_and_preserves_original_reminder_body():
    with notification_fixture(TimeoutError('private-account@private.invalid raw SMTP body')) as fixture:
        result = run(fixture)
        rows = notes(fixture)
        message = next(row['message'] for row in rows if row['channel'] == 'in_app')
        email = next(row for row in rows if row['channel'] == 'email')
        assert result['email_failed_count'] == 1
        assert email['status'] == 'failed_not_retried'
        assert email['message'] == message + '（发送失败：连接超时）'
        assert 'private-account' not in json.dumps(rows) and 'private.invalid' not in json.dumps(rows)


def test_success_has_smtp_acceptance_status_without_failure_suffix():
    with notification_fixture({'status': 'sent', 'accepted': True}) as fixture:
        result = run(fixture)
        email = next(row for row in notes(fixture) if row['channel'] == 'email')
        assert result['email_accepted_count'] == 1
        assert email['status'] == 'accepted_by_smtp' and '（发送失败：' not in email['message']
        assert '不代表已投递到收件箱' in notification_table(notes(fixture))


def test_failed_attempt_is_not_resent_or_duplicated_after_transport_recovers():
    with notification_fixture(TimeoutError('synthetic private detail')) as fixture:
        assert run(fixture)['email_failed_count'] == 1
        first = notes(fixture)
        fixture['mailer'].outcome = {'status': 'sent', 'accepted': True}
        second = run(fixture)
        assert fixture['mailer'].attempts == 1
        assert len(first) == len(notes(fixture)) == 2  # 首次站内、邮件各一条，同渠道不重复。
        assert notes(fixture) == first
        assert second['created_count'] == 0 and second['email_duplicate_or_changed_count'] == 1


def test_untrusted_returned_error_details_are_never_persisted():
    with notification_fixture({'status': 'failed', 'accepted': False,
                               'message': 'private-account@private.invalid raw SMTP body'}) as fixture:
        run(fixture)
        email = next(row for row in notes(fixture) if row['channel'] == 'email')
        assert email['message'].endswith('（发送失败：结果未确认）')
        assert 'private.invalid' not in email['message']


def test_completed_failure_cannot_append_twice_or_later_change_to_success():
    with notification_fixture(TimeoutError()) as fixture:
        run(fixture)
        email = next(row for row in notes(fixture) if row['channel'] == 'email')
        assert not fixture['repository'].finish_email_notification(email['id'], accepted=False, failure_reason='连接超时')
        assert not fixture['repository'].finish_email_notification(email['id'], accepted=True)
        assert next(row for row in notes(fixture) if row['channel'] == 'email') == email


@pytest.mark.parametrize('error,expected', [
    (TimeoutError('private.invalid'), '连接超时'),
    (smtplib.SMTPAuthenticationError(535, b'private.invalid account'), '认证未通过'),
    (smtplib.SMTPRecipientsRefused({'private@private.invalid': (550, b'private')}), '收件方拒绝'),
    (smtplib.SMTPServerDisconnected('private.invalid'), '连接中断'),
    (smtplib.SMTPDataError(554, b'private.invalid body'), '服务器未接受邮件'),
    (ConnectionError('private.invalid'), '连接失败'),
    (RuntimeError('private.invalid'), '发送异常'),
])
def test_exception_categories_never_copy_exception_payload(error, expected):
    assert safe_mail_failure_reason(error=error) == expected


def test_real_smtp_adapter_maps_mocked_transport_error_without_network():
    with patch('src.notify.mail.smtplib.SMTP', side_effect=TimeoutError('private@private.invalid private password')):
        outcome = SMTPMailer(enabled=True, approved=True, host='smtp.example.invalid',
                             sender='fixture@example.invalid').send('recipient@example.invalid', '合成测试', '合成正文')
    assert outcome == {'status': 'failed', 'accepted': False, 'message': '连接超时'}


def test_three_ui_labels_correspond_to_existing_backend_statuses():
    statuses = ('created_in_app', 'accepted_by_smtp', 'failed_not_retried')
    labels = ('站内提醒', '已发送（不代表已投递到收件箱）', '发送失败')
    for status, expected in zip(statuses, labels):
        html = notification_table([{'status': status, 'message': '合成提醒'}])
        assert expected in html and status not in html
        assert '合成提醒' in html


def test_notification_processing_does_not_change_columns_or_migration_records():
    with notification_fixture(TimeoutError()) as fixture:
        database = fixture['database']
        columns = [column['name'] for column in inspect(database.engine).get_columns('notifications')]
        with database.session() as session:
            versions = list(session.execute(select(SchemaMigration.version, SchemaMigration.checksum)))
        run(fixture)
        assert [column['name'] for column in inspect(database.engine).get_columns('notifications')] == columns
        with database.session() as session:
            assert list(session.execute(select(SchemaMigration.version, SchemaMigration.checksum))) == versions


def api_notification_projection(fixture):
    from src.api.workspace import create_workspace_app
    from src.services.review import ReviewService
    base = ROOT / '.runtime/tests'
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='w16-notification-api-', dir=base) as directory:
        service = ReviewService(root=Path(directory))
        app = create_workspace_app(service, database=fixture['database'], with_ui=False, prepare=False)
        # 不进入lifespan，避免用当前系统日期再次调度；API调用仍走真实身份中间件。
        client = TestClient(app)
        try:
            assert client.post('/api/auth/login', json={'email': fixture['email'], 'password': fixture['password']}).status_code == 200
            response = client.get('/api/obligations')
            assert response.status_code == 200
            return {'notifications': response.json()['notifications']}
        finally:
            client.close()


def test_api_retains_existing_status_field_without_new_notification_fields():
    with notification_fixture(TimeoutError()) as fixture:
        run(fixture)
        projection = api_notification_projection(fixture)
        assert projection['notifications'] == notes(fixture)
        expected = {'id', 'obligation_id', 'contract_id', 'contract_title', 'revision', 'threshold',
                    'threshold_days', 'channel', 'status', 'message', 'due_date', 'created_at_utc'}
        assert all(set(row) == expected for row in projection['notifications'])
        assert {row['status'] for row in projection['notifications']} == {'created_in_app', 'failed_not_retried'}
