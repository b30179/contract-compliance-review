"""W82 自动化测试：报告页条款追问、DOCX 混包与跨文档冲突深审、履约里程碑拆解及全接口/UI 隔离验证。"""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import secrets
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document
from fastapi.testclient import TestClient
import httpx

from src.agents.batch_conflict_llm import analyze_batch_conflicts, render_batch_conflicts_html
from src.agents.contract_qa_llm import ask_contract_question, render_contract_qa_html
from src.agents.obligation_llm import extract_obligations_llm, render_obligation_llm_html
from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.services.batch_review import inspect_batch, review_batch
from src.services.llm_engine import LLMRuntimeConfig
from src.services.review import ReviewService, _today
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w18_batch_review import FakeService, pdf_bytes, zip_bytes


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
        "产品销售合同\n"
        "第一条 货款与交付：总价款人民币 500000 元，乙方验收合格后 15 个工作日内支付 30% 尾款；剩余 5% 质保金于质保期满 12 个月后退还。\n"
        "第二条 违约责任：在任何情况下，甲方均不承担任何赔偿责任；乙方逾期付款每日按合同总额 0.5% 支付违约金。\n"
        "第三条 争议解决：发生争议向甲方所在地有管辖权的人民法院起诉。"
    )
    return {
        "review_id": "w82-review-1",
        "filename": "device_sales.docx",
        "scenario": "销售",
        "rule_result": {
            "text": text,
            "input_text_source": "text_layer",
            "clauses": [
                {"index": 0, "category": "付款", "text": "第一条 货款与交付：总价款人民币 500000 元，乙方验收合格后 15 个工作日内支付 30% 尾款；剩余 5% 质保金于质保期满 12 个月后退还。"},
                {"index": 1, "category": "违约责任", "text": "第二条 违约责任：在任何情况下，甲方均不承担任何赔偿责任；乙方逾期付款每日按合同总额 0.5% 支付违约金。"},
                {"index": 2, "category": "争议解决", "text": "第三条 争议解决：发生争议向甲方所在地有管辖权的人民法院起诉。"},
            ],
            "compliance_result": {
                "status": "success",
                "risk_score": 82,
                "findings": [
                    {
                        "clause_index": 1,
                        "risk_level": "高",
                        "text": "在任何情况下，甲方均不承担任何赔偿责任",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "law_references": [{"title": "《民法典》第五百零六条"}],
                    }
                ],
            },
        },
        "custom_rules_result": {"matches": []},
    }


def test_contract_qa_llm_guardrails_disabled_and_xss():
    payload = _sample_review_payload()
    disabled = ask_contract_question(
        payload,
        "如何改写免责条款？",
        config=LLMRuntimeConfig(enabled=False, api_key=None),
    )
    assert disabled["status"] == "disabled"
    assert "未开启云端大模型" in render_contract_qa_html([disabled])

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "direct_answer": "建议保留责任限制但删除绝对免责，该原句必然违法。<script>alert(1)</script>",
                "cited_clauses": [
                    {
                        "clause_label": "第 2 条",
                        "clause_excerpt": "在任何情况下，甲方均不承担任何赔偿责任",
                        "relevance": "排除己方核心违约责任",
                    },
                    {
                        "clause_label": "伪造条目",
                        "clause_excerpt": "合同原文根本没有的虚构保密罚款内容",
                        "relevance": "应被护栏剔除",
                    },
                ],
                "suggested_clauses": [
                    {
                        "style": "温和折中版",
                        "target": "第二条",
                        "proposed_text": "除故意或重大过失及造成人身损害外，违约方赔偿对方直接经济损失。",
                        "negotiation_tip": "否则肯定败诉且绝对无效，建议沟通对等上限。",
                    }
                ],
                "follow_up_questions": ["是否同步增加赔偿上限比例？"],
                "caveats": ["需结合实际交易毛利评估赔偿封顶倍数。"],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 220, "completion_tokens": 110, "total_tokens": 330},
        })

    res = ask_contract_question(
        payload,
        "对方不肯删第2条怎么加限制？",
        clause_index=1,
        stance="party_b",
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w82-qa"),
        transport=httpx.MockTransport(handler),
    )
    assert res["status"] == "success"
    assert res["guardrail_audit"]["total_raw_citations"] == 2
    assert res["guardrail_audit"]["verified_citations"] == 1
    assert res["guardrail_audit"]["rejected_citations"] == 1
    assert res["guardrail_audit"]["softened_overreaches_count"] >= 2
    assert "必然违法" not in res["direct_answer"]
    assert "伪造条目" not in json.dumps(res["cited_clauses"], ensure_ascii=False)

    html = render_contract_qa_html([res])
    assert "<script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "已通过原文锚定护栏" in html


