"""W91–W95 独立审查补丁专项回归测试（W94–W97 收口）。"""
from __future__ import annotations

from io import BytesIO
import json

from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import create_router
from src.services.amendment_builder import build_amendment_document
from src.services.signoff import SignoffStore, build_signoff_docx, render_signoff_panel_html
from src.services.statute_lookup import render_statute_lookup_html, search_local_statutes
from src.version_diff.revision_report import build_diff_docx, render_diff_html
from src.version_diff.service import compare_reviews
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


def test_standalone_routes_and_workspace_health_default_rule_based():
    with _isolated_app() as (ws_client, service, *_):
        ws_health = ws_client.get("/api/health").raise_for_status().json()
        assert ws_health["mode"] == "rule_based"
        assert "mode_label" in ws_health

        mini = FastAPI()
        mini.include_router(create_router(service))
        with TestClient(mini) as mini_client:
            mini_health = mini_client.get("/api/health").raise_for_status().json()
            assert mini_health["mode"] == "rule_based"
            rev = mini_client.post(
                "/api/review",
                files={"file": ("default.txt", b"first clause.\nsecond clause.", "text/plain")},
            ).raise_for_status().json()
            assert rev["mode"] == "rule_based"


def test_signoff_condition_statuses_and_amendment_pending_only(tmp_path):
    store = SignoffStore(root=tmp_path)
    principal = ("user", "u-cond")
    saved = store.save(
        principal,
        "rev-cond-1",
        decision="conditional_approve",
        conditions=[
            {"text": "已补充营业执照副本", "status": "fulfilled"},
            {"text": "补充违约金上限条款", "status": "pending"},
        ],
        approver="法务审批人",
    )
    assert saved["conditions"] == ["已补充营业执照副本", "补充违约金上限条款"]
    assert saved["condition_items"][0]["status"] == "fulfilled"
    assert saved["condition_items"][1]["status"] == "pending"

    panel_html = render_signoff_panel_html(saved, filename="测试合同.docx")
    assert "已完成" in panel_html and "待办" in panel_html

    doc = Document(BytesIO(build_signoff_docx(saved, {"review_id": "rev-cond-1", "filename": "测试合同.docx"})))
    paragraphs = "\n".join(p.text for p in doc.paragraphs)
    assert "[已完成] 已补充营业执照副本" in paragraphs
    assert "[待办] 补充违约金上限条款" in paragraphs

    amend = build_amendment_document(
        {"review_id": "rev-cond-1", "filename": "测试合同.docx", "rule_result": {"text": "甲方：A\n乙方：B"}},
        signoff=saved,
    )
    assert amend["conditions_used"] == ["补充违约金上限条款"]
    assert "补充违约金上限条款" in amend["text"]
    assert "已补充营业执照副本" not in amend["text"]


