"""Date provenance and confirmation tests; in-memory SQLite only, no law index."""
from __future__ import annotations

from datetime import date
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import gradio as gr
from sqlalchemy import func, select
from starlette.requests import Request

from src.api.workspace import create_workspace_app
from src.notify.service import build_due_candidates
from src.persistence import Database
from src.persistence.models import Obligation, ObligationAudit, Notification
from src.runtime import ROOT
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from src.ui.workspace import due_date_fields, save_obligation_from_form
from tests.test_w4_persistence import fixture_result


class W4DueDateAPITests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / ".runtime/tests"
        parent.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="w4r3-date-api-", dir=parent)
        self.secret = patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)})
        self.secret.start()
        self.no_preparation = patch.object(ReviewService, "start_preparation",
                                          side_effect=AssertionError("Date reads must not open a law index"))
        self.no_preparation.start()
        self.service = ReviewService(Path(self.temporary.name))
        self.database = Database.for_sqlite_fixture(":memory:")
        self.database.migrate()
        self.app = create_workspace_app(self.service, database=self.database, with_ui=False, prepare=False)
        self.facade = self.app.state.workspace
        self.clients = []
        self.owner = self.client()
        self.other = self.client()
        self.owner.get("/api/auth/me").raise_for_status()
        self.other.get("/api/auth/me").raise_for_status()
        self.principal = self.facade.auth.anonymous_principal(self.owner.cookies.get(ANON_COOKIE))

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.database.dispose()
        self.no_preparation.stop()
        self.secret.stop()
        self.temporary.cleanup()

    def client(self):
        result = TestClient(self.app)
        self.clients.append(result)
        return result

    def save_review(self, text, contract_id=None):
        review = fixture_result(text.encode("utf-8"))
        result = self.facade.repository.save_review(review, self.principal, contract_id=contract_id)
        return result["id"], review

    def counts(self):
        with self.database.session() as session:
            return tuple(session.scalar(select(func.count()).select_from(model))
                         for model in (Obligation, ObligationAudit, Notification))

    def candidate(self, contract_id, review_id=None, client=None):
        return (client or self.owner).get("/api/contracts/" + contract_id + "/due-date",
                                          params={"review_id": review_id} if review_id else {})

    def test_latest_and_explicit_historical_input_keep_exact_provenance(self):
        contract_id, older = self.save_review("隔离日期夹具：本合同有效期至2027年1月15日。")
        _, newer = self.save_review("隔离日期夹具：本合同有效期至2027年2月18日。", contract_id)
        before = self.counts()
        latest = self.candidate(contract_id)
        historical = self.candidate(contract_id, older["review_id"])
        self.assertEqual(latest.status_code, 200, latest.text)
        self.assertEqual(historical.status_code, 200, historical.text)
        current, old = latest.json(), historical.json()
        self.assertEqual(current["due_date"], "2027-02-18")
        self.assertEqual(old["due_date"], "2027-01-15")
        self.assertEqual(current["selection"], "latest_review")
        self.assertEqual(old["selection"], "specified_review")
        self.assertEqual(current["review_id"], newer["review_id"])
        self.assertEqual(old["review_id"], older["review_id"])
        for actual, original in ((current, newer), (old, older)):
            self.assertEqual(actual["contract_id"], contract_id)
            self.assertEqual(actual["input_sha256"], original["input_sha256"])
            self.assertEqual(actual["source"], "review.rule_result.text")
            self.assertFalse(actual["persisted"])
            self.assertTrue(actual["confirmation_required"])
            for candidate in actual["candidates"]:
                self.assertEqual(original["rule_result"]["text"][candidate["start_offset"]:candidate["end_offset"]],
                                 candidate["evidence"])
        self.assertEqual(self.counts(), before)

    def test_another_anonymous_session_cannot_extract_owner_text(self):
        contract_id, review = self.save_review("隔离日期夹具：到期日：2027-01-15。")
        self.assertEqual(self.candidate(contract_id).status_code, 200)
        denied = self.candidate(contract_id, review["review_id"], self.other)
        self.assertEqual(denied.status_code, 404)
        self.assertNotIn("2027-01-15", denied.text)
        self.assertEqual(self.counts(), (0, 0, 0))

    def test_registered_claim_keeps_candidate_private_from_anonymous_and_other_user(self):
        contract_id, _ = self.save_review("隔离日期夹具：到期日：2027-01-15。")
        for client, label in ((self.owner, "owner"), (self.other, "other")):
            registered = client.post("/api/auth/register", json={
                "email": "date-fixture." + label + "@example.invalid", "password": "isolated date fixture password"})
            self.assertEqual(registered.status_code, 200, registered.text)
        claimed = self.owner.post("/api/auth/claim")
        self.assertEqual(claimed.status_code, 200, claimed.text)
        self.assertEqual(self.candidate(contract_id).status_code, 200)
        self.assertEqual(self.candidate(contract_id, client=self.other).status_code, 404)
        self.owner.post("/api/auth/logout", follow_redirects=False)
        self.assertEqual(self.candidate(contract_id).status_code, 404)

    def test_archived_contract_does_not_expose_body_for_date_extraction(self):
        contract_id, _ = self.save_review("隔离日期夹具：到期日：2027-01-15。")
        archived = self.owner.delete("/api/contracts/" + contract_id, params={"confirmed": True})
        self.assertEqual(archived.status_code, 200, archived.text)
        self.assertEqual(self.candidate(contract_id).status_code, 404)
        self.assertEqual(self.counts(), (0, 0, 0))

    def test_review_from_different_owned_contract_cannot_replace_selected_source(self):
        contract_id, _ = self.save_review("隔离日期夹具甲：到期日：2027-01-15。")
        _, foreign_review = self.save_review("隔离日期夹具乙：到期日：2027-02-18。")
        response = self.candidate(contract_id, foreign_review["review_id"])
        self.assertEqual(response.status_code, 404, response.text)
        self.assertNotIn("2027-02-18", response.text)

    def test_unknown_review_id_returns_404_without_falling_back_to_latest(self):
        contract_id, _ = self.save_review("隔离日期夹具：到期日：2027-01-15。")
        response = self.candidate(contract_id, str(uuid4()))
        self.assertEqual(response.status_code, 404, response.text)

    def test_no_date_returns_null_clears_prefill_and_creates_no_business_rows(self):
        contract_id, _ = self.save_review("隔离空白模板：供货期自 年 月 日至 年 月 日；验收后 日内付款。")
        response = self.candidate(contract_id)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertIsNone(result["due_date"])
        self.assertEqual(due_date_fields(result), ("", "", ""))
        self.assertEqual(self.counts(), (0, 0, 0))
        self.assertEqual(self.owner.get("/api/obligations").json()["items"], [])

    def test_conflicting_dates_do_not_prefill_one_arbitrary_date(self):
        contract_id, _ = self.save_review("隔离歧义夹具：到期日2027年1月15日。到期日2027年2月18日。")
        response = self.candidate(contract_id)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertIsNone(result["due_date"])
        self.assertEqual(due_date_fields(result), ("", "", ""))
        self.assertEqual(self.counts(), (0, 0, 0))

    def test_confirmed_candidate_round_trips_provenance_audit_and_reminder(self):
        contract_id, review = self.save_review("隔离日期夹具：本合同有效期至2027年1月15日。")
        result = self.candidate(contract_id).json()
        description, due, note = due_date_fields(result)
        self.assertEqual(due, "2027-01-15")
        self.assertIn(review["review_id"], note)
        self.assertIn(review["input_sha256"], note)
        self.assertIn(result["candidates"][0]["evidence"], note)
        self.assertIn(str(result["candidates"][0]["start_offset"]), note)
        self.assertIn("用户", note)
        self.assertEqual(self.counts(), (0, 0, 0), "Extraction alone must never claim manual confirmation")
        saved = self.owner.post("/api/obligations", json={"contract_id": contract_id,
            "description": description, "due_date": due, "source_note": note})
        self.assertEqual(saved.status_code, 200, saved.text)
        row = saved.json()
        self.assertEqual(row["source_kind"], "manual")
        self.assertEqual(row["source_note"], note)
        self.assertEqual(row["due_date"], due)
        self.assertEqual(self.counts(), (1, 1, 0))
        with self.database.session() as session:
            audit = session.scalar(select(ObligationAudit).where(ObligationAudit.obligation_id == row["id"]))
            self.assertIsNone(audit.before_json)
            self.assertEqual(audit.actor_kind, "anonymous")
            self.assertEqual(audit.actor_id, self.principal.id)
            self.assertEqual(audit.after_json["source_note"], note)
        candidates = build_due_candidates(self.owner.get("/api/obligations").json()["items"],
                                          today=date(2027, 1, 1))
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["obligation_id"], row["id"])
        self.assertEqual(candidates[0]["days_remaining"], 14)
        self.assertEqual(candidates[0]["threshold"], "30")
        self.assertEqual(candidates[0]["source_note"], note)
        self.candidate(contract_id).raise_for_status()
        self.assertEqual(self.counts(), (1, 1, 0), "Reading a candidate must not duplicate a saved obligation")

    def test_unbacked_date_payload_never_prefills_a_form(self):
        self.assertEqual(due_date_fields({"due_date": "2027-01-15", "candidates": []}), ("", "", ""))

    def form_request(self):
        # Exercise the same cookie identity path as a Gradio callback request.
        cookie = ANON_COOKIE + "=" + self.owner.cookies.get(ANON_COOKIE)
        return Request({"type": "http", "method": "POST", "path": "/ui/09-obligation/",
                        "headers": [(b"cookie", cookie.encode("ascii"))]})

    def test_late_contract_a_candidate_cannot_be_saved_on_contract_b(self):
        contract_a, _ = self.save_review("隔离日期夹具甲：到期日：2027-01-15。")
        contract_b, _ = self.save_review("隔离日期夹具乙：到期日：2027-02-18。")
        candidate_a = self.candidate(contract_a).json()
        description, due, note = due_date_fields(candidate_a)
        with patch.object(self.facade, "add_obligation", wraps=self.facade.add_obligation) as save:
            with self.assertRaises(gr.Error):
                save_obligation_from_form(self.facade, self.form_request(), contract_b,
                                          description, due, note, candidate_a)
            save.assert_not_called()
        self.assertEqual(self.counts(), (0, 0, 0))
        self.assertEqual(self.owner.get("/api/obligations").json()["items"], [])

    def test_matching_candidate_can_be_confirmed_through_actual_form_service(self):
        contract_id, review = self.save_review("隔离日期夹具：到期日：2027-01-15。")
        candidate = self.candidate(contract_id).json()
        description, due, note = due_date_fields(candidate)
        saved = save_obligation_from_form(self.facade, self.form_request(), contract_id,
                                          description, due, note, candidate)
        self.assertEqual(saved["contract_id"], contract_id)
        self.assertEqual(saved["due_date"], "2027-01-15")
        self.assertEqual(saved["source_kind"], "manual")
        self.assertIn(review["review_id"], saved["source_note"])
        self.assertEqual(self.counts(), (1, 1, 0))

    def test_empty_candidate_keeps_pure_manual_form_entry_available(self):
        contract_id, _ = self.save_review("隔离人工日期夹具：履行日期由用户据原始资料录入。")
        saved = save_obligation_from_form(self.facade, self.form_request(), contract_id,
                                          "隔离测试人工履约事项", "2027-01-15",
                                          "隔离测试人工核对来源，不是业务数据", {})
        self.assertEqual(saved["contract_id"], contract_id)
        self.assertEqual(saved["due_date"], "2027-01-15")
        self.assertEqual(saved["source_kind"], "manual")
        self.assertEqual(saved["source_note"], "隔离测试人工核对来源，不是业务数据")
        self.assertEqual(self.counts(), (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
