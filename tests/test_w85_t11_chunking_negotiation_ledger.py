"""W85 自动化测试：T-11 审查链路接入、长合同分块并发深审、原文双层高亮、谈判沟通函及核心商业要素台账。"""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import secrets
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document
from fastapi.testclient import TestClient
import httpx

from src.agents.key_terms import (
    MISSING_TERM_LABEL,
    build_library_ledger_csv,
    extract_key_terms,
    render_key_terms_table_html,
    sanitize_csv_cell,
)
from src.agents.llm_specialists import (
    _partition_clauses_for_chunks,
    prepare_llm_review_context,
    run_llm_multi_agent_pipeline,
)
from src.agents.negotiation_letter_llm import (
    build_negotiation_facts,
    build_negotiation_letter_docx,
    generate_negotiation_letter,
    render_negotiation_letter_html,
    render_negotiation_letter_markdown,
)
from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.services.llm_engine import LLMRuntimeConfig
from src.services.review import ReviewService, _today
from src.ui.advisory import render_source_risk_overlay_html
from src.ui.workspace import PAGE_PATHS, build_workspace


ROOT = Path(__file__).resolve().parents[1]


def _sample_review_payload(review_id: str = "w85-review-1") -> dict:
    text = (
        "软件系统采购与技术服务合同\n"
        "甲方（买方）：启航智能装备有限公司\n"
        "乙方（卖方）：云桥软件科技有限公司\n"
        "第一条 合同总价与付款：合同含税总价为人民币 680,000 元，合同有效期自 2026 年 12 月 1 日起 2 年。乙方验收合格后 15 个工作日内支付 70% 尾款；5% 质保金于质保期满 12 个月后退还。\n"
        "第二条 违约责任：任何情况下乙方均不承担任何间接损失或违约赔偿责任。\n"
        "第三条 争议解决：发生争议提交北京仲裁委员会仲裁。"
    )
    c0 = "第一条 合同总价与付款：合同含税总价为人民币 680,000 元，合同有效期自 2026 年 12 月 1 日起 2 年。乙方验收合格后 15 个工作日内支付 70% 尾款；5% 质保金于质保期满 12 个月后退还。"
    c1 = "第二条 违约责任：任何情况下乙方均不承担任何间接损失或违约赔偿责任。"
    c2 = "第三条 争议解决：发生争议提交北京仲裁委员会仲裁。"
    s0 = text.index(c0)
    s1 = text.index(c1)
    s2 = text.index(c2)
    return {
        "review_id": review_id,
        "filename": "saas_procurement_2026.docx",
        "scenario": "采购",
        "rag_policy": "topic_calibrated",
        "created_at_utc": "2026-11-29T05:00:00+00:00",
        "rule_result": {
            "text": text,
            "input_format": "txt",
            "input_text_source": "text_layer",
            "clauses": [
                {"index": 0, "category": "付款", "text": c0, "start_offset": s0, "end_offset": s0 + len(c0)},
                {"index": 1, "category": "违约责任", "text": c1, "start_offset": s1, "end_offset": s1 + len(c1)},
                {"index": 2, "category": "争议解决", "text": c2, "start_offset": s2, "end_offset": s2 + len(c2)},
            ],
            "compliance_result": {
                "status": "success",
                "risk_score": 80,
                "findings": [
                    {
                        "clause_index": 0,
                        "clause_type": "付款",
                        "risk_level": "低",
                        "text": c0,
                        "matched_rules": [],
                        "candidates": [],
                    },
                    {
                        "clause_index": 1,
                        "clause_type": "违约责任",
                        "risk_level": "高",
                        "text": c1,
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION", "risk_level": "高", "description": "单方免责"}],
                        "candidates": [{"record_id": "china-law:506", "law_title": "中华人民共和国民法典", "article_number": "第五百零六条", "text": "免责条款无效情形"}],
                    },
                    {
                        "clause_index": 2,
                        "clause_type": "争议解决",
                        "risk_level": "低",
                        "text": c2,
                        "matched_rules": [],
                        "candidates": [],
                    },
                ],
            },
        },
        "completeness_result": {
            "status": "success",
            "scenario": "采购",
            "items": [{"label": "保密义务与知识产权归属", "status": "missing", "importance": "建议补齐"}],
        },
        "stance_result": {"parties": {"party_a": "启航智能装备有限公司", "party_b": "云桥软件科技有限公司"}},
        "llm_multi_agent": {
            "status": "success",
            "semantic_findings": [
                {
                    "clause_index": 0,
                    "risk_level": "中",
                    "risk_title": "质保金退还缺乏逾期利息保障",
                    "category": "付款",
                    "evidence": "5% 质保金于质保期满 12 个月后退还",
                    "analysis": "未明确逾期退还质保金的违约计算方式。",
                    "law_record_ids": [],
                }
            ],
            "rewrites": [
                {
                    "clause_index": 1,
                    "target_label": "违约责任对等修订",
                    "original_excerpt": "任何情况下乙方均不承担任何间接损失或违约赔偿责任",
                    "proposed_clause": "第二条 违约责任：因一方故意或重大过失给对方造成损失的，应承担赔偿责任。",
                    "fallback_compromise": "可协商约定累计违约赔偿上限为合同总价的 100%。",
                }
            ],
        },
        "custom_rules_result": {"matches": []},
    }


