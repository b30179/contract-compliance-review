"""履约事项 iCalendar（RFC 5545 .ics）日历导出与 30/60/90 天可视化时间轴渲染模块。"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from html import escape
import re
from typing import Any

from src.notify.service import SHANGHAI


def _escape_ical_text(value: Any) -> str:
    """按 RFC 5545 规则转义文本值中的反斜杠、逗号、分号与换行符。"""
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\", "\\\\")
    text = text.replace(";", "\\;")
    text = text.replace(",", "\\,")
    text = text.replace("\n", "\\n")
    return text


def _fold_ical_line(line: str, max_octets: int = 75) -> str:
    """按 RFC 5545 以 75 UTF-8 字节为上限折行（续行以单个空格开头）。"""
    encoded = line.encode("utf-8")
    if len(encoded) <= max_octets:
        return line
    chunks: list[str] = []
    cur = ""
    cur_bytes = 0
    limit = max_octets
    for ch in line:
        ch_len = len(ch.encode("utf-8"))
        if cur and cur_bytes + ch_len > limit:
            chunks.append(cur)
            cur = " " + ch
            cur_bytes = 1 + ch_len
            limit = max_octets
        else:
            cur += ch
            cur_bytes += ch_len
    if cur:
        chunks.append(cur)
    return "\r\n".join(chunks)


def _safe_uid_token(raw_id: Any, fallback_idx: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "", str(raw_id or ""))
    return cleaned or f"obligation-{fallback_idx}"


def build_obligations_ics(
    items: list[dict[str, Any]],
    *,
    calendar_name: str = "合同履约提醒日历",
    include_closed: bool = False,
    now_utc: datetime | None = None,
) -> bytes:
    """将履约事项列表导出为标准 RFC 5545 .ics 日历文件（含提前 7 天 VALARM 提醒）。"""
    stamp = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//ContractCompliance//ObligationCalendar//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ical_text(calendar_name)}",
        "X-WR-TIMEZONE:Asia/Shanghai",
    ]

    for idx, item in enumerate(items or [], 1):
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "open").strip().lower()
        if not include_closed and status != "open":
            continue
        raw_due = str(item.get("due_date") or "").strip()
        try:
            due = date.fromisoformat(raw_due)
        except ValueError:
            continue

        due_next = due + timedelta(days=1)
        contract_title = str(item.get("contract_title") or item.get("contract_id") or "未命名合同").strip()
        description = str(item.get("description") or item.get("content") or "合同履约事项").strip()
        source_note = str(item.get("source_note") or "").strip()
        source_kind = str(item.get("source_kind") or "manual").strip()

        uid = f"{_safe_uid_token(item.get('id'), idx)}@contract-compliance.local"
        summary = f"[合同履约] {contract_title} - {description[:60]}"
        detail_lines = [
            f"所属合同：{contract_title}",
            f"履约事项：{description}",
            f"状态：{status}",
            f"日期来源：{source_kind}",
        ]
        if source_note:
            detail_lines.append(f"依据说明：{source_note}")
        ical_status = "CANCELLED" if status == "cancelled" else "CONFIRMED"

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"SEQUENCE:{max(int(item.get('revision') or 1) - 1, 0)}",
            f"DTSTART;VALUE=DATE:{due.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{due_next.strftime('%Y%m%d')}",
            f"SUMMARY:{_escape_ical_text(summary)}",
            f"DESCRIPTION:{_escape_ical_text(chr(10).join(detail_lines))}",
            f"STATUS:{ical_status}",
            "TRANSP:TRANSPARENT",
        ])
        if status == "open":
            lines.extend([
                "BEGIN:VALARM", "ACTION:DISPLAY",
                f"DESCRIPTION:{_escape_ical_text('履约到期提醒：' + contract_title + ' · ' + description[:48])}",
                "TRIGGER:-P7D", "END:VALARM",
            ])
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    folded = [_fold_ical_line(line) for line in lines]
    return ("\r\n".join(folded) + "\r\n").encode("utf-8")


_TIMELINE_BUCKETS: tuple[tuple[str, str, str, str], ...] = (
    ("expired", "已逾期未关闭", "is-expired", "需立即核查或更正到期状态"),
    ("within_30", "30 天内紧急", "is-urgent", "建议立即推进履约验收或付款准备"),
    ("within_60", "31–60 天关注", "is-soon", "提前安排对接人、材料与资金计划"),
    ("within_90", "61–90 天计划", "is-planned", "纳入季度履约跟踪台账"),
    ("later_or_closed", "90 天后 / 已完结", "is-closed", "远期义务与已完成／已取消留痕"),
)


def render_obligation_timeline_html(
    items: list[dict[str, Any]],
    *,
    today: date | None = None,
) -> str:
    """将履约事项按逾期 / 30 / 60 / 90 天窗口分层渲染为安全 HTML 时间轴看板。"""
    ref_day = today or datetime.now(SHANGHAI).date()
    grouped: dict[str, list[tuple[date | None, str, dict[str, Any]]]] = {key: [] for key, _, _, _ in _TIMELINE_BUCKETS}

    for item in items or []:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "open").strip().lower()
        raw_due = str(item.get("due_date") or "").strip()
        try:
            due = date.fromisoformat(raw_due)
        except ValueError:
            due = None

        if status != "open" or due is None:
            badge_label = "已完成" if status == "completed" else ("已取消" if status == "cancelled" else "日期待确认")
            grouped["later_or_closed"].append((due, badge_label, item))
            continue

        delta_days = (due - ref_day).days
        if delta_days < 0:
            grouped["expired"].append((due, f"已逾期 {abs(delta_days)} 天", item))
        elif delta_days <= 30:
            countdown = "今日到期" if delta_days == 0 else f"剩余 {delta_days} 天"
            grouped["within_30"].append((due, countdown, item))
        elif delta_days <= 60:
            grouped["within_60"].append((due, f"剩余 {delta_days} 天", item))
        elif delta_days <= 90:
            grouped["within_90"].append((due, f"剩余 {delta_days} 天", item))
        else:
            grouped["later_or_closed"].append((due, f"剩余 {delta_days} 天", item))

    total_items = sum(len(v) for v in grouped.values())
    if total_items == 0:
        return (
            '<div class="od-timeline-empty">'
            '<p class="source-note">当前暂无已录入的履约事项；录入有真实原文依据的到期事项后，将自动展示 30/60/90 天到期时间轴。</p>'
            '</div>'
        )

    columns_html: list[str] = []
    for key, title, css_cls, subtitle in _TIMELINE_BUCKETS:
        bucket_rows = sorted(
            grouped[key],
            key=lambda entry: (entry[0] or date.max, str(entry[2].get("contract_title") or "")),
        )
        cards_html: list[str] = []
        for due, countdown_label, item in bucket_rows[:8]:
            contract_title = str(item.get("contract_title") or item.get("contract_id") or "未命名合同")
            desc = str(item.get("description") or item.get("content") or "")
            source_note = str(item.get("source_note") or "")
            due_str = due.isoformat() if due else "—"
            cards_html.append(
                '<article class="od-timeline-item">'
                '<div class="od-timeline-item-top">'
                f'<span class="od-timeline-date">{escape(due_str)}</span>'
                f'<span class="od-timeline-countdown {css_cls}">{escape(countdown_label)}</span>'
                '</div>'
                f'<div class="od-timeline-contract">{escape(contract_title)}</div>'
                f'<div class="od-timeline-desc">{escape(desc[:120])}</div>'
                + (f'<div class="od-timeline-basis">依据：{escape(source_note[:80])}</div>' if source_note else "")
                + '</article>'
            )
        if len(bucket_rows) > 8:
            cards_html.append(f'<p class="source-note">另有 {len(bucket_rows) - 8} 条，可在上方完整列表中查看。</p>')
        if not cards_html:
            cards_html.append('<p class="od-timeline-none">本窗口暂无事项</p>')

        columns_html.append(
            f'<section class="od-timeline-bucket {css_cls}">'
            '<header class="od-timeline-bucket-head">'
            f'<div><strong>{escape(title)}</strong><div class="od-timeline-sub">{escape(subtitle)}</div></div>'
            f'<span class="od-timeline-count">{len(bucket_rows)}</span>'
            '</header>'
            f'<div class="od-timeline-list">{"".join(cards_html)}</div>'
            '</section>'
        )

    return (
        '<div class="od-timeline-wrap">'
        f'<p class="source-note">基准日期（Asia/Shanghai）：{escape(ref_day.isoformat())} ｜ 共追踪 {total_items} 条真实已录履约事项。</p>'
        f'<div class="od-timeline-grid">{"".join(columns_html)}</div>'
        '</div>'
    )
