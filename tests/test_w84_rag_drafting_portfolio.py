"""W84 自动化测试：RAG 主题门控重排(T-11)、行业红线包与JSON导入导出、空白填空与缺失起草导出、管理层多合同简报。"""
from __future__ import annotations

from io import BytesIO
import inspect
import json
from pathlib import Path
import secrets
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document
from fastapi.testclient import TestClient
import httpx

from src.agents.clause_draft_llm import (
    draft_missing_clauses,
    extract_blank_slots,
    render_clause_draft_html,
)
from src.agents.portfolio_brief_llm import (
    BRIEF_HTML_CSP,
    build_portfolio_brief_docx,
    generate_portfolio_brief,
    render_portfolio_brief_html,
    summarize_portfolio_facts,
)
from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.rag.index import LawRetriever, build_index, ranking_policy
from src.rag.reranker import rerank_and_gate_candidates, search_regulations, statute_topic_alignment
from src.services.custom_rules import CustomRuleStore
from src.services.docx_export import build_completed_docx
from src.services.llm_engine import LLMRuntimeConfig
from src.services.review import ReviewService, _today
from src.ui.workspace import PAGE_PATHS, build_workspace


ROOT = Path(__file__).resolve().parents[1]


def _docx_bytes(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _sample_review_payload() -> dict:
    text = (
        "软件技术服务合同\n"
        "第一条 交付地点：______ ；合同总价：人民币______元。\n"
        "第二条 违约责任：任何情况下甲方均不承担任何间接损失或违约赔偿责任。\n"
        "第三条 争议解决：提交仲裁委员会解决。"
    )
    return {
        "review_id": "w84-review-1",
        "filename": "saas_service_contract.docx",
        "scenario": "采购",
        "rule_result": {
            "text": text,
            "input_text_source": "text_layer",
            "clauses": [
                {"index": 0, "category": "交付与价款", "text": "第一条 交付地点：______ ；合同总价：人民币______元。"},
                {"index": 1, "category": "违约责任", "text": "第二条 违约责任：任何情况下甲方均不承担任何间接损失或违约赔偿责任。"},
                {"index": 2, "category": "争议解决", "text": "第三条 争议解决：提交仲裁委员会解决。"},
            ],
            "compliance_result": {
                "status": "success",
                "risk_score": 78,
                "findings": [
                    {
                        "clause_index": 1,
                        "risk_level": "高",
                        "text": "任何情况下甲方均不承担任何间接损失或违约赔偿责任",
                        "matched_rules": [{"rule_id": "R-04"}],
                    }
                ],
            },
        },
        "completeness_result": {
            "status": "success",
            "scenario": "采购",
            "items": [
                {"label": "验收标准与异议期", "status": "missing", "importance": "必备"},
                {"label": "保密与知识产权归属", "status": "missing", "importance": "建议补齐"},
            ],
        },
        "stance_result": {"parties": {"party_a": "甲科技有限公司", "party_b": "乙网络服务公司"}},
        "llm_multi_agent": {
            "status": "success",
            "rewrites": [
                {
                    "clause_index": 1,
                    "target_label": "违约责任对等修订",
                    "original_excerpt": "任何情况下甲方均不承担任何间接损失或违约赔偿责任",
                    "proposed_clause": "第二条 违约责任：因一方故意或重大过失给对方造成直接损失的，应当承担赔偿责任。",
                    "fallback_compromise": "可约定累计赔偿上限不超过本合同已付服务费总额。",
                }
            ],
        },
        "custom_rules_result": {"matches": []},
    }


def test_rag_reranker_mismatch_gating_and_regulations():
    clause = "对免除保险人责任的间接损失或附带损失条款，保险人不承担赔偿责任，且无需作出足以引起投保人注意的提示或明确说明。"
    bad_statute = "关系社会公众利益的保险险种、依法实行强制保险的险种的保险条款和保险费率，应当报国务院保险监督管理机构批准并备案。"
    good_statute = "采用保险人提供的格式条款订立的保险合同，免除保险人依法应承担的义务或者加重投保人责任的条款无效。"
    reg_article = {
        "record_id": "reg-ins-17",
        "law_title": "最高人民法院关于适用〈中华人民共和国保险法〉若干问题的解释（二）",
        "article_number": "第十一条",
        "text": "保险合同订立时，保险人在投保单或者保险单上对免除保险人责任的条款作出足以引起投保人注意的提示，并对条款内容以书面或者口头形式作出明确说明。",
        "source": "regulations",
    }

    bad_align = statute_topic_alignment(clause, bad_statute, "中华人民共和国保险法")
    good_align = statute_topic_alignment(clause, good_statute, "中华人民共和国保险法")
    assert bad_align["alignment_status"] == "topic_mismatch"
    assert bad_align["alignment_score"] < 0.22
    assert good_align["alignment_score"] > bad_align["alignment_score"]

    raw_candidates = [
        {"record_id": "law-rate-135", "law_title": "中华人民共和国保险法", "article_number": "第一百三十五条", "text": bad_statute, "similarity": 0.62},
        {"record_id": "law-ex-19", "law_title": "中华人民共和国保险法", "article_number": "第十九条", "text": good_statute, "similarity": 0.45},
    ]
    res = rerank_and_gate_candidates(
        clause,
        raw_candidates,
        regulations_articles=[reg_article],
        top_k=3,
    )
    kept_ids = [c["record_id"] for c in res["candidates"]]
    dropped_ids = [c["record_id"] for c in res["filtered_out"]]
    assert "law-rate-135" in dropped_ids
    assert "law-rate-135" not in kept_ids
    assert "law-ex-19" in kept_ids
    assert any(c.get("source") == "regulations" for c in res["candidates"])

    reg_hits = search_regulations("保险人对免除保险人责任条款未作出足以引起注意的提示或明确说明。", [reg_article], top_k=2)
    assert len(reg_hits) == 1 and reg_hits[0]["record_id"] == "reg-ins-17"


def test_law_retriever_backward_compatibility_and_topic_calibration():
    sig = inspect.signature(LawRetriever.search)
    assert sig.parameters["calibrate"].default is False

    def make_rec(rid: str, text: str, art: str) -> dict:
        return {
            "record_id": rid,
            "record_kind": "law",
            "text": text,
            "source": {"dataset": "china-law-mcp", "path": "tests/w84-fixture", "record_id": rid, "license": "test-only"},
            "raw_fields": {"law_id": "fixture-ins", "status": "现行有效"},
            "law_metadata": {"law_name": "测试保险法夹具", "status": "现行有效", "publish_date": "2020-01-01", "effective_date": "2020-02-01", "version_date": "2020-01-01"},
            "law_ref": [{"law_title": "测试保险法夹具", "article_number": art, "status": "现行有效"}],
        }

    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w84-rag-", dir=ROOT / ".runtime/tests") as tmp_dir:
        tmp = Path(tmp_dir)
        laws_path = tmp / "laws.jsonl"
        recs = [
            make_rec(
                "fix-rate-1",
                "本保险合同保险条款和保险费率应当报保险监督管理机构审批与备案，保险监督管理机构监督管理保险条款和保险费率。",
                "第一百三十五条",
            ),
            make_rec(
                "fix-ex-2",
                "合同免除保险人责任、不予赔偿、不承担赔偿责任或减轻保险人责任的除外责任条款，应当作出足以引起注意的提示。",
                "第十九条",
            ),
        ]
        laws_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
        idx_dir = tmp / "index"
        build_index(laws_path, idx_dir, "2026-11-28")

        query = "对于间接损失与违约金，本合同保险人不承担保险责任，不予赔偿。"
        with LawRetriever(laws_path, idx_dir, "2026-11-28") as retriever:
            default_hits = retriever.search(query, top_k=2)
            assert any(r["record_id"] == "fix-rate-1" for r in default_hits) or len(default_hits) >= 1
            calibrated_hits = retriever.search(query, top_k=2, calibrate=True)
            assert all(r["record_id"] != "fix-rate-1" for r in calibrated_hits)
            assert any(r.get("ranking_policy") == "topic_calibrated" for r in calibrated_hits)

        with ranking_policy("topic_calibrated"), LawRetriever(laws_path, idx_dir, "2026-11-28") as pol_ret:
            hits = pol_ret.search(query, top_k=2)
            assert all(r["record_id"] != "fix-rate-1" for r in hits)


def test_custom_rule_industry_packs_and_json_export_import_isolation():
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w84-rules-", dir=ROOT / ".runtime/tests") as tmp_dir:
        store = CustomRuleStore(Path(tmp_dir))
        p_a = SimpleNamespace(kind="anonymous", id="anon-a", name="用户A")
        p_b = SimpleNamespace(kind="anonymous", id="anon-b", name="用户B")

        packs = store.list_industry_packs()
        assert {p["key"] for p in packs} == {"procurement", "saas_tech", "employment"}

        added = store.add_industry_pack(p_a, "procurement")
        assert len(added) == 4
        added_again = store.add_industry_pack(p_a, "procurement")
        assert len(added_again) == 4

        exported = store.export_rules_payload(p_a)
        assert exported["version"] == 1 and exported["rule_count"] == 4
        assert "anon-a" not in json.dumps(exported, ensure_ascii=False)

        assert store.list_rules(p_b) == []
        imp1 = store.import_rules_payload(p_b, exported)
        assert imp1["imported"] == 4 and imp1["skipped"] == 0 and len(imp1["items"]) == 4
        imp2 = store.import_rules_payload(p_b, json.dumps(exported, ensure_ascii=False))
        assert imp2["imported"] == 0 and imp2["skipped"] == 4

        try:
            store.import_rules_payload(p_b, {"rules": [{"name": "坏规则", "risk_level": "极高", "keywords": ["测试"]}]})
            raise AssertionError("应拒绝非法 risk_level")
        except ValueError:
            pass


def test_extract_blanks_clause_draft_llm_and_build_completed_docx():
    payload = _sample_review_payload()
    blanks = extract_blank_slots(payload["rule_result"]["text"])
    assert len(blanks) >= 2
    assert any("交付地点" in b["label"] for b in blanks)

    disabled = draft_missing_clauses(payload, config=LLMRuntimeConfig(enabled=False, api_key=None))
    assert disabled["status"] == "disabled"
    assert "未开启云端大模型" in render_clause_draft_html(disabled)

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "summary": "补齐验收期可避免无限期拖延尾款，原无该条款必然违法。",
                "drafted_clauses": [
                    {
                        "dimension": "验收标准与异议期",
                        "title": "第 X 条 交付验收与异议期<script>alert(9)</script>",
                        "clause_text": "乙方交付成果后，甲方应在【待双方确认：验收工作日】个工作日内完成书面验收；逾期未书面提出具体不合格依据的，视为验收合格。",
                        "rationale": "若无约定验收视为通过节点，必然违法且100%败诉。",
                        "negotiation_note": "参照行业通用 SaaS 交付实践设定明确异议窗。",
                    }
                ],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 180, "completion_tokens": 110, "total_tokens": 290},
        })

    draft_res = draft_missing_clauses(
        payload,
        target_labels=["验收标准与异议期"],
        stance="party_b",
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w84-draft"),
        transport=httpx.MockTransport(handler),
    )
    assert draft_res["status"] == "success"
    assert draft_res["softened_overreaches_count"] >= 2
    assert len(draft_res["drafted_clauses"]) == 1
    assert "【待双方确认：" in draft_res["drafted_clauses"][0]["clause_text"]

    html_out = render_clause_draft_html(draft_res)
    assert "<script>" not in html_out and "&lt;script&gt;" in html_out

    src_docx = _docx_bytes([
        "软件技术服务合同",
        "第一条 交付地点：______ ；合同总价：人民币______元。",
        "第二条 违约责任：任何情况下甲方均不承担任何间接损失或违约赔偿责任。",
        "第三条 争议解决：提交仲裁委员会解决。",
    ])
    completed_bytes = build_completed_docx(
        payload,
        source_docx_bytes=src_docx,
        selected_rewrite_indices=[0],
        blank_fills={"交付地点": "上海市浦东新区张江路 88 号"},
        drafted_clauses=draft_res["drafted_clauses"],
    )
    with ZipFile(BytesIO(completed_bytes), "r") as zin:
        doc_xml = zin.read("word/document.xml").decode("utf-8")
    assert "上海市浦东新区张江路 88 号" in doc_xml
    assert "应当承担赔偿责任" in doc_xml
    assert "第 X 条 交付验收与异议期" in doc_xml
    assert "空白填补与缺失条款补全清单" in doc_xml


