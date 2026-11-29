"""W88 自动化测试：粘贴文本直审、工作台待办行动中心、时段筛选/热点规则/相对方画像、合同脱敏预览与导出。"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, timedelta
from io import BytesIO
import os
from pathlib import Path
import secrets
import tempfile
from unittest.mock import patch

from docx import Document
from fastapi.testclient import TestClient

from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.action_center import build_action_center, render_action_center_html
from src.services.counterparty_profile import (
    build_counterparty_profiles,
    build_hot_rules_drilldown,
    render_counterparty_profiles_html,
    render_hot_rules_html,
)
from src.services.llm_engine import LLMRuntimeConfig
from src.services.redaction import (
    build_redacted_docx,
    redact_contract_text,
    render_redaction_preview_html,
)
from src.services.review import ReviewService
from src.services.workspace import WorkspaceFacade
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w18_batch_review import prepare_small_index


@contextmanager
def _isolated_app(*, with_ui: bool = False):
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(os.environ, {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w88-test-", dir=ROOT / ".runtime/tests") as tmp_str,
    ):
        app_root = Path(tmp_str) / "app"
        app_root.mkdir(parents=True, exist_ok=True)
        db = Database.for_sqlite_fixture(":memory:")
        db.migrate()
        service = ReviewService(root=app_root, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
        prepare_small_index(service)
        app = create_workspace_app(service=service, database=db, with_ui=with_ui, prepare=False)
        client = TestClient(app)
        try:
            yield client, service, db, app
        finally:
            client.close()
            db.dispose()


def _register_and_login(client: TestClient, username: str, password: str = "Passw0rd!W88") -> None:
    email = f"{username}@example.com"
    res = client.post("/api/auth/register", json={"email": email, "password": password})
    assert res.status_code in (200, 201), res.text
    login_res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text


def test_paste_text_review_api_and_empty_validation():
    with _isolated_app() as (client, _service, _db, _app):
        empty_res = client.post("/api/review/text", json={"text": "   ", "title": "空文本"})
        assert empty_res.status_code == 422

        sample_text = (
            "软件技术服务合同\n"
            "甲方：星河智能科技有限公司\n"
            "乙方：云帆数据服务有限公司\n"
            "第一条 服务期限为12个月，合同总金额人民币360000元。\n"
            "第二条 乙方违约时仅在故意情形下承担责任，且累计赔偿以合同总额10%为限，甲方不得主张间接损失，一切争议均由乙方所在地法院管辖。\n"
        )
        ok_res = client.post(
            "/api/review/text",
            json={
                "text": sample_text,
                "title": "星河-云帆草稿<测试>",
                "mode": "rule_based",
                "stance": "party_a",
                "orchestration": "multi_specialist",
            },
        )
        assert ok_res.status_code == 200, ok_res.text
        body = ok_res.json()
        rid = body["review_id"]
        assert rid
        assert body["filename"].endswith(".txt")
        assert "<" not in body["filename"]
        assert "rule_result" in body and "compliance_result" in body["rule_result"]
        assert "findings" in body["rule_result"]["compliance_result"]

        fetched = client.get(f"/api/review/{rid}")
        assert fetched.status_code == 200
        assert "星河智能科技有限公司" in (fetched.json().get("rule_result") or {}).get("text", "")


def test_action_center_unit_and_api_priority():
    anchor = date(2026, 11, 29)
    reviews = [
        {
            "review_id": "rev-high",
            "filename": "高风险采购.docx",
            "created_at_utc": "2026-11-29T08:00:00Z",
            "overall_risk_level": "高",
            "high_risk_count": 2,
            "medium_risk_count": 1,
            "findings": [{"rule_id": "liability_cap", "risk_level": "高"}],
            "contract_text": "甲方：A公司\n乙方：B公司\n合同金额10000元，有效期一年。",
        },
        {
            "review_id": "rev-blank",
            "filename": "空白模板.docx",
            "created_at_utc": "2026-11-28T08:00:00Z",
            "overall_risk_level": "未判定",
            "template_blank": {"is_mostly_blank": True},
            "findings": [{"rule_id": "template_blank", "risk_level": "未判定"}],
            "contract_text": "甲方：[待填]\n合同草案。",
        },
    ]
    obligations = [
        {"id": "ob-overdue", "contract_id": "c1", "title": "已逾期尾款支付", "due_date": (anchor - timedelta(days=2)).isoformat(), "status": "open", "owner": "张三"},
        {"id": "ob-soon", "contract_id": "c1", "title": "10天内验收确认", "due_date": (anchor + timedelta(days=10)).isoformat(), "status": "open", "owner": "李四"},
        {"id": "ob-far", "contract_id": "c1", "title": "60天后续签评估", "due_date": (anchor + timedelta(days=60)).isoformat(), "status": "open"},
        {"id": "ob-done", "contract_id": "c1", "title": "已完成事项", "due_date": (anchor + timedelta(days=3)).isoformat(), "status": "completed"},
    ]
    payload = build_action_center(reviews, obligations, today=anchor, due_window_days=30)
    assert payload["totals"]["due_obligations"] == 2
    assert payload["totals"]["high_medium_reviews"] == 1
    assert payload["totals"]["template_or_missing"] >= 1
    due_titles = [x["title"] for x in payload["groups"]["due_obligations"]]
    assert due_titles == ["已逾期尾款支付", "10天内验收确认"]
    assert payload["groups"]["high_medium_reviews"][0]["action_url"] == "/ui/05-report/?review_id=rev-high&tab=finding-review"
    assert payload["groups"]["template_or_missing"][0]["action_url"].endswith("&tab=drafting")

    rendered = render_action_center_html(payload)
    assert "今日待办行动中心" in rendered
    assert "/ui/09-obligation/" in rendered
    assert "已逾期尾款支付" in rendered

    with _isolated_app() as (client, _service, _db, _app):
        _register_and_login(client, "user_ac_a")
        post_res = client.post(
            "/api/review/text",
            json={
                "text": "甲方：华东科技公司\n乙方：[待填写]\n本合同未约定违约赔偿责任，一切争议归乙方所在地仲裁。",
                "title": "华东缺失模板",
                "mode": "rule_based",
            },
        )
        assert post_res.status_code == 200
        ac_res = client.get("/api/dashboard/action-center")
        assert ac_res.status_code == 200, ac_res.text
        ac_data = ac_res.json()
        assert ac_data["totals"]["all_actions"] >= 1
        assert "华东缺失模板" in ac_data["html"]


def test_analytics_date_filter_hot_rules_and_counterparty_profiles():
    reviews = [
        {
            "review_id": "r1",
            "db_contract_id": "c-alpha",
            "filename": "云平台采购2026-10.docx",
            "created_at_utc": "2026-10-15T10:00:00Z",
            "rule_result": {
                "text": "甲方：北京智联云科技有限公司\n乙方：上海星图软件有限公司\n总金额人民币200000元。",
                "summary": {"overall_risk_level": "高", "risk_counts": {"高": 1, "中": 0, "低": 0}},
                "findings": [{"rule_id": "unilateral_indemnity", "rule_name": "单方免责限制", "risk_level": "高"}],
            },
        },
        {
            "review_id": "r2",
            "db_contract_id": "c-beta",
            "filename": "云平台二期2026-11.docx",
            "created_at_utc": "2026-11-20T10:00:00Z",
            "rule_result": {
                "text": "甲方：北京智联云科技 有限公司\n乙方：深圳风控科技有限公司\n总金额人民币80000元。",
                "summary": {"overall_risk_level": "低", "risk_counts": {"高": 0, "中": 0, "低": 1}},
                "findings": [{"rule_id": "notice_period", "rule_name": "通知期限失衡", "risk_level": "低"}],
            },
        },
    ]
    obligations = [{"id": "ob-1", "contract_id": "c-alpha", "status": "open"}]

    hot_all = build_hot_rules_drilldown(reviews)
    assert len(hot_all) == 2
    assert hot_all[0]["sample_reviews"][0]["url"].startswith("/ui/05-report/?review_id=")
    assert "热点规则命中下钻" in render_hot_rules_html(hot_all)

    hot_nov = build_hot_rules_drilldown(reviews, start_date="2026-11-01", end_date="2026-11-30")
    assert [r["rule_id"] for r in hot_nov] == ["notice_period"]

    profiles = build_counterparty_profiles(reviews, obligations, query="智联云")
    assert profiles["total"] == 1
    item = profiles["items"][0]
    assert item["review_count"] == 2
    assert item["high_risk_count"] == 1
    assert item["high_risk_rate"] == 0.5
    assert item["open_obligations"] == 1
    assert "高风险率 50%" in render_counterparty_profiles_html(profiles)

    with _isolated_app() as (client, _service, _db, _app):
        _register_and_login(client, "user_cp_a")
        r_post = client.post(
            "/api/review/text",
            json={
                "text": (
                    "甲方：杭州晨光数字股份有限公司\n"
                    "乙方：苏州云盾安全有限公司\n"
                    "第一条 乙方享有最终解释权，且可随时任意解除合同；甲方逾期按日支付0.5%违约金。"
                ),
                "title": "晨光合作协议",
                "mode": "rule_based",
            },
        )
        assert r_post.status_code == 200
        an_res = client.get("/api/analytics", params={"start_date": "2020-01-01", "end_date": "2099-12-31"})
        assert an_res.status_code == 200, an_res.text
        an_json = an_res.json()
        assert "hot_rules" in an_json and "hot_rules_html" in an_json
        assert any(str(hr.get("rule_id") or "").startswith("R-") for hr in an_json["hot_rules"])

        bad_date_res = client.get("/api/analytics", params={"start_date": "2026-12-01", "end_date": "2026-11-01"})
        assert bad_date_res.status_code == 422

        cp_res = client.get("/api/analytics/counterparties", params={"query": "晨光"})
        assert cp_res.status_code == 200, cp_res.text
        cp_json = cp_res.json()
        assert cp_json["total"] >= 1
        assert any("晨光" in row["party_name"] for row in cp_json["items"])

        # 租户 B 隔离验证
        _register_and_login(client, "user_cp_b")
        b_cp = client.get("/api/analytics/counterparties", params={"query": "晨光"}).json()
        assert b_cp["total"] == 0


def test_contract_redaction_preview_export_and_tenant_isolation():
    sample = {
        "review_id": "rev-redact-1",
        "filename": "采购协议原件.docx",
        "rule_result": {
            "text": (
                "甲方：北京远景科技有限公司\n"
                "乙方：上海盛海供应链管理有限公司\n"
                "统一社会信用代码：91110108MA0123456X\n"
                "联系人手机：13800138000，座机：010-88886666，邮箱：legal@yuanjing.cn\n"
                "法定代表人身份证号：110105199001011234\n"
                "收款银行账号：6222021001122334455\n"
                "合同总金额为人民币580,000.00元。\n"
            ),
            "clauses": [],
            "findings": [],
        },
    }
    prev_default = redact_contract_text(sample)
    assert prev_default["category_counts"]["id_card"] == 1
    assert prev_default["category_counts"]["tax_id"] == 1
    redacted_txt = prev_default["redacted_text"]
    assert "北京远景科技有限公司" not in redacted_txt
    assert "上海盛海供应链管理有限公司" not in redacted_txt
    assert "13800138000" not in redacted_txt
    assert "110105199001011234" not in redacted_txt
    assert "6222021001122334455" not in redacted_txt
    assert "91110108MA0123456X" not in redacted_txt
    assert "legal@yuanjing.cn" not in redacted_txt
    assert "580,000.00元" in redacted_txt  # 默认不脱敏金额

    prev_with_amount = redact_contract_text(sample, categories=["parties", "phone", "amount"])
    assert "[合同金额]" in prev_with_amount["redacted_text"]
    assert "580,000.00元" not in prev_with_amount["redacted_text"]
    assert "od-redact-mark" in render_redaction_preview_html(prev_with_amount)

    docx_bytes = build_redacted_docx(prev_default)
    doc = Document(BytesIO(docx_bytes))
    doc_text = "\n".join(p.text for p in doc.paragraphs)
    assert "13800138000" not in doc_text
    assert "[电话号码]" in doc_text

    with _isolated_app() as (client, _service, _db, _app):
        _register_and_login(client, "user_red_a")
        created = client.post(
            "/api/review/text",
            json={
                "text": sample["rule_result"]["text"],
                "title": "脱敏测试合同",
                "mode": "rule_based",
            },
        )
        assert created.status_code == 200
        rid = created.json()["review_id"]

        prev_res = client.post(f"/api/review/{rid}/redaction-preview", json={"categories": ["parties", "phone", "bank_account"]})
        assert prev_res.status_code == 200, prev_res.text
        assert prev_res.json()["total_hits"] >= 3
        assert "13800138000" not in prev_res.json()["redacted_text"]

        exp_docx = client.post(f"/api/review/{rid}/redacted-export", json={"format": "docx"})
        assert exp_docx.status_code == 200, exp_docx.text
        exp_doc = Document(BytesIO(exp_docx.content))
        exp_doc_text = "\n".join(p.text for p in exp_doc.paragraphs)
        assert "6222021001122334455" not in exp_doc_text
        assert "[银行账号]" in exp_doc_text

        exp_txt = client.post(f"/api/review/{rid}/redacted-export", json={"format": "txt"})
        assert exp_txt.status_code == 200
        assert "13800138000" not in exp_txt.content.decode("utf-8")

        bad_fmt = client.post(f"/api/review/{rid}/redacted-export", json={"format": "exe"})
        assert bad_fmt.status_code == 422

        # 用户 B 越权访问必须返回 404
        _register_and_login(client, "user_red_b")
        assert client.post(f"/api/review/{rid}/redaction-preview", json={}).status_code == 404
        assert client.post(f"/api/review/{rid}/redacted-export", json={"format": "txt"}).status_code == 404


def test_w88_ui_blocks_and_elem_ids_present():
    with _isolated_app(with_ui=False) as (_client, service, db, _app):
        facade = WorkspaceFacade(service, db)
        pages = build_workspace(facade, include_human_review=True)
        assert set(pages.keys()) >= set(PAGE_PATHS.values())

        def _elem_ids(blocks) -> set[str]:
            return {
                getattr(comp, "elem_id", None)
                for comp in getattr(blocks, "blocks", {}).values()
                if getattr(comp, "elem_id", None)
            }

        assert "dashboard-action-center" in _elem_ids(pages[PAGE_PATHS["dashboard"]])
        upload_ids = _elem_ids(pages[PAGE_PATHS["upload"]])
        assert {"upload-paste-accordion", "upload-paste-title", "upload-paste-text", "upload-paste-submit"} <= upload_ids

        report_ids = _elem_ids(pages[PAGE_PATHS["report"]])
        assert {
            "report-redaction-accordion",
            "report-redaction-categories",
            "report-redaction-preview-btn",
            "report-redaction-export-docx",
            "report-redaction-export-txt",
            "report-redaction-preview",
        } <= report_ids

        analytics_ids = _elem_ids(pages[PAGE_PATHS["analytics"]])
        assert {
            "analytics-range-preset",
            "analytics-start-date",
            "analytics-end-date",
            "analytics-filter-apply",
            "analytics-hot-rules",
            "analytics-cp-search",
            "analytics-cp-refresh",
            "analytics-counterparties",
        } <= analytics_ids
