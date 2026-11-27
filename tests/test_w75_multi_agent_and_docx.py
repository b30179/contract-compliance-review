"""W75 测试：必备条款缺失专家、我方立场专家、多专家并行 DAG、带批注 Word 导出与协作看板。"""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import secrets
from threading import Barrier
import tempfile
from unittest.mock import patch
from xml.etree import ElementTree as ET
import zipfile

from docx import Document
from fastapi.testclient import TestClient
import pytest

from src.agents.completeness_auditor import SCENARIO_CHECKLISTS, audit_completeness
from src.agents.stance_auditor import audit_stance, extract_named_parties, normalize_stance
from src.agents.supervisor import build_graph, run_specialist_collaboration
from src.api.workspace import create_workspace_app
from src.auth.security import migrate_auth_v2
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.docx_export import build_annotated_docx
from src.services.review import ReviewService
from src.ui.collaboration_viz import render_collaboration_topology, render_completeness_and_stance_panel
from tests.test_w40_index_guard import fixture_law


_CONTRACT_TEXT = "\n".join([
    "设备销售合同",
    "出卖人（甲方）：华星智能设备有限公司",
    "买受人（乙方）：远景科技股份有限公司",
    "第一条 价款与支付：合同价款 100000 元，乙方分期支付至甲方账户，甲方开具发票。",
    "第二条 免责条款：在任何情况下，甲方不承担任何赔偿责任。",
    "第三条 解释权：本合同最终解释权归甲方所有，甲方有权随时解除本合同。",
    "第四条 违约责任：乙方逾期付款的，每日按合同总金额的 0.5% 向甲方支付违约金。",
])


def test_completeness_auditor_detects_present_and_missing_across_scenarios():
    assert set(SCENARIO_CHECKLISTS) >= {
        "销售", "采购", "服务", "雇佣", "合作", "租赁",
        "建设工程", "承揽", "技术开发", "委托代理", "运输物流", "物业服务", "借款融资", "通用",
    }
    sales = audit_completeness(_CONTRACT_TEXT, "销售")
    assert sales["status"] == "success"
    assert sales["present_count"] >= 2
    assert "争议解决与管辖法院/仲裁" in sales["missing_labels"]
    assert "交付与验收标准/期限" in sales["missing_labels"]

    tech = audit_completeness("第一条 技术开发内容\n开发智能识别系统，保密期限三年。", "技术开发")
    assert tech["scenario"] == "技术开发"
    assert "知识产权与既有成果归属" in tech["missing_labels"]

    skipped = audit_completeness("   ", "租赁")
    assert skipped["status"] == "skipped"


