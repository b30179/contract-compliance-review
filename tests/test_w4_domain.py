"""W4 isolated domain tests. All synthetic dates/results are test fixtures only."""

from __future__ import annotations

import copy
from datetime import date, timedelta
import hashlib
from pathlib import Path
import unittest

from src.notify.service import (ReminderService, build_due_candidates,
                                summarize_obligations, threshold_for)
from src.services.analytics import build_analytics
from src.version_diff.service import compare_files, compare_reviews, compare_texts


ROOT = Path(__file__).resolve().parents[1]


class ComparisonTests(unittest.TestCase):
    def test_line_diff_reconstructs_unicode_and_original_newlines(self):
        left, right = "第一条 标的\r\n服务甲\r\n第二条 付款\r\n十元", "第一条 标的\n服务甲\n第二条 付款\n二十元\n"
        result = compare_texts(left, right)
        self.assertTrue(all(result["verification"].values()))
        self.assertEqual("".join(row["left_text"] for row in result["line_diff"]), left)
        self.assertEqual("".join(row["right_text"] for row in result["line_diff"]), right)
        self.assertEqual(result["counts"]["modified"], 2)

    def test_added_clause_does_not_shift_risk_pairing(self):
        left = "第一条 价款\n支付十元。\n第二条 保密\n双方保密。"
        right = "第一条 价款\n支付十元。\n第二条 保密\n双方保密。\n第三条 期限\n期限一年。"
        result = compare_texts(left, right,
            left_findings=[{"clause_index": 1, "risk_level": "高"}],
            right_findings=[{"clause_index": 1, "risk_level": "中"}])
        self.assertEqual(result["counts"], {"added": 1, "removed": 0, "modified": 0, "unchanged": 2})
        changed_risk = [row for row in result["clause_diff"] if row["risk_changed"]]
        self.assertEqual([(row["left_index"], row["right_index"], row["risk_change"]) for row in changed_risk], [(1, 1, "高 → 中")])
        self.assertIsNone(result["clause_diff"][-1]["right_risk_level"])

    def test_removed_clause_is_not_a_modified_successor(self):
        left = "第一条 价款\n支付十元。\n第二条 保密\n双方保密。\n第三条 期限\n期限一年。"
        right = "第一条 价款\n支付十元。\n第三条 期限\n期限一年。"
        result = compare_texts(left, right)
        self.assertEqual(result["counts"]["removed"], 1)
        self.assertEqual(result["counts"]["modified"], 0)
        self.assertEqual(result["clause_diff"][1]["right_index"], None)

    def test_replaced_same_heading_is_modified(self):
        result = compare_texts("第一条 费用\n支付十元。", "第一条 费用\n支付二十元。")
        self.assertEqual(result["counts"]["modified"], 1)
        self.assertIn("支付十元", result["unified_diff"])
        self.assertIn("支付二十元", result["unified_diff"])

    def test_duplicate_headings_are_not_overwritten(self):
        result = compare_texts("第一条 付款甲。\n第一条 付款乙。", "第一条 付款甲。\n第一条 付款丙。")
        self.assertEqual([row["left_index"] for row in result["clause_diff"] if row["left_index"] is not None], [0, 1])
        self.assertTrue(all(result["verification"].values()))

    def test_formatting_only_keeps_original_text(self):
        result = compare_texts("第一条 价款\n支付十元。", "第 一 条 价款\n支付十元。")
        self.assertTrue(result["clause_diff"][0]["formatting_only"])
        self.assertEqual(result["clause_diff"][0]["right_text"], "第 一 条 价款\n支付十元。")

    def test_unreviewed_and_unassessed_are_never_low(self):
        result = compare_texts("第一条 约定。", "第一条 约定。",
                               left_findings=[{"clause_index": 0, "risk_level": "未判定"}])
        row = result["clause_diff"][0]
        self.assertEqual(row["left_risk_level"], "未判定")
        self.assertIsNone(row["right_risk_level"])
        self.assertIsNone(row["risk_changed"])

    def test_historical_reviews_require_same_contract(self):
        a = {"review_id": "test-a", "db_contract_id": "test-contract-a", "rule_result": {"text": "合同正文。"}}
        b = {"review_id": "test-b", "db_contract_id": "test-contract-b", "rule_result": {"text": "合同正文。"}}
        with self.assertRaises(ValueError):
            compare_reviews(a, b)

    def test_text_limits_do_not_silently_truncate(self):
        with self.assertRaises(ValueError):
            compare_texts("", "合同")
        with self.assertRaises(ValueError):
            compare_texts("甲" * 60001, "乙")

    def test_two_real_same_template_files_are_read_only(self):
        folder = ROOT / "data/raw/chinese_contracts/beijing-market-contracts"
        left = folder / "texts/t20221017_2837494.txt"
        right = folder / "originals/P020221017541265260286.docx"
        before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in (left, right)}
        result = compare_files(left, right)
        self.assertTrue(all(result["verification"].values()))
        self.assertEqual(result["left"]["input_sha256"], before[left])
        self.assertEqual(result["right"]["input_sha256"], before[right])
        self.assertEqual(result["left"]["clause_count"], 13)
        self.assertEqual(result["right"]["clause_count"], 12)
        self.assertIn("extracted_text", result["comparison_scope"])
        self.assertEqual(before, {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in before})
        self.assertTrue(all(row["left_risk_level"] is None and row["right_risk_level"] is None for row in result["clause_diff"]))


