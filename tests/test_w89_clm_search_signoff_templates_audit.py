"""W89 自动化测试：全库条款检索/自定义标签、审批签核决策单与归档联动、标准范本生成/送审、审计日志与 CSV 防注入。"""
from __future__ import annotations

from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import tempfile
from unittest.mock import patch
import zipfile

from docx import Document
from fastapi.testclient import TestClient

from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.audit_log import AuditLogStore
from src.services.contract_templates import (
    BUILTIN_CONTRACT_TEMPLATES,
    build_template_docx,
    render_contract_template,
)
from src.services.library_search import (
    ContractTagStore,
    render_clause_search_html,
    search_clauses_across_reviews,
)
from src.services.llm_engine import LLMRuntimeConfig
from src.services.review import ReviewService
from src.services.signoff import SignoffStore, build_signoff_docx
from src.services.workspace import WorkspaceFacade
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w18_batch_review import prepare_small_index


@contextmanager
def _isolated_app(*, with_ui: bool = False):
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(os.environ, {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w89-test-", dir=ROOT / ".runtime/tests") as tmp_str,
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
            yield client, service, db, app, app_root
        finally:
            client.close()
            db.dispose()


def _register_and_login(client: TestClient, username: str, password: str = "Passw0rd!W89") -> None:
    email = f"{username}@example.com"
    res = client.post("/api/auth/register", json={"email": email, "password": password})
    assert res.status_code in (200, 201), res.text
    login_res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text


def test_library_clause_search_and_custom_tags_isolation():
    reviews = [
        {
            "review_id": "rev-s1",
            "db_contract_id": "cid-1",
            "filename": "采购主协议.docx",
            "created_at_utc": "2026-11-29T10:00:00Z",
            "rule_result": {
                "compliance_result": {
                    "findings": [
                        {
                            "clause_index": 2,
                            "clause_type": "违约责任",
                            "risk_level": "高",
                            "text": "乙方承担连带责任并按日 0.5% 支付违约金。",
                            "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}],
                        },
                        {
                            "clause_index": 4,
                            "clause_type": "保密条款",
                            "risk_level": "低",
                            "text": "双方对商业秘密负有三年保密义务。",
                            "matched_rules": [],
                        },
                    ]
                }
            },
        }
    ]
    res = search_clauses_across_reviews(reviews, "连带责任")
    assert res["total_hits"] == 1
    assert res["matched_contracts"] == 1
    assert '<mark class="od-search-mark">连带责任</mark>' in res["items"][0]["snippet_html"]
    assert "/ui/05-report/?review_id=rev-s1&tab=finding-review" == res["items"][0]["report_url"]
    assert "采购主协议.docx" in render_clause_search_html(res)
    assert search_clauses_across_reviews(reviews, "连带责任", risk_level="低")["total_hits"] == 0

    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_tag_a")
        created = client.post(
            "/api/review/text",
            json={
                "text": (
                    "甲方：北京天宇科技有限公司\n"
                    "乙方：深圳蓝海云科技有限公司\n"
                    "第一条 乙方享有最终解释权，且可随时任意解除合同；甲方逾期按日支付0.5%违约金。"
                ),
                "title": "天宇云协议",
                "mode": "rule_based",
            },
        )
        assert created.status_code == 200
        contracts = client.get("/api/contracts").json()["items"]
        cid = contracts[0]["id"]

        cs_res = client.get("/api/library/clause-search", params={"q": "最终解释权"})
        assert cs_res.status_code == 200
        assert cs_res.json()["total_hits"] >= 1

        tag_put = client.put(
            f"/api/contracts/{cid}/tags",
            json={"tags": ["重点客户", "待二稿", "重点客户"], "note": "需补充赔偿上限"},
        )
        assert tag_put.status_code == 200, tag_put.text
        assert tag_put.json()["tags"] == ["重点客户", "待二稿"]

        tags_list = client.get("/api/library/tags", params={"tag": "重点客户"})
        assert tags_list.status_code == 200
        assert "重点客户" in tags_list.json()["html"]

        # 用户 B 隔离校验
        _register_and_login(client, "user_tag_b")
        assert client.get("/api/library/clause-search", params={"q": "最终解释权"}).json()["total_hits"] == 0
        assert client.get("/api/library/tags").json()["items"] == {}
        assert client.put(f"/api/contracts/{cid}/tags", json={"tags": ["越权"]}).status_code == 404


def test_signoff_decision_archive_zip_action_center_and_isolation():
    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_sign_a")
        r_res = client.post(
            "/api/review/text",
            json={
                "text": (
                    "甲方：上海金桥集团有限公司\n"
                    "乙方：杭州数智信息有限公司\n"
                    "第一条 乙方享有最终解释权，且可随时任意解除合同；甲方逾期按日支付0.5%违约金。"
                ),
                "title": "金桥数智合作",
                "mode": "rule_based",
            },
        )
        assert r_res.status_code == 200
        rid = r_res.json()["review_id"]

        # 初始 pending 状态
        init_so = client.get(f"/api/review/{rid}/signoff")
        assert init_so.status_code == 200
        assert init_so.json()["decision"] == "pending"

        # 签核前 archive.zip 不含 08-审批签核决策单
        zip_before = client.get(f"/api/review/{rid}/archive.zip")
        assert zip_before.status_code == 200
        with zipfile.ZipFile(BytesIO(zip_before.content)) as zf:
            assert "08-审批签核决策单.html" not in zf.namelist()

        # 非法结论校验 422
        bad = client.post(f"/api/review/{rid}/signoff", json={"decision": "unknown_status"})
        assert bad.status_code == 422

        # 保存有条件签署
        saved = client.post(
            f"/api/review/{rid}/signoff",
            json={
                "decision": "conditional_approve",
                "approver": "王法务总监",
                "conditions": ["删除单方最终解释权", "调整日违约金至 0.05%"],
                "comment": "满足两项改稿前提后可签署",
            },
        )
        assert saved.status_code == 200, saved.text
        so_data = saved.json()
        assert so_data["decision"] == "conditional_approve"
        assert so_data["decision_label"] == "有条件签署"
        assert len(so_data["history"]) == 1

        # 下载签核 docx 与 html
        so_docx = client.get(f"/api/review/{rid}/signoff.docx")
        assert so_docx.status_code == 200
        doc = Document(BytesIO(so_docx.content))
        txt = "\n".join(p.text for p in doc.paragraphs)
        assert "有条件签署" in txt and "王法务总监" in txt

        so_html = client.get(f"/api/review/{rid}/signoff.html")
        assert so_html.status_code == 200
        assert "删除单方最终解释权" in so_html.content.decode("utf-8")

        # 签核后 archive.zip 自动收录签核单
        zip_after = client.get(f"/api/review/{rid}/archive.zip")
        assert zip_after.status_code == 200
        with zipfile.ZipFile(BytesIO(zip_after.content)) as zf:
            names = zf.namelist()
            assert "08-审批签核决策单.html" in names
            assert "09-审批签核决策单.docx" in names

        # 行动中心同步展示签核状态
        ac = client.get("/api/dashboard/action-center")
        assert ac.status_code == 200
        assert "有条件签署" in ac.json()["html"]

        # 跨租户 B 访问签核接口必须 404
        _register_and_login(client, "user_sign_b")
        assert client.get(f"/api/review/{rid}/signoff").status_code == 404
        assert client.post(f"/api/review/{rid}/signoff", json={"decision": "approve"}).status_code == 404
        assert client.get(f"/api/review/{rid}/signoff.docx").status_code == 404


def test_contract_templates_render_docx_and_direct_review():
    for tpl in BUILTIN_CONTRACT_TEMPLATES:
        rendered = render_contract_template(
            tpl["id"],
            {"party_a": "甲方演示公司", "party_b": "乙方演示公司", "amount": "人民币100,000元"},
        )
        assert "甲方演示公司" in rendered["text"] and "乙方演示公司" in rendered["text"]
        doc = Document(BytesIO(build_template_docx(rendered)))
        assert any("甲方演示公司" in p.text for p in doc.paragraphs)

    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_tpl_a")
        tpl_list = client.get("/api/templates")
        assert tpl_list.status_code == 200
        assert tpl_list.json()["count"] == 5

        assert client.post("/api/templates/non-existent/render", json={}).status_code == 404

        exp = client.post(
            "/api/templates/tpl-saas-procurement/render",
            json={
                "output_format": "docx",
                "fields": {"party_a": "明智集团", "party_b": "智云科技"},
            },
        )
        assert exp.status_code == 200
        doc = Document(BytesIO(exp.content))
        assert any("明智集团" in p.text for p in doc.paragraphs)

        rev = client.post(
            "/api/templates/tpl-saas-procurement/render",
            json={
                "output_format": "review",
                "mode": "rule_based",
                "fields": {"party_a": "明智集团", "party_b": "智云科技"},
            },
        )
        assert rev.status_code == 200, rev.text
        rev_data = rev.json()
        assert rev_data["review_id"]
        # 标准低风险范本不应触发任何规则高/中危风险
        findings = rev_data["review_result_payload"]["rule_result"]["compliance_result"]["findings"]
        assert not any(f.get("risk_level") in {"高", "中"} for f in findings)


def test_audit_logs_recording_filtering_csv_and_isolation():
    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_audit_a")
        r = client.post(
            "/api/review/text",
            json={
                "text": "甲方：测试企业\n乙方：=cmd|'!A0\n本合同适用中华人民共和国法律。",
                "title": "=HYPERLINK_EVIL",
                "mode": "rule_based",
            },
        )
        assert r.status_code == 200
        rid = r.json()["review_id"]
        client.post(f"/api/review/{rid}/signoff", json={"decision": "approve", "approver": "=SUM(1,2)"})
        client.post(f"/api/review/{rid}/redacted-export", json={"format": "txt"})

        logs = client.get("/api/audit-logs")
        assert logs.status_code == 200
        actions = [item["action"] for item in logs.json()["items"]]
        assert "paste_review" in actions
        assert "signoff_save" in actions
        assert "redacted_export" in actions
        assert "合规操作审计台账" in logs.json()["html"]

        filtered = client.get("/api/audit-logs", params={"action": "signoff_save"})
        assert filtered.status_code == 200
        assert all(i["action"] == "signoff_save" for i in filtered.json()["items"])

        csv_res = client.get("/api/audit-logs/export.csv")
        assert csv_res.status_code == 200
        csv_text = csv_res.content.decode("utf-8-sig")
        assert "'=HYPERLINK_EVIL" in csv_text  # 公式注入已前置单引号防御

        # 用户 B 不可见用户 A 的审计事件
        _register_and_login(client, "user_audit_b")
        assert client.get("/api/audit-logs").json()["count"] == 0


def test_w89_ui_blocks_and_frozen_library_tabs_preserved():
    with _isolated_app(with_ui=False) as (_client, service, db, _app, _root):
        facade = WorkspaceFacade(service, db)
        pages = build_workspace(facade, include_human_review=True)
        assert set(pages.keys()) >= set(PAGE_PATHS.values())

        def _elem_ids(blocks) -> set[str]:
            return {
                getattr(comp, "elem_id", None)
                for comp in getattr(blocks, "blocks", {}).values()
                if getattr(comp, "elem_id", None)
            }

        assert {
            "upload-template-accordion",
            "upload-tpl-select",
            "upload-tpl-preview-btn",
            "upload-tpl-docx-btn",
            "upload-tpl-review-btn",
        } <= _elem_ids(pages[PAGE_PATHS["upload"]])

        assert {
            "report-signoff-accordion",
            "report-signoff-decision",
            "report-signoff-save-btn",
            "report-signoff-export-docx",
            "report-signoff-panel",
        } <= _elem_ids(pages[PAGE_PATHS["report"]])

        assert {
            "analytics-audit-section",
            "analytics-audit-action",
            "analytics-audit-refresh",
            "analytics-audit-html",
        } <= _elem_ids(pages[PAGE_PATHS["analytics"]])

        lib_blocks = pages[PAGE_PATHS["auth-library"]]
        assert {
            "library-clause-search-section",
            "library-clause-query",
            "library-clause-search-btn",
            "library-clause-results",
            "library-tags-section",
            "library-tag-contract",
            "library-tag-save-btn",
            "library-tags-html",
        } <= _elem_ids(lib_blocks)

        # 冻结验证：workspace-library-tabs 下 tabitem 集合不得变化
        lib_tabs = next(
            comp
            for comp in lib_blocks.blocks.values()
            if getattr(comp, "elem_id", None) == "workspace-library-tabs"
        )
        tab_ids = set()

        def _walk_tabs(node):
            if node.__class__.__name__ == "Tab":
                if getattr(node, "id", None):
                    tab_ids.add(node.id)
            for child in getattr(node, "children", []) or []:
                _walk_tabs(child)

        _walk_tabs(lib_tabs)
        assert tab_ids == {"contracts", "archive", "claim", "archive-report", "archive-source", "archive-findings"}
