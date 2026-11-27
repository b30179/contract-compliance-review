"""W77 测试：二稿谈判成效对比导出（HTML/DOCX）与本地预处理助手脚本。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import shutil
import sys
import zipfile

from docx import Document
import fitz
import pytest

from scripts import prepare_contract_file
from src.version_diff.revision_report import (
    DIFF_HTML_CSP,
    build_diff_docx,
    build_revision_impact,
    render_diff_html,
    render_revision_impact_html,
)
from src.version_diff.service import compare_texts

ROOT = Path(__file__).resolve().parents[1]


def _sample_comparison_texts() -> tuple[str, str]:
    v1 = (
        "设备采购合同\n"
        "甲方（采购方）：星海科技有限公司\n"
        "乙方（供货方）：远航设备制造有限公司\n"
        "第一条 合同标的与价款\n"
        "甲方采购乙方设备，合同总价款为人民币100万元，分两期付款。\n"
        "第二条 交付期限\n"
        "乙方应于签约后30日内完成交付并经甲方验收。\n"
        "第三条 免责与法律适用\n"
        "无论任何原因，乙方不承担任何赔偿责任。本合同适用《中华人民共和国合同法》。\n"
    )
    v2 = (
        "设备采购合同\n"
        "甲方（采购方）：星海科技有限公司\n"
        "乙方（供货方）：远航设备制造有限公司\n"
        "第一条 合同标的与价款\n"
        "甲方采购乙方设备，合同总价款为人民币100万元，分两期付款。\n"
        "第二条 交付期限与质量标准\n"
        "乙方应于签约后30日内完成交付并经甲方验收，设备须符合国家标准，质保期为24个月，质保期内免费维修。\n"
        "第三条 违约责任与法律适用\n"
        "若乙方逾期交付，应按日承担违约责任及赔偿损失，赔付上限为合同总额的20%。本合同适用《中华人民共和国民法典》。\n"
        "第四条 争议解决\n"
        "因本合同引起的争议，由甲方所在地人民法院诉讼解决。\n"
    )
    return v1, v2


def test_build_revision_impact_text_preview() -> None:
    v1, v2 = _sample_comparison_texts()
    comparison = compare_texts(v1, v2, left_label="一稿.docx", right_label="二稿.docx")

    impact = build_revision_impact(comparison)

    assert impact["rule_source"] == "text_preview"
    assert impact["changed_clause_count"] == (
        impact["counts"]["added"] + impact["counts"]["removed"] + impact["counts"]["modified"]
    )
    assert impact["changed_clause_count"] > 0
    assert "R-ABSOLUTE-EXEMPTION" in impact["resolved_rule_ids"]
    assert "R-OLD-CONTRACT-LAW" in impact["resolved_rule_ids"]
    assert impact["new_rule_ids"] == []
    assert impact["left_risk_score"] == 80
    assert impact["right_risk_score"] is None
    assert impact["risk_score_delta"] is None
    assert "质量标准与质保/售后" in impact["filled_essential_clauses"]
    assert "违约责任与赔付上限" in impact["filled_essential_clauses"]
    assert "争议解决与管辖法院/仲裁" in impact["filled_essential_clauses"]
    assert "解除/终止条件与通知程序" in impact["still_missing_clauses"]
    assert impact["stance_direct_risk_delta"] is None
    assert "消除 2 项红线" in impact["summary"]
    assert "补齐" in impact["summary"]


def test_build_revision_impact_from_saved_reviews() -> None:
    v1, v2 = _sample_comparison_texts()
    comparison = compare_texts(v1, v2, left_label="一稿", right_label="二稿")

    left_review = {
        "rule_result": {
            "scenario": "采购",
            "text": v1,
            "compliance_result": {
                "status": "success",
                "risk_score": 80,
                "findings": [
                    {
                        "clause_index": 0,
                        "matched_rules": [
                            {"rule_id": "R-ABSOLUTE-EXEMPTION", "weight": 80},
                            {"rule_id": "R-DAILY-PENALTY", "weight": 50},
                        ],
                    }
                ],
            },
        },
        "completeness_result": {
            "status": "success",
            "scenario": "采购",
            "items": [
                {"label": "质量标准与质保/售后", "status": "missing"},
                {"label": "违约责任与赔付上限", "status": "missing"},
            ],
            "missing_labels": ["质量标准与质保/售后", "违约责任与赔付上限"],
        },
        "stance_result": {"status": "success", "high_priority_count": 3},
    }
    right_review = {
        "rule_result": {
            "scenario": "采购",
            "text": v2,
            "compliance_result": {
                "status": "success",
                "risk_score": 50,
                "findings": [
                    {
                        "clause_index": 0,
                        "matched_rules": [
                            {"rule_id": "R-DAILY-PENALTY", "weight": 50},
                            {"rule_id": "R-UNILATERAL-DISCRETION", "weight": 50},
                        ],
                    }
                ],
            },
        },
        "completeness_result": {
            "status": "success",
            "scenario": "采购",
            "items": [
                {"label": "质量标准与质保/售后", "status": "present"},
                {"label": "违约责任与赔付上限", "status": "missing"},
            ],
            "missing_labels": ["违约责任与赔付上限"],
        },
        "stance_result": {"status": "success", "high_priority_count": 1},
    }

    impact = build_revision_impact(comparison, left_review=left_review, right_review=right_review)

    assert impact["rule_source"] == "saved_review"
    assert impact["resolved_rule_ids"] == ["R-ABSOLUTE-EXEMPTION"]
    assert impact["new_rule_ids"] == ["R-UNILATERAL-DISCRETION"]
    assert impact["remaining_rule_ids"] == ["R-DAILY-PENALTY"]
    assert impact["risk_score_delta"] == -30
    assert impact["filled_essential_clauses"] == ["质量标准与质保/售后"]
    assert impact["still_missing_clauses"] == ["违约责任与赔付上限"]
    assert impact["stance_direct_risk_delta"] == -2


def test_render_diff_html_csp_and_xss_escaping() -> None:
    xss_left = "第一条 付款\n<script>alert('xss_left')</script> 乙方不承担任何责任。\n"
    xss_right = "第一条 付款\n<img src=x onerror=\"alert(1)\"> 双方协商承担责任。\n"
    comparison = compare_texts(
        xss_left,
        xss_right,
        left_label='一稿"><script>alert(1)</script>',
        right_label="二稿.docx",
    )

    impact = build_revision_impact(comparison)
    card_html = render_revision_impact_html(impact)
    assert 'class="od-revision-impact"' in card_html

    full_html = render_diff_html(comparison)
    assert DIFF_HTML_CSP in full_html
    assert '<meta http-equiv="Content-Security-Policy"' in full_html
    assert 'class="od-revision-impact"' in full_html
    assert "<script>" not in full_html
    assert "<img src=x" not in full_html
    assert "&lt;script&gt;alert(&#x27;xss_left&#x27;)&lt;/script&gt;" in full_html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in full_html


def test_build_diff_docx_structure_and_tables() -> None:
    v1, v2 = _sample_comparison_texts()
    v1_ctrl = v1 + "\x07"
    comparison = compare_texts(v1_ctrl, v2, left_label="一稿", right_label="二稿")

    raw_docx = build_diff_docx(comparison)
    assert isinstance(raw_docx, bytes)
    assert len(raw_docx) > 1000

    with zipfile.ZipFile(BytesIO(raw_docx), "r") as zf:
        names = set(zf.namelist())
        assert "[Content_Types].xml" in names
        assert "word/document.xml" in names

    doc = Document(BytesIO(raw_docx))
    paragraphs_text = "\n".join(p.text for p in doc.paragraphs)
    assert "合同版本对比与二稿谈判成效报告" in paragraphs_text
    assert "二稿谈判成效汇总" in paragraphs_text
    assert "逐条差异对照" in paragraphs_text

    assert len(doc.tables) == 2
    summary_table = doc.tables[0]
    assert summary_table.rows[0].cells[0].text == "评估维度"
    diff_table = doc.tables[1]
    headers = [cell.text for cell in diff_table.rows[0].cells]
    assert headers == ["变更状态", "左侧原文", "右侧原文", "风险变化"]
    assert len(diff_table.rows) >= 2


def _make_multipage_raster_pdf(path: Path, page_count: int = 3) -> int:
    """生成体积较大的多页彩色图文 PDF，便于离线测试真实 JPEG 阶梯压缩。"""
    doc = fitz.open()
    width, height = 600, 800
    # 构造确定性渐变噪点纹理（RGB），PNG/Flate 插入 PDF 后体积较大，JPEG 重渲染可明显缩小
    pixels = bytearray(width * height * 3)
    for y in range(height):
        row_offset = y * width * 3
        for x in range(width):
            idx = row_offset + x * 3
            pixels[idx] = (x * 7 + y * 3) % 256
            pixels[idx + 1] = (x * 5 + y * 11) % 256
            pixels[idx + 2] = (x * 13 + y * 17) % 256

    pix = fitz.Pixmap(fitz.csRGB, width, height, bytes(pixels), False)
    png_bytes = pix.tobytes("png")
    for page_idx in range(page_count):
        page = doc.new_page(width=595, height=842)
        page.insert_image(fitz.Rect(30, 60, 565, 790), stream=png_bytes)
        page.insert_text((40, 40), f"Contract Page {page_idx + 1}")
    doc.save(path, deflate=False)
    doc.close()
    return path.stat().st_size


def test_compress_pdf_under_limit_reduces_size_and_keeps_pages(tmp_path: Path) -> None:
    src = tmp_path / "scanned_contract.pdf"
    dst = tmp_path / "scanned_contract_prepared.pdf"
    before_bytes = _make_multipage_raster_pdf(src, page_count=3)
    src_bytes_snapshot = src.read_bytes()

    # 设定目标上限显著低于原始体积，迫使进入 PyMuPDF 渲染与压缩阶梯
    target_limit = max(30_000, before_bytes // 3)
    result = prepare_contract_file.compress_pdf_under_limit(
        src,
        dst,
        max_bytes=target_limit,
        initial_dpi=150,
        initial_quality=80,
    )

    assert result["ok"] is True
    assert result["under_limit"] is True
    assert result["before_bytes"] == before_bytes
    assert result["after_bytes"] <= target_limit
    assert result["page_count"] == 3
    assert dst.is_file()
    assert src.read_bytes() == src_bytes_snapshot

    with fitz.open(dst) as out_doc:
        assert len(out_doc) == 3


def test_compress_pdf_already_within_limit_and_no_overwrite(tmp_path: Path) -> None:
    src = tmp_path / "small.pdf"
    dst = tmp_path / "small_prepared.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((40, 60), "Small Contract")
    doc.save(src)
    doc.close()

    res = prepare_contract_file.compress_pdf_under_limit(src, dst, max_bytes=1_000_000)
    assert res["ok"] is True
    assert res["within_limit"] is True
    assert res["under_limit"] is True
    assert res["page_count"] == 1
    assert dst.is_file()

    with pytest.raises(ValueError):
        prepare_contract_file.compress_pdf_under_limit(src, src, max_bytes=1_000_000)


def test_doc_extension_exits_gracefully_with_code_2_when_no_converter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    legacy_doc = tmp_path / "legacy_contract.doc"
    legacy_doc.write_bytes(b"mock legacy binary doc")

    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setitem(sys.modules, "win32com", None)
    monkeypatch.setitem(sys.modules, "win32com.client", None)

    exit_code = prepare_contract_file.main(["--input", str(legacy_doc)])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "请使用 Word 或 WPS 打开 `.doc` 并另存为 `.docx` 后上传系统" in captured.err
    assert not (tmp_path / "legacy_contract_prepared.docx").exists()


def test_favicon_and_compare_export_endpoints_with_owner_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    import json
    import secrets
    import tempfile
    from fastapi.testclient import TestClient

    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence import Database, Principal
    from src.services.review import ReviewService
    from src.ui.workspace import render_diff
    from tests.test_w40_index_guard import fixture_law
    from tests.test_w4_persistence import fixture_result

    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CONTRACT_REVIEW_JWT_SECRET", secrets.token_urlsafe(48))

    with tempfile.TemporaryDirectory(prefix="w77-cmp-exp-", dir=parent) as directory:
        service = ReviewService(root=Path(directory))
        service.laws_path.parent.mkdir(parents=True, exist_ok=True)
        service.laws_path.write_text(json.dumps(fixture_law("w77-law"), ensure_ascii=False) + "\n", encoding="utf-8")
        assert service.prepare_index()["status"] == "ready"

        db = Database.for_sqlite_fixture(":memory:")
        db.migrate()
        migrate_auth_v2(db)
        app = create_workspace_app(service, database=db, with_ui=False, prepare=False)
        try:
            with TestClient(app) as owner, TestClient(app) as peer:
                assert owner.get("/favicon.ico").status_code == 200
                assert "image/svg+xml" in owner.get("/favicon.ico").headers["content-type"]

                assert owner.post("/api/auth/register", json={"email": "w77o@example.invalid", "password": "Owner-Password-77!"}).status_code in (200, 201)
                assert peer.post("/api/auth/register", json={"email": "w77p@example.invalid", "password": "Peer-Password-77!"}).status_code in (200, 201)
                actor = Principal("user", owner.get("/api/auth/me").json()["id"])
                repo = app.state.workspace.repository

                left = fixture_result("第一条 付款\n在任何情况下，甲方不承担任何责任。".encode())
                right = fixture_result("第一条 付款\n双方按约分期支付款项。\n第二条 争议解决\n由合同履行地法院管辖。".encode())
                cid = repo.save_review(left, actor)["id"]
                repo.save_review(right, actor, cid)
                lid, rid = left["review_id"], right["review_id"]

                cmp_resp = owner.post("/api/compare", json={"left_id": lid, "right_id": rid})
                assert cmp_resp.status_code == 200
                ui_html = render_diff(cmp_resp.json())
                assert "od-revision-impact" in ui_html
                assert "/api/compare/export.html" in ui_html
                assert "/api/compare/export.docx" in ui_html

                h_resp = owner.get("/api/compare/export.html", params={"left_id": lid, "right_id": rid})
                assert h_resp.status_code == 200
                assert h_resp.headers["content-security-policy"] == DIFF_HTML_CSP
                assert "二稿" in h_resp.text

                d_resp = owner.get("/api/compare/export.docx", params={"left_id": lid, "right_id": rid})
                assert d_resp.status_code == 200
                assert "wordprocessingml.document" in d_resp.headers["content-type"]
                with zipfile.ZipFile(BytesIO(d_resp.content), "r") as zf:
                    assert "word/document.xml" in zf.namelist()

                assert peer.get("/api/compare/export.html", params={"left_id": lid, "right_id": rid}).status_code == 404
                assert peer.get("/api/compare/export.docx", params={"left_id": lid, "right_id": rid}).status_code == 404
        finally:
            db.dispose()