def test_portfolio_brief_llm_facts_grounding_and_exports():
    analytics_payload = {
        "as_of": "2026-11-28",
        "summary": {
            "reviewed_contracts": 3,
            "review_count": 4,
            "high_risk_contracts": 2,
            "unknown_risk_contracts": 0,
        },
        "charts": [
            {"id": "contract_types", "series": [{"label": "采购", "value": 2}, {"label": "销售", "value": 1}]}
        ],
    }
    reviews = [
        {"status": "success", **_sample_review_payload(), "db_contract_id": "c-1"},
        {"status": "success", **{**_sample_review_payload(), "review_id": "r-2", "filename": "proc_2.docx"}, "db_contract_id": "c-2"},
    ]
    facts = summarize_portfolio_facts(analytics_payload, reviews)
    assert facts["reviewed_contracts"] == 3 and facts["high_risk_contracts"] == 2
    assert facts["top_triggered_rules"][0]["rule_id"] == "R-04"
    assert facts["top_triggered_rules"][0]["hit_contracts_or_clauses"] == 2
    assert any(x["clause_label"] == "验收标准与异议期" for x in facts["top_missing_clauses"])

    empty_brief = generate_portfolio_brief({"summary": {"reviewed_contracts": 0}, "charts": []}, [])
    assert empty_brief["status"] == "empty"
    disabled_brief = generate_portfolio_brief(analytics_payload, reviews, config=LLMRuntimeConfig(enabled=False, api_key=None))
    assert disabled_brief["status"] == "disabled"

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "executive_summary": "当前 3 份已审合同中有 2 份高风险，需关注绝对免责条款<img onerror=alert(1)>，否则必然违法。",
                "top_systemic_risks": [
                    {"title": "单方免责过度", "evidence_summary": "R-04 规则命中 2 份采购合同", "impact": "违约发生后救济受限"},
                ],
                "template_upgrade_recommendations": [
                    {"target_scenario": "采购", "action": "明确验收异议期与违约金上限对等标准", "priority": "P0"},
                ],
                "governance_priorities": ["统一更新采购合同标准模板中的验收条款"],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 200, "completion_tokens": 120, "total_tokens": 320},
        })

    brief = generate_portfolio_brief(
        analytics_payload,
        reviews,
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w84-brief"),
        transport=httpx.MockTransport(handler),
    )
    assert brief["status"] == "success"
    assert brief["softened_overreaches_count"] >= 1
    assert "必然违法" not in brief["executive_summary"]

    standalone_html = render_portfolio_brief_html(brief, standalone=True)
    assert standalone_html.startswith("<!doctype html>")
    assert "<img" not in standalone_html and "&lt;img" in standalone_html

    docx_bytes = build_portfolio_brief_docx(brief)
    loaded_doc = Document(BytesIO(docx_bytes))
    joined_text = "\n".join(p.text for p in loaded_doc.paragraphs)
    assert "多合同组合合规风险治理简报" in joined_text
    assert "单方免责过度" in joined_text


