"""合同核心商业要素结构化台账提取、防注入 CSV 导出与安全 HTML 渲染模块。"""
from __future__ import annotations

import csv
from html import escape
from io import BytesIO, StringIO
import re
from typing import Any
from urllib.parse import quote

from src.agents.risk_state import review_risk_score_state, risk_score_state_label


MISSING_TERM_LABEL = "未见明确约定"

_PARTY_A_RE = re.compile(r"(?:甲方|委托方|买方|发包方|出租方|需方)(?:[（(][^）)]{1,12}[）)])?\s*[：:]\s*([^\n。；;，,（(]{2,42})")
_PARTY_B_RE = re.compile(r"(?:乙方|受托方|卖方|承包方|承租方|供方)(?:[（(][^）)]{1,12}[）)])?\s*[：:]\s*([^\n。；;，,（(]{2,42})")
_AMOUNT_RE = re.compile(
    r"(?:合同(?:含税)?总价(?:款)?|总价款|总金额|合同金额|合同价格|服务费总额|价款总额|人民币|RMB|¥|￥)"
    r"[^\n。；;]{0,18}?(?:\d[\d,]*(?:\.\d+)?\s*(?:万元|元)|[壹贰叁肆伍陆柒捌玖拾佰仟万亿]+元)"
)
_AMOUNT_FALLBACK_RE = re.compile(r"(?:人民币|RMB|¥|￥)?\s*\d[\d,]*(?:\.\d+)?\s*万元")
_DURATION_RE = re.compile(
    r"(?:合同(?:有效)?期(?:限)?|履行期(?:限)?|合作期(?:限)?|服务期(?:限)?|交付期(?:限)?|工期|租期)"
    r"[^\n。；;]{0,16}?(?:自\s*\d{4}\s*年[^\n。；;]{1,30}|\d+\s*(?:年|个月|日|工作日|天))"
)
_PAYMENT_RE = re.compile(r"[^\n。；;]*(?:付款|支付|结算|账期|预付款|尾款)[^\n。；;]{4,56}")
_WARRANTY_RE = re.compile(r"[^\n。；;]*(?:质保金|保证金|质量保证期|质保期|保修期)[^\n。；;]{2,48}")
_DISPUTE_RE = re.compile(r"(?:提交|由|向)[^\n。；;]{1,42}(?:仲裁委员会|人民法院|仲裁院)[^\n。；;]{0,20}")

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

LEDGER_COLUMNS: tuple[tuple[str, str], ...] = (
    ("contract_id", "合同标识"),
    ("review_id", "最新审查标识"),
    ("filename", "合同名称"),
    ("scenario", "识别场景"),
    ("risk_level", "规则风险等级"),
    ("risk_score", "规则风险分"),
    ("reviewed_at", "审查日期"),
    ("party_a", "甲方/买方/委托方"),
    ("party_b", "乙方/卖方/受托方"),
    ("contract_amount", "合同金额/价款"),
    ("term_or_duration", "履行/合同期限"),
    ("payment_terms", "付款节点/账期"),
    ("warranty_or_retention", "质保/保证金"),
    ("dispute_forum", "争议管辖机构"),
)


def _clean_snippet(raw: str, max_len: int = 56) -> str:
    compact = re.sub(r"\s+", " ", str(raw or "")).strip("：:;；，,。 ")
    if not compact:
        return MISSING_TERM_LABEL
    return compact[:max_len] + ("…" if len(compact) > max_len else "")


def _risk_level_from_payload(payload: dict[str, Any]) -> tuple[str, int | str]:
    state, score = review_risk_score_state(payload)
    if state != "hit":
        return risk_score_state_label(state), "—"
    comp = ((payload.get("rule_result") or {}).get("compliance_result")) or {}
    levels = {str(f.get("risk_level") or "") for f in (comp.get("findings") or []) if isinstance(f, dict)}
    if "高" in levels:
        return "高", score if score is not None else "—"
    if "中" in levels:
        return "中", score if score is not None else "—"
    if "低" in levels:
        return "低", score if score is not None else "—"
    return "低（无高/中命中）", score if score is not None else "—"