def test_review_service_rag_calibrate_default_and_enabled():
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w85-svc-", dir=ROOT / ".runtime/tests") as tmp_dir:
        app_root = Path(tmp_dir)
        laws = app_root / "data/processed/laws.jsonl"
        laws.parent.mkdir(parents=True, exist_ok=True)
        law_rows = [
            {
                "record_id": "china-law:ex-1",
                "record_kind": "law",
                "text": "免除保险人责任、不承担赔偿责任的条款未提示说明的，该条款不成为合同内容。",
                "source": {"dataset": "china-law-mcp", "path": "tests/w85", "record_id": "china-law:ex-1", "license": "test"},
                "raw_fields": {"law_id": "test-ins", "status": "现行有效"},
                "law_metadata": {"law_name": "测试保险法", "status": "现行有效", "publish_date": "2020-01-01", "effective_date": "2020-02-01", "version_date": "2020-01-01"},
                "law_ref": [{"law_title": "测试保险法", "article_number": "第十七条", "status": "现行有效"}],
            },
        ]
        laws.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in law_rows) + "\n", encoding="utf-8")
        svc = ReviewService(root=app_root)
        svc.prepare_index()
        try:
            doc_bytes = "保险合同\n第一条 免责：本公司不承担任何间接损失赔偿责任。".encode("utf-8")
            default_res = svc.review_bytes(doc_bytes, "default.txt", mode="rule_based")
            cal_res = svc.review_bytes(doc_bytes, "calibrated.txt", mode="rule_based", rag_calibrate=True)
            assert default_res["rag_policy"] == "default"
            assert cal_res["rag_policy"] == "topic_calibrated"
        finally:
            svc.stop_preparation()