def review(identifier, contract, stamp, *, mode="rule_based", levels=("未判定",), category="付款", kind="采购"):
    return {"review_id": identifier, "db_contract_id": contract, "created_at_utc": stamp,
            "status": "success", "mode": mode,
            "rule_result": {"type": kind, "type_method": "test_fixture_only",
                "compliance_result": {"findings": [{"clause_index": i, "clause_type": category, "risk_level": level}
                                                   for i, level in enumerate(levels)]}},
            "llm_result": {"suggestions": [{"risk_level": "高", "clause_index": 0}]}}


class AnalyticsTests(unittest.TestCase):
    def test_zero_denominators_are_empty_and_five_charts_exist(self):
        result = build_analytics([], today=date(2026, 10, 22))
        self.assertEqual(len(result["charts"]), 5)
        for chart in result["charts"]:
            self.assertEqual(chart["denominator"], 0)
            self.assertEqual(chart["status"], "empty")
            self.assertEqual(chart["series"], [])
            self.assertEqual(chart["source_review_ids"], [])

    def test_repeated_review_uuid_deduplicates_and_latest_contract_wins(self):
        a = review("test-a", "test-contract", "2026-10-21T03:00:00+00:00", levels=("高",))
        b = review("test-b", "test-contract", "2026-10-22T03:00:00+00:00", levels=("未判定",), mode="llm_assisted")
        result = build_analytics([a, b, a], today=date(2026, 10, 22))
        self.assertEqual(result["summary"]["review_count"], 2)
        self.assertEqual(result["summary"]["reviewed_contracts"], 1)
        self.assertEqual(result["summary"]["high_risk_contracts"], 0)
        self.assertEqual(result["summary"]["unknown_risk_contracts"], 1)
        risk = result["charts"][1]
        self.assertEqual(risk["denominator"], 0)
        self.assertEqual(risk["unassessed_clause_count"], 1)
        self.assertEqual(result["charts"][4]["denominator"], 2)
        self.assertEqual(result["charts"][2]["status"], "ready")

    def test_latest_per_contract_per_day_denominator(self):
        a = review("test-a", "one", "2026-10-21T03:00:00+00:00", levels=("高",))
        b = review("test-b", "one", "2026-10-21T04:00:00+00:00", levels=("中",))
        c = review("test-c", "two", "2026-10-21T05:00:00+00:00")
        result = build_analytics([a, b, c])
        daily = result["charts"][0]["series"][0]
        self.assertEqual((daily["value"], daily["denominator"], daily["review_count"]), (2, 3, 3))
        trend = result["charts"][2]
        self.assertEqual(trend["denominator"], 2)
        self.assertEqual(trend["status"], "insufficient")
        self.assertEqual(trend["series"], [])
        self.assertEqual(trend["additional_distinct_dates_required"], 1)

    def test_shanghai_date_range_is_inclusive(self):
        row = review("test-a", "one", "2026-10-21T16:01:00+00:00")
        included = build_analytics([row], start_date=date(2026, 10, 22), end_date=date(2026, 10, 22), today=date(2026, 10, 22))
        self.assertEqual(included["summary"]["today_review_count"], 1)
        excluded = build_analytics([row], end_date=date(2026, 10, 21))
        self.assertEqual(excluded["summary"]["review_count"], 0)

    def test_rule_denominator_counts_clauses_without_llm_mixing(self):
        row = review("test-a", "one", "2026-10-22T03:00:00+00:00", levels=("中", "未判定", "中"))
        result = build_analytics([row])
        risk = result["charts"][1]
        self.assertEqual(risk["denominator"], 2)
        self.assertEqual(risk["series"][0]["value"], 2)
        self.assertEqual(result["summary"]["high_risk_contracts"], 0)
        self.assertEqual(risk["source_review_ids"], ["test-a"])

    def test_unknown_timestamp_not_replaced_by_today_or_file_date(self):
        row = review("test-a", "one", "not-a-date")
        result = build_analytics([row], today=date(2026, 10, 22))
        self.assertEqual(result["summary"]["review_count"], 1)
        self.assertEqual(result["summary"]["today_review_count"], 0)
        self.assertEqual(result["charts"][0]["series"], [])
        self.assertEqual(result["missing_timestamp_review_ids"], ["test-a"])
        self.assertTrue(result["warnings"])

    def test_input_results_are_not_mutated(self):
        rows = [review("test-a", "one", "2026-10-22T03:00:00+00:00")]
        original = copy.deepcopy(rows)
        build_analytics(rows)
        self.assertEqual(rows, original)

    def test_failed_reviews_are_not_completed_business_counts(self):
        row = review("test-a", "one", "2026-10-22T03:00:00+00:00")
        row["status"] = "error"
        self.assertEqual(build_analytics([row])["summary"]["review_count"], 0)

    def test_contract_types_chart_prefers_identified_scenario_over_default_other(self):
        identified = review("test-a", "c-1", "2026-10-22T03:00:00+00:00", kind="其他")
        identified["rule_result"]["scenario"] = "采购"
        uncertain = review("test-b", "c-2", "2026-10-22T04:00:00+00:00", kind="其他")
        uncertain["rule_result"]["scenario"] = "未确定"
        legacy = review("test-c", "c-3", "2026-10-22T05:00:00+00:00", kind="服务")
        result = build_analytics([identified, uncertain, legacy], today=date(2026, 10, 22))
        series = {item["label"]: item["value"] for item in result["charts"][3]["series"]}
        self.assertEqual(series, {"采购": 1, "未确定": 1, "服务": 1})