def test_stance_auditor_switches_focus_and_flags_breach_asymmetry():
    parties = extract_named_parties(_CONTRACT_TEXT)
    assert parties["party_a_name"] == "华星智能设备有限公司"
    assert parties["party_b_name"] == "远景科技股份有限公司"

    findings = [
        {"clause_index": 4, "risk_level": "高", "text": "在任何情况下，甲方不承担任何赔偿责任。",
         "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}]},
        {"clause_index": 5, "risk_level": "中", "text": "本合同最终解释权归甲方所有，甲方有权随时解除本合同。",
         "matched_rules": [{"rule_id": "R-UNILATERAL-DISCRETION"}]},
    ]
    res_b = audit_stance(_CONTRACT_TEXT, findings, stance="party_b")
    res_a = audit_stance(_CONTRACT_TEXT, findings, stance="party_a")
    assert res_b["high_priority_count"] == 2
    assert all(row["impact"] == "direct_risk" for row in res_b["focused_findings"])
    assert res_a["high_priority_count"] == 0
    assert all(row["impact"] == "counterparty_side" for row in res_a["focused_findings"])
    assert len(res_b["asymmetry_alerts"]) == 1
    assert "乙方" in res_b["asymmetry_alerts"][0]["detail"]

    with pytest.raises(ValueError):
        normalize_stance("unknown_role")


def test_multi_specialist_dag_runs_three_branches_in_parallel_and_isolates_failure():
    barrier = Barrier(3, timeout=5)

    def parallel_extract(state):
        barrier.wait()
        clauses = [{"text": state["text"], "clause_type": "通用", "start_offset": 0,
                    "end_offset": len(state["text"]), "confidence": 0.9}]
        return {"clauses": clauses, "extraction_result": {"status": "success", "clauses": clauses,
                "message": "ok"}, "events": ["clause_extractor"]}

    def parallel_route(*args, **kwargs):
        barrier.wait()
        return {"label": "销售", "method": "override", "confidence": 1.0,
                "evidence": [], "reason": "manual", "policy": {}}

    def parallel_completeness(state):
        barrier.wait()
        return {"completeness_result": audit_completeness(state["text"], "销售"),
                "events": ["completeness_auditor"]}

    def ok_checker(state):
        findings = [{**c, "risk_level": "高", "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                     "candidates": [], "opinion": "待核对"} for c in state["clauses"]]
        return {"compliance_result": {"status": "success", "findings": findings, "risk_score": 80,
                "risk_score_scale": "rule_priority_max_v1", "law_ref": [], "message": "ok"},
                "events": ["compliance_checker"]}

    with patch("src.agents.supervisor.clause_extractor", parallel_extract), \
         patch("src.agents.supervisor.classify_scenario", parallel_route), \
         patch("src.agents.supervisor.completeness_auditor", parallel_completeness), \
         patch("src.agents.supervisor.compliance_checker", ok_checker):
        result = build_graph("rule_based", orchestration="multi_specialist").invoke({
            "text": _CONTRACT_TEXT, "contract_id": "w75-dag", "scenario_override": "销售", "stance": "party_b",
        })
    assert result["orchestration"] == "multi_specialist"
    assert result["errors"] == []
    assert result["stance_result"]["status"] == "success"
    assert len(result["collaboration_summary"]["specialists"]) == 6

    def broken_completeness(_state):
        raise RuntimeError("completeness fault")

    with patch("src.agents.supervisor.clause_extractor", parallel_extract), \
         patch("src.agents.supervisor.classify_scenario", parallel_route), \
         patch("src.agents.supervisor.completeness_auditor", broken_completeness), \
         patch("src.agents.supervisor.compliance_checker", ok_checker):
        barrier_2 = Barrier(2, timeout=5)
        with patch.object(barrier, "wait", side_effect=barrier_2.wait):
            degraded = build_graph("rule_based", orchestration="multi_specialist").invoke({
                "text": _CONTRACT_TEXT, "contract_id": "w75-deg", "scenario_override": "销售", "stance": "party_b",
            })
    assert degraded["completeness_result"]["status"] == "error"
    assert degraded["compliance_result"]["status"] == "success"
    assert degraded["stance_result"]["status"] == "success"
    assert "completeness fault" in degraded["report_result"]["markdown"]
    assert degraded["collaboration_summary"]["cross_check"]["isolated_stage_errors"] == 1


def test_annotated_docx_injects_valid_ooxml_comments_on_docx_and_fallback_txt():
    doc = Document()
    for line in _CONTRACT_TEXT.splitlines():
        doc.add_paragraph(line)
    buf = BytesIO()
    doc.save(buf)
    original_bytes = buf.getvalue()

    findings = [
        {"clause_index": 4, "risk_level": "高", "text": "在任何情况下，甲方不承担任何赔偿责任。",
         "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}], "opinion": "免责条款待确认"},
        {"clause_index": 6, "risk_level": "中", "text": "乙方逾期付款的，每日按合同总金额的 0.5% 向甲方支付违约金。",
         "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}], "opinion": "日违约金待核对"},
    ]
    sample_result = {
        "filename": "test.docx",
        "rule_result": {
            "text": _CONTRACT_TEXT,
            "scenario": "销售",
            "extraction_result": {"clauses": [{"text": f["text"]} for f in findings]},
            "compliance_result": {"risk_score": 80, "findings": findings},
        },
        "completeness_result": audit_completeness(_CONTRACT_TEXT, "销售"),
        "stance_result": audit_stance(_CONTRACT_TEXT, findings, stance="party_b"),
    }
    annotated = build_annotated_docx(
        sample_result,
        source_docx_bytes=original_bytes,
        finding_reviews=[{"clause_index": 4, "note": "要求删除绝对免责表述"}],
    )
    assert annotated != original_bytes
    with zipfile.ZipFile(BytesIO(annotated), "r") as zf:
        names = set(zf.namelist())
        assert "word/comments.xml" in names
        comments_xml = zf.read("word/comments.xml").decode("utf-8")
        assert "要求删除绝对免责表述" in comments_xml
        assert "R-ABSOLUTE-EXEMPTION" in comments_xml
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "commentRangeStart" in doc_xml
        assert "commentReference" in doc_xml
        ct_xml = zf.read("[Content_Types].xml").decode("utf-8")
        assert "/word/comments.xml" in ct_xml
        rels_xml = zf.read("word/_rels/document.xml.rels").decode("utf-8")
        assert "comments" in rels_xml

    fallback_docx = build_annotated_docx(sample_result, source_docx_bytes=None)
    with zipfile.ZipFile(BytesIO(fallback_docx), "r") as zf:
        assert "word/comments.xml" in zf.namelist()
        ET.fromstring(zf.read("word/comments.xml"))


def test_api_review_stance_docx_export_archive_and_ui_mounting(monkeypatch):
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTRACT_REVIEW_JWT_SECRET", secrets.token_urlsafe(48))
    doc = Document()
    for line in _CONTRACT_TEXT.splitlines():
        doc.add_paragraph(line)
    buf = BytesIO()
    doc.save(buf)

    with tempfile.TemporaryDirectory(prefix="w75-api-", dir=parent) as directory:
        service = ReviewService(root=Path(directory))
        service.laws_path.parent.mkdir(parents=True, exist_ok=True)
        service.laws_path.write_text(json.dumps(fixture_law("w75-law-1"), ensure_ascii=False) + "\n", encoding="utf-8")
        assert service.prepare_index()["status"] == "ready"

        db = Database.for_sqlite_fixture(":memory:")
        db.migrate()
        migrate_auth_v2(db)
        app = create_workspace_app(service, database=db, with_ui=True, prepare=False)
        try:
            with TestClient(app) as owner, TestClient(app) as peer:
                assert owner.post("/api/auth/register", json={"email": "w75owner@example.invalid", "password": "Owner-Password-99!"}).status_code in (200, 201)
                assert peer.post("/api/auth/register", json={"email": "w75peer@example.invalid", "password": "Peer-Password-99!"}).status_code in (200, 201)

                bad = owner.post("/api/review", files={"file": ("bad.txt", _CONTRACT_TEXT.encode())},
                                 data={"mode": "rule_based", "stance": "invalid_role"})
                assert bad.status_code == 422

                ok = owner.post("/api/review", files={"file": ("sales.docx", buf.getvalue())},
                                data={"mode": "rule_based", "stance": "party_b"})
                assert ok.status_code == 200, ok.text
                payload = ok.json()
                rid = payload["review_id"]
                assert payload["stance"] == "party_b"
                assert payload["completeness_result"]["status"] == "success"
                assert payload["stance_result"]["stance"] == "party_b"
                assert payload["collaboration_summary"]["cross_check"]["missing_essential_clauses"] >= 1

                docx_resp = owner.get(f"/api/review/{rid}/report.docx")
                assert docx_resp.status_code == 200
                assert "wordprocessingml.document" in docx_resp.headers["content-type"]
                with zipfile.ZipFile(BytesIO(docx_resp.content), "r") as zf:
                    assert "word/comments.xml" in zf.namelist()
                assert peer.get(f"/api/review/{rid}/report.docx").status_code == 404

                cid = owner.get("/api/contracts").json()["items"][0]["id"]
                assert owner.delete(f"/api/contracts/{cid}?confirmed=true").status_code == 200
                assert owner.get(f"/api/review/{rid}/report.docx").status_code == 404
                arch = owner.get(f"/api/review/{rid}/report.docx?archived=true")
                assert arch.status_code == 200
                with zipfile.ZipFile(BytesIO(arch.content), "r") as zf:
                    assert "word/comments.xml" in zf.namelist()
                assert peer.get(f"/api/review/{rid}/report.docx?archived=true").status_code == 404
        finally:
            db.dispose()


def test_collaboration_viz_escapes_html_and_renders_svg_and_checklist():
    xss_payload = {
        "filename": "<script>alert(1)</script>.docx",
        "stance": "party_b",
        "rule_result": {
            "text": _CONTRACT_TEXT,
            "scenario": "销售",
            "extraction_result": {"status": "success", "clauses": [{"text": "第一条"}]},
            "compliance_result": {"status": "success", "findings": [], "risk_score": None},
            "report_result": {"status": "success", "markdown": "ok"},
        },
        **run_specialist_collaboration({
            "text": _CONTRACT_TEXT,
            "scenario": "销售",
            "extraction_result": {"status": "success", "clauses": [{"text": "第一条"}]},
            "compliance_result": {"status": "success", "findings": [], "risk_score": None},
            "report_result": {"status": "success", "markdown": "ok"},
        }, stance="party_b"),
    }
    topo = render_collaboration_topology(xss_payload)
    panel = render_completeness_and_stance_panel(xss_payload)
    assert "<svg" in topo and "条款抽取专家" in topo and "立场对等专家" in topo
    assert "必备条款完备性检查" in panel and "我方为乙方" in panel
    assert "<script>" not in topo and "<script>" not in panel