def test_long_contract_chunked_concurrent_semantic_deep_review():
    clauses_list = []
    findings_list = []
    full_parts = []
    for i in range(6):
        tail_marker = f"【分段{i + 1}隐蔽责任条款】若发生服务中断乙方不退费亦不赔偿任何损失。"
        txt = f"第{i + 1}条 " + ("标准履约与商务常规说明条款内容重复填充。" * 180) + tail_marker
        clauses_list.append({"index": i, "category": "权利义务", "text": txt})
        findings_list.append({
            "clause_index": i,
            "clause_type": "违约责任" if i >= 4 else "权利义务",
            "risk_level": "高" if i == 5 else "低",
            "text": txt,
            "matched_rules": [],
            "candidates": [],
        })
        full_parts.append(txt)

    raw_res = {
        "text": "\n".join(full_parts),
        "clauses": clauses_list,
        "compliance_result": {"status": "success", "findings": findings_list},
    }
    ctx = prepare_llm_review_context(raw_res)
    assert ctx["coverage"]["chunked"] is True
    assert 2 <= ctx["coverage"]["chunk_count"] <= 4
    assert ctx["coverage"]["covered_clauses"] == 6

    chunks_short = _partition_clauses_for_chunks([{"clause_index": 0, "text": "短合同第一条。"}], budget_chars=18000)
    assert len(chunks_short) == 1

    calls = {"semantic": 0, "redline": 0, "critic": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        user_payload = json.loads(body["messages"][1]["content"])
        sys_prompt = body["messages"][0]["content"]
        if "Agent 1" in sys_prompt:
            calls["semantic"] += 1
            chunk_clauses = user_payload["clauses"]
            last_c = chunk_clauses[-1]
            c_idx = last_c["clause_index"]
            ev = f"【分段{c_idx + 1}隐蔽责任条款】若发生服务中断乙方不退费亦不赔偿任何损失。"
            return httpx.Response(200, json={
                "model": "deepseek-chat",
                "choices": [{"message": {"content": json.dumps({
                    "semantic_findings": [
                        {
                            "clause_index": c_idx,
                            "risk_level": "高" if c_idx >= 4 else "中",
                            "risk_title": f"分段{c_idx + 1}单方免责风险",
                            "category": "违约责任",
                            "evidence": ev,
                            "analysis": "尾部免责过宽，该条款必然违法待协商。",
                            "law_record_ids": ["fake-law-999"],
                        }
                    ]
                }, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 60, "total_tokens": 180},
            })
        if "Agent 2" in sys_prompt:
            calls["redline"] += 1
            return httpx.Response(200, json={
                "model": "deepseek-chat",
                "choices": [{"message": {"content": json.dumps({"rewrites": []}, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            })
        calls["critic"] += 1
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "executive_summary": "长合同全段核查已完成。",
                "negotiation_strategy": "重点修订尾段免责条款。",
                "conflicts": [],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 90, "completion_tokens": 50, "total_tokens": 140},
        })

    cfg = LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w85-chunk", max_calls_per_review=3)
    res = run_llm_multi_agent_pipeline(raw_res, config=cfg, transport=httpx.MockTransport(handler))
    assert res["status"] == "success"
    assert calls["semantic"] == ctx["coverage"]["chunk_count"]
    assert len(res["semantic_findings"]) >= 2
    assert any(sf["clause_index"] == 5 for sf in res["semantic_findings"])
    assert res["guardrail_audit"]["stripped_citations_count"] >= 2
    assert res["guardrail_audit"]["softened_overreaches_count"] >= 2


def test_source_risk_overlay_html_dual_layer_links():
    payload = _sample_review_payload("rid-overlay-1")
    html = render_source_risk_overlay_html(payload)
    assert "规则命中 · 高级" in html
    assert "大模型语义风险 · 中级" in html
    assert "定位原文" in html and "追问此条款" in html and "前往人工复核" in html
    assert "tab=qa&amp;clause=0" in html or "tab=qa&clause=0" in html
    assert "evidence_start=" in html


def test_negotiation_letter_llm_guardrails_and_exports():
    payload = _sample_review_payload()
    facts = build_negotiation_facts(payload)
    assert len(facts["selected_rewrites"]) == 1 and facts["missing_labels"]

    disabled = generate_negotiation_letter(payload, config=LLMRuntimeConfig(enabled=False, api_key=None))
    assert disabled["status"] == "disabled"
    assert "未开启云端大模型" in render_negotiation_letter_html(disabled)

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "subject": "关于《软件系统采购合同》首轮修订意见沟通<script>alert(1)</script>",
                "salutation": "尊敬的云桥软件商务及法务团队：",
                "opening": "感谢贵司提供的合作文本，现附我方分级修订意见如下（原免责条款必然违法）。",
                "p0_must_change": [
                    {
                        "title": "第2条 违约责任单方免责删除",
                        "original_excerpt": "任何情况下乙方均不承担任何间接损失或违约赔偿责任",
                        "requested_change": "修改为因故意或重大过失造成损失应承担赔偿责任。",
                        "commercial_reason": "保障履约兜底对等性。",
                    }
                ],
                "p1_negotiable": [
                    {
                        "title": "第1条 质保金与责任上限平衡",
                        "preferred_change": "建议约定违约累计赔付上限及逾期退保息。",
                        "fallback_option": "可协商以合同总价 100% 作为双方违约赔付上限。",
                        "negotiation_note": "先提不设上限，若对方坚持则退至 100% 总额上限。",
                    }
                ],
                "p2_additions": [
                    {"title": "保密义务与知产归属", "summary": "补充双方定制代码及商业秘密保护约定。"}
                ],
                "closing": "期待贵司确认后推进定稿签约。",
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 210, "completion_tokens": 130, "total_tokens": 340},
        })

    letter = generate_negotiation_letter(
        payload,
        stance="party_a",
        tone="balanced",
        counterparty_name="云桥软件团队",
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w85-neg"),
        transport=httpx.MockTransport(handler),
    )
    assert letter["status"] == "success"
    assert letter["softened_overreaches_count"] >= 1
    assert "必然违法" not in letter["opening"]
    assert "【一、核心红线必改项（P0）】" in letter["full_email_text"]

    html = render_negotiation_letter_html(letter)
    assert "<script>" not in html and "&lt;script&gt;" in html
    md = render_negotiation_letter_markdown(letter)
    assert "# 对外谈判沟通函与分级修改说明" in md
    doc = Document(BytesIO(build_negotiation_letter_docx(letter)))
    assert any("对外谈判沟通函与分级修改说明" in p.text for p in doc.paragraphs)


def test_key_terms_extraction_and_csv_formula_injection_defense():
    payload = _sample_review_payload()
    row = extract_key_terms(payload, contract_id="cid-1")
    assert row["party_a"] == "启航智能装备有限公司"
    assert row["party_b"] == "云桥软件科技有限公司"
    assert "680,000" in row["contract_amount"]
    assert "2 年" in row["term_or_duration"] or "2026" in row["term_or_duration"]
    assert "北京仲裁委员会" in row["dispute_forum"]
    assert row["risk_level"] == "高"

    empty_row = extract_key_terms({"review_id": "r-empty", "filename": "blank.txt", "rule_result": {"text": "普通无条款文本"}}, contract_id="c-2")
    assert empty_row["contract_amount"] == MISSING_TERM_LABEL
    assert empty_row["dispute_forum"] == MISSING_TERM_LABEL

    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("@SUM(A1)") == "'@SUM(A1)"
    csv_bytes = build_library_ledger_csv([{**row, "filename": "=EVIL()"}])
    assert csv_bytes.startswith(b"\xef\xbb\xbf")
    assert b"'=EVIL()" in csv_bytes
    assert "启航智能装备有限公司" in render_key_terms_table_html([row])


def test_w85_http_apis_and_cross_tenant_isolation():
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with (
        patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}),
        tempfile.TemporaryDirectory(prefix="w85-api-", dir=ROOT / ".runtime/tests") as svc_tmp,
    ):
        service = ReviewService(
            Path(svc_tmp) / "reviews",
            llm_runtime_config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w85-api"),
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
            **_sample_review_payload("85000000-0000-4000-8000-000000000001"),
            "input_sha256": "d" * 64,
        }
        facade.repository.save_review(p1, principal)

        # 未生成谈判函前 GET 应返回 404；跨租户 POST/GET 均应返回 404
        assert owner.get(f"/api/review/{p1['review_id']}/negotiation-letter.md").status_code == 404
        assert peer.post(f"/api/review/{p1['review_id']}/negotiation-letter", json={"confirmed_cloud": True}).status_code == 404

        with patch("src.agents.negotiation_letter_llm.generate_negotiation_letter", return_value={
            "status": "success",
            "provider": "deepseek",
            "model": "deepseek-chat",
            "tone": "balanced",
            "tone_label": "专业平和（推荐）",
            "elapsed_seconds": 0.4,
            "subject": "关于采购合同修订沟通",
            "salutation": "您好：",
            "opening": "请核对 P0 必改项。",
            "p0_must_change": [{"title": "违约责任", "original_excerpt": "免责", "requested_change": "改写", "commercial_reason": "对等"}],
            "p1_negotiable": [],
            "p2_additions": [],
            "closing": "谢谢。",
            "full_email_text": "主题：关于采购合同修订沟通",
        }):
            gen_resp = owner.post(f"/api/review/{p1['review_id']}/negotiation-letter", json={"stance": "party_a", "tone": "balanced", "confirmed_cloud": True})
            assert gen_resp.status_code == 200 and "违约责任" in gen_resp.json()["html"]

        md_resp = owner.get(f"/api/review/{p1['review_id']}/negotiation-letter.md")
        docx_resp = owner.get(f"/api/review/{p1['review_id']}/negotiation-letter.docx")
        assert md_resp.status_code == 200 and "关于采购合同修订沟通" in md_resp.text
        assert docx_resp.status_code == 200 and "openxmlformats-officedocument" in docx_resp.headers["content-type"]
        assert peer.get(f"/api/review/{p1['review_id']}/negotiation-letter.md").status_code == 404
        assert peer.get(f"/api/review/{p1['review_id']}/negotiation-letter.docx").status_code == 404

        # 核心商业要素台账与 CSV 导出按身份隔离
        ledger_owner = owner.get("/api/library/ledger")
        assert ledger_owner.status_code == 200 and ledger_owner.json()["count"] == 1
        assert peer.get("/api/library/ledger").json()["count"] == 0
        csv_owner = owner.get("/api/library/ledger.csv")
        assert csv_owner.status_code == 200 and "text/csv" in csv_owner.headers["content-type"]
        assert "启航智能装备有限公司" in csv_owner.content.decode("utf-8-sig")

        owner.close()
        peer.close()
        database.dispose()