def extract_key_terms(review_payload: dict[str, Any], *, contract_id: str = "") -> dict[str, Any]:
    """采用确定性规则从合同审查快照中提取核心商业要素摘要（无明确表述时不编造）。"""
    rule = review_payload.get("rule_result") or {}
    text = str(rule.get("text") or "")
    head = text[:3000]

    parties = ((review_payload.get("stance_result") or {}).get("parties")) or {}
    party_a = str(parties.get("party_a") or "").strip()
    party_b = str(parties.get("party_b") or "").strip()
    if not party_a:
        m_a = _PARTY_A_RE.search(head)
        party_a = _clean_snippet(m_a.group(1), 36) if m_a else MISSING_TERM_LABEL
    if not party_b:
        m_b = _PARTY_B_RE.search(head)
        party_b = _clean_snippet(m_b.group(1), 36) if m_b else MISSING_TERM_LABEL

    m_amt = _AMOUNT_RE.search(text) or _AMOUNT_FALLBACK_RE.search(text)
    amount = _clean_snippet(m_amt.group(0), 48) if m_amt else MISSING_TERM_LABEL

    m_dur = _DURATION_RE.search(text)
    duration = _clean_snippet(m_dur.group(0), 48) if m_dur else MISSING_TERM_LABEL

    m_pay = _PAYMENT_RE.search(text)
    payment = _clean_snippet(m_pay.group(0), 56) if m_pay else MISSING_TERM_LABEL

    m_war = _WARRANTY_RE.search(text)
    warranty = _clean_snippet(m_war.group(0), 48) if m_war else MISSING_TERM_LABEL

    m_dis = _DISPUTE_RE.search(text)
    dispute = _clean_snippet(m_dis.group(0), 48) if m_dis else MISSING_TERM_LABEL

    risk_level, risk_score = _risk_level_from_payload(review_payload)
    reviewed_at = str(
        review_payload.get("created_at_utc")
        or (rule.get("review_date"))
        or ""
    )[:10] or "—"

    return {
        "contract_id": str(contract_id or review_payload.get("db_contract_id") or ""),
        "review_id": str(review_payload.get("review_id") or ""),
        "filename": str(review_payload.get("filename") or "未命名合同"),
        "scenario": str(review_payload.get("scenario") or rule.get("scenario") or "未确定"),
        "risk_level": risk_level,
        "risk_score": risk_score,
        "reviewed_at": reviewed_at,
        "party_a": party_a,
        "party_b": party_b,
        "contract_amount": amount,
        "term_or_duration": duration,
        "payment_terms": payment,
        "warranty_or_retention": warranty,
        "dispute_forum": dispute,
    }


def sanitize_csv_cell(value: Any) -> str:
    """防御 Excel/WPS CSV 公式注入（转义 =/+/-/@ 前导字符并折叠换行）。"""
    clean = re.sub(r"[\r\n]+", " ", str("" if value is None else value)).strip()
    if clean and clean.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + clean
    return clean


def build_library_ledger_csv(rows: list[dict[str, Any]]) -> bytes:
    """生成带 UTF-8 BOM 的合同核心要素 CSV 台账字节流。"""
    sio = StringIO()
    writer = csv.writer(sio)
    writer.writerow([label for _, label in LEDGER_COLUMNS])
    for row in rows:
        writer.writerow([sanitize_csv_cell(row.get(key, "")) for key, _ in LEDGER_COLUMNS])
    buf = BytesIO(sio.getvalue().encode("utf-8-sig"))
    return buf.getvalue()


def _risk_badge_class(level: str) -> str:
    if level.startswith("高"):
        return "is-high"
    if level.startswith("中"):
        return "is-medium"
    if level.startswith("低"):
        return "is-low"
    return "is-unknown"


def render_key_terms_table_html(rows: list[dict[str, Any]], *, compact: bool = False) -> str:
    """渲染合同核心商业要素结构化台账 HTML 表格。"""
    if not rows:
        return '<div class="od-ledger-panel"><p class="source-note">当前筛选条件下暂无已审查合同核心要素记录。</p></div>'

    shown = rows[:5] if compact else rows
    trs: list[str] = []
    for row in shown:
        rid = str(row.get("review_id") or "")
        fname = escape(str(row.get("filename") or ""))
        name_cell = (
            f'<a href="/ui/05-report/?review_id={quote(rid, safe="")}">{fname}</a>'
            if rid else fname
        )
        rlevel = str(row.get("risk_level") or "未判定")
        badge = f'<span class="od-ledger-badge {_risk_badge_class(rlevel)}">{escape(rlevel)}</span>'
        if compact:
            trs.append(
                "<tr>"
                f"<td>{name_cell}</td>"
                f"<td>{escape(str(row.get('scenario') or ''))}</td>"
                f"<td>{badge}</td>"
                f"<td>{escape(str(row.get('party_a') or MISSING_TERM_LABEL))} / {escape(str(row.get('party_b') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('contract_amount') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('dispute_forum') or MISSING_TERM_LABEL))}</td>"
                "</tr>"
            )
        else:
            trs.append(
                "<tr>"
                f"<td>{name_cell}</td>"
                f"<td>{escape(str(row.get('scenario') or ''))}</td>"
                f"<td>{badge}</td>"
                f"<td>{escape(str(row.get('party_a') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('party_b') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('contract_amount') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('term_or_duration') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('payment_terms') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('warranty_or_retention') or MISSING_TERM_LABEL))}</td>"
                f"<td>{escape(str(row.get('dispute_forum') or MISSING_TERM_LABEL))}</td>"
                "</tr>"
            )

    if compact:
        headers = ("合同名称", "场景", "风险等级", "签约双方", "合同金额", "争议管辖")
        caption = f"展示最近 {len(shown)} / {len(rows)} 份合同核心商业要素；完整筛选与 CSV 导出请进入资料库「核心要素台账」。"
    else:
        headers = ("合同名称", "场景", "风险等级", "甲方/委托方", "乙方/受托方", "合同金额", "履行期限", "付款节点", "质保/保证金", "争议管辖")
        caption = f"共提取 {len(rows)} 份已审查合同核心商业要素（未明确约定项如实标注，绝不编造）。"

    th_html = "".join(f"<th>{escape(h)}</th>" for h in headers)
    return (
        '<div class="od-ledger-panel">'
        f'<p class="source-note">{escape(caption)}</p>'
        '<div class="od-ledger-scroll"><table class="od-ledger-table">'
        f"<thead><tr>{th_html}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody>"
        "</table></div></div>"
    )
