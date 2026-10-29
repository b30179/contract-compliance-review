"""Authentication security lifecycle, entirely in isolated SQLite and memory."""
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import inspect, select

from src.auth.models import AuthSession, AuthToken, AuthUserState
from src.auth.security import AUTH_CHECKSUM, AUTH_TABLES, auth_security_health, auth_v2_sql, migrate_auth_v2
from src.auth.service import AuthService, verify_password
from src.notify.mail import SMTPMailer
from src.persistence.database import Database, StoreError
from src.persistence.models import SchemaMigration, User
from src.persistence.repository import Principal


class MemoryMailer:
    def __init__(self, ready=True, accepted=True):
        self.ready, self.accepted, self.messages = ready, accepted, []

    def status(self):
        return {"status": "ready" if self.ready else "not_configured"}

    def send(self, recipient, subject, body):
        self.messages.append((recipient, subject, body))
        return {"status": "sent" if self.accepted else "failed", "accepted": self.accepted}

    def token(self):
        link = next(line for line in self.messages[-1][2].splitlines() if line.startswith("http://"))
        assert not urlsplit(link).query
        return parse_qs(urlsplit(link).fragment)["token"][0]


class W5AuthSecurityTests(unittest.TestCase):
    def setUp(self):
        self.db = Database.for_sqlite_fixture(":memory:")
        self.db.migrate()
        migrate_auth_v2(self.db)
        self.now = datetime(2026, 10, 29, 8, tzinfo=timezone.utc)
        self.mailer = MemoryMailer()
        self.auth = AuthService(self.db, jwt_secret=secrets.token_urlsafe(48),
                                mailer=self.mailer, now=lambda: self.now)
        self.password = secrets.token_urlsafe(24)
        self.account = self.auth.register("fixture.auth@example.invalid", self.password)
        self.principal = Principal("user", self.account["user"]["id"])

    def tearDown(self):
        self.db.dispose()

    def reject(self, function, *args, status=None):
        with self.assertRaises(StoreError) as caught:
            function(*args)
        if status is not None:
            self.assertEqual(caught.exception.status_code, status)

    def test_password_digest_login_and_wrong_password(self):
        with self.db.session() as session:
            user = session.get(User, self.principal.id)
            self.assertTrue(user.password_hash.startswith("scrypt$"))
            self.assertNotIn(self.password, user.password_hash)
            self.assertTrue(verify_password(self.password, user.password_hash))
        self.assertEqual(self.auth.login("fixture.auth@example.invalid", self.password)["user"]["id"], self.principal.id)
        self.reject(self.auth.login, "fixture.auth@example.invalid", secrets.token_urlsafe(24), status=401)
        self.reject(self.auth.login, "missing.auth@example.invalid", self.password, status=401)

    def test_verification_purpose_single_use_and_digest_only_storage(self):
        self.assertEqual(self.auth.request_email_verification(self.principal)["status"], "sent")
        token = self.mailer.token()
        self.reject(self.auth.reset_password, token, secrets.token_urlsafe(24), status=400)
        with self.db.session() as session:
            records = list(session.scalars(select(AuthToken).where(AuthToken.purpose == "email_verify")))
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].token_hash, hashlib.sha256(token.encode("ascii")).hexdigest())
            self.assertNotEqual(records[0].token_hash, token)
        self.assertTrue(self.auth.verify_email(token)["user"]["email_verified"])
        self.assertTrue(self.auth.public_user(self.principal)["email_verified"])
        self.reject(self.auth.verify_email, token, status=400)
        self.assertEqual(self.auth.request_email_verification(self.principal)["status"], "already_verified")

    def test_verification_expiry_email_binding_and_bad_tokens(self):
        self.auth.request_email_verification(self.principal)
        token = self.mailer.token()
        self.now += timedelta(seconds=self.auth.verification_expires_in)
        self.reject(self.auth.verify_email, token, status=400)
        self.auth.request_email_verification(self.principal)
        token = self.mailer.token()
        with self.db.session() as session:
            session.get(User, self.principal.id).email = "changed.auth@example.invalid"
        self.reject(self.auth.verify_email, token, status=400)
        for value in (None, "short", "x" * 129, secrets.token_urlsafe(32)):
            with self.subTest(kind=type(value).__name__):
                self.reject(self.auth.verify_email, value, status=400)
        self.assertFalse(self.auth.public_user(self.principal)["email_verified"])

    def test_reset_public_shape_does_not_reveal_existence_or_cooldown(self):
        known = self.auth.request_password_reset("fixture.auth@example.invalid")
        unknown = self.auth.request_password_reset("missing.auth@example.invalid")
        cooldown = self.auth.request_password_reset("fixture.auth@example.invalid")
        self.assertEqual(known, unknown)
        self.assertEqual(known, cooldown)
        self.assertEqual(len(self.mailer.messages), 1)
        self.mailer.ready = False
        self.assertEqual(self.auth.request_password_reset("fixture.auth@example.invalid"),
                         self.auth.request_password_reset("missing.auth@example.invalid"))

    def test_reset_invalidates_old_password_all_sessions_and_other_challenges(self):
        second = self.auth.login("fixture.auth@example.invalid", self.password)
        self.auth.request_email_verification(self.principal)
        verification = self.mailer.token()
        self.auth.request_password_reset("fixture.auth@example.invalid")
        reset = self.mailer.token()
        replacement = secrets.token_urlsafe(24)
        self.assertEqual(self.auth.reset_password(reset, replacement)["status"], "password_reset")
        self.reject(self.auth.reset_password, reset, secrets.token_urlsafe(24), status=400)
        self.reject(self.auth.verify_email, verification, status=400)
        for result in (self.account, second):
            self.reject(self.auth.authenticate, result["access_token"], status=401)
            self.reject(self.auth.refresh, result["refresh_token"], status=401)
        self.reject(self.auth.login, "fixture.auth@example.invalid", self.password, status=401)
        fresh = self.auth.login("fixture.auth@example.invalid", replacement)
        self.assertEqual(self.auth.authenticate(fresh["access_token"]), self.principal)

    def test_reset_expired_and_verification_request_requires_user(self):
        self.auth.request_password_reset("fixture.auth@example.invalid")
        reset = self.mailer.token()
        self.now += timedelta(seconds=self.auth.reset_expires_in)
        self.reject(self.auth.reset_password, reset, secrets.token_urlsafe(24), status=400)
        self.reject(self.auth.request_email_verification, Principal("anonymous", "fixture"), status=401)

    def test_failed_mail_never_activates_challenge_or_leaks_failure_for_reset(self):
        self.mailer.accepted = False
        self.assertEqual(self.auth.request_email_verification(self.principal)["status"], "unavailable")
        self.reject(self.auth.verify_email, self.mailer.token(), status=400)
        self.assertEqual(self.auth.request_password_reset("fixture.auth@example.invalid"),
                         self.auth.request_password_reset("missing.auth@example.invalid"))
        self.reject(self.auth.reset_password, self.mailer.token(), secrets.token_urlsafe(24), status=400)

    def test_access_expiry_refresh_rotation_replay_revokes_session(self):
        self.now += timedelta(seconds=self.auth.access_expires_in)
        self.reject(self.auth.authenticate, self.account["access_token"], status=401)
        replacement = self.auth.refresh(self.account["refresh_token"])
        self.assertNotEqual(replacement["refresh_token"], self.account["refresh_token"])
        self.assertEqual(self.auth.authenticate(replacement["access_token"]), self.principal)
        self.reject(self.auth.refresh, self.account["refresh_token"], status=401)
        self.reject(self.auth.authenticate, replacement["access_token"], status=401)
        self.reject(self.auth.refresh, replacement["refresh_token"], status=401)
        with self.db.session() as session:
            records = list(session.scalars(select(AuthToken).where(AuthToken.purpose == "refresh")))
            self.assertEqual(len(records), 2)
            self.assertTrue(any(record.replacement_hash for record in records))

    def test_refresh_absolute_expiry_and_logout_only_current_session(self):
        second = self.auth.login("fixture.auth@example.invalid", self.password)
        self.assertEqual(self.auth.logout(self.account["access_token"], self.account["refresh_token"])["revoked_sessions"], 1)
        self.reject(self.auth.authenticate, self.account["access_token"], status=401)
        self.assertEqual(self.auth.authenticate(second["access_token"]), self.principal)
        self.now += timedelta(seconds=self.auth.refresh_expires_in)
        self.reject(self.auth.refresh, second["refresh_token"], status=401)

    def test_rate_limit_verification_and_no_mail_issue_when_unconfigured(self):
        self.mailer.ready = False
        self.assertEqual(self.auth.request_email_verification(self.principal)["status"], "not_configured")
        self.assertEqual(len(self.mailer.messages), 0)
        self.mailer.ready = True
        self.auth.request_email_verification(self.principal)
        self.reject(self.auth.request_email_verification, self.principal, status=429)

    def test_migration_idempotent_separate_from_business_metadata(self):
        before = set(inspect(self.db.engine).get_table_names())
        self.assertFalse(migrate_auth_v2(self.db)["applied"])
        self.assertEqual(set(inspect(self.db.engine).get_table_names()), before)
        self.assertTrue(auth_security_health(self.db)["enabled"])
        self.assertEqual(self.db.health()["schema_version"], 1)
        statements = auth_v2_sql()
        self.assertEqual(sum("CREATE TABLE" in sql for sql in statements), 3)
        self.assertFalse(any("DROP " in sql or "ALTER " in sql for sql in statements))

    def test_marker_corruption_or_deletion_with_tables_present_fails_closed(self):
        with self.db.session() as session:
            session.get(SchemaMigration, 2).checksum = "invalid-fixture-checksum"
        self.assertEqual(auth_security_health(self.db)["status"], "unavailable")
        self.reject(self.auth.login, "fixture.auth@example.invalid", self.password, status=503)
        self.reject(self.auth.authenticate, self.account["access_token"], status=503)
        self.reject(migrate_auth_v2, self.db, status=503)
        with self.db.session() as session:
            session.delete(session.get(SchemaMigration, 2))
        self.assertEqual(auth_security_health(self.db)["status"], "unavailable")
        self.reject(self.auth.login, "fixture.auth@example.invalid", self.password, status=503)

    def test_schema_drift_rejects_access_without_legacy_fallback(self):
        # Fixture-only DDL: prove an incomplete auth schema cannot enable sessions.
        with self.db.engine.begin() as connection:
            connection.exec_driver_sql("DROP INDEX ix_auth_challenge_window")
        self.assertEqual(auth_security_health(self.db)["status"], "unavailable")
        self.reject(self.auth.authenticate, self.account["access_token"], status=503)

    def test_invalid_existing_table_is_rejected_before_other_tables_are_created(self):
        other = Database.for_sqlite_fixture(":memory:")
        other.migrate()
        try:
            AuthUserState.__table__.create(other.engine)
            with other.engine.begin() as connection:
                connection.exec_driver_sql("ALTER TABLE auth_user_state RENAME COLUMN updated_at_utc TO broken_fixture_column")
            before = set(inspect(other.engine).get_table_names())
            self.reject(migrate_auth_v2, other, status=503)
            self.assertEqual(set(inspect(other.engine).get_table_names()), before)
            with other.session() as session:
                self.assertIsNone(session.get(SchemaMigration, 2))
        finally:
            other.dispose()

    def test_legacy_v1_short_session_and_explicit_upgrade_requires_relogin(self):
        other = Database.for_sqlite_fixture(":memory:")
        other.migrate()
        try:
            auth = AuthService(other, jwt_secret=secrets.token_urlsafe(48), mailer=self.mailer, now=lambda: self.now)
            initial_tables = set(inspect(other.engine).get_table_names())
            result = auth.register("fixture.legacy@example.invalid", self.password)
            self.assertNotIn("refresh_token", result)
            self.assertEqual(result["expires_in"], 8 * 60 * 60)
            self.assertEqual(auth.authenticate(result["access_token"]).id, result["user"]["id"])
            self.reject(auth.request_password_reset, "fixture.legacy@example.invalid", status=503)
            self.assertEqual(set(inspect(other.engine).get_table_names()), initial_tables)
            applied = migrate_auth_v2(other)
            self.assertEqual(set(applied["created_tables"]), set(AUTH_TABLES))
            self.reject(auth.authenticate, result["access_token"], status=401)
            self.assertIn("refresh_token", auth.login("fixture.legacy@example.invalid", self.password))
        finally:
            other.dispose()