def test_w85_ui_mounts_without_shifting_existing_contracts():
    payload = _sample_review_payload()

    class _StubFacade:
        def __init__(self):
            self.service = SimpleNamespace(
                llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None),
                readiness=lambda start_if_needed=True: {"status": "ready", "message": "就绪", "as_of": _today()},
            )

        def latest_review(self, request):
            return payload

        def get_review(self, request, rid, flush_pending=True):
            return payload

        def adoption_history(self, request, rid):
            return {"records": [], "revision": "ok", "skipped_rows": [], "message": "ok"}

    pages = build_workspace(_StubFacade())
    dash_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["dashboard"]].config["components"] if isinstance(c.get("props"), dict)}
    up_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["upload"]].config["components"] if isinstance(c.get("props"), dict)}
    rev_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["review"]].config["components"] if isinstance(c.get("props"), dict)}
    rep_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["report"]].config["components"] if isinstance(c.get("props"), dict)}
    lib_ids = {c["props"].get("elem_id") for c in pages[PAGE_PATHS["auth-library"]].config["components"] if isinstance(c.get("props"), dict)}

    assert "dashboard-key-terms" in dash_ids
    assert "workspace-rag-calibrate" in up_ids
    assert "review-dual-layer-signals" in rev_ids
    assert {"neg-stance", "neg-tone", "neg-counterparty", "neg-generate-btn", "neg-result", "neg-email-copy", "neg-download"}.issubset(rep_ids)
    assert {"ledger-risk-filter", "ledger-refresh-btn", "ledger-table", "ledger-export-links"}.issubset(lib_ids)