def test_batch_review_supports_docx_and_mixed_zip_while_keeping_txt_rejected(tmp_path):
    docx_primary = _docx_bytes(["产品购销主合同\n第一条 总价款人民币 500000 元。\n第二条 甲方不承担任何责任。"])
    docx_supp = _docx_bytes(["补充协议\n第一条 总价款变更调整为人民币 460000 元。"])
    pkg_zip = zip_bytes([("主合同.docx", docx_primary), ("补充协议.docx", docx_supp), ("说明书.pdf", pdf_bytes())])

    inspected = inspect_batch([("主合同.docx", docx_primary), ("补充协议.docx", docx_supp), ("说明.txt", b"hello")])
    assert [row["role"] for row in inspected[:2]] == ["primary", "supplement"]
    assert inspected[0]["page_count"] == 1 and inspected[0]["error"] is None
    assert inspected[2]["page_count"] is None and "单件入口" in (inspected[2]["error"] or "")

    service = FakeService(tmp_path)
    zipped_result = review_batch(service, [("混合合同包.zip", pkg_zip)])
    assert zipped_result["status"] == "completed"
    assert zipped_result["overview"]["ok_count"] == 3
    assert "主合同" in zipped_result["report_markdown"]
    assert "补充协议" in zipped_result["report_markdown"]


def test_batch_conflict_llm_bilateral_guardrail_and_rendering():
    docs = [
        {"filename": "主合同.docx", "role": "primary", "text": "第一条 总价款人民币 500000 元。发生争议向甲方所在地人民法院起诉。"},
        {"filename": "补充协议.docx", "role": "supplement", "text": "第一条 经协商总价款调整为人民币 460000 元。所有争议提交北京仲裁委员会仲裁。"},
    ]
    disabled = analyze_batch_conflicts(docs, config=LLMRuntimeConfig(enabled=False, api_key=None))
    assert disabled["status"] == "disabled"

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "overall_summary": "价款与争议解决管辖均存在明显冲突，条款冲突必然违法。",
                "conflicts": [
                    {
                        "dimension": "金额与价款",
                        "severity": "高",
                        "title": "合同总价前后不一致",
                        "doc_a_name": "主合同.docx",
                        "doc_a_excerpt": "总价款人民币 500000 元。",
                        "doc_b_name": "补充协议.docx",
                        "doc_b_excerpt": "总价款调整为人民币 460000 元。",
                        "conflict_analysis": "主合同与补充协议价款相差 4 万元。",
                        "resolution_advice": "在补充协议写明本协议价款优先于主合同适用。",
                    },
                    {
                        "dimension": "交付与履约期限",
                        "severity": "中",
                        "title": "幻觉编造冲突",
                        "doc_a_name": "主合同.docx",
                        "doc_a_excerpt": "主合同不存在的虚假交货日期",
                        "doc_b_name": "补充协议.docx",
                        "doc_b_excerpt": "所有争议提交北京仲裁委员会仲裁。",
                        "conflict_analysis": "应被拦截",
                        "resolution_advice": "应被拦截",
                    },
                ],
                "consistent_points": [{"dimension": "签约基础", "summary": "双方签约主体一致。"}],
                "priority_actions": ["确认<script>x</script>以补充协议 46 万元为准"],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 180, "completion_tokens": 90, "total_tokens": 270},
        })

    res = analyze_batch_conflicts(
        docs,
        stance="party_a",
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w82-batch"),
        transport=httpx.MockTransport(handler),
    )
    assert res["status"] == "success"
    assert res["guardrail_audit"]["total_raw_conflicts"] == 2
    assert res["guardrail_audit"]["verified_conflicts"] == 1
    assert res["guardrail_audit"]["rejected_count"] == 1
    assert res["guardrail_audit"]["softened_overreaches_count"] >= 1
    assert "必然违法" not in res["overall_summary"]

    html = render_batch_conflicts_html(res)
    assert "<script>" not in html and "&lt;script&gt;x&lt;/script&gt;" in html
    assert "合同总价前后不一致" in html
    assert "幻觉编造冲突" not in html


def test_obligation_llm_guardrails_ocr_date_lock_and_rendering():
    payload = _sample_review_payload()

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "summary": "共拆解出尾款与质保金两个关键里程碑，逾期必然违法。",
                "obligations": [
                    {
                        "title": "验收后支付30%尾款",
                        "obligor": "乙方",
                        "obligation_type": "payment",
                        "trigger_condition": "验收合格后15个工作日内",
                        "amount_or_ratio": "30%尾款",
                        "suggested_due_date": "2026-12-31",
                        "source_excerpt": "乙方验收合格后 15 个工作日内支付 30% 尾款",
                        "basis_note": "相对验收条件条款",
                    },
                    {
                        "title": "幻觉义务条目",
                        "obligor": "甲方",
                        "obligation_type": "delivery",
                        "trigger_condition": "虚拟条件",
                        "amount_or_ratio": "",
                        "suggested_due_date": "2026-12-01",
                        "source_excerpt": "合同正文根本没有的一段虚假条款",
                        "basis_note": "应被拦截",
                    },
                ],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 160, "completion_tokens": 80, "total_tokens": 240},
        })

    normal = extract_obligations_llm(
        payload,
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w82-ob"),
        transport=httpx.MockTransport(handler),
    )
    assert normal["status"] == "success"
    assert normal["guardrail_audit"]["verified_items"] == 1
    assert normal["guardrail_audit"]["rejected_count"] == 1
    assert normal["items"][0]["suggested_due_date"] == "2026-12-31"

    # OCR 合同必须锁定日期为空，严禁采用模型推测日期
    ocr_payload = {
        **payload,
        "rule_result": {**payload["rule_result"], "input_text_source": "ocr_only"},
    }
    ocr_res = extract_obligations_llm(
        ocr_payload,
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w82-ob"),
        transport=httpx.MockTransport(handler),
    )
    assert ocr_res["guardrail_audit"]["ocr_date_locked"] is True
    assert ocr_res["items"][0]["suggested_due_date"] is None
    assert "OCR 原件日期锁定" in render_obligation_llm_html(ocr_res)


