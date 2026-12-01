"""审后衍生文书一键生成：《合同补充协议》与《合同续签确认函》。

自动读取原合同核心商业要素（甲乙方/金额/期限/管辖）并结合当前审批签核的前置修改条件，
生成纯离线标准文本、预览 HTML 与标准 .docx 文件（支持直接送审检验合规性）。
"""

from __future__ import annotations

from datetime import date
import html
from io import BytesIO
from typing import Any

from docx import Document

from src.agents.key_terms import MISSING_TERM_LABEL, extract_key_terms
from src.services.review import ReviewError


AMENDMENT_TYPES: dict[str, str] = {
    "supplement": "合同补充协议",
    "renewal": "合同续签确认函",
}

AMENDMENT_SOURCE_FIELDS = {
    "party_a": "甲方",
    "party_b": "乙方",
    "contract_amount": "原合同金额",
    "term_or_duration": "原履行期限",
    "dispute_forum": "争议解决机构",
}


def _effective_date(value: str) -> str:
    value = str(value or "").strip()
    if not value:
        return ""
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return value
    except ValueError:
        pass
    raise ReviewError(422, "invalid_amendment_date", "生效日期须为有效的 YYYY-MM-DD 日期。")


def _extension_months(value) -> str:
    if value is None or value == "":
        return ""
    text = str(value)
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    if not (text.isascii() and text.isdecimal() and len(text) <= 3 and 1 <= int(text) <= 120):
        raise ReviewError(422, "invalid_amendment_months", "续签月数须为 1 到 120 之间的整数。")
    return str(int(text))


