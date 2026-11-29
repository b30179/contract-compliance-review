"""合同脱敏预览与脱敏版导出（纯离线确定性正则 + 关键商业要素掩码）。

支持类别（REDACTION_CATEGORIES）：
- parties: 甲方/乙方/丙方主体名称脱敏为 [甲方主体]/[乙方主体]/[丙方主体]
- phone: 11 位手机号码与座机号 -> [电话号码]
- id_card: 18 位身份证号 -> [身份证号]
- bank_account: 银行卡/收款账号（结合上下文锚点或 15~21 位账号）-> [银行账号]
- tax_id: 18 位统一社会信用代码/税号 -> [统一社会信用代码]
- email: 电子邮箱 -> [电子邮箱]
- amount: 合同金额（可选，默认不开启，用户勾选时掩码为 [合同金额]）
"""

from __future__ import annotations

from collections import Counter
import html
from io import BytesIO
import re
from typing import Any

from docx import Document

from src.agents.key_terms import MISSING_TERM_LABEL, extract_key_terms


REDACTION_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("parties", "主体名称（甲方/乙方）", "[合作主体]"),
    ("phone", "电话 / 手机号", "[电话号码]"),
    ("id_card", "身份证号", "[身份证号]"),
    ("bank_account", "银行账号", "[银行账号]"),
    ("tax_id", "税号 / 统一社会信用代码", "[统一社会信用代码]"),
    ("email", "电子邮箱", "[电子邮箱]"),
    ("amount", "合同金额（可选）", "[合同金额]"),
)

DEFAULT_REDACTION_CATEGORIES: tuple[str, ...] = (
    "parties",
    "phone",
    "id_card",
    "bank_account",
    "tax_id",
    "email",
)

_EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TAX_ID_RE = re.compile(r"\b[159Y][1239]\d{6}[0-9A-HJ-NPQRTUWXY]{10}\b")
_ID_CARD_RE = re.compile(r"(?<!\d)\d{6}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
_MOBILE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_LANDLINE_RE = re.compile(r"(?<!\d)0\d{2,3}-\d{7,8}(?!\d)")
_BANK_ANCHORED_RE = re.compile(
    r"((?:银行账号|开户账号|收款账号|付款账号|卡号|账户|账号)[：:\s]*)(?<!\d)(\d{12,21})(?!\d)"
)
_BANK_LONG_RE = re.compile(r"(?<!\d)\d{15,21}(?!\d)")
_PARTY_LINE_RE = re.compile(r"((?:甲|乙|丙)\s*方[（(]?[^：:\n]{0,12}[)）]?[：:\s]+)([^\n，。,；;]{2,48})")
_AMOUNT_RE = re.compile(
    r"(?:人民币|RMB|￥|USD|\$)\s*\d[\d,]*(?:\.\d{1,2})?\s*(?:万元|亿元|元)?|\b\d[\d,]*(?:\.\d{1,2})?\s*(?:万元|亿元|元整|元)"
)


def normalize_redaction_categories(categories: list[str] | tuple[str, ...] | None) -> list[str]:
    """过滤并标准化用户选择的脱敏类别列表，保留固定顺序。"""
    allowed = {key for key, _, _ in REDACTION_CATEGORIES}
    if not categories:
        return list(DEFAULT_REDACTION_CATEGORIES)
    selected = {str(item or "").strip() for item in categories if str(item or "").strip() in allowed}
    if not selected:
        return list(DEFAULT_REDACTION_CATEGORIES)
    return [key for key, _, _ in REDACTION_CATEGORIES if key in selected]


def _extract_source_text(review: dict[str, Any]) -> str:
    rule = review.get("rule_result") if isinstance(review.get("rule_result"), dict) else {}
    text = str(review.get("contract_text") or rule.get("text") or "").strip()
    if text:
        return text
    clauses = review.get("clauses") or rule.get("clauses") or []
    parts = []
    for cl in clauses:
        title = str(cl.get("title") or "").strip()
        body = str(cl.get("text") or "").strip()
        if title and body:
            parts.append(f"{title}\n{body}")
        elif body:
            parts.append(body)
    return "\n\n".join(parts)


def redact_contract_text(
    review: dict[str, Any],
    *,
    categories: list[str] | tuple[str, ...] | None = None,
    custom_text: str | None = None,
) -> dict[str, Any]:
    """对合同全文执行确定性脱敏并生成前后对照命中记录。"""
    active = normalize_redaction_categories(categories)
    source = str(custom_text if custom_text is not None else _extract_source_text(review) or "")
    redacted = source
    counts: Counter[str] = Counter()
    replacements: list[dict[str, str]] = []

    def _record_sub(category: str, pattern: re.Pattern[str], token: str, *, group_prefix: int = 0) -> None:
        nonlocal redacted

        def _repl(match: re.Match[str]) -> str:
            counts[category] += 1
            if group_prefix:
                prefix = match.group(group_prefix)
                orig = match.group(group_prefix + 1)
                if len(replacements) < 40:
                    replacements.append({"category": category, "original": orig, "masked": token})
                return prefix + token
            orig = match.group(0)
            if len(replacements) < 40:
                replacements.append({"category": category, "original": orig, "masked": token})
            return token

        redacted = pattern.sub(_repl, redacted)

    if "id_card" in active:
        _record_sub("id_card", _ID_CARD_RE, "[身份证号]")
    if "tax_id" in active:
        _record_sub("tax_id", _TAX_ID_RE, "[统一社会信用代码]")
    if "email" in active:
        _record_sub("email", _EMAIL_RE, "[电子邮箱]")
    if "bank_account" in active:
        _record_sub("bank_account", _BANK_ANCHORED_RE, "[银行账号]", group_prefix=1)
        _record_sub("bank_account", _BANK_LONG_RE, "[银行账号]")
    if "phone" in active:
        _record_sub("phone", _MOBILE_RE, "[电话号码]")
        _record_sub("phone", _LANDLINE_RE, "[电话号码]")
    if "amount" in active:
        _record_sub("amount", _AMOUNT_RE, "[合同金额]")
    if "parties" in active:
        rule = review.get("rule_result") if isinstance(review.get("rule_result"), dict) else {}
        norm_payload = review if "rule_result" in review else {
            **review,
            "rule_result": {"text": source, "clauses": review.get("clauses") or [], "findings": review.get("findings") or []},
        }
        terms = extract_key_terms(norm_payload, contract_id=str(review.get("contract_id") or review.get("db_contract_id") or ""))
        for role_key, token in (("party_a", "[甲方主体]"), ("party_b", "[乙方主体]")):
            party_val = str(terms.get(role_key) or "").strip()
            if party_val and party_val != MISSING_TERM_LABEL and len(party_val) >= 2:
                escaped = re.compile(re.escape(party_val))
                _record_sub("parties", escaped, token)

        def _party_line_repl(match: re.Match[str]) -> str:
            prefix = match.group(1)
            body = match.group(2).strip()
            if body.startswith("[") and body.endswith("]"):
                return match.group(0)
            counts["parties"] += 1
            token = "[甲方主体]" if "甲" in prefix else ("[乙方主体]" if "乙" in prefix else "[丙方主体]")
            if len(replacements) < 40:
                replacements.append({"category": "parties", "original": body, "masked": token})
            return prefix + token

        redacted = _PARTY_LINE_RE.sub(_party_line_repl, redacted)

    label_map = {k: label for k, label, _ in REDACTION_CATEGORIES}
    summary = [
        {"category": key, "label": label_map.get(key, key), "count": int(counts.get(key, 0))}
        for key in active
    ]
    total_hits = sum(counts.values())
    return {
        "review_id": str(review.get("review_id") or review.get("id") or ""),
        "filename": str(review.get("filename") or review.get("contract_title") or "contract"),
        "categories": active,
        "total_hits": int(total_hits),
        "category_counts": {k: int(counts.get(k, 0)) for k in active},
        "summary": summary,
        "replacements": replacements,
        "original_text": source,
        "redacted_text": redacted,
    }


def render_redaction_preview_html(preview: dict[str, Any]) -> str:
    """渲染脱敏统计徽章与前后原文高亮对照视图。"""
    summary = preview.get("summary") or []
    badges = " ".join(
        f'<span class="od-action-pill">{html.escape(str(item.get("label") or ""))}：{int(item.get("count") or 0)}</span>'
        for item in summary
    )
    redacted_text = str(preview.get("redacted_text") or "")
    escaped = html.escape(redacted_text)
    highlighted = re.sub(
        r"(\[(?:甲方主体|乙方主体|丙方主体|合作主体|电话号码|身份证号|银行账号|统一社会信用代码|电子邮箱|合同金额)\])",
        r'<mark class="od-redact-mark">\1</mark>',
        escaped,
    )
    rows_html = ""
    sample_rows = preview.get("replacements") or []
    if sample_rows:
        trs = "".join(
            f'<tr><td>{html.escape(str(r.get("category") or ""))}</td>'
            f'<td><code>{html.escape(str(r.get("original") or ""))}</code></td>'
            f'<td><mark class="od-redact-mark">{html.escape(str(r.get("masked") or ""))}</mark></td></tr>'
            for r in sample_rows[:15]
        )
        rows_html = (
            '<div class="od-table-wrap"><table class="od-table">'
            "<thead><tr><th>类别</th><th>原文片段</th><th>脱敏占位符</th></tr></thead>"
            f"<tbody>{trs}</tbody></table></div>"
        )
    return (
        '<div class="od-redact-preview" data-testid="report-redaction-preview">'
        f'<div class="od-panel-head"><h3>脱敏对照预览</h3><span>累计替换 <strong>{int(preview.get("total_hits") or 0)}</strong> 处敏感信息</span></div>'
        f'<div class="od-action-pills" style="margin-bottom:10px">{badges}</div>'
        + rows_html
        + f'<pre class="od-redact-pre">{highlighted or "暂无可脱敏合同正文。"}</pre>'
        "</div>"
    )


def build_redacted_docx(preview: dict[str, Any]) -> bytes:
    """将脱敏后的合同正文生成 .docx 字节流。"""
    doc = Document()
    title = str(preview.get("filename") or "合同脱敏版").strip()
    doc.add_heading(f"{title}（脱敏版）", level=1)
    doc.add_paragraph(
        f"脱敏类别：{', '.join(preview.get('categories') or [])} | 累计替换：{int(preview.get('total_hits') or 0)} 处"
    )
    text = str(preview.get("redacted_text") or "").strip()
    for block in text.splitlines():
        if block.strip():
            doc.add_paragraph(block)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
