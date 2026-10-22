"""Authentication semantics in explicit isolated SQLite; no production fixture users."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import unittest

import jwt
from sqlalchemy import select

from src.auth.service import AuthService, hash_password, verify_password
from src.persistence import Database, StoreError
from src.persistence.models import User


class W4AuthTests(unittest.TestCase):
    def setUp(self):
        self.db = Database.for_sqlite_fixture(":memory:")
        self.db.migrate()
        self.secret = "isolated-test-configuration-" * 2
        self.auth = AuthService(self.db, jwt_secret=self.secret)

    def tearDown(self):
        self.db.dispose()

    def test_scrypt_is_salted_and_checks_password_without_plaintext(self):
        one = hash_password("isolated fixture password")
        two = hash_password("isolated fixture password")
        self.assertNotEqual(one, two)
        self.assertNotIn("isolated fixture password", one)
        self.assertTrue(verify_password("isolated fixture password", one))
        self.assertFalse(verify_password("incorrect", one))
        self.assertFalse(verify_password("anything", "corrupt"))

    def test_register_login_and_email_normalization(self):
        result = self.auth.register("  Fixture.Owner@EXAMPLE.INVALID ", "isolated fixture password")
        user = result["user"]
        self.assertEqual(user["email"], "fixture.owner@example.invalid")
        self.assertFalse(user["email_verified"])
        principal = self.auth.authenticate(result["access_token"])
        self.assertEqual(principal.id, user["id"])
        self.assertEqual(self.auth.public_user(principal), user)
        logged_in = self.auth.login(user["email"], "isolated fixture password")
        self.assertEqual(self.auth.authenticate(logged_in["access_token"]), principal)
        with self.db.session() as session:
            stored = session.scalar(select(User))
            self.assertNotIn("isolated fixture password", stored.password_hash)

    def test_wrong_password_unknown_account_and_duplicate_account(self):
        self.auth.register("fixture.owner@example.invalid", "isolated fixture password")
        for email in ("fixture.owner@example.invalid", "fixture.unknown@example.invalid"):
            with self.subTest(email=email), self.assertRaises(StoreError) as caught:
                self.auth.login(email, "wrong fixture password")
            self.assertEqual(caught.exception.status_code, 401)
            self.assertEqual(caught.exception.code, "invalid_credentials")
        with self.assertRaises(StoreError) as caught:
            self.auth.register("FIXTURE.OWNER@example.invalid", "isolated fixture password")
        self.assertEqual(caught.exception.status_code, 409)

    def test_unsigned_wrong_secret_expired_and_malformed_tokens_are_rejected(self):
        claims = {"sub": "fixture-only-id", "kind": "user", "iat": datetime.now(timezone.utc),
                  "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
                  "iss": "contract-review-local", "aud": "contract-review"}
        expired = jwt.encode(claims, self.secret, algorithm="HS256")
        live = self.auth.register("fixture.token@example.invalid", "isolated fixture password")["access_token"]
        for token in (expired, "broken-token", jwt.encode(claims, "other-test-secret-" * 3, algorithm="HS256")):
            with self.subTest(token_kind=token[:8]), self.assertRaises(StoreError) as caught:
                self.auth.authenticate(token)
            self.assertEqual(caught.exception.status_code, 401)
        self.assertEqual(self.auth.authenticate(live).kind, "user")

    def test_anonymous_identity_has_no_database_dependency_and_is_not_user_identity(self):
        offline = AuthService(Database(), jwt_secret="")
        principal, raw = offline.new_anonymous()
        self.assertEqual(principal.kind, "anonymous")
        self.assertEqual(principal.id, hashlib.sha256(raw.encode()).hexdigest())
        self.assertNotEqual(raw, principal.id)
        self.assertEqual(offline.anonymous_principal(raw), principal)
        with self.assertRaises(StoreError):
            offline.anonymous_principal("guessed")
        with self.assertRaises(StoreError) as caught:
            offline.register("fixture.unavailable@example.invalid", "isolated fixture password")
        self.assertEqual(caught.exception.code, "authentication_unconfigured")


if __name__ == "__main__":
    unittest.main()
