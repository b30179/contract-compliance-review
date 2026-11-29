"""W86 回归与增量测试：在线红绿修订预览与标准条款库、履约日历与批量维护、合同包 ZIP 交付与参数对齐、协作可观测性。"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from io import BytesIO
import os
from pathlib import Path
import secrets
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

from docx import Document
from fastapi.testclient import TestClient

from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.batch_review import build_batch_dossier_zip, review_batch
from src.services.clause_library import (
    ClauseLibraryStore,
    PRESET_STANDARD_CLAUSES,
    render_inline_redline_diff_html,
    render_rewrites_redline_preview_html,
)
from src.services.docx_export import build_annotated_docx, build_completed_docx, build_revised_docx
from src.services.llm_engine import LLMRuntimeConfig
from src.services.obligation_calendar import build_obligations_ics, render_obligation_timeline_html
from src.services.review import ReviewService
from src.ui.collaboration_viz import render_observability_panel
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w18_batch_review import FakeService, pdf_bytes, prepare_small_index
from tests.test_w81_docx_revised_and_diff_llm import _sample_result_for_docx


def _make_source_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


@contextmanager
def _isolated_client():
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(os.environ, {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w86-test-", dir=ROOT / ".runtime/tests") as tmp_str,
    ):
        app_root = Path(tmp_str) / "app"
        app_root.mkdir(parents=True, exist_ok=True)
        db = Database.for_sqlite_fixture(":memory:")
        db.migrate()
        service = ReviewService(root=app_root, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
        prepare_small_index(service)
        app = create_workspace_app(service=service, database=db, with_ui=False, prepare=False)
        client = TestClient(app)
        try:
            yield client, service, db, app
        finally:
            client.close()
            db.dispose()


# ---------- 模块一：在线红绿修订预览、行内微调导出与企业标准条款库 ----------


def test_inline_redline_diff_and_preview_with_overrides_and_xss():
    diff_html, del_cnt, ins_cnt = render_inline_redline_diff_html(
        "乙方有权单方解除<script>alert(1)</script>本协议。",
        "经双方协商一致，任一方不得擅自解除本协议。",
    )
    assert del_cnt > 0 and ins_cnt > 0
    assert '<del class="od-redline-del">' in diff_html
    assert '<ins class="od-redline-ins">' in diff_html
    assert "<script>" not in diff_html and "&lt;script&gt;" in diff_html

    result, _ = _sample_result_for_docx()
    preview_all = render_rewrites_redline_preview_html(result)
    assert "共预览 <strong>3</strong>/3 条拟修订条款" in preview_all
    assert "含人工微调 <strong>0</strong> 条" in preview_all

    preview_edited = render_rewrites_redline_preview_html(
        result,
        selected_indices=[0, 2],
        overrides={0: "人工微调后的违约金封顶保护条款。"},
    )
    assert "共预览 <strong>2</strong>/3 条拟修订条款" in preview_edited
    assert "含人工微调 <strong>1</strong> 条" in preview_edited
    assert "已人工微调" in preview_edited
    assert "人工微调后的违约金封顶保护条款" in preview_edited


def test_docx_exports_respect_rewrite_overrides():
    result, _ = _sample_result_for_docx()
    src_docx = _make_source_docx_bytes(
        [
            "第1条 甲方有权随时单方解除合同且不承担任何责任。",
            "第2条 乙方逾期每日按合同总额的0.5%支付违约金。",
        ]
    )
    overrides = {"0": "经提前十五日书面通知并结清已发生费用后方可协商解除合同。"}

    rev_bytes = build_revised_docx(
        result,
        source_docx_bytes=src_docx,
        selected_rewrite_indices=[0],
        rewrite_overrides=overrides,
    )
    rev_doc = Document(BytesIO(rev_bytes))
    full_rev = "\n".join(p.text for p in rev_doc.paragraphs)
    assert "经提前十五日书面通知并结清已发生费用后方可协商解除合同" in full_rev
    rev_tbl_text = "\n".join(c.text for t in rev_doc.tables for r in t.rows for c in r.cells)
    assert "含人工行内微调" in rev_tbl_text

    ann_bytes = build_annotated_docx(
        result,
        source_docx_bytes=src_docx,
        selected_rewrite_indices=[0],
        rewrite_overrides=overrides,
    )
    with zipfile.ZipFile(BytesIO(ann_bytes)) as zf:
        comments_xml = zf.read("word/comments.xml").decode("utf-8")
        assert "经提前十五日书面通知并结清已发生费用后方可协商解除合同" in comments_xml

    comp_bytes = build_completed_docx(
        result,
        source_docx_bytes=src_docx,
        selected_rewrite_indices=[0],
        blank_fills={},
        drafted_clauses=[{"title": "标准保密条款", "clause_text": "双方对商业秘密负有三年保密义务。"}],
        rewrite_overrides=overrides,
    )
    comp_doc = Document(BytesIO(comp_bytes))
    full_comp = "\n".join(p.text for p in comp_doc.paragraphs)
    assert "经提前十五日书面通知并结清已发生费用后方可协商解除合同" in full_comp
    assert "双方对商业秘密负有三年保密义务" in full_comp


def test_clause_library_store_and_api_isolation():
    with _isolated_client() as (client_a, service, _db, app):
        client_b = TestClient(app)
        try:
            store = ClauseLibraryStore(storage_dir=service.root / ".runtime/clause-library")
            p_a = SimpleNamespace(kind="anonymous", id="anon-a")
            p_b = SimpleNamespace(kind="anonymous", id="anon-b")
            presets = store.add_presets(p_a)
            assert len(presets) == len(PRESET_STANDARD_CLAUSES)
            # 幂等去重
            assert len(store.add_presets(p_a)) == len(PRESET_STANDARD_CLAUSES)
            assert store.list_clauses(p_b) == []

            exported = store.export_payload(p_a)
            assert exported["clause_count"] == len(PRESET_STANDARD_CLAUSES)
            imp_res = store.import_payload(p_b, exported)
            assert imp_res["imported"] == len(PRESET_STANDARD_CLAUSES)
            imp_again = store.import_payload(p_b, exported)
            assert imp_again["imported"] == 0 and imp_again["skipped"] == len(PRESET_STANDARD_CLAUSES)

            # API CRUD + 跨主体隔离 + /export-revised.docx
            resp_p = client_a.post("/api/clause-library/presets")
            assert resp_p.status_code == 200 and resp_p.json()["count"] == len(PRESET_STANDARD_CLAUSES)
            resp_add = client_a.post(
                "/api/clause-library",
                json={"title": "定制责任上限条款", "content": "累计赔偿不超过合同总价100%。", "category": "违约与赔偿", "tags": ["风控"]},
            )
            assert resp_add.status_code == 200
            created_id = resp_add.json()["item"]["id"]

            resp_search = client_a.get("/api/clause-library", params={"query": "累计赔偿", "category": "违约与赔偿"})
            assert resp_search.status_code == 200 and resp_search.json()["count"] >= 1

            # 另一个匿名会话看不到 client_a 的条目
            assert client_b.get("/api/clause-library").json()["count"] == 0
            assert client_b.delete(f"/api/clause-library/{created_id}").status_code == 404
            assert client_a.delete(f"/api/clause-library/{created_id}").status_code == 200

            # 保存一份真实离线审查并测试 export-revised.docx 越权与成功路径
            up = client_a.post(
                "/api/review",
                files={"file": ("sample.txt", "甲方有权任意解除。乙方承担全部损失。".encode("utf-8"))},
                data={"mode": "rule_based"},
            )
            assert up.status_code == 200
            rid = up.json()["review_id"]
            rev_dl = client_a.post(f"/api/review/{rid}/export-revised.docx", json={"selected_rewrites": [], "variant": "revised"})
            assert rev_dl.status_code == 200
            assert rev_dl.content[:2] == b"PK"
            assert client_b.post(f"/api/review/{rid}/export-revised.docx", json={"variant": "revised"}).status_code == 404
        finally:
            client_b.close()


# ---------- 模块二：履约 .ics 日历导出、到期时间轴与批量维护 ----------


def test_obligation_ics_and_timeline_rendering():
    items = [
        {
            "id": "ob-1",
            "contract_id": "c-1",
            "contract_title": "云服务框架合同;内部版",
            "description": "支付首期款项，含验收确认单\n需附发票",
            "due_date": "2026-12-05",
            "source_kind": "manual",
            "source_note": "第3条约定",
            "status": "open",
        },
        {
            "id": "ob-2",
            "contract_id": "c-1",
            "contract_title": "测试合同<script>bad()</script>",
            "description": "已完成历史条款",
            "due_date": "2026-11-15",
            "source_kind": "manual",
            "source_note": "第5条",
            "status": "completed",
        },
        {
            "id": "ob-3",
            "contract_id": "c-2",
            "contract_title": "逾期设备采购合同",
            "description": "尾款结算节点",
            "due_date": "2026-11-20",
            "source_kind": "manual",
            "source_note": "第8条",
            "status": "open",
        },
    ]

    ics_open = build_obligations_ics(items, now_utc=datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)).decode("utf-8")
    assert "\r\n" in ics_open
    assert ics_open.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0")
    assert "UID:ob-1@contract-compliance.local" in ics_open
    assert "UID:ob-3@contract-compliance.local" in ics_open
    assert "UID:ob-2@contract-compliance.local" not in ics_open
    assert "DTSTART;VALUE=DATE:20261205" in ics_open
    assert "DTEND;VALUE=DATE:20261206" in ics_open
    assert "TRIGGER:-P7D" in ics_open
    assert "\\;" in ics_open and "\\n" in ics_open

    ics_all = build_obligations_ics(items, include_closed=True).decode("utf-8")
    assert "UID:ob-2@contract-compliance.local" in ics_all

    tl_html = render_obligation_timeline_html(items, today=date(2026, 11, 29))
    assert "已逾期未关闭" in tl_html and "已逾期 9 天" in tl_html
    assert "30 天内紧急" in tl_html and "剩余 6 天" in tl_html
    assert "已完成" in tl_html
    assert "<script>" not in tl_html and "&lt;script&gt;" in tl_html


def test_obligation_ics_and_batch_api():
    with _isolated_client() as (client, _service, _db, app):
        peer = TestClient(app)
        try:
            up = client.post(
                "/api/review",
                files={"file": ("supply.txt", "甲方应当于2026年12月20日前付款；乙方应当于2026年12月31日前交付。".encode("utf-8"))},
                data={"mode": "rule_based"},
            )
            assert up.status_code == 200
            contracts = client.get("/api/contracts").json()["items"]
            cid = contracts[0]["id"]

            ob1 = client.post(
                "/api/obligations",
                json={"contract_id": cid, "description": "节点一：预付款", "due_date": "2026-12-10", "source_note": "合同第2条"},
            ).json()
            ob2 = client.post(
                "/api/obligations",
                json={"contract_id": cid, "description": "节点二：验收款", "due_date": "2026-12-20", "source_note": "合同第4条"},
            ).json()

            ics_resp = client.get("/api/obligations/calendar.ics")
            assert ics_resp.status_code == 200
            assert "text/calendar" in ics_resp.headers["content-type"]
            ics_text = ics_resp.content.decode("utf-8")
            assert f"UID:{ob1['id']}@contract-compliance.local" in ics_text
            assert f"UID:{ob2['id']}@contract-compliance.local" in ics_text

            # 跨主体导出应不含他人履约日历
            peer_ics = peer.get("/api/obligations/calendar.ics").content.decode("utf-8")
            assert ob1["id"] not in peer_ics

            # 批量顺延 10 天（缺少 source_note 须被 422 拦截）
            bad_shift = client.post("/api/obligations/batch", json={"obligation_ids": [ob1["id"]], "action": "shift_days", "shift_days": 10})
            assert bad_shift.status_code == 422

            ok_shift = client.post(
                "/api/obligations/batch",
                json={"obligation_ids": [ob1["id"], ob2["id"]], "action": "shift_days", "shift_days": 10, "source_note": "双方签署补充展期备忘"},
            )
            assert ok_shift.status_code == 200
            assert ok_shift.json()["updated_count"] == 2
            assert {row["due_date"] for row in ok_shift.json()["updated"]} == {"2026-12-20", "2026-12-30"}

            # 批量完成（传入跨主体未知 id 会记入 skipped 而不是越权修改）
            ok_complete = client.post(
                "/api/obligations/batch",
                json={"obligation_ids": [ob1["id"], "non-existent-id"], "action": "complete"},
            )
            assert ok_complete.status_code == 200
            assert ok_complete.json()["updated_count"] == 1
            assert ok_complete.json()["skipped_count"] == 1

            # 已完成的不再被重复顺延
            again = client.post(
                "/api/obligations/batch",
                json={"obligation_ids": [ob1["id"]], "action": "complete"},
            )
            assert again.status_code == 200 and again.json()["skipped_count"] == 1
        finally:
            peer.close()


# ---------- 模块三：合同包参数透传与 ZIP 一体化交付 ----------


def test_batch_review_passes_stance_and_rag_calibrate_and_builds_zip(tmp_path):
    fake = FakeService(tmp_path)
    res = review_batch(
        fake,
        [("主合同.pdf", pdf_bytes()), ("补充协议.pdf", pdf_bytes())],
        stance="party_a",
        rag_calibrate=True,
    )
    assert res["overview"]["stance"] == "party_a"
    assert res["overview"]["rag_policy"] == "topic_calibrated"
    assert all(
        c[1].get("stance") == "party_a" and c[1].get("rag_calibrate") is True
        for c in fake.calls
    )

    # build_batch_dossier_zip
    reviews_by_id = {
        item["review_id"]: {
            "review_id": item["review_id"],
            "filename": item["filename"],
            "package_role": item["role"],
            "scenario": "采购合同",
            "created_at_utc": "2026-11-29T10:00:00Z",
            "report_markdown": item["report_markdown"],
            "rule_result": {
                "scenario": "采购合同",
                "text": "甲方：星辰科技公司\n乙方：云桥供应商\n合同总价款：人民币 120000 元\n争议提交北京仲裁委员会解决。",
                "compliance_result": {"risk_score": 50, "findings": []},
            },
        }
        for item in res["items"]
    }
    zip_bytes = build_batch_dossier_zip(
        [item["review_id"] for item in res["items"]],
        reviews_by_id=reviews_by_id,
        roles_by_id={item["review_id"]: item["role"] for item in res["items"]},
        conflict_analysis={
            "status": "success",
            "overall_summary": "主合同与补充协议存在违约金上限口径差异。",
            "conflicts": [
                {
                    "dimension": "违约责任",
                    "severity": "高",
                    "title": "违约金上限冲突",
                    "doc_a_name": "主合同.pdf",
                    "doc_a_excerpt": "不超过合同总价10%",
                    "doc_b_name": "补充协议.pdf",
                    "doc_b_excerpt": "赔偿全部直接及间接损失",
                    "conflict_analysis": "补充协议取消了原上限封顶。",
                    "resolution_advice": "建议以主合同10%上限为准。",
                }
            ],
        },
        batch_overview=res["overview"],
    )
    with zipfile.ZipFile(BytesIO(zip_bytes)) as zf:
        names = set(zf.namelist())
        assert "00-合同包审查汇总报告.docx" in names
        assert "01-合同包核心商业要素台账.csv" in names
        assert "03-合同包汇总报告.md" in names
        assert "manifest.json" in names
        assert any(n.startswith("02-单件批注稿/") and n.endswith("-annotated.docx") for n in names)
        summary_doc = Document(BytesIO(zf.read("00-合同包审查汇总报告.docx")))
        summary_text = "\n".join(p.text for p in summary_doc.paragraphs) + "\n" + "\n".join(
            c.text for t in summary_doc.tables for r in t.rows for c in r.cells
        )
        assert "违约金上限冲突" in summary_text
        assert "我方为甲方" in summary_text


def test_batch_export_zip_api_and_isolation():
    with _isolated_client() as (client, _service, _db, app):
        peer = TestClient(app)
        try:
            resp = client.post(
                "/api/review/batch",
                files=[
                    ("files", ("主合同.docx", _make_source_docx_bytes(["甲方：买方公司\n乙方：供方公司\n合同总价：10000元。"]), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
                    ("files", ("补充协议.docx", _make_source_docx_bytes(["双方约定延长交付期限至2026年12月30日。"]), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
                ],
                data={"inspect_only": "false", "stance": "party_b", "rag_calibrate": "true"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["overview"]["stance"] == "party_b"
            assert data["overview"]["rag_policy"] == "topic_calibrated"
            rids = [item["review_id"] for item in data["items"] if item["status"] == "ok"]
            assert len(rids) == 2

            dl = client.post("/api/review/batch/export.zip", json={"review_ids": rids, "batch_overview": data["overview"]})
            assert dl.status_code == 200 and dl.content[:2] == b"PK"
            with zipfile.ZipFile(BytesIO(dl.content)) as zf:
                assert "00-合同包审查汇总报告.docx" in zf.namelist()

            # 跨主体导出应 404
            assert peer.post("/api/review/batch/export.zip", json={"review_ids": rids}).status_code == 404
        finally:
            peer.close()


# ---------- 模块四：协作页执行可观测性与 UI 挂载/契约守护 ----------


def test_observability_panel_renders_telemetry_and_guardrail_details():
    empty_html = render_observability_panel(None)
    assert "执行可观测性与护栏审计" in empty_html

    sample_result = {
        "status": "success",
        "elapsed_seconds": 6.42,
        "rag_policy": "topic_calibrated",
        "fallback_reason": "",
        "timing_breakdown": {
            "rule_seconds": 1.15,
            "llm_seconds": 5.02,
            "other_seconds": 0.25,
            "total_seconds": 6.42,
            "llm_budget_seconds": 60.0,
        },
        "collaboration_summary": {
            "specialists": [
                {"stage": "clause_extractor", "role": "条款抽取专家", "status": "success", "elapsed_ms": 18.4},
                {"stage": "compliance_checker", "role": "合规与RAG检索", "status": "success", "elapsed_ms": 420.0},
            ]
        },
        "rule_result": {
            "extraction_result": {"clauses": [{"text": f"条款{i}"} for i in range(18)]},
            "compliance_result": {
                "findings": [
                    {
                        "clause_index": 0,
                        "retrieved_laws": [
                            {"record_id": "LAW-497", "title": "民法典第四百九十七条", "kind": "law"},
                            {"record_id": "REG-12", "title": "互联网信息服务管理办法<script>", "kind": "regulation"},
                        ],
                    }
                ]
            },
        },
        "llm_multi_agent": {
            "status": "success",
            "attempted_calls": 4,
            "successful_calls": 4,
            "provider_response_calls": 4,
            "external_requests": 4,
            "usage": {"total_tokens": 3210},
            "agents": {
                "semantic_risk": {
                    "role": "语义风险深审 Agent",
                    "status": "success",
                    "elapsed_seconds": 2.4,
                    "chunk_count": 3,
                    "covered_clauses": 18,
                    "usage": {"total_tokens": 1800},
                },
                "stance_redline": {"role": "立场改写 Agent", "status": "success", "elapsed_seconds": 1.5, "usage": {"total_tokens": 810}},
                "critic_judge": {"role": "质检辩论仲裁 Agent", "status": "success", "elapsed_seconds": 1.12, "usage": {"total_tokens": 600}},
            },
            "guardrail_audit": {
                "rejected_count": 1,
                "stripped_citations_count": 1,
                "softened_overreaches_count": 2,
                "rejected_items": [
                    {
                        "item_type": "semantic_finding",
                        "clause_index": 4,
                        "title": "未对齐幻觉风险<script>",
                        "evidence": "合同中不存在的伪造摘录",
                        "reason": "ungrounded_evidence",
                    }
                ],
                "stripped_citations": [
                    {"clause_index": 2, "record_id": "FAKE-LAW-999", "risk_title": "违约金条款"}
                ],
            },
        },
    }

    html_out = render_observability_panel(sample_result)
    assert "主题校准重排（regs + 场景定向）" in html_out
    assert "3 块并发" in html_out
    assert "18/18" in html_out
    assert "1 / 1 / 2" in html_out
    assert "FAKE-LAW-999" in html_out
    assert "原文证据未能连续匹配合同正文" in html_out
    assert "<script>" not in html_out and "&lt;script&gt;" in html_out


def test_ui_mounts_all_w86_controls_without_breaking_frozen_callbacks():
    result, _ = _sample_result_for_docx()

    class _StubFacade:
        def __init__(self):
            self.service = SimpleNamespace(
                llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None),
                readiness=lambda start_if_needed=True: {"status": "ready", "message": "就绪", "as_of": "2026-11-29"},
            )

        def latest_review(self, request):
            return result

        def get_review(self, request, rid):
            return result

        def adoption_history(self, request, rid):
            return {"records": [], "revision": "ok", "skipped_rows": [], "message": "ok"}

        def list_clause_library(self, request, **kwargs):
            return {"items": [], "count": 0}

        def obligations(self, request):
            return {
                "items": [],
                "notifications": [],
                "contracts": [],
                "metrics": {"within_30": 0, "within_60": 0, "within_90": 0, "expired": 0},
                "db_status": {"status": "ready"},
                "scheduler": {"running": False, "state": "stopped"},
                "message": "ok",
            }

    pages = build_workspace(_StubFacade())

    def _ids(page_key: str) -> set[str]:
        comps = pages[PAGE_PATHS[page_key]].config["components"]
        return {c["props"].get("elem_id") for c in comps if isinstance(c.get("props"), dict) and c["props"].get("elem_id")}

    collab_ids = _ids("collaboration")
    assert "workspace-collaboration-observability" in collab_ids

    rep_ids = _ids("report")
    assert {
        "report-redline-accordion",
        "report-redline-preview",
        "report-redline-pick",
        "report-redline-editor",
        "report-redline-apply",
        "report-redline-export",
        "report-redline-save-lib",
        "clause-library-section",
        "clause-lib-preset-btn",
        "clause-lib-insert-btn",
    }.issubset(rep_ids)

    ob_ids = _ids("obligation")
    assert {
        "obligation-ics-link",
        "obligation-timeline",
        "obligation-batch-panel",
        "obligation-batch-select",
        "obligation-batch-action",
        "obligation-batch-apply",
    }.issubset(ob_ids)

    # 冻结回调返回契约检验
    ob_page = pages[PAGE_PATHS["obligation"]]
    load_ob = next(fn.fn for fn in ob_page.fns.values() if fn.fn.__name__ == "load_obligations")
    assert len(load_ob(SimpleNamespace(query_params={}))) == 8

    rep_page = pages[PAGE_PATHS["report"]]
    load_ma = next(fn.fn for fn in rep_page.fns.values() if fn.fn.__name__ == "load_multi_agent")
    assert len(load_ma(SimpleNamespace(query_params={}))) == 3
    export_fn = next(fn.fn for fn in rep_page.fns.values() if fn.fn.__name__ == "export_report")
    assert "variant=revised" in export_fn(result["review_id"], True, ["0"], SimpleNamespace(query_params={}))