def test_config_restore_recognizes_archived_owned_contract_tags_and_archived_comparison():
    with _isolated_app() as (client, *_):
        _register_and_login(client, "w94-arch-owner")
        v1 = client.post(
            "/api/review/text",
            json={"title": "归档标签测试v1", "text": "第一条 责任限制：在任何情况下，甲方不承担任何责任。", "mode": "rule_based"},
        ).raise_for_status().json()["review_id"]
        cid = client.get(f"/api/review/{v1}").raise_for_status().json()["db_contract_id"]
        v2 = client.post(
            "/api/review/text",
            json={
                "title": "归档标签测试v2",
                "text": "第一条 双方按约定承担违约责任。",
                "mode": "rule_based",
                "contract_id": cid,
                "base_review_id": v1,
            },
        ).raise_for_status().json()["review_id"]

        cmp_saved = client.post("/api/compare", json={"left_id": v1, "right_id": v2}).raise_for_status().json()
        assert cmp_saved["comparison_saved"]

        client.put(f"/api/contracts/{cid}/tags", json={"tags": ["核心归档"], "note": "已归档测试备注"}).raise_for_status()
        bkp_bytes = client.get("/api/workspace/config-backup.zip").raise_for_status().content

        # 清空标签并归档合同
        client.put(f"/api/contracts/{cid}/tags", json={"tags": [], "note": ""}).raise_for_status()
        client.delete(f"/api/contracts/{cid}?confirmed=true").raise_for_status()

        preview = client.post(
            "/api/workspace/config-restore/preview",
            files={"file": ("bkp.zip", bkp_bytes, "application/zip")},
        ).raise_for_status().json()
        assert preview["can_apply"]
        tag_items = preview["contract_tags"]["items"]
        assert len(tag_items) == 1
        assert tag_items[0]["status"] == "new"

        # 传空 token 必须被拒绝
        empty_tok = client.post(
            "/api/workspace/config-restore",
            files={"file": ("bkp.zip", bkp_bytes, "application/zip")},
            data={"preview_token": ""},
        )
        assert empty_tok.status_code == 409

        restored = client.post(
            "/api/workspace/config-restore",
            files={"file": ("bkp.zip", bkp_bytes, "application/zip")},
            data={"preview_token": preview["preview_token"]},
        ).raise_for_status().json()
        assert restored["contract_tags"]["imported"] == 1
        tags_after = client.get("/api/library/tags").raise_for_status().json()["items"]
        assert tags_after[cid]["tags"] == ["核心归档"]


def test_diff_exports_mark_uncomparable_and_ambiguous_alignment():
    left = {
        "review_id": "v1",
        "db_contract_id": "c-diff",
        "mode": "rule_based",
        "rule_result": {"text": "第一条 设备验收。\n第一条 资料交付。", "compliance_result": {"rag": {"as_of": "2026-12-01"}}},
    }
    right = {
        "review_id": "v2",
        "db_contract_id": "c-diff",
        "mode": "llm_assisted",
        "rule_result": {"text": "第一条 设备验收。\n第一条 交付后确认。", "compliance_result": {"rag": {"as_of": "2026-12-02"}}},
    }
    comp = compare_reviews(left, right)
    assert comp["risk_comparable"] is False

    html_doc = render_diff_html(comp)
    assert "对齐待核对" in html_doc

    doc = Document(BytesIO(build_diff_docx(comp)))
    doc_text = "\n".join(p.text for p in doc.paragraphs)
    assert "核对提示：" in doc_text
    table_text = "\n".join(cell.text for tbl in doc.tables for row in tbl.rows for cell in row.cells)
    assert "对齐待核对" in table_text
    assert "待核对" in table_text
    # 红线三行在 risk_needs_review=True 时不得印成“无”
    summary_map = {row.cells[0].text: row.cells[1].text for row in doc.tables[0].rows[1:]}
    assert summary_map["已消除红线规则"] == "待核对"
    assert summary_map["新版新增红线规则"] == "待核对"
    assert summary_map["仍留存红线规则"] == "待核对"


def test_statutes_prioritize_effective_and_warn_on_repealed_copy(tmp_path):
    fp = tmp_path / "data/processed/laws.jsonl"
    fp.parent.mkdir(parents=True)
    rows = [
        {
            "record_id": "law-old",
            "article_number": "第一条",
            "text": "测试 条文 旧版内容",
            "law_metadata": {"law_name": "测试法", "status": "已废止", "version_date": "2010-01-01"},
            "source": {"dataset": "夹具"},
        },
        {
            "record_id": "law-active",
            "article_number": "第一条",
            "text": "测试 条文 现行内容",
            "law_metadata": {"law_name": "测试法", "status": "现行有效", "version_date": "2024-01-01"},
            "source": {"dataset": "夹具"},
        },
    ]
    fp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")

    top1 = search_local_statutes("测试 条文", root=tmp_path, limit=1)
    assert top1["total_hits"] == 2
    assert len(top1["items"]) == 1
    assert top1["items"][0]["record_id"] == "law-active"

    all_hits = search_local_statutes("测试 条文", root=tmp_path, limit=10)
    html_out = render_statute_lookup_html(all_hits)
    assert "[快照状态：已废止，请核对现行法]" in html_out
