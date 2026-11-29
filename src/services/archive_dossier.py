"""单合同完整归档交付包（.zip）与全库三表风控联合汇总包（.zip）生成模块（零新增依赖）。"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from io import BytesIO, StringIO
import json
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

from src.agents.key_terms import build_library_ledger_csv, sanitize_csv_cell
from src.services.docx_export import build_annotated_docx, build_revised_docx
from src.services.finding_review_report import render_review_checklist
from src.services.obligation_calendar import build_obligations_ics


def build_single_review_archive_zip(
    result: dict[str, Any],
    *,
    source_docx_bytes: bytes | None = None,
    finding_reviews: list[dict[str, Any]] | None = None,
    negotiation_letter: dict[str, Any] | None = None,
    obligations: list[dict[str, Any]] | None = None,
    citation_map_path: str | None = None,
    signoff: dict[str, Any] | None = None,
) -> bytes:
    """将单份合同的批注稿、修订二稿、离线报告、人工复核清单、谈判函与履约日历打包为一整套 ZIP。"""
    from scripts.w28_html_report import render_html, safe_load_citation_map

    review_id = str(result.get("review_id") or "")
    annotated = build_annotated_docx(
        result,
        source_docx_bytes=source_docx_bytes,
        finding_reviews=finding_reviews,
    )
    revised = build_revised_docx(
        result,
        source_docx_bytes=source_docx_bytes,
    )
    if citation_map_path:
        cmap = safe_load_citation_map(citation_map_path)
        html_report = render_html(result, cmap, allow_default_map=False)
    else:
        html_report = render_html(result)
    md_report = str(result.get("report_markdown") or "# 合规审查报告\n\n暂无正文。\n")
    normalized_findings: list[dict[str, Any]] = []
    for idx, item in enumerate(finding_reviews or [], 1):
        if not isinstance(item, dict):
            continue
        c_idx = item.get("clause_index")
        clause_idx = int(c_idx) if isinstance(c_idx, int) and not isinstance(c_idx, bool) else 0
        note_str = str(item.get("note") or "")
        status_val = str(item.get("status") or ("reviewed" if note_str.strip() or item.get("confirmed") else "pending"))
        normalized_findings.append({
            "finding_id": item.get("finding_id") or idx,
            "clause_index": clause_idx,
            "clause_type": str(item.get("clause_type") or "条款"),
            "origin": str(item.get("origin") or "rule"),
            "status": status_val,
            "note": note_str,
            "reviewed_at_utc": str(item.get("reviewed_at_utc") or ""),
            "text": str(item.get("text") or ""),
        })
    checklist_html = render_review_checklist(result, normalized_findings, archived=False)

    included: list[str] = [
        "01-带批注审查稿.docx",
        "02-一键修订二稿.docx",
        "03-离线合规报告.html",
        "04-合规报告正文.md",
        "05-人工复核清单.html",
    ]
    out_buf = BytesIO()
    with ZipFile(out_buf, "w", compression=ZIP_DEFLATED) as zf:
        zf.writestr("01-带批注审查稿.docx", annotated)
        zf.writestr("02-一键修订二稿.docx", revised)
        zf.writestr("03-离线合规报告.html", html_report.encode("utf-8"))
        zf.writestr("04-合规报告正文.md", md_report.encode("utf-8"))
        zf.writestr("05-人工复核清单.html", checklist_html.encode("utf-8"))

        if isinstance(negotiation_letter, dict) and negotiation_letter.get("status") == "success":
            from src.agents.negotiation_letter_llm import (
                build_negotiation_letter_docx,
                render_negotiation_letter_markdown,
            )
            zf.writestr("06-对外谈判沟通函.md", render_negotiation_letter_markdown(negotiation_letter).encode("utf-8"))
            zf.writestr("06-对外谈判沟通函.docx", build_negotiation_letter_docx(negotiation_letter))
            included.extend(["06-对外谈判沟通函.md", "06-对外谈判沟通函.docx"])

        if obligations:
            zf.writestr("07-合同履约提醒.ics", build_obligations_ics(obligations, include_closed=True))
            included.append("07-合同履约提醒.ics")

        if isinstance(signoff, dict) and signoff.get("decision") and signoff.get("decision") != "pending":
            from src.services.signoff import build_signoff_docx, render_signoff_document_html

            zf.writestr("08-审批签核决策单.html", render_signoff_document_html(signoff, result).encode("utf-8"))
            zf.writestr("09-审批签核决策单.docx", build_signoff_docx(signoff, result))
            included.extend(["08-审批签核决策单.html", "09-审批签核决策单.docx"])

        manifest = {
            "review_id": review_id,
            "filename": str(result.get("filename") or ""),
            "stance": str(result.get("stance") or "neutral"),
            "rag_policy": str(result.get("rag_policy") or "default"),
            "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "files": included,
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    return out_buf.getvalue()


def _build_findings_detail_csv(reviews: list[dict[str, Any]]) -> bytes:
    sio = StringIO()
    writer = csv.writer(sio)
    writer.writerow(["合同名称", "审查标识", "识别场景", "条款位次", "风险等级", "命中规则", "合规复核线索", "条款摘录"])
    for rev in reviews or []:
        if not isinstance(rev, dict):
            continue
        rid = str(rev.get("review_id") or "")
        fname = str(rev.get("filename") or "")
        rule = rev.get("rule_result") or {}
        scenario = str(rev.get("scenario") or rule.get("scenario") or "未确定")
        comp = rule.get("compliance_result") or {}
        for pos, finding in enumerate(comp.get("findings") or []):
            if not isinstance(finding, dict):
                continue
            matched = [mr for mr in (finding.get("matched_rules") or []) if isinstance(mr, dict)]
            if not matched:
                continue
            c_idx = finding.get("clause_index")
            clause_num = (int(c_idx) + 1) if isinstance(c_idx, int) and not isinstance(c_idx, bool) else (pos + 1)
            rule_ids = "、".join(str(mr.get("rule_id") or "") for mr in matched if mr.get("rule_id"))
            writer.writerow([
                sanitize_csv_cell(fname),
                sanitize_csv_cell(rid),
                sanitize_csv_cell(scenario),
                sanitize_csv_cell(f"第 {clause_num} 条"),
                sanitize_csv_cell(finding.get("risk_level") or "未判定"),
                sanitize_csv_cell(rule_ids),
                sanitize_csv_cell(finding.get("opinion") or ""),
                sanitize_csv_cell(str(finding.get("text") or "")[:180]),
            ])
    return sio.getvalue().encode("utf-8-sig")


def _build_obligations_csv(obligations: list[dict[str, Any]]) -> bytes:
    sio = StringIO()
    writer = csv.writer(sio)
    writer.writerow(["所属合同", "履约事项", "到期日期", "状态", "日期来源", "依据说明"])
    for item in obligations or []:
        if not isinstance(item, dict):
            continue
        writer.writerow([
            sanitize_csv_cell(item.get("contract_title") or item.get("contract_id") or ""),
            sanitize_csv_cell(item.get("description") or item.get("content") or ""),
            sanitize_csv_cell(item.get("due_date") or ""),
            sanitize_csv_cell(item.get("status") or ""),
            sanitize_csv_cell(item.get("source_kind") or ""),
            sanitize_csv_cell(item.get("source_note") or ""),
        ])
    return sio.getvalue().encode("utf-8-sig")


def build_library_risk_bundle_zip(
    ledger_rows: list[dict[str, Any]],
    *,
    reviews: list[dict[str, Any]],
    obligations: list[dict[str, Any]],
) -> bytes:
    """将全库商业要素台账、全库红线命中明细、履约台账与 .ics 日历打成三表风控联合包。"""
    ledger_csv = build_library_ledger_csv(ledger_rows)
    findings_csv = _build_findings_detail_csv(reviews)
    obligations_csv = _build_obligations_csv(obligations)
    ics_bytes = build_obligations_ics(obligations, include_closed=False)

    out_buf = BytesIO()
    with ZipFile(out_buf, "w", compression=ZIP_DEFLATED) as zf:
        zf.writestr("01-合同核心商业要素台账.csv", ledger_csv)
        zf.writestr("02-全库命中红线风险明细.csv", findings_csv)
        zf.writestr("03-合同履约提醒台账.csv", obligations_csv)
        zf.writestr("04-合同履约日历.ics", ics_bytes)
        zf.writestr(
            "manifest.json",
            json.dumps(
                {
                    "ledger_contract_count": len(ledger_rows),
                    "review_count": len(reviews),
                    "obligation_count": len(obligations),
                    "csv_formula_sanitized": True,
                    "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8"),
        )
    return out_buf.getvalue()