def test_w84_http_apis_and_cross_tenant_isolation():
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w84-api-", dir=ROOT / ".runtime/tests") as svc_tmp,
    ):
        service = ReviewService(
            Path(svc_tmp) / "reviews",
            llm_runtime_config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w84-api"),
        )
        database = Database.for_sqlite_fixture(":memory:")
        database.migrate()
        app = create_workspace_app(service, database=database, with_ui=False, prepare=False)
        facade = app.state.workspace

        owner = TestClient(app)
        peer = TestClient(app)
        owner.get("/api/auth/me").raise_for_status()
        peer.get("/api/auth/me").raise_for_status()
        principal = facade.auth.anonymous_principal(owner.cookies.get("contract_anon"))

        # 行业红线包与 JSON 导入导出按身份隔离
        assert owner.post("/api/custom-rules/packs/unknown_pack").status_code == 422
        pack_resp = owner.post("/api/custom-rules/packs/saas_tech")
        assert pack_resp.status_code == 200 and len(pack_resp.json()["items"]) == 4
        exported = owner.get("/api/custom-rules/export").json()
        assert exported["rule_count"] == 4
        assert peer.get("/api/custom-rules/export").json()["rule_count"] == 0
        imp_resp = peer.post("/api/custom-rules/import", json=exported)
        assert imp_resp.status_code == 200 and imp_resp.json()["imported"] == 4

        # 保存审查并验证起草/定稿 Word 接口隔离
        p1 = {
            **_sample_review_payload(),
            "review_id": "84000000-0000-4000-8000-000000000001",
            "input_sha256": "c" * 64,
            "created_at_utc": "2026-11-28T14:00:00+00:00",
        }
        facade.repository.save_review(p1, principal)

        assert peer.post(f"/api/review/{p1['review_id']}/draft-missing", json={"confirmed_cloud": True}).status_code == 404
        with patch("src.agents.clause_draft_llm.draft_missing_clauses", return_value={
            "status": "success",
            "summary": "已起草验收条款",
            "drafted_clauses": [{"dimension": "验收标准", "title": "第 X 条 验收", "clause_text": "5个工作日内验收。", "rationale": "必要", "negotiation_note": ""}],
            "provider": "deepseek",
            "model": "deepseek-chat",
            "elapsed_seconds": 0.4,
        }):
            dr_resp = owner.post(f"/api/review/{p1['review_id']}/draft-missing", json={"target_labels": ["验收标准"], "stance": "neutral", "confirmed_cloud": True})
            assert dr_resp.status_code == 200 and "第 X 条 验收" in dr_resp.json()["html"]

        assert peer.post(f"/api/review/{p1['review_id']}/export-completed.docx", json={}).status_code == 404
        exp_docx_resp = owner.post(
            f"/api/review/{p1['review_id']}/export-completed.docx",
            json={"blank_fills": {"交付地点": "北京市海淀区"}, "drafted_clauses": dr_resp.json()["drafted_clauses"]},
        )
        assert exp_docx_resp.status_code == 200
        assert "openxmlformats-officedocument" in exp_docx_resp.headers["content-type"]

        # 管理层多合同合规简报接口与导出隔离
        assert owner.get("/api/analytics/executive-brief.html").status_code == 404
        with patch("src.agents.portfolio_brief_llm.generate_portfolio_brief", return_value={
            "status": "success",
            "provider": "deepseek",
            "model": "deepseek-chat",
            "elapsed_seconds": 0.3,
            "verified_facts": {"as_of": "2026-11-28", "reviewed_contracts": 1, "review_count": 1, "high_risk_contracts": 1, "unknown_risk_contracts": 0},
            "executive_summary": "组合含 1 份高风险合同，建议补齐验收约定。",
            "top_systemic_risks": [],
            "template_upgrade_recommendations": [],
            "governance_priorities": ["补全验收异议期条款"],
        }):
            gen_resp = owner.post("/api/analytics/executive-brief", json={"confirmed_cloud": True})
            assert gen_resp.status_code == 200 and "补齐验收约定" in gen_resp.json()["html"]

        html_dl = owner.get("/api/analytics/executive-brief.html")
        assert html_dl.status_code == 200 and html_dl.headers.get("content-security-policy") == BRIEF_HTML_CSP
        docx_dl = owner.get("/api/analytics/executive-brief.docx")
        assert docx_dl.status_code == 200 and len(docx_dl.content) > 500
        assert peer.get("/api/analytics/executive-brief.html").status_code == 404
        assert peer.get("/api/analytics/executive-brief.docx").status_code == 404

        owner.close()
        peer.close()
        database.dispose()


