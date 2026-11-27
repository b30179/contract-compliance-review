"""W77 本机 OCR 全链路脚本辅助函数与参数解析烟雾测试（不启动真实 OCR 模型）。"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import zipfile

from docx import Document

from scripts.w77_ocr_real_scan_e2e import (
    DEFAULT_SCAN_DIR,
    discover_scan_pdfs,
    parse_args,
    validate_annotated_docx_bytes,
    validate_png_bytes,
)
from src.services.docx_export import build_annotated_docx


def test_discover_scan_pdfs_filters_and_sorts(tmp_path: Path) -> None:
    """仅返回目录下按文件名排序的普通 .pdf 文件，跳过缺失路径、子目录与非 PDF 文件。"""
    assert discover_scan_pdfs(tmp_path / "missing-dir") == []

    plain_file = tmp_path / "single.pdf"
    plain_file.write_bytes(b"%PDF-1.4\n")
    assert discover_scan_pdfs(plain_file) == []

    scan_dir = tmp_path / "scans"
    scan_dir.mkdir()
    (scan_dir / "b_scan.pdf").write_bytes(b"%PDF-1.4\n")
    (scan_dir / "a_scan.PDF").write_bytes(b"%PDF-1.4\n")
    (scan_dir / "readme.txt").write_text("not a pdf", encoding="utf-8")
    (scan_dir / "preview.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (scan_dir / "dir_named.pdf").mkdir()

    found = discover_scan_pdfs(scan_dir)
    assert [path.name for path in found] == ["a_scan.PDF", "b_scan.pdf"]


def test_validate_png_bytes() -> None:
    """校验 PNG 魔数签名与最小长度阈值（> 100 字节）。"""
    valid_png = b"\x89PNG\r\n\x1a\n" + b"A" * 120
    assert validate_png_bytes(valid_png) is True

    too_short_exact_100 = b"\x89PNG\r\n\x1a\n" + b"A" * 92
    assert len(too_short_exact_100) == 100
    assert validate_png_bytes(too_short_exact_100) is False

    wrong_header = b"NOTAPNG!" + b"A" * 120
    assert validate_png_bytes(wrong_header) is False
    assert validate_png_bytes(b"") is False


def test_validate_annotated_docx_bytes() -> None:
    """核验带批注 .docx 含合法 word/comments.xml、word/document.xml 与表格结构。"""
    sample_result = {
        "filename": "w77-smoke.pdf",
        "stance": "party_b",
        "rule_result": {
            "scenario": "买卖合同",
            "text": "第一条 免责条款\n乙方在任何情况下概不承担任何责任。",
            "extraction_result": {
                "clauses": [
                    {
                        "text": "第一条 免责条款\n乙方在任何情况下概不承担任何责任。",
                        "start_offset": 0,
                        "end_offset": 30,
                    }
                ]
            },
            "compliance_result": {
                "risk_score": 0.9,
                "findings": [
                    {
                        "clause_index": 0,
                        "risk_level": "高",
                        "text": "第一条 免责条款\n乙方在任何情况下概不承担任何责任。",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "建议删除绝对免责表述，待人工确认。",
                    }
                ],
            },
        },
        "completeness_result": {"missing_labels": []},
        "stance_result": {"stance_label": "买受方/乙方", "asymmetry_alerts": [], "focused_findings": []},
        "custom_rules_result": {"matches": []},
        "critic_result": {"flags": []},
    }
    annotated_bytes = build_annotated_docx(sample_result)
    annotated_report = validate_annotated_docx_bytes(annotated_bytes)
    assert annotated_report["valid"] is True
    assert annotated_report["has_comments_xml"] is True
    assert annotated_report["has_document_xml"] is True
    assert annotated_report["comment_count"] >= 2
    assert annotated_report["has_table"] is True

    # 普通 .docx 缺少 word/comments.xml
    plain_doc = Document()
    plain_doc.add_paragraph("普通段落")
    plain_buf = BytesIO()
    plain_doc.save(plain_buf)
    plain_report = validate_annotated_docx_bytes(plain_buf.getvalue())
    assert plain_report == {
        "valid": False,
        "has_comments_xml": False,
        "has_document_xml": True,
        "comment_count": 0,
        "has_table": False,
    }

    # 含空 comments.xml 的压缩包应判定 valid=False
    empty_comments_buf = BytesIO()
    with zipfile.ZipFile(empty_comments_buf, "w") as zout:
        zout.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p/></w:body></w:document>',
        )
        zout.writestr(
            "word/comments.xml",
            '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>',
        )
    empty_comments_report = validate_annotated_docx_bytes(empty_comments_buf.getvalue())
    assert empty_comments_report["valid"] is False
    assert empty_comments_report["has_comments_xml"] is True
    assert empty_comments_report["has_document_xml"] is True
    assert empty_comments_report["comment_count"] == 0

    # 损坏的字节流应安全兜底返回无效结果
    invalid_report = validate_annotated_docx_bytes(b"not-a-zip-archive")
    assert invalid_report["valid"] is False
    assert invalid_report["has_comments_xml"] is False
    assert invalid_report["has_document_xml"] is False


def test_parse_args_defaults_and_overrides() -> None:
    """核验 parse_args 默认参数值与显式覆盖参数值。"""
    default_args = parse_args([])
    assert default_args.scan_dir == DEFAULT_SCAN_DIR
    assert default_args.out is None
    assert default_args.sample_docx_dir is None
    assert default_args.ocr_timeout == 320

    custom_args = parse_args(
        [
            "--scan-dir",
            "tmp/scans",
            "--out",
            "docs/reports/evidence/W77/receipt.json",
            "--sample-docx-dir",
            "tmp/samples",
            "--ocr-timeout",
            "180",
        ]
    )
    assert custom_args.scan_dir == Path("tmp/scans")
    assert custom_args.out == Path("docs/reports/evidence/W77/receipt.json")
    assert custom_args.sample_docx_dir == Path("tmp/samples")
    assert custom_args.ocr_timeout == 180