def test_w82_http_apis_and_cross_tenant_isolation(tmp_path):
    with patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}):
        service = ReviewService(
            tmp_path / "reviews",
            llm_runtime_config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w82-api"),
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

        p1 = {
            **_sample_review_payload(),
            "review_id": "11111111-1111-4111-8111-111111111111",
            "input_sha256": "a" * 64,
            "created_at_utc": "2026-11-28T11:00:00+00:00",
        }
        p2 = {
            **_sample_review_payload(),
            "review_id": "22222222-2222-4222-8222-222222222222",
            "filename": "supplement.docx",
            "package_role": "supplement",
            "input_sha256": "b" * 64,
            "created_at_utc": "2026-11-28T11:05:00+00:00",
            "rule_result": {
                **_sample_review_payload()["rule_result"],
                "text": "补充协议\n第一条 总价款调整为人民币 460000 元。",
            },
        }
        c1 = facade.repository.save_review(p1, principal)
        facade.repository.save_review(p2, principal, contract_id=c1["id"])

        assert owner.post(f"/api/review/{p1['review_id']}/qa", json={"question": "   ", "confirmed_cloud": True}).status_code == 422
        assert peer.post(f"/api/review/{p1['review_id']}/qa", json={"question": "如何修改？", "confirmed_cloud": True}).status_code == 404

        with patch("src.agents.contract_qa_llm.ask_contract_question", return_value={"status": "success", "direct_answer": "建议限制赔付上限。"}):
            qa_resp = owner.post(f"/api/review/{p1['review_id']}/qa", json={"question": "如何限制责任？", "clause_index": 1, "confirmed_cloud": True})
            assert qa_resp.status_code == 200 and qa_resp.json()["direct_answer"] == "建议限制赔付上限。"

        assert owner.post("/api/review/batch/cross-analysis", json={"review_ids": [p1["review_id"]], "confirmed_cloud": True}).status_code == 422
        assert peer.post("/api/review/batch/cross-analysis", json={"review_ids": [p1["review_id"], p2["review_id"]], "confirmed_cloud": True}).status_code == 404
        with patch("src.agents.batch_conflict_llm.analyze_batch_conflicts", return_value={"status": "success", "overall_summary": "价款冲突", "conflicts": [], "consistent_points": [], "priority_actions": [], "guardrail_audit": {"grounding_pass_rate": 1.0, "rejected_count": 0}}):
            cross_resp = owner.post("/api/review/batch/cross-analysis", json={"review_ids": [p1["review_id"], p2["review_id"]], "confirmed_cloud": True})
            assert cross_resp.status_code == 200 and "价款冲突" in cross_resp.json()["html"]

        assert peer.post(f"/api/contracts/{c1['id']}/obligations-llm", json={"confirmed_cloud": True}).status_code == 404
        with patch("src.agents.obligation_llm.extract_obligations_llm", return_value={"status": "success", "summary": "提取1项", "items": [], "guardrail_audit": {"grounding_pass_rate": 1.0, "rejected_count": 0}}):
            ob_resp = owner.post(f"/api/contracts/{c1['id']}/obligations-llm", json={"confirmed_cloud": True})
            assert ob_resp.status_code == 200 and "提取1项" in ob_resp.json()["html"]

        owner.close()
        peer.close()
        database.dispose()


def test_w82_ui_mounts_controls_without_breaking_existing_contracts():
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
    rep_page = pages[PAGE_PATHS["report"]]
    ob_page = pages[PAGE_PATHS["obligation"]]
    up_page = pages[PAGE_PATHS["upload"]]

    rep_ids = {c["props"].get("elem_id") for c in rep_page.config["components"] if isinstance(c.get("props"), dict)}
    ob_ids = {c["props"].get("elem_id") for c in ob_page.config["components"] if isinstance(c.get("props"), dict)}
    up_html = json.dumps(up_page.config, ensure_ascii=False)

    assert {"qa-preset-1", "qa-clause-select", "qa-stance", "qa-question", "qa-submit", "qa-clear", "qa-result"}.issubset(rep_ids)
    assert {"obligation-llm-extract", "obligation-llm-result", "obligation-llm-pick", "obligation-llm-fill"}.issubset(ob_ids)
    assert "data-batch-conflict-btn" in up_html and ".docx" in up_html
