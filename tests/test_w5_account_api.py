"""HTTP account lifecycle in isolated SQLite; no production keys or email."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import secrets
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import jwt

from src.api.workspace import create_workspace_app
from src.auth.service import AuthService
from src.auth.security import migrate_auth_v2
from src.persistence.database import Database
from src.persistence.repository import Principal, Repository
from src.runtime import ROOT
from src.services.review import ReviewService
from tests.test_w4_persistence import fixture_result


class CaptureMailer:
    def __init__(self):
        self.messages = []

    def status(self):
        return {"status": "ready", "configured": True, "reason": "isolated in-memory test only"}

    def send(self, recipient, subject, body):
        self.messages.append((recipient, subject, body))
        return {"status": "sent", "reason": "isolated in-memory capture; no external message"}

    def latest_token(self):
        for url in re.findall(r"https?://[^\s<>]+", self.messages[-1][2]):
            fields = parse_qs(urlsplit(url).fragment)
            if "token" in fields:
                return fields["token"][0]
        raise AssertionError("No fragment-based challenge link in captured test delivery")


class W5AccountAPITests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".runtime/tests"
        base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="w5-account-api-", dir=base)
        self.secret = secrets.token_urlsafe(48)
        self.environment = patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": self.secret})
        self.environment.start()
        self.db = Database.for_sqlite_fixture(":memory:")
        self.db.migrate()
        migrate_auth_v2(self.db)
        service = ReviewService(root=Path(self.temp.name))
        self.app = create_workspace_app(service, database=self.db, with_ui=False, prepare=False)
        self.mailer = CaptureMailer()
        self.app.state.workspace.auth = AuthService(self.db, jwt_secret=self.secret, mailer=self.mailer)
        self.client = TestClient(self.app)
        self.password = secrets.token_urlsafe(24)

    def tearDown(self):
        self.client.close()
        self.db.dispose()
        self.environment.stop()
        self.temp.cleanup()

    def register(self, client=None, email="fixture.w5-api@example.invalid"):
        client = client or self.client
        response = client.post("/api/auth/register", json={"email": email, "password": self.password})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("access_token", response.json())
        self.assertNotIn("refresh_token", response.json())
        return response.json()["user"]

    def test_cookie_lifecycle_expired_access_refresh_and_logout_revocation(self):
        user = self.register()
        access = self.client.cookies.get("contract_auth")
        refresh = self.client.cookies.get("contract_refresh")
        self.assertTrue(bool(refresh))
        cookie = next(c for c in self.client.cookies.jar if c.name == "contract_refresh")
        self.assertEqual(cookie.path, "/api/auth")
        self.assertIn("HttpOnly", cookie._rest)
        claims = jwt.decode(access, self.secret, algorithms=["HS256"], audience="contract-review", issuer="contract-review-local")
        claims["exp"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.client.cookies.delete("contract_auth")
        self.client.cookies.set("contract_auth", jwt.encode(claims, self.secret, algorithm="HS256"), domain="testserver.local", path="/")
        self.assertEqual(self.client.get("/api/contracts/fixture-denied").status_code, 401)
        response = self.client.post("/api/auth/refresh")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["id"], user["id"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        active = self.client.cookies.get("contract_auth")
        self.assertEqual(self.client.get("/api/auth/me").json()["kind"], "user")
        self.assertEqual(self.client.post("/api/auth/logout", follow_redirects=False).status_code, 303)
        with TestClient(self.app) as other:
            other.cookies.set("contract_auth", active)
            self.assertEqual(other.get("/api/contracts/fixture-denied").status_code, 401)

    def test_old_refresh_replay_revokes_rotated_session(self):
        self.register()
        old = self.client.cookies.get("contract_refresh")
        self.assertEqual(self.client.post("/api/auth/refresh").status_code, 200)
        with TestClient(self.app) as replay:
            replay.cookies.set("contract_refresh", old, path="/api/auth")
            self.assertEqual(replay.post("/api/auth/refresh").status_code, 401)
        self.assertEqual(self.client.get("/api/contracts/fixture-denied").status_code, 401)

    def test_verification_single_use_and_reset_invalidates_old_credentials(self):
        user = self.register()
        response = self.client.post("/api/auth/verification/request")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(any(key in response.json() for key in ("token", "verification_token", "url")))
        verify_token = self.mailer.latest_token()
        self.assertEqual(self.client.post("/api/auth/verification/confirm", json={"token": verify_token}).status_code, 200)
        self.assertTrue(self.app.state.workspace.auth.public_user(Principal("user", user["id"]))["email_verified"])
        self.assertNotEqual(self.client.post("/api/auth/verification/confirm", json={"token": verify_token}).status_code, 200)
        old_access = self.client.cookies.get("contract_auth")
        self.assertEqual(self.client.post("/api/auth/password-reset/request", json={"email": user["email"]}).status_code, 200)
        reset_token = self.mailer.latest_token()
        new_password = secrets.token_urlsafe(24)
        self.assertEqual(self.client.post("/api/auth/password-reset/confirm", json={"token": reset_token, "password": new_password}).status_code, 200)
        with TestClient(self.app) as old:
            old.cookies.set("contract_auth", old_access)
            self.assertEqual(old.get("/api/contracts/fixture-denied").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={"email": user["email"], "password": self.password}).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={"email": user["email"], "password": new_password}).status_code, 200)

    def test_new_security_paths_retain_origin_and_owner_boundaries(self):
        user = self.register()
        repo = Repository(self.db)
        item = repo.save_review(fixture_result(), Principal("user", user["id"]))
        with TestClient(self.app) as other:
            self.assertEqual(other.get("/api/contracts/" + item["id"]).status_code, 404)
            self.assertEqual(other.post("/api/auth/verification/request").status_code, 401)
        response = self.client.post("/api/auth/verification/request", headers={"Origin": "https://outside.invalid"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self.mailer.messages), 0)
        page = self.client.get("/account/security")
        self.assertEqual(page.status_code, 200)
        self.assertIn("history.replaceState", page.text)
        self.assertIn('Cache-Control', page.headers)

    def test_unmigrated_database_does_not_silently_enable_security_features(self):
        other_db = Database.for_sqlite_fixture(":memory:")
        other_db.migrate()
        app = create_workspace_app(ReviewService(root=Path(self.temp.name)), database=other_db, with_ui=False, prepare=False)
        try:
            with TestClient(app) as client:
                self.assertEqual(client.post("/api/auth/register", json={"email": "fixture.v1@example.invalid", "password": self.password}).status_code, 200)
                self.assertEqual(client.post("/api/auth/verification/request").status_code, 503)
                self.assertIsNone(client.cookies.get("contract_refresh"))
                self.assertEqual(other_db.health()["schema_version"], 1)
        finally:
            other_db.dispose()


if __name__ == "__main__":
    unittest.main()