def test_w84_ui_mounts_without_shifting_existing_outputs():
    payload = _sample_review_payload()

    class _StubFacade:
        def __init__(self):
            self.service = SimpleNamespace(
                llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None),
                readiness=lambda start_if_needed=True: {"status": "ready", "message": "就绪", "as_of": _today()},
            )

        def latest_review(self, request):
            return payload

        def get_review(self, request, rid):
            return payload

        def adoption_history(self, request, rid):
            return {"records": [], "revision": "ok", "skipped_rows": [], "message": "ok"}

    pages = build_workspace(_StubFacade())
    up_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["upload"]].config["components"] if isinstance(c.get("props"), dict)}
    rep_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["report"]].config["components"] if isinstance(c.get("props"), dict)}
    ana_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["analytics"]].config["components"] if isinstance(c.get("props"), dict)}

    assert {"custom-rule-pack-select", "custom-rule-pack-apply", "custom-rule-export-btn", "custom-rule-import-btn", "custom-rule-json-box", "custom-rule-io-status"}.issubset(up_ids)
    assert {"draft-blanks-info", "draft-blank-fills", "draft-missing-select", "draft-stance", "draft-generate-btn", "draft-result", "draft-export-btn", "draft-download"}.issubset(rep_ids)
    assert {"analytics-brief-generate", "analytics-brief-result", "analytics-brief-download"}.issubset(ana_ids)