def build_amendment_document(
    review_payload: dict[str, Any],
    *,
    doc_type: str = "supplement",
    signoff: dict[str, Any] | None = None,
    extend_months: int | None = None,
    effective_date: str = "",
    custom_clauses: str = "",
    facts: dict[str, str] | None = None,
    facts_confirmed: bool = False,
) -> dict[str, Any]:
    """根据原审查合同与当前签核前置条件生成补充协议或续签确认函。"""
    dtype = str(doc_type or "supplement").strip().lower()
    if dtype not in AMENDMENT_TYPES:
        raise ReviewError(
            422,
            "invalid_amendment_type",
            "文书类型仅支持 supplement（合同补充协议）或 renewal（合同续签确认函）。",
        )

    rid = str(review_payload.get("review_id") or "")
    cid = str(review_payload.get("db_contract_id") or review_payload.get("contract_id") or "")
    fname = str(review_payload.get("filename") or "原合作协议").strip()
    terms = extract_key_terms(review_payload, contract_id=cid)

    if facts is not None and (not isinstance(facts, dict) or any(
            key not in AMENDMENT_SOURCE_FIELDS or not isinstance(value, str) or len(value) > 500
            for key, value in facts.items())):
        raise ReviewError(422, "invalid_amendment_facts", "请填写已列出的合同要素，每项最多 500 字。")
    field_sources = {}

    def field(key, label, value, source):
        value = value or f"[待填：{label}]"
        field_sources[key] = {"label": label, "value": value, "source": source}
        return value

    for key, label in AMENDMENT_SOURCE_FIELDS.items():
        supplied = (facts or {}).get(key, "").strip()
        extracted = str(terms.get(key) or "").strip()
        if supplied:
            field(key, label, supplied, "用户填写")
        elif extracted and extracted != MISSING_TERM_LABEL and "[待填" not in extracted:
            field(key, label, extracted, "原文提取 · 请核对")
        else:
            field(key, label, "", "待填写")
    party_a, party_b, amount, duration, forum = (row["value"] for row in field_sources.values())
    date_input = _effective_date(effective_date)
    eff_date = field("effective_date", "生效日期", date_input, "用户填写" if date_input else "待填写")
    months = None
    if dtype == "renewal":
        extension_input = _extension_months(extend_months)
        months = field("extend_months", "续签月数", extension_input, "用户填写" if extension_input else "待填写")

    decision = (signoff or {}).get("decision") or "pending"
    cond_items = (signoff or {}).get("condition_items")
    if decision == "conditional_approve":
        if isinstance(cond_items, list) and cond_items:
            conditions = [
                str(row.get("text") or "").strip()
                for row in cond_items
                if isinstance(row, dict)
                and str(row.get("text") or "").strip()
                and row.get("status") != "fulfilled"
            ]
        else:
            conditions = [str(c).strip() for c in ((signoff or {}).get("conditions") or []) if str(c).strip()]
    else:
        conditions = []
    extra_lines = [line.strip() for line in str(custom_clauses or "").splitlines() if line.strip()]
    merged_clauses = conditions + extra_lines
    required = (*AMENDMENT_SOURCE_FIELDS, "effective_date") + (("extend_months",) if dtype == "renewal" else ())
    missing_fields = [field_sources[key]["label"] for key in required if field_sources[key]["source"] == "待填写"]
    if not merged_clauses and dtype == "supplement":
        missing_fields.append("补充条款")
    if facts_confirmed is True and missing_fields:
        raise ReviewError(422, "amendment_facts_incomplete", "尚有要素待填写：" + "、".join(missing_fields))
    decision_note = {
        "pending": "尚无内审决策。", "revise": "内审结论为退回修改。", "reject": "内审结论为拒绝签署。",
        "conditional_approve": "引用的是内审前置条件，是否已落实仍待核验。",
        "approve": "当前留存了内审建议签署意见。",
    }.get(decision, "内审结论待核。")
    stage = "草案 · 要素已核对" if facts_confirmed is True else "草案 · 要素待核对"
    banner = f"{stage}。{decision_note} 签署与生效情况由双方另行确认。"
    clause_block = "\n".join(f"{idx}. {line}" for idx, line in enumerate(merged_clauses, 1))

    if dtype == "supplement":
        text = (
            f"关于《{fname}》之补充协议（草案）\n\n{banner}\n\n"
            f"甲方：{party_a}\n"
            f"乙方：{party_b}\n"
            f"生效基准日期：{eff_date}\n\n"
            f"关联原合同《{fname}》（原约定金额：{amount}；原履行期限：{duration}）。\n\n"
            "第一条 条款修订与补充约定\n"
            f"{clause_block or '[待填：补充条款]'}\n\n"
            "第二条 法律效力与解释顺位\n"
            "1. 本补充协议与原合同具有同等法律效力；本补充协议与原合同约定不一致的，以本补充协议为准。\n"
            "2. 除本补充协议明确修订的条款外，原合同其余全部条款继续完全有效，对双方具有约束力。\n\n"
            "第三条 争议解决\n"
            f"因履行本补充协议引发的争议，双方协商不成的，仍提交 {forum} 解决。"
        )
    else:
        text = (
            f"关于《{fname}》之续签确认函（草案）\n\n{banner}\n\n"
            f"甲方：{party_a}\n"
            f"乙方：{party_b}\n"
            f"拟生效日期：{eff_date}\n\n"
            f"关联原合同《{fname}》（原金额：{amount}；原期限：{duration}）。\n\n"
            "第一条 续签期限\n"
            f"拟自 {eff_date} 起顺延 {months} 个月，具体以双方确认的续签安排为准。\n\n"
            "第二条 续签履约条件\n"
            f"{clause_block or '未填写额外的续签条件。'}\n\n"
            "第三条 效力延续与争议管辖\n"
            f"除上述续签期限及特别确认事项外，原合同其余实质性权利义务及保密条款保持不变；争议解决仍适用 {forum}。"
        )

    label = AMENDMENT_TYPES[dtype]
    out_filename = f"{label}-{party_a}-{party_b}".replace("/", "_").replace("\\", "_")[:60] + ".txt"
    source_details = "".join(
        f"<li><strong>{html.escape(row['label'])}</strong> · {html.escape(row['value'])} · {html.escape(row['source'])}</li>"
        for row in field_sources.values()
    )
    preview_html = (
        '<div class="od-amendment-preview" data-testid="report-amendment-preview">'
        f'<div class="od-panel-head"><h3>{html.escape(label)}预览</h3>'
        f'<span>{stage} · 已带入签核条件 {len(conditions)} 条</span></div>'
        f'<p class="source-note">{html.escape(decision_note)}</p>'
        f'<details><summary>查看各要素的来源</summary><ul>{source_details}</ul></details>'
        f'<pre class="od-redact-pre">{html.escape(text)}</pre>'
        "</div>"
    )
    return {
        "doc_type": dtype,
        "doc_type_label": label,
        "filename": out_filename,
        "source_review_id": rid,
        "party_a": party_a,
        "party_b": party_b,
        "conditions_used": conditions,
        "field_sources": field_sources,
        "missing_fields": missing_fields,
        "facts_confirmed": facts_confirmed is True,
        "signoff_decision": decision,
        "text": text,
        "html": preview_html,
    }


def build_amendment_docx(rendered: dict[str, Any]) -> bytes:
    """将补充协议或续签确认函渲染为标准 .docx 字节流。"""
    doc = Document()
    lines = str(rendered.get("text") or "").strip().splitlines()
    if lines:
        doc.add_heading(lines[0], level=1)
        for line in lines[1:]:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("第") and "条" in stripped[:8]:
                doc.add_heading(stripped, level=2)
            else:
                doc.add_paragraph(stripped)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
