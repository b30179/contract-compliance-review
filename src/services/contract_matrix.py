"""多合同横向比选矩阵（2~5 份已审查合同商业要素与风险并行对比 + CSV 导出）。"""

from __future__ import annotations

import csv
from decimal import Decimal
import html
from io import StringIO
import re
from typing import Any

from src.agents.key_terms import MISSING_TERM_LABEL, extract_key_terms, sanitize_csv_cell
from src.agents.obligation_candidates import input_uses_ocr
from src.services.action_center import _risk_counts, _risk_level
from src.services.counterparty_profile import _findings_of, _iter_rule_hits
from src.services.review import ReviewError
from src.services.signoff import SIGNOFF_DECISIONS
from src.services.source_evidence import evidence_at, evidence_url


MATRIX_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("scenario", "识别场景"),
    ("party_a", "甲方"),
    ("party_b", "乙方"),
    ("contract_amount", "合同金额"),
    ("term_or_duration", "履行期限"),
    ("payment_terms", "付款节点"),
    ("warranty_or_retention", "质保 / 保证金"),
    ("dispute_forum", "争议解决 / 管辖"),
    ("risk_summary", "风险概览（高/中）"),
    ("top_rules", "高频命中规则"),
    ("signoff_label", "审批签核状态"),
)

_TERM_KEYS = tuple(key for key, _ in MATRIX_DIMENSIONS[1:8])
_CURRENCY = {
    "CNY": ("人民币", "CNY", "RMB", "￥", "¥"),
    "USD": ("美元", "USD", "US$"),
    "EUR": ("欧元", "EUR", "€"),
    "HKD": ("港元", "港币", "HKD", "HK$"),
}
_CODE = "|".join(re.escape(token) for tokens in _CURRENCY.values() for token in tokens)
_NUMBER = r"[0-9][\d,，]*(?:\.\d+)?"
_MONEY = re.compile(rf"(?:{_CODE})\s*{_NUMBER}(?:\s*万元|\s*元)?|{_NUMBER}\s*(?:万元|元|{_CODE})", re.I)
_RELATIVE = re.compile(r"(?:起算|之日起|之日后|工作日|后\s*\d|以.{0,12}为准|另行)")


def _term_evidence(review, terms):
    rule = review.get("rule_result") or {}
    original = rule.get("text") or ""
    ocr = input_uses_ocr(rule)
    result = {}
    for key in _TERM_KEYS:
        value = terms.get(key)
        if not value or value == MISSING_TERM_LABEL:
            result[key] = {"state": "待核对", "reason": "缺少明确原文", "sources": []}
            continue
        phrases = value.removesuffix("…").split()
        matches = list(re.finditer(r"\s+".join(re.escape(word) for word in phrases), original)) if phrases else []
        sources = [evidence_at(review, match.start(), match.end()) for match in matches[:4]]
        uncertain = ocr or len(matches) != 1 or key in {"term_or_duration", "payment_terms"} and bool(_RELATIVE.search(value))
        result[key] = {"state": "待核对" if uncertain else "原文可定位",
                       "reason": "含 OCR 文本" if ocr else "原文位置或起算条件待核" if uncertain else "",
                       "sources": [source for source in sources if source]}

    matches = list(_MONEY.finditer(original))
    if matches:
        contexts = [re.split(r"[\n。；;]", original[max(0, match.start()-35):match.start()])[-1]
                    + match.group() + re.split(r"[\n。；;]", original[match.end():match.end()+24])[0]
                    for match in matches]
        labels = list(dict.fromkeys(match.group() for match in matches))
        sources = [evidence_at(review, match.start(), match.end()) for match in matches[:8]]
        codes = {code for code, tokens in _CURRENCY.items()
                 if any(token.upper() in match.group().upper() for match in matches for token in tokens)}
        tax = {"不含税" if "不含税" in context else "含税" for context in contexts if "含税" in context}
        periods = {period for context in contexts for period in ("每月", "每年", "每次", "一次性", "合同总价")
                   if period in context}
        amount = result["contract_amount"]
        amount.update(sources=sources, amount_candidates=labels, currencies=sorted(codes),
                      tax_basis=sorted(tax), pricing_period=sorted(periods))
        if ocr or len(matches) != 1 or len(codes) != 1 or len(tax) != 1 or len(periods) != 1 or not all(sources):
            amount.update(state="待核对", reason="含 OCR 文本" if ocr else "需核对金额口径、币种、税或计价周期")
        else:
            raw = matches[0].group()
            number = re.search(_NUMBER, raw).group().translate(str.maketrans("", "", ",，"))
            value = Decimal(number) * (10000 if "万元" in raw else 1)
            amount.update(state="原文可定位", reason="", normalized_amount=str(value.normalize()))
        if len(labels) > 1 or not terms.get("contract_amount") or terms["contract_amount"] == MISSING_TERM_LABEL:
            terms["contract_amount"] = "、".join(labels)
    return result


