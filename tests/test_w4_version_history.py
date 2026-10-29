"""Owner-scoped version history with isolated SQLite and explicit result fixtures.

No upload, model, law-index or production database is used. Filename extensions
are metadata fixtures here; the separate browser check uses actual source files.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event

from src.api.workspace import create_workspace_app
from src.persistence import Database
from src.persistence.models import Review
from src.runtime import ROOT
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from src.ui.workspace import review_choices
from tests.test_w4_persistence import fixture_result


LEFT = "第一条 付款\n甲方支付十元。\n第二条 交付\n乙方交付货物。"
RIGHT = "第一条 付款\n甲方支付二十元。\n第二条 交付\n乙方交付货物。"


class W4VersionHistoryTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / ".runtime/tests"
        parent.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="w4-version-history-", dir=parent)
        self.no_preparation = patch.object(ReviewService, "start_preparation",
            side_effect=AssertionError("Version history must not open a law index"))
        self.no_preparation.start()
        self.database = Database.for_sqlite_fixture(":memory:")
        self.database.migrate()
        self.app = create_workspace_app(ReviewService(Path(self.temporary.name)),
            database=self.database, with_ui=False, prepare=False)
        self.facade = self.app.state.workspace
        self.repository = self.facade.repository
        self.owner = TestClient(self.app)
        self.other = TestClient(self.app)
        self.owner.get("/api/auth/me").raise_for_status()
        self.other.get("/api/auth/me").raise_for_status()
        token = self.owner.cookies.get(ANON_COOKIE)
        self.principal = self.facade.auth.anonymous_principal(token)
        self.request = SimpleNamespace(cookies={ANON_COOKIE: token})

    def tearDown(self):
        self.owner.close()
        self.other.close()
        self.database.dispose()
        self.no_preparation.stop()
        self.temporary.cleanup()

    def save(self, text, filename, contract_id=None, **extra):
        result = fixture_result(text.encode("utf-8"))
        result["filename"] = filename
        result["rule_result"]["contract_id"] = result["input_sha256"]
        result.update(extra)
        saved = self.repository.save_review(result, self.principal, contract_id=contract_id)
        return saved["id"], result

    def pair(self):
        contract_id, left = self.save(LEFT, "isolated-old.txt")
        _, right = self.save(RIGHT, "isolated-new.docx", contract_id)
        return contract_id, left, right

    def test_same_group_distinct_inputs_reach_unique_choices_and_http_comparison(self):
        contract_id, left, right = self.pair()
        self.assertNotEqual(left["input_sha256"], right["input_sha256"])
        self.assertNotEqual(left["rule_result"]["contract_id"], right["rule_result"]["contract_id"])
        library = self.owner.get("/api/contracts")
        self.assertEqual(library.status_code, 200, library.text)
        contract = library.json()["items"][0]
        self.assertEqual(contract["id"], contract_id)
        self.assertEqual(contract["distinct_input_count"], 2)
        self.assertEqual([row["review_sequence"] for row in contract["reviews"]], [1, 2])
        self.assertEqual([row["filename"] for row in contract["reviews"]], [left["filename"], right["filename"]])
        self.assertEqual([row["input_sha256"] for row in contract["reviews"]], [left["input_sha256"], right["input_sha256"]])
        self.assertTrue(all("result_json" not in row for row in contract["reviews"]))
        choices = review_choices(library.json())
        self.assertEqual([value for _, value in choices], [left["review_id"], right["review_id"]])
        self.assertEqual(len(set(value for _, value in choices)), 2)
        self.assertIn("审查 1", choices[0][0])
        self.assertIn(left["filename"], choices[0][0])
        self.assertIn("最新审查", choices[1][0])
        for original in (left, right):
            fetched = self.owner.get("/api/review/" + original["review_id"])
            self.assertEqual(fetched.status_code, 200, fetched.text)
            self.assertEqual(fetched.json()["db_contract_id"], contract_id)
            self.assertEqual(fetched.json()["filename"], original["filename"])
            self.assertEqual(fetched.json()["rule_result"], original["rule_result"])
        compared = self.owner.post("/api/compare", json={"left_id": left["review_id"], "right_id": right["review_id"]})
        self.assertEqual(compared.status_code, 200, compared.text)
        result = compared.json()
        self.assertEqual(result["counts"], {"added": 0, "removed": 0, "modified": 1, "unchanged": 1})
        self.assertTrue(all(result["verification"].values()))
        self.assertEqual("".join(row["left_text"] for row in result["line_diff"]), LEFT)
        self.assertEqual("".join(row["right_text"] for row in result["line_diff"]), RIGHT)
        self.assertEqual(result["left"]["db_contract_id"], contract_id)
        self.assertEqual(result["right"]["db_contract_id"], contract_id)

    def test_different_groups_remain_rejected_even_with_matching_rule_identifiers(self):
        # The database group must win even if a payload's input-derived IDs agree.
        left, right = fixture_result(LEFT.encode("utf-8")), fixture_result(RIGHT.encode("utf-8"))
        for payload in (left, right):
            payload["rule_result"]["contract_id"] = "matching-isolated-rule-id"
        first = self.repository.save_review(left, self.principal)
        second = self.repository.save_review(right, self.principal)
        self.assertNotEqual(first["id"], second["id"])
        with self.assertRaisesRegex(ValueError, "同一合同"):
            self.facade.compare(self.request, left_id=left["review_id"], right_id=right["review_id"])

    def test_other_identity_cannot_list_read_or_compare_owner_history(self):
        contract_id, left, right = self.pair()
        self.assertEqual(self.other.get("/api/contracts").json()["items"], [])
        self.assertEqual(self.other.get("/api/contracts/" + contract_id).status_code, 404)
        self.assertEqual(self.other.get("/api/review/" + left["review_id"]).status_code, 404)
        response = self.other.post("/api/compare", json={"left_id": left["review_id"], "right_id": right["review_id"]})
        self.assertEqual(response.status_code, 404, response.text)

    def test_archived_group_no_longer_appears_or_compares(self):
        contract_id, left, right = self.pair()
        self.repository.archive(contract_id, self.principal)
        self.assertEqual(self.owner.get("/api/contracts").json()["items"], [])
        response = self.owner.post("/api/compare", json={"left_id": left["review_id"], "right_id": right["review_id"]})
        self.assertEqual(response.status_code, 404, response.text)

    def test_list_and_detail_metadata_neither_sort_nor_lazy_load_large_json(self):
        contract_id, left = self.save(LEFT, "isolated-old.txt", report_markdown="isolated large payload " * 50_000)
        self.save(RIGHT, "isolated-new.docx", contract_id, report_markdown="isolated second payload " * 50_000)
        statements = []
        def capture(_connection, _cursor, statement, _parameters, _context, _executemany):
            statements.append(statement)
        event.listen(self.database.engine, "before_cursor_execute", capture)
        try:
            listed = self.repository.list(self.principal)
            detailed = self.repository.get(contract_id, self.principal)
            self.assertEqual(listed[0]["reviews"], detailed["reviews"])
            self.assertEqual(len(review_choices({"items": listed})), 2)
            json.dumps({"items": listed, "detail": detailed})
        finally:
            event.remove(self.database.engine, "before_cursor_execute", capture)
        selected = [sql for sql in statements if sql.lstrip().upper().startswith("SELECT")]
        self.assertTrue(selected)
        self.assertTrue(any("ORDER BY" in sql.upper() for sql in selected))
        self.assertTrue(all("result_json" not in sql.lower() for sql in selected), selected)
        self.assertNotIn("report_markdown", json.dumps(listed))

    def test_get_review_authoritative_metadata_and_nested_copy_preserve_storage(self):
        forged = str(uuid4())
        contract_id, original = self.save(LEFT, "isolated-copy.txt", db_contract_id=forged)
        unchanged = copy.deepcopy(original)
        fetched = self.repository.get_review(original["review_id"], self.principal)
        self.assertNotEqual(fetched["db_contract_id"], forged)
        self.assertEqual(fetched["db_contract_id"], contract_id)
        self.assertEqual(fetched["filename"], original["filename"])
        fetched["rule_result"]["text"] = "mutated consumer copy"
        fetched["rule_result"]["clauses"][0]["text"] = "mutated nested copy"
        fetched["llm_result"]["suggestions"].append({"fixture": "mutated copy"})
        fresh = self.repository.get_review(original["review_id"], self.principal)
        self.assertEqual(fresh["rule_result"], unchanged["rule_result"])
        self.assertEqual(fresh["llm_result"], unchanged["llm_result"])
        self.assertEqual(original, unchanged)
        with self.database.session() as session:
            row = session.get(Review, original["review_id"])
            self.assertEqual(row.result_json, unchanged)
            self.assertEqual(row.result_json["db_contract_id"], forged)

    def test_legacy_latest_only_choice_fallback_is_retained(self):
        identifier = str(uuid4())
        choices = review_choices({"items": [{"title": "isolated latest-only fixture", "latest_review_id": identifier}]})
        self.assertEqual(choices, [("isolated latest-only fixture · 最新审查", identifier)])


if __name__ == "__main__":
    unittest.main()
