"""W81 测试：采集器暂停开关、勾选定制批注 & 一键修订二稿 Word 导出、版本对比大模型商业解读与界面交互。"""
from __future__ import annotations

from io import BytesIO
import hashlib
import json
from pathlib import Path
import secrets
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
import zipfile

from docx import Document
from fastapi.testclient import TestClient
import httpx
import pytest

from scripts import w12_contract_collector as collector
from src.agents.revision_llm import analyze_revision_business_impact, render_revision_llm_html
from src.api.workspace import create_workspace_app
from src.persistence import Database
from src.persistence.models import Contract, Review
from src.runtime import ROOT
from src.services.docx_export import build_annotated_docx, build_revised_docx
from src.services.llm_engine import LLMRuntimeConfig
from src.services.review import ReviewService
from src.ui.workspace import PAGE_PATHS, build_workspace
from src.version_diff.service import compare_texts


def _sample_result_for_docx() -> tuple[dict, bytes]:
    doc = Document()
    doc.add_heading("产品销售合同", level=1)
    p1 = "第一条 标的与价款：甲方向乙方销售工业传感器 100 台。"
    p2 = "第三条 免责约定：在任何情况下，甲方均不承担任何责任。"
    p3 = "第五条 违约责任：乙方逾期付款的，每日按照合同总金额的 0.5% 支付违约金。"
    for p in (p1, p2, p3):
        doc.add_paragraph(p)
    buf = BytesIO()
    doc.save(buf)
    src_bytes = buf.getvalue()

    full_text = "\n".join(["产品销售合同", p1, p2, p3])
    clauses = [
        {"text": p1, "start_offset": full_text.index(p1), "end_offset": full_text.index(p1) + len(p1)},
        {"text": p2, "start_offset": full_text.index(p2), "end_offset": full_text.index(p2) + len(p2)},
        {"text": p3, "start_offset": full_text.index(p3), "end_offset": full_text.index(p3) + len(p3)},
    ]
    result = {
        "review_id": "81818181-8181-4181-8181-818181818181",
        "filename": "sales.docx",
        "input_sha256": hashlib.sha256(src_bytes).hexdigest(),
        "created_at_utc": "2026-11-28T10:00:00+00:00",
        "mode": "llm_assisted",
        "stance": "party_b",
        "rule_result": {
            "text": full_text,
            "scenario": "销售",
            "clauses": clauses,
            "extraction_result": {"status": "success", "clauses": clauses},
            "compliance_result": {"status": "success", "risk_score": 80, "findings": [
                {"clause_index": 1, "risk_level": "高", "clause_type": "违约责任", "text": p2,
                 "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}], "opinion": "绝对免责风险。"},
                {"clause_index": 2, "risk_level": "中", "clause_type": "违约责任", "text": p3,
                 "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}], "opinion": "日违约金偏高。"},
            ]},
            "report_result": {"status": "success", "markdown": "# 报告"},
        },
        "completeness_result": {"missing_labels": []},
        "stance_result": {"stance": "party_b", "stance_label": "我方为乙方", "focused_findings": [], "asymmetry_alerts": []},
        "custom_rules_result": {"matches": []},
        "critic_result": {"flags": []},
        "llm_multi_agent": {
            "enabled": True,
            "status": "success",
            "provider": "deepseek",
            "model": "deepseek-chat",
            "semantic_findings": [],
            "rewrites": [
                {
                    "clause_index": 1,
                    "target_label": "免责条款对等修订",
                    "original_excerpt": "在任何情况下，甲方均不承担任何责任。",
                    "proposed_clause": "第三条 免责约定：除法定不可抗力外，任一方违约均应赔偿对方直接损失。",
                    "rationale": "平衡双方免责与违约赔偿。",
                    "fallback_compromise": "赔偿上限不少于合同总价 100%。",
                },
                {
                    "clause_index": 2,
                    "target_label": "违约金比例下调",
                    "original_excerpt": "每日按照合同总金额的 0.5% 支付违约金。",
                    "proposed_clause": "第五条 违约责任：乙方逾期付款的，每日按逾期未付款金额的 0.05% 支付违约金。",
                    "rationale": "降低过高违约金倍率。",
                    "fallback_compromise": "违约金累计不超过未付金额的 10%。",
                },
                {
                    "clause_index": None,
                    "target_label": "补充争议解决条款",
                    "original_excerpt": "",
                    "proposed_clause": "第六条 争议解决：因本合同引起的争议，由被告住所地人民法院管辖。",
                    "rationale": "补全缺失的争议管辖条款。",
                    "fallback_compromise": "或提交中国国际经济贸易仲裁委员会仲裁。",
                },
            ],
        },
    }
    return result, src_bytes


def test_collector_is_paused_by_default_while_preserving_dry_run_and_force(capsys, tmp_path):
    with patch.object(sys, "argv", ["collector"]), \
            patch.object(collector, "cninfo_candidates", side_effect=AssertionError("paused collector must not crawl")):
        assert collector.main() == 0
    out = json.loads(capsys.readouterr().out.strip())
    assert out["status"] == "PAUSED"
    assert collector.COLLECTOR_PAUSED is True

    # --force 应允许绕过默认暂停（此处 mock 掉实际抓取函数避免发外网）
    work_dir = tmp_path / "work-out"
    state_file = tmp_path / "state.json"
    state_file.write_text(json.dumps({"known": {}, "runs": []}), encoding="utf-8")
    ev_dir = tmp_path / "ev-out"
    with patch.object(sys, "argv", [
        "collector", "--force", "--sources", "legacy", "--no-notify",
        "--work-dir", str(work_dir), "--state-file", str(state_file), "--evidence-dir", str(ev_dir),
    ]), patch.object(collector, "ROOT", tmp_path / "repo"), \
            patch.object(collector, "cninfo_candidates", return_value=[]) as crawled:
        assert collector.main() == 0
    assert crawled.call_count == 1
    assert (ev_dir / "checks.json").is_file()


def test_selective_annotated_and_revised_docx_export():
    result, src_bytes = _sample_result_for_docx()

    full_ann = build_annotated_docx(result, source_docx_bytes=src_bytes)
    only_first_ann = build_annotated_docx(result, source_docx_bytes=src_bytes, selected_rewrite_indices=[0])
    none_ann = build_annotated_docx(result, source_docx_bytes=src_bytes, selected_rewrite_indices=[])

    def _comment_texts(raw: bytes) -> list[str]:
        with zipfile.ZipFile(BytesIO(raw), "r") as zf:
            root = ET.fromstring(zf.read("word/comments.xml"))
            return ["".join(t.text or "" for t in c.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
                    for c in root.findall("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}comment")]

    assert len(_comment_texts(full_ann)) > len(_comment_texts(only_first_ann)) > len(_comment_texts(none_ann))
    first_joined = "\n".join(_comment_texts(only_first_ann))
    assert "免责条款对等修订" in first_joined
    assert "违约金比例下调" not in first_joined
    assert "已按人工勾选纳入 1/3 项" in first_joined

    # 一键生成修订二稿（选中第 0 条替换原文 + 第 2 条文末补充 + 含控制字符测试清洗）
    result["llm_multi_agent"]["rewrites"][2]["proposed_clause"] += "\x07"
    revised_bytes = build_revised_docx(result, source_docx_bytes=src_bytes, selected_rewrite_indices=[0, 2])
    rev_doc = Document(BytesIO(revised_bytes))
    full_para_text = "\n".join(p.text for p in rev_doc.paragraphs)
    assert "除法定不可抗力外，任一方违约均应赔偿对方直接损失。" in full_para_text
    assert "在任何情况下，甲方均不承担任何责任。" not in full_para_text
    assert "每日按照合同总金额的 0.5% 支付违约金。" in full_para_text  # 未勾选的第 1 条应完整保留原文
    assert "【补充条款】补充争议解决条款" in full_para_text
    assert "由被告住所地人民法院管辖。" in full_para_text
    assert "已应用修订对照表" in full_para_text
    assert rev_doc.tables and rev_doc.tables[0].rows[0].cells[0].text == "修订条款与方式"


def test_revision_llm_business_analysis_guardrails_and_rendering():
    left_txt = "第一条 价款：总价款人民币 500000 元。\n第二条 交付：2026年12月20日前交付。\n第三条 责任：乙方不承担任何赔偿责任。"
    right_txt = "第一条 价款：总价款调整为人民币 480000 元。\n第二条 交付：2026年12月25日前交付。\n第三条 责任：若因供方违约造成损失，承担赔偿责任但新增最终解释权归乙方。"
    comp = compare_texts(left_txt, right_txt, left_label="v1.docx", right_label="v2.docx")

    disabled = analyze_revision_business_impact(comp, config=LLMRuntimeConfig(enabled=False, api_key=None))
    assert disabled["status"] == "disabled"
    assert "未开启云端大模型" in render_revision_llm_html(disabled)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "overall_verdict": "二稿价款让步 2 万元且交期推迟 5 天，该条款必然违法需删除。<script>x</script>",
                "wins_for_us": [
                    {"title": "删除绝对免责", "before_excerpt": "乙方不承担任何赔偿责任。", "after_excerpt": "承担赔偿责任", "impact": "恢复基础违约救济"},
                    {"title": "幻觉编造条款", "before_excerpt": "合同里不存在的一段伪造原文", "after_excerpt": "承担赔偿责任", "impact": "应被拦截"},
                ],
                "commercial_concessions": [
                    {"title": "价款与交期让步", "before_excerpt": "总价款人民币 500000 元。", "after_excerpt": "总价款调整为人民币 480000 元。", "concession_analysis": "总价下降 2 万元，交付延后 5 天。", "risk_level": "中"},
                ],
                "new_hidden_risks": [
                    {"title": "新增单方最终解释权", "after_excerpt": "新增最终解释权归乙方。", "analysis": "绝对违法且不利。", "risk_level": "高"},
                ],
                "next_round_talking_points": ["要求删去最终解释权归乙方表述。"],
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 300, "completion_tokens": 120, "total_tokens": 420},
        })

    res = analyze_revision_business_impact(
        comp,
        stance="party_a",
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w81-test"),
        transport=httpx.MockTransport(handler),
    )
    assert res["status"] == "success"
    assert res["guardrail_audit"]["rejected_count"] == 1
    assert res["guardrail_audit"]["verified_items"] == 3
    assert res["guardrail_audit"]["softened_overreaches_count"] >= 2
    assert "必然违法" not in res["overall_verdict"]
    assert "幻觉编造条款" not in json.dumps(res, ensure_ascii=False)

    html = render_revision_llm_html(res)
    assert "<script>" not in html and "&lt;script&gt;x&lt;/script&gt;" in html
    assert "大模型二稿谈判损益与新陷阱解读" in html
    assert "价款与交期让步" in html