def build_contract_matrix(
    reviews: list[dict[str, Any]],
    *,
    signoffs: dict[str, dict[str, Any]] | None = None,
    max_contracts: int = 5,
) -> dict[str, Any]:
    """校验 2~5 份已审查合同并构建横向对比矩阵与差异标记。"""
    items = [r for r in (reviews or []) if isinstance(r, dict) and r.get("review_id")]
    if len(items) < 2 or len(items) > max_contracts:
        raise ReviewError(
            422,
            "invalid_matrix_selection",
            f"请选择 2 至 {max_contracts} 份已审查合同进行横向比选。",
        )

    columns: list[dict[str, Any]] = []
    for rev in items:
        rid = str(rev.get("review_id") or "")
        cid = str(rev.get("db_contract_id") or rev.get("contract_id") or "")
        terms = extract_key_terms(rev, contract_id=cid)
        term_evidence = _term_evidence(rev, terms)
        risk_lvl = _risk_level(rev)
        high_c, med_c = _risk_counts(rev)
        rule_names: list[str] = []
        seen_rules: set[str] = set()
        for f in _findings_of(rev):
            for hit in _iter_rule_hits(f):
                rid_name = str(hit.get("rule_id") or "")
                if rid_name and rid_name not in seen_rules:
                    seen_rules.add(rid_name)
                    rule_names.append(rid_name)
        so = (signoffs or {}).get(rid) or {}
        so_dec = str(so.get("decision") or "pending")
        so_label = str(so.get("decision_label") or SIGNOFF_DECISIONS.get(so_dec, "待审批"))

        columns.append(
            {
                "review_id": rid,
                "filename": str(rev.get("filename") or terms.get("filename") or rid),
                "report_url": f"/ui/05-report/?review_id={rid}",
                "scenario": str(terms.get("scenario") or "未确定"),
                "party_a": str(terms.get("party_a") or "未见明确约定"),
                "party_b": str(terms.get("party_b") or "未见明确约定"),
                "contract_amount": str(terms.get("contract_amount") or "未见明确约定"),
                "term_or_duration": str(terms.get("term_or_duration") or "未见明确约定"),
                "payment_terms": str(terms.get("payment_terms") or "未见明确约定"),
                "warranty_or_retention": str(terms.get("warranty_or_retention") or "未见明确约定"),
                "dispute_forum": str(terms.get("dispute_forum") or "未见明确约定"),
                "risk_summary": f"{risk_lvl}（高 {high_c} / 中 {med_c}）",
                "top_rules": "、".join(rule_names[:4]) if rule_names else "未命中规则",
                "signoff_label": so_label,
                "term_evidence": term_evidence,
            }
        )

    rows: list[dict[str, Any]] = []
    diff_count = 0
    for key, label in MATRIX_DIMENSIONS:
        values = [str(col.get(key) or "") for col in columns]
        evidence = [col["term_evidence"].get(key) for col in columns] if key in _TERM_KEYS else []
        comparable = all(cell["state"] != "待核对" for cell in evidence)
        if key == "contract_amount":
            bases = {(tuple(cell.get("currencies", [])), tuple(cell.get("tax_basis", [])), tuple(cell.get("pricing_period", [])))
                     for cell in evidence}
            comparable = comparable and len(bases) == 1
        comparison_values = [cell.get("normalized_amount") for cell in evidence] if key == "contract_amount" else values
        has_diff = comparable and len(set(comparison_values)) > 1
        if has_diff:
            diff_count += 1
        rows.append(
            {
                "key": key,
                "label": label,
                "values": values,
                "has_diff": has_diff,
                "needs_review": not comparable,
                "evidence": evidence,
            }
        )

    return {
        "contract_count": len(columns),
        "diff_count": diff_count,
        "columns": columns,
        "rows": rows,
    }


