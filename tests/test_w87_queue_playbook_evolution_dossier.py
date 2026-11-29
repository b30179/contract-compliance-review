"""W87 自动化测试：队列溢出修复、审查策略包（Playbook）、多版本风险演变及单合同/全库归档 ZIP。"""
from __future__ import annotations

from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

from docx import Document
from fastapi.testclient import TestClient

from src.agents.scenario import allowed_scenario_labels
from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.archive_dossier import build_library_risk_bundle_zip, build_single_review_archive_zip
from src.services.llm_engine import LLMRuntimeConfig
from src.services.playbooks import BUILTIN_PLAYBOOKS, PlaybookStore
from src.services.review import ReviewService
from src.services.version_evolution import build_contract_evolution, render_contract_evolution_html
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w18_batch_review import prepare_small_index
from tests.test_w81_docx_revised_and_diff_llm import _sample_result_for_docx


@contextmanager
def _isolated_app(*, with_ui: bool = False):
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(os.environ, {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w87-test-", dir=ROOT / ".runtime/tests") as tmp_str,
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


def test_gradio_blocks_queue_capacity_expanded_beyond_page_load_burst():
    with _isolated_app(with_ui=False) as (_client, service, db, _app):
        app_with_ui = create_workspace_app(service=service, database=db, with_ui=True, prepare=False)
        # 检查所有挂载子应用的 Gradio Blocks 队列配置（max_size >= 16, default_concurrency_limit >= 2）
        checked = 0
        for route in app_with_ui.routes:
            sub_app = getattr(route, "app", None)
            blocks = getattr(sub_app, "blocks", None)
            queue_obj = getattr(blocks, "_queue", None)
            if queue_obj is not None and hasattr(queue_obj, "max_size"):
                assert queue_obj.max_size >= 16
                assert queue_obj.default_concurrency_limit >= 2
                checked += 1
        assert checked >= 10


def test_playbooks_builtin_validation_and_apply_api():
    valid_scenarios = {"auto", *allowed_scenario_labels()}
    for pb in BUILTIN_PLAYBOOKS:
        assert pb["scenario"] in valid_scenarios
        assert pb["stance"] in {"neutral", "party_a", "party_b"}

    with _isolated_app() as (client_a, service, _db, app):
        client_b = TestClient(app)
        try:
            store = PlaybookStore(storage_dir=service.root / ".runtime/playbooks")
            pa = SimpleNamespace(kind="anonymous", id="anon-1")
            pb_user = SimpleNamespace(kind="anonymous", id="anon-2")
            assert len(store.list_playbooks(pa)) == len(BUILTIN_PLAYBOOKS)

            # 内置策略包不可删除
            try:
                store.delete_playbook(pa, BUILTIN_PLAYBOOKS[0]["id"])
                assert False, "应禁止删除内置策略"
            except ValueError:
                pass

            # API 列出、创建、跨主体隔离与一键应用
            res_list = client_a.get("/api/playbooks")
            assert res_list.status_code == 200 and res_list.json()["count"] == len(BUILTIN_PLAYBOOKS)

            apply_res = client_a.post("/api/playbooks/builtin-procurement-buyer/apply")
            assert apply_res.status_code == 200
            applied = apply_res.json()
            assert applied["playbook"]["stance"] == "party_a"
            assert applied["playbook"]["rag_calibrate"] is True
            assert len(applied["custom_rules"]) >= 4

            created = client_a.post(
                "/api/playbooks",
                json={
                    "name": "自定义采购策略",
                    "scenario": "采购",
                    "stance": "party_a",
                    "rag_calibrate": True,
                },
            )
            assert created.status_code == 200
            custom_id = created.json()["item"]["id"]
            assert client_b.delete(f"/api/playbooks/{custom_id}").status_code == 404
            assert client_b.get("/api/playbooks").json()["count"] == len(BUILTIN_PLAYBOOKS)
            assert client_a.delete(f"/api/playbooks/{custom_id}").status_code == 200
        finally:
            client_b.close()


def test_version_evolution_calculation_and_api_isolation():
    contract = {"id": "c-evo-1", "title": "设备采购合同"}
    reviews = [
        {
            "review_id": "rev-v1",
            "filename": "采购_v1.docx",
            "created_at_utc": "2026-11-28T09:00:00Z",
            "scenario": "采购",
            "rag_policy": "default",
            "rule_result": {
                "compliance_result": {
                    "risk_score": 85,
                    "findings": [
                        {"matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}, {"rule_id": "R-DAILY-PENALTY"}]}
                    ],
                }
            },
        },
        {
            "review_id": "rev-v2",
            "filename": "采购_v2.docx",
            "created_at_utc": "2026-11-29T10:00:00Z",
            "scenario": "采购",
            "rag_policy": "topic_calibrated",
            "rule_result": {
                "compliance_result": {
                    "risk_score": 40,
                    "findings": [
                        {"matched_rules": [{"rule_id": "R-TEMPLATE-BLANK"}]}
                    ],
                }
            },
        },
    ]

    evo = build_contract_evolution(contract, reviews)
    assert evo["version_count"] == 2
    assert evo["overall_trend"] == "improved"
    v2 = evo["versions"][1]
    assert v2["version_label"] == "v2"
    assert v2["score_delta"] == -45
    assert v2["resolved_rules"] == ["R-ABSOLUTE-EXEMPTION", "R-DAILY-PENALTY"]
    assert v2["introduced_rules"] == ["R-TEMPLATE-BLANK"]
    assert "left_id=rev-v1&right_id=rev-v2" in v2["diff_href"]

    evo_html = render_contract_evolution_html({**evo, "contract_title": "<script>alert(1)</script>采购"})
    assert "<svg " in evo_html and "<polyline " in evo_html
    assert "已化解红线：R-ABSOLUTE-EXEMPTION、R-DAILY-PENALTY" in evo_html
    assert "<script>" not in evo_html and "&lt;script&gt;" in evo_html

    # HTTP API 跨版本追踪与隔离
    with _isolated_app() as (client, _service, _db, app):
        peer = TestClient(app)
        try:
            r1 = client.post(
                "/api/review",
                files={"file": ("v1.txt", "甲方有权随时单方解除合同，乙方承担全部损失。".encode("utf-8"))},
                data={"mode": "rule_based"},
            ).json()
            cid = client.get("/api/contracts").json()["items"][0]["id"]
            r2 = client.post(
                "/api/review",
                files={"file": ("v2.txt", "双方协商一致可变更或解除本合同，履行期限为一年。".encode("utf-8"))},
                data={"mode": "rule_based", "contract_id": cid, "rag_calibrate": "true"},
            ).json()
            assert r2["review_id"] != r1["review_id"]

            evo_resp = client.get(f"/api/contracts/{cid}/evolution")
            assert evo_resp.status_code == 200
            evo_data = evo_resp.json()
            assert evo_data["version_count"] == 2
            assert peer.get(f"/api/contracts/{cid}/evolution").status_code == 404
        finally:
            peer.close()


def test_single_archive_and_library_risk_bundle_zip_exports():
    sample, src_docx = _sample_result_for_docx()
    zip_single = build_single_review_archive_zip(
        sample,
        source_docx_bytes=src_docx,
        finding_reviews=[{"clause_index": 1, "note": "人工复核确认免责条款需修改", "confirmed": True}],
        negotiation_letter={
            "status": "success",
            "subject": "修改沟通函",
            "salutation": "您好：",
            "opening": "请核对 P0 项。",
            "p0_must_change": [],
            "p1_negotiable": [],
            "p2_additions": [],
            "closing": "顺颂商祺",
            "full_email_text": "正文",
        },
        obligations=[
            {
                "id": "ob-s1",
                "contract_id": "c-1",
                "contract_title": "销售合同",
                "description": "首付款",
                "due_date": "2026-12-20",
                "source_note": "第2条",
                "status": "open",
            }
        ],
    )
    with zipfile.ZipFile(BytesIO(zip_single)) as zf:
        names = set(zf.namelist())
        assert {
            "01-带批注审查稿.docx",
            "02-一键修订二稿.docx",
            "03-离线合规报告.html",
            "04-合规报告正文.md",
            "05-人工复核清单.html",
            "06-对外谈判沟通函.md",
            "06-对外谈判沟通函.docx",
            "07-合同履约提醒.ics",
            "manifest.json",
        }.issubset(names)
        assert Document(BytesIO(zf.read("02-一键修订二稿.docx"))).paragraphs

    zip_bundle = build_library_risk_bundle_zip(
        [{"contract_id": "c1", "review_id": "r1", "filename": "=EVIL()", "scenario": "采购", "risk_level": "高", "risk_score": 80}],
        reviews=[{
            "review_id": "r1",
            "filename": "=EVIL()",
            "scenario": "采购",
            "rule_result": {
                "scenario": "采购",
                "compliance_result": {"findings": [{"clause_index": 0, "risk_level": "高", "matched_rules": [{"rule_id": "R-1"}], "opinion": "+TEST()", "text": "条款正文"}]},
            },
        }],
        obligations=[{"id": "ob1", "contract_id": "c1", "contract_title": "@TEST", "description": "付款", "due_date": "2026-12-15", "status": "open", "source_kind": "manual", "source_note": "第1条"}],
    )
    with zipfile.ZipFile(BytesIO(zip_bundle)) as zf:
        names = set(zf.namelist())
        assert {
            "01-合同核心商业要素台账.csv",
            "02-全库命中红线风险明细.csv",
            "03-合同履约提醒台账.csv",
            "04-合同履约日历.ics",
            "manifest.json",
        } == names
        assert b"'=EVIL()" in zf.read("01-合同核心商业要素台账.csv")
        assert b"'+TEST()" in zf.read("02-全库命中红线风险明细.csv")
        assert b"'@TEST" in zf.read("03-合同履约提醒台账.csv")

    with _isolated_app() as (client, _service, _db, app):
        peer = TestClient(app)
        try:
            up = client.post(
                "/api/review",
                files={"file": ("archive-test.txt", "甲方有权随时单方解除合同，乙方承担全部责任。".encode("utf-8"))},
                data={"mode": "rule_based"},
            ).json()
            rid = up["review_id"]
            resp_arch = client.get(f"/api/review/{rid}/archive.zip")
            assert resp_arch.status_code == 200 and resp_arch.content[:2] == b"PK"
            assert peer.get(f"/api/review/{rid}/archive.zip").status_code == 404

            resp_bundle = client.get("/api/library/risk-bundle.zip")
            assert resp_bundle.status_code == 200 and resp_bundle.content[:2] == b"PK"
        finally:
            peer.close()


def test_ui_mounts_w87_controls_and_preserves_frozen_contracts():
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

        def list_playbooks(self, request):
            return {"items": list(BUILTIN_PLAYBOOKS), "count": len(BUILTIN_PLAYBOOKS)}

        def library(self, request, **kwargs):
            return {"items": [], "identity": {"kind": "anonymous"}, "db_status": {"status": "ready"}, "message": "ok"}

    pages = build_workspace(_StubFacade())

    def _ids(page_key: str) -> set[str]:
        comps = pages[PAGE_PATHS[page_key]].config["components"]
        return {c["props"].get("elem_id") for c in comps if isinstance(c.get("props"), dict) and c["props"].get("elem_id")}

    assert {"upload-playbook-select", "upload-playbook-apply", "upload-playbook-save", "upload-playbook-delete"}.issubset(_ids("upload"))
    assert {"diff-clause-action-panel", "diff-clause-pick", "diff-clause-save-lib"}.issubset(_ids("version-diff"))
    assert {"library-evolution-section", "evolution-contract-select", "evolution-refresh-btn", "evolution-timeline-html"}.issubset(_ids("auth-library"))

    # 校验 08-auth-library tabitem 集合仍完全冻结（只包含既定 6 个 id）
    lib_comps = pages[PAGE_PATHS["auth-library"]].config["components"]
    tab_ids = {c["props"].get("id") for c in lib_comps if c["type"] == "tabitem" and c["props"].get("id")}
    assert tab_ids == {"contracts", "archive", "claim", "archive-report", "archive-source", "archive-findings"}

    # 校验 05-report export_report 仍保留 4 参并含 archive.zip
    rep_page = pages[PAGE_PATHS["report"]]
    export_fn = next(fn.fn for fn in rep_page.fns.values() if fn.fn.__name__ == "export_report")
    links_html = export_fn(result["review_id"], True, ["0"], SimpleNamespace(query_params={}))
    assert "/archive.zip" in links_html and "variant=revised" in links_html
