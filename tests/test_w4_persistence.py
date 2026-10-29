"""Explicit SQLite fixtures only; never seed users/contracts/dates in production MySQL."""
from __future__ import annotations

import copy
from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from sqlalchemy import func, select

from src.persistence import Database, Principal, Repository, StoreError
from src.persistence.database import utc_now
from src.persistence.models import ObligationAudit, ReviewFinding
from src.runtime import ROOT


def fixture_result(content=b"W4 isolated fixture; never business data", identifier=None):
    text = content.decode("utf-8")
    return {"review_id": identifier or str(uuid4()), "created_at_utc": utc_now(),
        "input_sha256": hashlib.sha256(content).hexdigest(), "filename": "isolated-fixture.txt",
        "status": "success", "mode": "rule_based", "elapsed_seconds": 0.25,
        "rule_result": {"title": "隔离测试夹具，不是业务合同", "type": "其他", "type_method": "fixture",
            "text": text, "clauses": [{"text": text, "start_offset": 0, "end_offset": len(text)}],
            "compliance_result": {"findings": [{"clause_index": 0, "clause_type": "其他", "risk_level": "未判定",
                "text": text, "start_offset": 0, "end_offset": len(text), "matched_rules": []}]}},
        "llm_result": {"suggestions": []}, "report_markdown": "仅隔离测试夹具报告。"}