def test_http_api_selective_docx_and_compare_llm_with_isolation():
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w81-api-", dir=parent) as tmp_dir, \
            patch.dict("os.environ", {"CONTRACT_REVIEW_JWT_SECRET": secrets.token_urlsafe(48)}):
        service = ReviewService(
            Path(tmp_dir),
            llm_runtime_config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w81-api"),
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

        result, _ = _sample_result_for_docx()
        rid = result["review_id"]
        contract = facade.repository.save_review(result, principal)
        cid = contract["id"]

        # 第二份版本用于版本对比 API 测试
        v2 = {
            **result,
            "review_id": "82828282-8282-4282-8282-828282828282",
            "filename": "sales_v2.docx",
            "input_sha256": hashlib.sha256(b"sales_v2_bytes").hexdigest(),
            "created_at_utc": "2026-11-28T10:05:00+00:00",
            "rule_result": {
                **result["rule_result"],
                "text": result["rule_result"]["text"].replace("100 台", "120 台").replace("在任何情况下，甲方均不承担任何责任。", "甲乙双方按各自过错承担直接损失。"),
            },
        }
        facade.repository.save_review(v2, principal, contract_id=cid)

        r_rev = owner.get(f"/api/review/{rid}/report.docx", params={"variant": "revised", "selected_rewrites": "0"})
        assert r_rev.status_code == 200
        assert "revised.docx" in r_rev.headers["content-disposition"]
        assert "除法定不可抗力外" in "\n".join(p.text for p in Document(BytesIO(r_rev.content)).paragraphs)

        assert owner.get(f"/api/review/{rid}/report.docx", params={"variant": "bad"}).status_code == 422
        assert owner.get(f"/api/review/{rid}/report.docx", params={"selected_rewrites": "abc"}).status_code == 422
        assert peer.get(f"/api/review/{rid}/report.docx", params={"variant": "revised"}).status_code == 404

        mocked_analysis = {
            "enabled": True, "status": "success", "provider": "deepseek", "model": "deepseek-chat",
            "stance": "party_a", "stance_label": "我方为甲方", "elapsed_seconds": 1.2,
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            "overall_verdict": "数量由 100 台调整为 120 台并消除免责。",
            "wins_for_us": [], "commercial_concessions": [], "new_hidden_risks": [], "next_round_talking_points": [],
            "guardrail_audit": {"total_raw_items": 0, "verified_items": 0, "rejected_count": 0, "softened_overreaches_count": 0, "grounding_pass_rate": 1.0},
        }
        with patch("src.agents.revision_llm.analyze_revision_business_impact", return_value=mocked_analysis) as mocked_fn:
            cmp_res = owner.post("/api/compare/llm-analysis", json={"left_id": rid, "right_id": v2["review_id"], "stance": "party_a", "confirmed_cloud": True})
            assert cmp_res.status_code == 200
            assert cmp_res.json()["overall_verdict"] == mocked_analysis["overall_verdict"]
            assert mocked_fn.call_count == 1
        assert peer.post("/api/compare/llm-analysis", json={"left_id": rid, "right_id": v2["review_id"], "confirmed_cloud": True}).status_code == 404

        owner.close()
        peer.close()
        database.dispose()


def test_ui_mounts_w81_controls_without_shifting_load_report_indices():
    result, _ = _sample_result_for_docx()

    class _StubFacade:
        def __init__(self):
            self.service = SimpleNamespace(
                llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None),
                readiness=lambda start_if_needed=True: {"status": "ready", "message": "就绪", "as_of": "2026-11-28"},
            )

        def latest_review(self, request):
            return result

        def get_review(self, request, rid):
            return result

        def adoption_history(self, request, rid):
            return {"records": [], "revision": "ok", "skipped_rows": [], "message": "ok"}

    pages = build_workspace(_StubFacade())
    rep_page = pages[PAGE_PATHS["report"]]
    diff_page = pages[PAGE_PATHS["version-diff"]]
    rep_ids = {c["props"].get("elem_id") for c in rep_page.config["components"] if isinstance(c.get("props"), dict)}
    diff_ids = {c["props"].get("elem_id") for c in diff_page.config["components"] if isinstance(c.get("props"), dict)}
    assert "report-rewrite-selector" in rep_ids
    assert {"diff-llm-stance", "diff-llm-analyze", "diff-llm-result"}.issubset(diff_ids)

    load_ma = next(fn.fn for fn in rep_page.fns.values() if fn.fn.__name__ == "load_multi_agent")
    _, _, selector_update = load_ma(SimpleNamespace(query_params={}))
    assert selector_update.constructor_args["visible"] is True
    assert len(selector_update.constructor_args["choices"]) == 3
    assert selector_update.constructor_args["value"] == ["0", "1", "2"]

    export_fn = next(fn.fn for fn in rep_page.fns.values() if fn.fn.__name__ == "export_report")
    dl_html = export_fn(result["review_id"], True, ["0", "2"], SimpleNamespace(query_params={}))
    assert "variant=annotated" in dl_html and "variant=revised" in dl_html
    assert "selected_rewrites=0%2C2" in dl_html