class FakeReminderRepository:
    """Isolated protocol fixture; never connects to or seeds a business DB."""
    def __init__(self, rows):
        self.rows, self.keys, self.calls = rows, set(), []
        self.last_principal = None

    def list_active_obligations(self, principal=None):
        self.last_principal = principal
        return copy.deepcopy(self.rows)

    def insert_notification_if_absent(self, obligation_id, revision, threshold, channel="in_app", message=None):
        key = obligation_id, revision, threshold, channel
        self.calls.append((key, message))
        if key in self.keys:
            return False
        self.keys.add(key)
        return True


def obligation(days, *, identifier="test-obligation", revision=1):
    return {"id": identifier, "contract_id": "test-contract", "contract_title": "仅单元测试夹具",
            "content": "仅测试义务，不是实际合同承诺", "due_date": (date(2026, 10, 22) + timedelta(days=days)).isoformat(),
            "source_kind": "manual", "source_note": "仅隔离测试边界，不导入真实业务库",
            "status": "open", "revision": revision, "owner_kind": "anonymous", "owner_id": "test-owner"}


class ReminderTests(unittest.TestCase):
    def test_all_30_60_90_day_boundaries(self):
        today = date(2026, 10, 22)
        for days, expected in [(-1, "overdue"), (0, "30"), (30, "30"), (31, "60"),
                               (60, "60"), (61, "90"), (90, "90"), (91, None)]:
            with self.subTest(days=days):
                self.assertEqual(threshold_for(today + timedelta(days=days), today=today), expected)

    def test_open_manual_with_basis_only(self):
        rows = [obligation(10, identifier=str(i)) for i in range(5)]
        rows[1]["source_kind"] = "guessed"
        rows[2]["source_note"] = ""
        rows[3]["status"] = "completed"
        rows[4]["due_date"] = "来源日期未知"
        result = build_due_candidates(rows, today=date(2026, 10, 22))
        self.assertEqual([row["obligation_id"] for row in result], ["0"])
        self.assertEqual(result[0]["days_remaining"], 10)
        self.assertIn("未由原文自动核验", result[0]["message"])

    def test_manual_and_cron_share_idempotence(self):
        repo = FakeReminderRepository([obligation(30)])
        service = ReminderService(repo)
        first = service.run_once(principal="test-principal", today=date(2026, 10, 22), actor="manual")
        self.assertEqual(repo.last_principal, "test-principal")
        second = service.run_once(today=date(2026, 10, 22))
        self.assertEqual((first["created_count"], second["created_count"], second["duplicate_or_changed_count"]), (1, 0, 1))
        self.assertEqual(first["mail_status"]["status"], "not_enabled")
        self.assertTrue(all(call[0][-1] == "in_app" for call in repo.calls))

    def test_changed_revision_gets_distinct_reminder(self):
        repo = FakeReminderRepository([obligation(10)])
        service = ReminderService(repo)
        self.assertEqual(service.run_once(today=date(2026, 10, 22))["created_count"], 1)
        repo.rows[0]["revision"] = 2
        self.assertEqual(service.run_once(today=date(2026, 10, 22))["created_count"], 1)
        self.assertEqual(len(repo.keys), 2)

    def test_database_exception_text_never_leaks(self):
        class Broken:
            def list_active_obligations(self, principal=None):
                raise RuntimeError("password=NOT_A_REAL_SECRET_TEST_MARKER")
        result = ReminderService(Broken()).run_once(today=date(2026, 10, 22))
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("NOT_A_REAL_SECRET_TEST_MARKER", str(result))
        self.assertEqual(result["created_count"], 0)

    def test_empty_reminders_are_real_zero_counts(self):
        result = ReminderService(FakeReminderRepository([])).run_once(today=date(2026, 10, 22))
        self.assertEqual((result["status"], result["checked_count"], result["created_count"]), ("success", 0, 0))

    def test_cumulative_windows_do_not_count_unknown_as_zero_days(self):
        rows = [obligation(day, identifier=str(day)) for day in (-1, 0, 30, 31, 60, 61, 90, 91)]
        invalid = obligation(0, identifier="unknown")
        invalid["due_date"] = None
        result = summarize_obligations(rows + [invalid], today=date(2026, 10, 22))
        self.assertEqual((result["within_30_days"], result["within_60_days"], result["within_90_days"]), (2, 4, 6))
        self.assertEqual((result["overdue_count"], result["unknown_due_date_count"]), (1, 1))

    def test_scheduler_not_running_before_start(self):
        service = ReminderService(FakeReminderRepository([]))
        self.assertFalse(service.status()["running"])
        service.stop()
        self.assertEqual(service.status()["mail_status"]["status"], "not_enabled")


if __name__ == "__main__":
    unittest.main()