def render_contract_matrix_html(matrix: dict[str, Any]) -> str:
    """将横向比选矩阵渲染为差异高亮 HTML 表格。"""
    columns = matrix.get("columns") or []
    rows = matrix.get("rows") or []
    if not columns:
        return '<div class="od-action-empty">请先选择 2 至 5 份合同执行横向比选。</div>'

    ths = [
        f'<th><div>{html.escape(str(c.get("filename") or ""))}</div>'
        f'<a class="od-inline-link" href="{html.escape(str(c.get("report_url") or "/ui/05-report/"))}">打开报告</a></th>'
        for c in columns
    ]
    trs = []
    for row in rows:
        has_diff = bool(row.get("has_diff"))
        row_cls = " class='od-matrix-diff-row'" if has_diff else ""
        badge = '<span class="od-action-badge od-action-badge-warn">存在差异</span>' if has_diff else '<span class="od-action-meta">一致</span>'
        if row.get("needs_review"):
            badge = '<span class="od-action-badge od-action-badge-warn">口径待核对</span>'
        cells = []
        evidence = row.get("evidence") or []
        for index, value in enumerate(row.get("values") or []):
            content = html.escape(str(value or "—"))
            if index < len(evidence):
                cell = evidence[index]
                content += f'<div class="source-note">{html.escape(cell["state"])} {html.escape(cell["reason"])}</div>'
                basis = ["、".join(cell.get(name, [])) for name in ("currencies", "tax_basis", "pricing_period")]
                if any(basis):
                    content += f'<div class="source-note">{html.escape(" / ".join(value or "待核" for value in basis))}</div>'
                for source in cell["sources"]:
                    href = html.escape(evidence_url(source), quote=True)
                    content += f'<a class="od-inline-link" href="{href}">核对原文</a> '
            cells.append("<td>" + content + "</td>")
        trs.append(
            f"<tr{row_cls}>"
            f"<th>{html.escape(str(row.get('label') or ''))}<div>{badge}</div></th>"
            f"{''.join(cells)}</tr>"
        )

    return (
        '<div class="od-matrix-box" data-testid="diff-matrix-table">'
        f'<div class="od-panel-head"><h3>多合同横向比选矩阵</h3><span>共对比 <strong>{int(matrix.get("contract_count") or len(columns))}</strong> 份合同 · 检出 <strong>{int(matrix.get("diff_count") or 0)}</strong> 项维度差异</span></div>'
        '<div class="od-table-wrap"><table class="od-table od-matrix-table">'
        f'<thead><tr><th>比选维度</th>{"".join(ths)}</tr></thead>'
        f'<tbody>{"".join(trs)}</tbody>'
        "</table></div></div>"
    )


def build_contract_matrix_csv(matrix: dict[str, Any]) -> bytes:
    """生成 UTF-8 BOM 防公式注入的多合同横向对比 CSV。"""
    columns = matrix.get("columns") or []
    rows = matrix.get("rows") or []
    buf = StringIO()
    writer = csv.writer(buf)
    header = ["比选维度", "是否存在差异"] + [sanitize_csv_cell(c.get("filename")) for c in columns]
    writer.writerow(header)
    for row in rows:
        vals = [sanitize_csv_cell(v) for v in (row.get("values") or [])]
        comparison = "待核对" if row.get("needs_review") else "是" if row.get("has_diff") else "否"
        writer.writerow([sanitize_csv_cell(row.get("label")), comparison, *vals])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