class W5SMTPTransportTests(unittest.TestCase):
    def configured(self, **kwargs):
        return SMTPMailer(enabled=True, approved=True, host="smtp.example.invalid", sender="sender@example.invalid", **kwargs)

    @patch("src.notify.mail.smtplib.SMTP")
    def test_disabled_or_invalid_configuration_never_connects(self, smtp):
        for transport in (SMTPMailer(), self.configured(port=0), self.configured(timeout=11),
                          self.configured(username="fixture-user"), self.configured(security="plain")):
            self.assertFalse(transport.send("recipient@example.invalid", "fixture", "body")["accepted"])
        smtp.assert_not_called()

    @patch("src.notify.mail.smtplib.SMTP")
    def test_tls_acceptance_refusal_and_sanitized_errors(self, smtp):
        client = smtp.return_value
        client.send_message.return_value = {}
        self.assertEqual(self.configured().send("recipient@example.invalid", "fixture", "body")["status"], "sent")
        client.starttls.assert_called_once()
        client.send_message.return_value = {"recipient@example.invalid": (550, "fixture refusal")}
        self.assertEqual(self.configured().send("recipient@example.invalid", "fixture", "body")["status"], "failed")
        marker = secrets.token_urlsafe(24)
        client.send_message.side_effect = RuntimeError(marker)
        response = self.configured().send("recipient@example.invalid", "fixture", "body")
        self.assertEqual(response["status"], "failed")
        self.assertNotIn(marker, str(response))

    @patch("src.notify.mail.smtplib.SMTP_SSL")
    def test_ssl_and_header_injection_rejection(self, smtp_ssl):
        client = smtp_ssl.return_value
        client.send_message.return_value = {}
        transport = self.configured(security="ssl")
        self.assertEqual(transport.send("recipient@example.invalid", "fixture", "body")["status"], "sent")
        smtp_ssl.assert_called_once()
        self.assertEqual(transport.send("recipient@example.invalid", "bad\r\nBcc: fixture", "body")["status"], "failed")
        self.assertEqual(smtp_ssl.call_count, 1)


if __name__ == "__main__":
    unittest.main()
