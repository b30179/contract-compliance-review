"""Owner-bound HTTP/download tests; only isolated runtime files and in-memory SQLite."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import quote

from fastapi.testclient import TestClient
import gradio as gr
import jwt
from starlette.requests import Request

from src.api.app import create_w3_reference_app
from src.api.workspace import create_workspace_app
from src.persistence import Database, StoreError
from src.services.review import ROOT, ReviewService, _today
from src.services.workspace import ANON_COOKIE, AUTH_COOKIE
from tests.test_w3_service import FixtureAdviser, FixtureGraph, TEXT
from tests.test_w4_persistence import fixture_result


class W4OwnershipTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".runtime/tests"
        base.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="w4r2-owner-", dir=base)
        self.root = Path(self.temporary.name)
        self.secret = secrets.token_urlsafe(48)
        self.environment = patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": self.secret})
        self.environment.start()
        self.graph = patch("src.services.review.build_graph", return_value=FixtureGraph())
        self.graph.start()
        self.service = ReviewService(self.root, adviser=FixtureAdviser())
        self.service._state = {"status": "ready", "as_of": _today(), "message": "隔离夹具索引"}
        self.db = Database.for_sqlite_fixture(":memory:")
        self.db.migrate()
        self.app = create_workspace_app(self.service, database=self.db, with_ui=False, prepare=False)
        self.facade = self.app.state.workspace
        self.clients = []

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.db.dispose()
        self.graph.stop()
        self.environment.stop()
        self.temporary.cleanup()

    def client(self, app=None):
        client = TestClient(app or self.app)
        self.clients.append(client)
        return client

    def upload(self, client):
        response = client.post("/api/review", files={"file": ("隔离权限夹具.txt", TEXT.encode("utf-8"))},
                               data={"mode": "rule_based"})
        self.assertEqual(response.status_code, 200, response.text)
        return response

    def register(self, client, name="owner"):
        response = client.post("/api/auth/register", json={
            "email": "fixture." + name + "@example.invalid", "password": "isolated fixture password"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("access_token", response.json())
        cookie_flags = response.headers.get("set-cookie", "").lower()
        self.assertTrue("httponly" in cookie_flags, "Auth cookie must be HttpOnly")
        self.assertTrue("samesite=lax" in cookie_flags, "Auth cookie must use SameSite=Lax")
        return response.json()["user"]

    def test_first_request_identity_and_upload_use_the_new_anonymous_cookie(self):
        fresh_identity = self.client().get("/api/auth/me")
        self.assertEqual(fresh_identity.status_code, 200)
        self.assertEqual(fresh_identity.json()["kind"], "anonymous")
        owner = self.client()
        result = self.upload(owner).json()
        self.assertEqual(owner.get("/api/review/" + result["review_id"]).status_code, 200)
        self.assertEqual(owner.get("/api/auth/me").json()["kind"], "anonymous")

    def test_invalid_anonymous_cookie_is_replaced_in_the_same_request(self):
        owner = self.client()
        owner.cookies.set(ANON_COOKIE, "invalid-fixture-session")
        response = owner.get("/api/auth/me")
        self.assertEqual(response.json()["kind"], "anonymous")
        self.assertIsNotNone(response.cookies.get(ANON_COOKIE))
        self.assertEqual(owner.get("/api/auth/me").json()["id"], response.json()["id"])

    def test_anonymous_read_result_report_detail_and_export_are_owner_scoped(self):
        owner, other = self.client(), self.client()
        result = self.upload(owner).json()
        identifier = result["review_id"]
        contract_id = owner.get("/api/contracts").json()["items"][0]["id"]
        for path in ("/api/review/" + identifier, "/api/review/" + identifier + "/report",
                     "/api/contracts/" + contract_id,
                     "/api/contracts/" + contract_id + "/export?confirmed=true"):
            with self.subTest(path=path):
                self.assertEqual(owner.get(path).status_code, 200)
                self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(other.get("/api/contracts").json()["items"], [])
        self.assertEqual(owner.get("/api/contracts/" + contract_id + "/export").status_code, 422)

    def test_archive_404_cannot_be_bypassed_using_the_memory_owner_map(self):
        owner = self.client()
        result = self.upload(owner).json()
        contract_id = owner.get("/api/contracts").json()["items"][0]["id"]
        self.assertEqual(owner.delete("/api/contracts/" + contract_id + "?confirmed=true").status_code, 200)
        self.assertEqual(owner.get("/api/review/" + result["review_id"]).status_code, 404)
        self.assertEqual(owner.get("/api/review/" + result["review_id"] + "/report").status_code, 404)
        self.assertTrue(self.service.report_path(result["review_id"]).is_file())

    def test_register_claim_logout_and_login_keep_claimed_records_user_scoped(self):
        owner, other = self.client(), self.client()
        result = self.upload(owner).json()
        anonymous_token = owner.cookies.get(ANON_COOKIE)
        user = self.register(owner)
        self.register(other, "other")
        self.assertEqual(owner.get("/api/contracts").json()["items"], [])
        claim = owner.post("/api/auth/claim")
        self.assertEqual(claim.status_code, 200, claim.text)
        self.assertEqual(claim.json(), {"claimed_contracts": 1, "claimed_reviews": 1})
        self.assertEqual(owner.get("/api/auth/me").json()["id"], user["id"])
        former_anonymous = self.client()
        former_anonymous.cookies.set(ANON_COOKIE, anonymous_token)
        path = "/api/review/" + result["review_id"] + "/report"
        self.assertEqual(owner.get(path).status_code, 200)
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(former_anonymous.get(path).status_code, 404)
        self.assertEqual(owner.post("/api/auth/logout", follow_redirects=False).status_code, 303)
        self.assertEqual(owner.get(path).status_code, 404)
        login = owner.post("/api/auth/login", json={
            "email": "fixture.owner@example.invalid", "password": "isolated fixture password"})
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(owner.get(path).status_code, 200)

    def test_pending_anonymous_review_is_flushed_before_claim(self):
        owner = self.client()
        with patch.object(self.facade.repository, "save_review",
                          side_effect=StoreError(503, "fixture_database_offline", "隔离数据库暂不可用")):
            response = self.upload(owner)
        self.assertEqual(response.headers["X-Persistence-Status"], "pending")
        result = response.json()
        anonymous_token = owner.cookies.get(ANON_COOKIE)
        self.register(owner)
        claim = owner.post("/api/auth/claim")
        self.assertEqual(claim.status_code, 200, claim.text)
        self.assertEqual(claim.json()["claimed_reviews"], 1)
        self.assertEqual(self.facade._pending, {})
        former_anonymous = self.client()
        former_anonymous.cookies.set(ANON_COOKIE, anonymous_token)
        path = "/api/review/" + result["review_id"] + "/report"
        self.assertEqual(owner.get(path).status_code, 200)
        self.assertEqual(former_anonymous.get(path).status_code, 404)
        self.assertEqual(former_anonymous.get("/api/contracts").json()["items"], [])

    def test_pending_review_is_readable_immediately_after_database_recovery(self):
        owner = self.client()
        with patch.object(self.facade.repository, "save_review",
                          side_effect=StoreError(503, "fixture_database_offline", "隔离数据库暂不可用")):
            result = self.upload(owner).json()
        self.assertEqual(owner.get("/api/review/" + result["review_id"]).status_code, 200)
        self.assertEqual(self.facade._pending, {})
        self.assertEqual(len(owner.get("/api/contracts").json()["items"]), 1)

    def test_database_down_file_fallback_is_bound_to_the_current_owner(self):
        owner, other = self.client(), self.client()
        with patch.object(self.facade.repository, "save_review",
                          side_effect=StoreError(503, "fixture_database_offline", "隔离数据库暂不可用")), \
             patch.object(self.facade.repository, "get_review",
                          side_effect=StoreError(503, "fixture_database_offline", "隔离数据库暂不可用")):
            result = self.upload(owner).json()
            for suffix in ("", "/report"):
                path = "/api/review/" + result["review_id"] + suffix
                self.assertEqual(owner.get(path).status_code, 200)
                self.assertEqual(other.get(path).status_code, 404)

    def test_malformed_expired_wrong_signature_and_unsigned_auth_cookies_never_downgrade(self):
        owner = self.client()
        result = self.upload(owner).json()
        claims = {"sub": "fixture-only-user", "kind": "user", "iat": datetime.now(timezone.utc),
                  "exp": datetime.now(timezone.utc) + timedelta(hours=1),
                  "iss": "contract-review-local", "aud": "contract-review"}
        expired = {**claims, "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}
        tokens = {"malformed": "fixture-malformed-token",
                  "expired": jwt.encode(expired, self.secret, algorithm="HS256"),
                  "wrong_signature": jwt.encode(claims, secrets.token_urlsafe(48), algorithm="HS256"),
                  "unsigned": jwt.encode(claims, "", algorithm="none")}
        path = "/api/review/" + result["review_id"] + "/report"
        for name, token in tokens.items():
            with self.subTest(kind=name):
                owner.cookies.set(AUTH_COOKIE, token)
                self.assertEqual(owner.get(path).status_code, 401)
        owner.cookies.delete(AUTH_COOKIE)
        self.assertEqual(owner.get(path).status_code, 200)

    def test_claim_requires_login_and_does_not_transfer_anonymous_data_on_rejection(self):
        owner = self.client()
        result = self.upload(owner).json()
        self.assertEqual(owner.post("/api/auth/claim").status_code, 401)
        self.assertEqual(owner.get("/api/review/" + result["review_id"]).status_code, 200)

    def test_gradio_direct_file_routes_are_denied_even_for_the_owner(self):
        owner, other = self.client(), self.client()
        result = self.upload(owner).json()
        path = quote(str(self.service.report_path(result["review_id"])), safe="")
        for suffix in ("file=" + path, "file/" + path):
            for client in (owner, other):
                response = client.get("/ui/02-upload/gradio_api/" + suffix)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["detail"]["code"], "private_file_endpoint_disabled")

    def test_historical_factory_uses_the_same_owner_checked_download_boundary(self):
        owner = self.client()
        result = self.upload(owner).json()
        with patch("src.persistence.database.Database.from_environment", return_value=self.db):
            historical = self.client(create_w3_reference_app(self.service, with_ui=False, prepare=False))
        path = "/api/review/" + result["review_id"] + "/report"
        self.assertEqual(historical.get(path).status_code, 404)
        self.assertEqual(historical.get("/gradio_api/file=arbitrary-fixture-path").status_code, 403)

    def test_gradio_request_reads_the_underlying_starlette_cookie_state(self):
        principal, raw = self.facade.auth.new_anonymous()
        underlying = Request({"type": "http", "method": "GET", "scheme": "http", "path": "/",
                              "headers": [], "query_string": b"", "server": ("testserver", 80),
                              "state": {"workspace_cookies": {ANON_COOKIE: raw}}})
        request = gr.Request(request=underlying)
        self.assertEqual(self.facade.anonymous(request), principal)

    def test_claim_and_record_serialize_the_database_and_memory_owner_transfer(self):
        anonymous, raw = self.facade.auth.new_anonymous()
        registered = self.facade.auth.register("fixture.concurrent@example.invalid", "isolated fixture password")
        user = self.facade.auth.authenticate(registered["access_token"])
        request = SimpleNamespace(cookies={ANON_COOKIE: raw, AUTH_COOKIE: registered["access_token"]})
        record_entered, allow_save, claim_lock_attempt = threading.Event(), threading.Event(), threading.Event()
        inner_lock = threading.RLock()

        class ObservedLock:
            def __enter__(self):
                if threading.current_thread().name == "fixture-claim":
                    claim_lock_attempt.set()
                inner_lock.acquire()
                return self

            def __exit__(self, *args):
                inner_lock.release()

        self.facade._lock = ObservedLock()
        original_save = self.facade.repository.save_review
        result, errors, claimed = fixture_result(), [], []

        def blocked_save(*args, **kwargs):
            record_entered.set()
            if not allow_save.wait(timeout=10):
                raise RuntimeError("隔离并发夹具等待保存许可超时")
            return original_save(*args, **kwargs)

        def record():
            try:
                self.facade._record(result, anonymous)
            except Exception as error:
                errors.append(type(error).__name__)

        def claim():
            try:
                claimed.append(self.facade.claim(request))
            except Exception as error:
                errors.append(type(error).__name__)

        record_thread = threading.Thread(target=record, name="fixture-record")
        claim_thread = threading.Thread(target=claim, name="fixture-claim")
        with patch.object(self.facade.repository, "save_review", side_effect=blocked_save):
            try:
                record_thread.start()
                self.assertTrue(record_entered.wait(timeout=10))
                claim_thread.start()
                self.assertTrue(claim_lock_attempt.wait(timeout=10))
            finally:
                allow_save.set()
                record_thread.join(timeout=10)
                if claim_thread.ident is not None:
                    claim_thread.join(timeout=10)
        self.assertFalse(record_thread.is_alive())
        self.assertFalse(claim_thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(claimed, [{"claimed_contracts": 1, "claimed_reviews": 1}])
        fetched = self.facade.repository.get_review(result["review_id"], user)
        self.assertEqual(fetched["db_contract_id"], self.facade.repository.list(user)[0]["id"])
        self.assertEqual(fetched["filename"], result["filename"])
        self.assertEqual({key: value for key, value in fetched.items() if key != "db_contract_id"}, result)
        self.assertEqual(self.facade.repository.list(anonymous), [])
        self.assertEqual(self.facade._owners[result["review_id"]], user)


if __name__ == "__main__":
    unittest.main()
