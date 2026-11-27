"""W79 专项回归：验证 Repository.list 与 list_notifications 排序不携带 JSON 列投影。"""
from __future__ import annotations

from datetime import date, timedelta
import time
import uuid

from src.persistence.database import Database
from src.persistence.repository import Principal, Repository


def _make_large_review(
    title: str,
    scenario: str,
    *,
    created_at_utc: str = "2026-11-27T10:00:00+00:00",
    payload_bytes: int = 300_000,
) -> dict:
    """构造超过 MySQL 默认 256 KB sort_buffer_size 的大体积审查结果快照。"""
    filler = "条款分析与深度合规依据详述：" * max(1, payload_bytes // 15)
    return {
        "review_id": str(uuid.uuid4()),
        "filename": f"{title}.docx",
        "mode": "llm_assisted",
        "status": "success",
        "assessment_status": "completed",
        "created_at_utc": created_at_utc,
        "elapsed_seconds": 1.25,
        "input_sha256": uuid.uuid4().hex * 2,
        "rule_result": {
            "title": title,
            "scenario": scenario,
            "text": "第一条 付款方式\n" + filler,
            "compliance_result": {"status": "success", "findings": [], "risk_score": 25},
        },
        "llm_multi_agent": {
            "enabled": True,
            "status": "success",
            "semantic_findings": [{"evidence": "第一条 付款方式", "analysis": filler[:2000]}],
        },
    }


def test_repository_list_with_large_json_preserves_order_and_scenario_filter() -> None:
    """含 >250KB result_json 时，Repository.list(with_latest_scenario=True) 及场景筛选保持正确且不在排序 SQL 中投影 JSON。"""
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    try:
        repo = Repository(db)
        actor = Principal("user", "w79-sort-user")

        rev_sales = _make_large_review("测试销售大合同", "销售", created_at_utc="2026-11-27T10:00:00+00:00")
        saved_sales = repo.save_review(rev_sales, actor)

        rev_service_v1 = _make_large_review("测试服务大合同", "采购", created_at_utc="2026-11-27T10:01:00+00:00")
        saved_service = repo.save_review(rev_service_v1, actor)
        # 同一合同第二版切换场景为“服务”，验证严格按最新 review_sequence 取场景
        rev_service_v2 = _make_large_review("测试服务大合同", "服务", created_at_utc="2026-11-27T10:02:00+00:00")
        repo.save_review(rev_service_v2, actor, contract_id=saved_service["id"])

        all_items = repo.list(actor, with_latest_scenario=True)
        assert [item["id"] for item in all_items] == [saved_service["id"], saved_sales["id"]]
        assert all_items[0]["latest_review_scenario"] == "服务"
        assert all_items[1]["latest_review_scenario"] == "销售"

        filtered_sales = repo.list(actor, with_latest_scenario=True, scenario="销售")
        assert [item["id"] for item in filtered_sales] == [saved_sales["id"]]

        filtered_service = repo.list(actor, with_latest_scenario=True, scenario="服务")
        assert [item["id"] for item in filtered_service] == [saved_service["id"]]
        assert repo.list(actor, with_latest_scenario=True, scenario="采购") == []
    finally:
        db.dispose()


def test_repository_list_notifications_reads_historical_revision_after_sort() -> None:
    """履约修订后，list_notifications 先排序再按主键取审计快照，历史通知仍能回读原到期日。"""
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    try:
        repo = Repository(db)
        actor = Principal("user", "w79-notice-user")
        rev = _make_large_review("测试通知合同", "采购", payload_bytes=20_000)
        contract = repo.save_review(rev, actor)

        first_due = (date.today() + timedelta(days=10)).isoformat()
        second_due = (date.today() + timedelta(days=45)).isoformat()
        obl = repo.save_obligation(actor, contract["id"], "首期付款", first_due, "合同第2条")
        assert repo.insert_notification_if_absent(obl["id"], obl["revision"], 30, channel="in_app", message="提醒1") is True

        repo.change_obligation(actor, obl["id"], action="reschedule", expected_revision=obl["revision"], due_date=second_due, source_note="变更补充协议")
        assert repo.insert_notification_if_absent(obl["id"], obl["revision"] + 1, 60, channel="in_app", message="提醒2") is True

        notices = repo.list_notifications(actor)
        assert len(notices) == 2
        by_msg = {n["message"]: n for n in notices}
        assert by_msg["提醒1"]["due_date"] == first_due
        assert by_msg["提醒2"]["due_date"] == second_due
    finally:
        db.dispose()