class W4PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.db = Database.for_sqlite_fixture(":memory:")
        self.db.migrate()
        self.repo = Repository(self.db)
        self.owner = Principal("anonymous", "a" * 64)
        self.other = Principal("anonymous", "b" * 64)

    def tearDown(self):
        self.db.dispose()

    def test_migration_is_idempotent_and_never_destructive(self):
        saved = self.repo.save_review(fixture_result(), self.owner)
        first = self.db.migrate()
        second = self.db.migrate()
        self.assertFalse(first["applied"])
        self.assertFalse(second["applied"])
        self.assertFalse(second["destructive"])
        self.assertEqual(second["table_count"], 8)
        self.assertEqual(self.repo.get(saved["id"], self.owner)["review_count"], 1)
        self.assertEqual(self.db.health()["status"], "ready")

    def test_default_database_rejects_other_databases_and_sqlite(self):
        for url in ("mysql+pymysql://root@127.0.0.1/employee_db",
                    "mysql+pymysql://root@example.invalid/contract_review", "sqlite:///:memory:"):
            with self.subTest(url=url), self.assertRaises(StoreError):
                Database(url)
        self.assertEqual(Database().health()["status"], "unconfigured")

    def test_identical_input_reuses_entity_but_retains_independent_reviews(self):
        first, second = fixture_result(), fixture_result()
        unchanged = copy.deepcopy(first)
        a = self.repo.save_review(first, self.owner)
        b = self.repo.save_review(second, self.owner)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(b["review_count"], 2)
        self.assertEqual(b["review_sequence"], 2)
        fetched = self.repo.get_review(first["review_id"], self.owner)
        self.assertEqual(fetched["db_contract_id"], a["id"])
        self.assertEqual(fetched["filename"], unchanged["filename"])
        self.assertEqual({key: value for key, value in fetched.items() if key != "db_contract_id"}, unchanged)
        self.assertEqual(first, unchanged)
        repeat = self.repo.save_review(first, self.owner)
        self.assertTrue(repeat["already_saved"])
        self.assertEqual(repeat["review_count"], 2)

    def test_explicit_contract_allows_second_file_after_scope_check(self):
        a = self.repo.save_review(fixture_result(), self.owner)
        b = self.repo.save_review(fixture_result(b"different isolated fixture"), self.owner, a["id"])
        self.assertEqual(b["id"], a["id"])
        self.assertEqual(b["distinct_input_count"], 2)
        with self.assertRaises(StoreError) as caught:
            self.repo.save_review(fixture_result(b"third fixture"), self.other, a["id"])
        self.assertEqual(caught.exception.status_code, 404)

    def test_scope_protects_list_detail_result_archive_and_export(self):
        result = fixture_result()
        saved = self.repo.save_review(result, self.owner)
        self.assertEqual(self.repo.list(self.other), [])
        self.assertEqual(self.repo.list_reviews(self.other), [])
        for action in (lambda: self.repo.get(saved["id"], self.other),
                       lambda: self.repo.get_review(result["review_id"], self.other),
                       lambda: self.repo.archive(saved["id"], self.other),
                       lambda: self.repo.export(saved["id"], self.other)):
            with self.assertRaises(StoreError) as caught:
                action()
            self.assertEqual(caught.exception.status_code, 404)
        exported = self.repo.export(saved["id"], self.owner)["reviews"]
        self.assertEqual(len(exported), 1)
        self.assertEqual(exported[0]["db_contract_id"], saved["id"])
        self.assertEqual(exported[0]["filename"], result["filename"])
        self.assertEqual([{key: value for key, value in row.items() if key != "db_contract_id"}
                          for row in exported], [result])

    def test_claim_transfers_only_actual_anonymous_owner(self):
        saved = self.repo.save_review(fixture_result(), self.owner)
        self.repo.save_review(fixture_result(), self.other)
        user = Principal("user", str(uuid4()))
        self.assertEqual(self.repo.claim_anon(self.owner, user), {"claimed_contracts": 1, "claimed_reviews": 1})
        self.assertEqual(self.repo.list(self.owner), [])
        self.assertEqual(len(self.repo.list(self.other)), 1)
        self.assertEqual(self.repo.get(saved["id"], user)["ownership_kind"], "user")
        with self.assertRaises(StoreError):
            self.repo.claim_anon(Principal("legacy", "legacy-import"), user)

    def test_rule_and_model_findings_remain_separate(self):
        result = fixture_result()
        result["llm_result"]["suggestions"] = [{"clause_index": 0, "risk_level": "中",
            "suggested_type": "付款", "evidence": "isolated fixture", "opinion": "fixture only"}]
        self.repo.save_review(result, self.owner)
        with self.db.session() as session:
            rows = list(session.scalars(select(ReviewFinding)))
            self.assertEqual({(r.origin, r.risk_level) for r in rows}, {("rule", "未判定"), ("llm", "中")})

    def test_import_is_read_only_idempotent_and_hash_deduplicated(self):
        parent = ROOT / ".runtime/tests"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="w4-import-fixture-", dir=parent) as folder:
            root = Path(folder)
            content = b"W4 isolated fixture; never business data"
            for _ in range(2):
                result = fixture_result(content)
                item = root / "data/reviews" / result["review_id"]
                item.mkdir(parents=True)
                (item / "input.txt").write_bytes(content)
                (item / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
                (item / "report.md").write_text(result["report_markdown"], encoding="utf-8")
            before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
            first, second = self.repo.import_legacy(root), self.repo.import_legacy(root)
            self.assertEqual((first["imported"], second["skipped"]), (2, 2))
            self.assertEqual(first["distinct_input_count"], 1)
            self.assertEqual(first["errors"], [])
            self.assertEqual(len({m["contract_id"] for m in first["manifest"]}), 1)
            self.assertEqual(self.repo.list(self.owner), [])
            after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
            self.assertEqual(before, after)

    def test_archive_is_soft_and_export_preserves_original_result(self):
        result = fixture_result()
        saved = self.repo.save_review(result, self.owner)
        action = self.repo.archive(saved["id"], self.owner)
        self.assertFalse(action["files_deleted"])
        self.assertEqual(self.repo.list(self.owner), [])
        with self.assertRaises(StoreError):
            self.repo.get_review(result["review_id"], self.owner)

    def test_due_date_source_and_revision_audit_and_notification_deduplication(self):
        contract = self.repo.save_review(fixture_result(), self.owner)
        obligation = self.repo.save_obligation(self.owner, contract["id"], "隔离夹具义务", date.today().isoformat(),
                                              "SQLite单元测试输入，不是公开合同事实")
        self.assertEqual(obligation["revision"], 1)
        self.assertEqual(self.repo.list_obligations(self.other), [])
        self.assertTrue(self.repo.insert_notification_if_absent(obligation["id"], 1, 30))
        self.assertFalse(self.repo.insert_notification_if_absent(obligation["id"], 1, 30))
        self.assertEqual(self.repo.list_notifications(self.other), [])
        self.assertEqual(self.repo.list_notifications(self.owner)[0]["status"], "created_in_app")
        updated = self.repo.save_obligation(self.owner, contract["id"], "夹具修订", date.today().isoformat(),
                                           "明确为SQLite测试人工输入", obligation_id=obligation["id"])
        self.assertEqual(updated["revision"], 2)
        self.assertFalse(self.repo.insert_notification_if_absent(obligation["id"], 1, 60))
        self.assertTrue(self.repo.insert_notification_if_absent(obligation["id"], 2, 30))
        with self.db.session() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(ObligationAudit)), 2)
        with self.assertRaises(StoreError):
            self.repo.save_obligation(self.owner, contract["id"], "内容", "2026-99-99", "fixture")
        with self.assertRaises(StoreError):
            self.repo.save_obligation(self.owner, contract["id"], "内容", date.today().isoformat(), "")


if __name__ == "__main__":
    unittest.main()
