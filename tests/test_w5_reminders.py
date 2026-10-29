"""Real Repository + ReminderService integration; dates are fixture facts only."""
from datetime import date, timedelta
import secrets
import unittest
from unittest.mock import patch

from sqlalchemy import inspect, select

from src.auth.models import AuthUserState
from src.auth.security import migrate_auth_v2
from src.auth.service import AuthService
from src.notify.service import ReminderService
from src.persistence.database import Database, StoreError
from src.persistence.models import Notification, Obligation
from src.persistence.repository import Principal, Repository
from tests.test_w4_persistence import fixture_result


class CaptureMailer:
    def __init__(self, *, ready=False, accepted=True, raises=False):
        self.ready, self.accepted, self.raises, self.messages = ready, accepted, raises, []

    def status(self):
        return {"status": "ready" if self.ready else "not_configured"}

    def send(self, recipient, subject, body):
        self.messages.append((recipient, subject, body))
        if self.raises:
            raise RuntimeError("fixture failure; not actual SMTP")
        return {"status": "sent" if self.accepted else "failed", "accepted": self.accepted}


class W5ReminderIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict("os.environ", {}, clear=True)
        self.environment.start()
        self.db = Database.for_sqlite_fixture(":memory:")
        self.db.migrate()
        migrate_auth_v2(self.db)
        self.repo = Repository(self.db)
        self.today = date(2026, 10, 29)
        auth = AuthService(self.db, jwt_secret=secrets.token_urlsafe(48), mailer=CaptureMailer())
        created = auth.register("fixture.reminder@example.invalid", secrets.token_urlsafe(24))
        self.owner = Principal("user", created["user"]["id"])
        self.other = Principal("anonymous", "other-fixture-reminder-owner")
        self.contract = self.repo.save_review(fixture_result(), self.owner)["id"]
        self.other_contract = self.repo.save_review(fixture_result(b"Other isolated fixture"), self.other)["id"]
        self.mailer = CaptureMailer()

    def tearDown(self):
        self.db.dispose()
        self.environment.stop()

    def due(self, days, *, owner=None, contract=None):
        return self.repo.save_obligation(owner or self.owner, contract or self.contract,
            "仅隔离测试义务，不是业务承诺", (self.today + timedelta(days=days)).isoformat(),
            "仅SQLite隔离测试的显式日期依据，不导入真库")

    def verify_owner(self):
        with self.db.session() as session:
            state = session.get(AuthUserState, self.owner.id)
            state.verified_email = "fixture.reminder@example.invalid"
            state.email_verified_at_utc = "2026-10-29T00:00:00+00:00"

    def run_reminders(self, *, principal=None, mailer=None, actor="manual"):
        return ReminderService(self.repo, mailer=mailer or self.mailer).run_once(
            principal=principal or self.owner, today=self.today, actor=actor)

    def test_real_repository_all_boundaries_and_overdue_sentinel(self):
        obligations = {day: self.due(day) for day in (-1, 0, 30, 31, 60, 61, 90, 91)}
        result = self.run_reminders()
        self.assertEqual((result["status"], result["checked_count"], result["candidate_count"], result["created_count"]),
                         ("success", 8, 7, 7))
        notes = self.repo.list_notifications(self.owner)
        actual = {row["obligation_id"]: row["threshold"] for row in notes}
        for day, expected in ((-1, -1), (0, 30), (30, 30), (31, 60), (60, 60), (61, 90), (90, 90)):
            with self.subTest(days=day):
                self.assertEqual(actual[obligations[day]["id"]], expected)
        self.assertNotIn(obligations[91]["id"], actual)
        overdue = next(row for row in notes if row["threshold"] == -1)
        self.assertIn("已逾期", overdue["threshold_days"])
        self.assertIn("已逾期1天", overdue["message"])
        self.assertTrue(all("日期为用户录入" in row["message"] for row in notes))

    def test_manual_and_scheduler_share_database_deduplication(self):
        self.due(30)
        first = self.run_reminders()
        second = ReminderService(self.repo, mailer=self.mailer).run_once(today=self.today, actor="scheduler")
        self.assertEqual((first["created_count"], second["created_count"], second["duplicate_or_changed_count"]), (1, 0, 1))
        self.assertEqual(len(self.repo.list_notifications(self.owner)), 1)

    def test_revision_has_distinct_notification_and_old_revision_rejected(self):
        row = self.due(30)
        self.assertEqual(self.run_reminders()["created_count"], 1)
        self.repo.save_obligation(self.owner, self.contract, row["content"], row["due_date"],
                                 row["source_note"], obligation_id=row["id"])
        self.assertFalse(self.repo.insert_notification_if_absent(row["id"], 1, 60))
        self.assertEqual(self.run_reminders()["created_count"], 1)
        self.assertEqual({notice["revision"] for notice in self.repo.list_notifications(self.owner)}, {1, 2})

    def test_owner_isolation_and_archived_contract_excluded(self):
        row = self.due(30)
        self.due(30, owner=self.other, contract=self.other_contract)
        self.assertEqual(self.run_reminders()["checked_count"], 1)
        self.assertEqual(len(self.repo.list_notifications(self.other)), 0)
        self.repo.archive(self.contract, self.owner)
        self.assertEqual(self.run_reminders()["checked_count"], 0)
        self.assertFalse(self.repo.insert_notification_if_absent(row["id"], 1, 60))
        self.assertEqual(self.repo.list_notifications(self.owner), [])

    def test_unconfirmed_source_or_non_open_record_never_notified(self):
        ids = [self.due(30)["id"] for _ in range(3)]
        with self.db.session() as session:
            session.get(Obligation, ids[0]).source_kind = "guessed_fixture"
            session.get(Obligation, ids[1]).source_note = ""
            session.get(Obligation, ids[2]).status = "completed"
        result = self.run_reminders()
        self.assertEqual((result["candidate_count"], result["created_count"]), (0, 0))
        self.assertFalse(self.repo.insert_notification_if_absent(ids[0], 1, 30))
        self.assertFalse(self.repo.insert_notification_if_absent(ids[1], 1, 30))

    def test_unconfigured_smtp_is_real_in_app_fallback_with_ui_reason(self):
        self.due(30)
        with patch("src.notify.mail.smtplib.SMTP") as connection:
            result = ReminderService(self.repo).run_once(principal=self.owner, today=self.today)
            connection.assert_not_called()
        self.assertEqual((result["status"], result["created_count"], result["email_accepted_count"]), ("success", 1, 0))
        self.assertIn("降级为站内", result["message"])
        self.assertIn("SMTP未配置", result["message"])

    def test_verified_email_has_separate_channel_and_repeated_run_never_resends(self):
        self.verify_owner()
        self.due(30)
        self.mailer.ready = True
        before = set(inspect(self.db.engine).get_table_names())
        result = self.run_reminders()
        self.assertEqual((result["created_count"], result["email_accepted_count"]), (1, 1))
        self.assertEqual(self.mailer.messages[0][0], "fixture.reminder@example.invalid")
        self.assertEqual({row["channel"] for row in self.repo.list_notifications(self.owner)}, {"in_app", "email"})
        self.assertEqual(next(row["status"] for row in self.repo.list_notifications(self.owner) if row["channel"] == "email"), "accepted_by_smtp")
        self.assertEqual(self.run_reminders()["email_duplicate_or_changed_count"], 1)
        self.assertEqual(len(self.mailer.messages), 1)
        self.assertEqual(set(inspect(self.db.engine).get_table_names()), before)

    def test_later_configured_email_is_independent_of_existing_in_app_notice(self):
        self.verify_owner()
        self.due(60)
        self.assertEqual(self.run_reminders()["created_count"], 1)
        self.mailer.ready = True
        result = self.run_reminders()
        self.assertEqual((result["created_count"], result["email_accepted_count"]), (0, 1))

    def test_unverified_or_anonymous_recipient_cannot_receive_email(self):
        self.mailer.ready = True
        self.due(30)
        self.assertEqual(self.run_reminders()["email_unverified_count"], 1)
        self.due(30, owner=self.other, contract=self.other_contract)
        self.assertEqual(self.run_reminders(principal=self.other)["email_unverified_count"], 1)
        self.assertEqual(self.mailer.messages, [])

    def test_failed_email_is_persisted_and_not_automatically_retried(self):
        self.verify_owner()
        self.due(30)
        self.mailer.ready, self.mailer.accepted = True, False
        result = self.run_reminders()
        self.assertEqual((result["created_count"], result["email_failed_count"]), (1, 1))
        self.assertIn("不会自动重试", result["message"])
        self.mailer.accepted = True
        self.assertEqual(self.run_reminders()["email_accepted_count"], 0)
        self.assertEqual(len(self.mailer.messages), 1)
        self.assertIn("failed_not_retried", {row["status"] for row in self.repo.list_notifications(self.owner)})

    def test_network_exception_never_leaks_and_is_not_automatically_retried(self):
        self.verify_owner()
        self.due(30)
        self.mailer.ready, self.mailer.raises = True, True
        first = self.run_reminders()
        self.assertEqual(first["email_failed_count"], 1)
        self.assertNotIn("fixture failure", str(first))
        self.run_reminders()
        self.assertEqual(len(self.mailer.messages), 1)

    def test_interrupted_bookkeeping_leaves_reserved_attempt_for_manual_reconciliation(self):
        self.verify_owner()
        self.due(30)
        self.mailer.ready = True
        with patch.object(self.repo, "finish_email_notification", side_effect=RuntimeError("fixture private error")):
            first = self.run_reminders()
        self.assertEqual(first["status"], "partial")
        self.assertNotIn("fixture private error", str(first))
        self.assertIn("pending", {row["status"] for row in self.repo.list_notifications(self.owner)})
        self.run_reminders()
        self.assertEqual(len(self.mailer.messages), 1)

    def test_changed_revision_or_archive_cannot_reserve_new_email(self):
        self.verify_owner()
        row = self.due(30)
        self.assertEqual(self.repo.reserve_email_notification(row["id"], 99, 30, message="fixture")["status"], "changed")
        self.repo.archive(self.contract, self.owner)
        self.assertNotEqual(self.repo.reserve_email_notification(row["id"], 1, 30, message="fixture")["status"], "reserved")


if __name__ == "__main__":
    unittest.main()
