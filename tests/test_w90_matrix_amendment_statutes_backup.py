"""W90 自动化测试：多合同横向比选矩阵、补充/续签协议生成、本地权威法规快查、个人资产配置备份与恢复及锚点契约。"""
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
from src.services.amendment_builder import build_amendment_document, build_amendment_docx
from src.services.contract_matrix import (
    build_contract_matrix,
    build_contract_matrix_csv,
    render_contract_matrix_html,
)
from src.services.llm_engine import LLMRuntimeConfig
from src.services.review import ReviewService
from src.services.statute_lookup import render_statute_lookup_html, search_local_statutes
from src.services.workspace import WorkspaceFacade
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w18_batch_review import prepare_small_index


@contextmanager
def _isolated_app(*, with_ui: bool = False):
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(os.environ, {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w90-test-", dir=ROOT / ".runtime/tests") as tmp_str,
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


def _register_and_login(client: TestClient, username: str, password: str = "Passw0rd!W90") -> None:
    email = f"{username}@example.com"
    res = client.post("/api/auth/register", json={"email": email, "password": password})
    assert res.status_code in (200, 201), res.text
    login_res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, login_res.text


def test_contract_matrix_comparison_csv_validation_and_isolation():
    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_mtx_a")
        r1 = client.post(
            "/api/review/text",
            json={
                "text": (
                    "软件采购合同A\n甲方：明月集团\n乙方：=SUM(1,2)供应商\n"
                    "第一条 合同金额人民币120000元，期限12个月。\n"
                    "第二条 乙方享有最终解释权，每日按0.5%支付违约金。"
                ),
                "title": "方案A-低价高风险",
                "mode": "rule_based",
            },
        )
        r2 = client.post(
            "/api/review/text",
            json={
                "text": (
                    "软件采购合同B\n甲方：明月集团\n乙方：稳健科技公司\n"
                    "第一条 合同金额人民币180000元，期限24个月，质保12个月。\n"
                    "第二条 双方协商不成提交北京仲裁委员会仲裁。"
                ),
                "title": "方案B-稳健",
                "mode": "rule_based",
            },
        )
        assert r1.status_code == 200 and r2.status_code == 200
        rid1 = r1.json()["review_id"]
        rid2 = r2.json()["review_id"]

        # 少于 2 份返回 422
        bad = client.post("/api/contracts/compare-matrix", json={"review_ids": [rid1]})
        assert bad.status_code == 422

        mtx = client.post("/api/contracts/compare-matrix", json={"review_ids": [rid1, rid2], "format": "json"})
        assert mtx.status_code == 200, mtx.text
        data = mtx.json()
        assert data["contract_count"] == 2
        assert data["diff_count"] >= 2
        assert "多合同横向比选矩阵" in data["html"]

        csv_res = client.post("/api/contracts/compare-matrix", json={"review_ids": [rid1, rid2], "format": "csv"})
        assert csv_res.status_code == 200
        csv_txt = csv_res.content.decode("utf-8-sig")
        assert "'=SUM" in csv_txt  # 公式注入已防护

        # 跨租户 B 越权对比 A 的审查 ID 必须返回 404
        _register_and_login(client, "user_mtx_b")
        assert client.post("/api/contracts/compare-matrix", json={"review_ids": [rid1, rid2]}).status_code == 404


def test_amendment_builder_signoff_integration_docx_and_review():
    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_amd_a")
        r = client.post(
            "/api/review/text",
            json={
                "text": (
                    "云平台采购合同\n甲方：晨曦数科有限公司\n乙方：海蓝云服务有限公司\n"
                    "第一条 合同总金额人民币260000元，期限12个月，提交上海仲裁委员会解决。"
                ),
                "title": "晨曦-海蓝原合同",
                "mode": "rule_based",
            },
        )
        assert r.status_code == 200
        rid = r.json()["review_id"]

        so = client.post(
            f"/api/review/{rid}/signoff",
            json={
                "decision": "conditional_approve",
                "conditions": ["删除单方任意解除条款", "增加双方对等违约上限"],
                "approver": "李总监",
            },
        )
        assert so.status_code == 200

        # 非法文书类型 422
        assert client.post(f"/api/review/{rid}/amendment", json={"doc_type": "invalid"}).status_code == 422

        sup = client.post(f"/api/review/{rid}/amendment", json={"doc_type": "supplement"})
        assert sup.status_code == 200, sup.text
        sup_data = sup.json()
        assert "晨曦数科有限公司" in sup_data["text"]
        assert "删除单方任意解除条款" in sup_data["text"]
        assert "增加双方对等违约上限" in sup_data["text"]

        ren_docx = client.post(
            f"/api/review/{rid}/amendment",
            json={"doc_type": "renewal", "extend_months": 6, "output_format": "docx"},
        )
        assert ren_docx.status_code == 200
        doc = Document(BytesIO(ren_docx.content))
        doc_txt = "\n".join(p.text for p in doc.paragraphs)
        assert "顺延 6 个月" in doc_txt

        # 一键送审校验生成的新协议能走完合规引擎
        rev_amd = client.post(
            f"/api/review/{rid}/amendment",
            json={"doc_type": "supplement", "output_format": "review", "mode": "rule_based"},
        )
        assert rev_amd.status_code == 200
        assert rev_amd.json()["review_id"]

        # 跨租户 B 访问返回 404
        _register_and_login(client, "user_amd_b")
        assert client.post(f"/api/review/{rid}/amendment", json={"doc_type": "supplement"}).status_code == 404


def test_local_statute_lookup_read_only_and_highlighting():
    with _isolated_app() as (client, _service, _db, _app, app_root):
        laws_path = app_root / "data" / "processed" / "laws.jsonl"
        laws_path.parent.mkdir(parents=True, exist_ok=True)
        rows = [
            {
                "record_id": "law-1",
                "law_ref": [{"law_title": "中华人民共和国民法典", "article_number": "第五百八十五条"}],
                "text": "当事人可以约定一方违约时应当根据违约情况向对方支付一定数额的违约金。约定的违约金过分高于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以适当减少。",
            },
            {
                "record_id": "law-2",
                "law_ref": [{"law_title": "中华人民共和国民法典", "article_number": "第四百九十六条"}],
                "text": "采用格式条款订立合同的，提供格式条款的一方应当遵循公平原则确定当事人之间的权利和义务。",
            },
            {
                "record_id": "law-3",
                "law_ref": [{"law_title": "中华人民共和国劳动合同法", "article_number": "第三十七条"}],
                "text": "劳动者提前三十日以书面形式通知用人单位，可以解除劳动合同。",
            },
        ]
        laws_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")

        res_u = search_local_statutes("违约金 减少", root=app_root)
        assert res_u["total_hits"] == 1
        assert res_u["items"][0]["citation"] == "《中华人民共和国民法典》第五百八十五条"
        assert '<mark class="od-search-mark">违约金</mark>' in res_u["items"][0]["snippet_html"]
        assert "复制规范引用" in render_statute_lookup_html(res_u)

        api_res = client.get("/api/statutes/search", params={"q": "解除", "law": "劳动合同法"})
        assert api_res.status_code == 200
        assert api_res.json()["total_hits"] == 1

        empty_res = client.get("/api/statutes/search", params={"q": ""})
        assert empty_res.status_code == 200
        assert empty_res.json()["total_hits"] == 0


def test_workspace_config_backup_and_restore_dedup_and_validation():
    with _isolated_app() as (client, _service, _db, _app, _root):
        _register_and_login(client, "user_bkp_a")
        # 造 4 类资产数据：1 条自定义红线、1 条标准条款、1 套自建策略包、1 个合同标签
        assert client.post(
            "/api/custom-rules",
            json={"name": "禁用单方免责", "keywords": ["单方免责"], "risk_level": "高", "advice": "改为双方对等"},
        ).status_code in (200, 201)
        assert client.post(
            "/api/clause-library",
            json={"title": "标准违约金封顶条款", "category": "违约与赔偿", "content": "违约赔偿累计不超过合同总价100%。"},
        ).status_code in (200, 201)
        assert client.post(
            "/api/playbooks",
            json={"name": "我的专有采购策略", "scenario": "采购", "stance": "party_a", "rag_calibrate": True},
        ).status_code in (200, 201)

        bkp = client.get("/api/workspace/config-backup.zip")
        assert bkp.status_code == 200
        with zipfile.ZipFile(BytesIO(bkp.content)) as zf:
            assert {"manifest.json", "custom_rules.json", "clause_library.json", "playbooks.json", "contract_tags.json"} <= set(zf.namelist())

        # 非法 ZIP 拦截 422
        bad_res = client.post(
            "/api/workspace/config-restore",
            files={"file": ("broken.zip", b"not-a-zip", "application/zip")},
        )
        assert bad_res.status_code == 422

        # 换一个全新账户 C 导入恢复，应完整导入且再次导入自动跳过重复
        _register_and_login(client, "user_bkp_c")
        rest1 = client.post(
            "/api/workspace/config-restore",
            files={"file": ("backup.zip", bkp.content, "application/zip")},
        )
        assert rest1.status_code == 200, rest1.text
        body1 = rest1.json()
        assert body1["custom_rules"]["imported"] == 1
        assert body1["clause_library"]["imported"] == 1
        assert body1["playbooks"]["imported"] == 1

        rest2 = client.post(
            "/api/workspace/config-restore",
            files={"file": ("backup.zip", bkp.content, "application/zip")},
        )
        assert rest2.status_code == 200
        body2 = rest2.json()
        assert body2["custom_rules"]["imported"] == 0 and body2["custom_rules"]["skipped"] == 1
        assert body2["clause_library"]["imported"] == 0 and body2["clause_library"]["skipped"] == 1
        assert body2["playbooks"]["imported"] == 0 and body2["playbooks"]["skipped"] == 1


def test_w90_ui_blocks_elem_ids_and_frozen_contracts():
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
            "report-amendment-accordion",
            "report-amend-type",
            "report-amend-preview-btn",
            "report-amend-docx-btn",
            "report-statute-accordion",
            "report-statute-query",
            "report-statute-search-btn",
        } <= _elem_ids(pages[PAGE_PATHS["report"]])

        assert {
            "diff-matrix-section",
            "diff-matrix-select",
            "diff-matrix-run-btn",
            "diff-matrix-csv-btn",
            "diff-matrix-html",
        } <= _elem_ids(pages[PAGE_PATHS["version-diff"]])

        lib_blocks = pages[PAGE_PATHS["auth-library"]]
        assert {
            "library-backup-section",
            "library-backup-download-link",
            "library-backup-upload",
            "library-backup-restore-btn",
            "library-backup-status",
        } <= _elem_ids(lib_blocks)

        # 冻结验证：workspace-library-tabs 下 tabitem 集合不得变化
        lib_tabs = next(
            comp
            for comp in lib_blocks.blocks.values()
            if getattr(comp, "elem_id", None) == "workspace-library-tabs"
        )
        tab_ids = set()

        def _walk_tabs(node):
            if node.__class__.__name__ == "Tab" and getattr(node, "id", None):
                tab_ids.add(node.id)
            for child in getattr(node, "children", []) or []:
                _walk_tabs(child)

        _walk_tabs(lib_tabs)
        assert tab_ids == {"contracts", "archive", "claim", "archive-report", "archive-source", "archive-findings"}
