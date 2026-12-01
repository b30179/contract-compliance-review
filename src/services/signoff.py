"""合同级审批签核决策单存储、渲染与导出（主体隔离，零外部依赖）。

支持 5 种审批结论：
- pending: 待审批
- approve: 建议签署
- conditional_approve: 有条件签署
- revise: 退回修改
- reject: 拒绝签署
"""

from __future__ import annotations

from datetime import datetime, timezone
import html
from io import BytesIO
import json
import os
from pathlib import Path
import threading
from typing import Any

from docx import Document

from src.runtime import ROOT
from src.services.playbooks import _compute_scope_hash
from src.services.review import ReviewError


SIGNOFF_DECISIONS: dict[str, str] = {
    "pending": "待审批",
    "approve": "建议签署",
    "conditional_approve": "有条件签署",
    "revise": "退回修改",
    "reject": "拒绝签署",
}


class SignoffStore:
    """按主体隔离保存单次合同审查的审批签核状态与完整历史时间线。"""

    def __init__(self, root: str | Path | None = None) -> None:
        base = Path(root) if root is not None else ROOT
        self.base_dir = base / ".runtime" / "signoffs"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, principal: Any) -> Path:
        return self.base_dir / f"{_compute_scope_hash(principal)}.json"

    def _read(self, principal: Any) -> dict[str, dict[str, Any]]:
        path = self._path(principal)
        if not path.is_file():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def _write(self, principal: Any, data: dict[str, dict[str, Any]]) -> None:
        path = self._path(principal)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def get_all(self, principal: Any) -> dict[str, dict[str, Any]]:
        with self._lock:
            return dict(self._read(principal))

    def get(self, principal: Any, review_id: str) -> dict[str, Any]:
        rid = str(review_id or "").strip()
        with self._lock:
            existing = self._read(principal).get(rid)
        if existing:
            record = dict(existing)
            if "condition_items" not in record:
                record["condition_items"] = [
                    {"text": str(c).strip(), "status": "pending"}
                    for c in (record.get("conditions") or [])
                    if str(c or "").strip()
                ]
            return record
        return {
            "review_id": rid,
            "decision": "pending",
            "decision_label": SIGNOFF_DECISIONS["pending"],
            "conditions": [],
            "condition_items": [],
            "comment": "",
            "approver": "",
            "updated_at_utc": "",
            "history": [],
        }

    def save(
        self,
        principal: Any,
        review_id: str,
        *,
        decision: str,
        conditions: list[Any] | str | None = None,
        comment: str = "",
        approver: str = "",
    ) -> dict[str, Any]:
        rid = str(review_id or "").strip()
        if not rid:
            raise ReviewError(422, "invalid_review_id", "缺少有效审查标识。")
        dec = str(decision or "").strip()
        if dec not in SIGNOFF_DECISIONS:
            raise ReviewError(
                422,
                "invalid_signoff_decision",
                "审批结论须为 pending / approve / conditional_approve / revise / reject。",
            )
        condition_items: list[dict[str, str]] = []
        if isinstance(conditions, str):
            for line in conditions.splitlines():
                raw = line.strip()
                if not raw:
                    continue
                if raw.startswith(("[已完成]", "[fulfilled]")):
                    text_part = raw.split("]", 1)[1].strip()
                    if text_part:
                        condition_items.append({"text": text_part, "status": "fulfilled"})
                elif raw.startswith(("[待办]", "[pending]")):
                    text_part = raw.split("]", 1)[1].strip()
                    if text_part:
                        condition_items.append({"text": text_part, "status": "pending"})
                else:
                    condition_items.append({"text": raw, "status": "pending"})
        elif isinstance(conditions, (list, tuple)):
            for item in conditions:
                if isinstance(item, dict):
                    txt = str(item.get("text") or item.get("condition") or "").strip()
                    st = str(item.get("status") or "pending").strip().lower()
                    if txt:
                        condition_items.append({
                            "text": txt,
                            "status": "fulfilled" if st in {"fulfilled", "done", "completed"} else "pending",
                        })
                else:
                    txt = str(item or "").strip()
                    if txt:
                        condition_items.append({"text": txt, "status": "pending"})
        condition_items = condition_items[:20]
        cond_list = [row["text"] for row in condition_items]
        if dec == "conditional_approve" and not cond_list:
            raise ReviewError(422, "signoff_conditions_required", "请选择有条件签署时，填写至少一项签署前置条件。")
        clean_comment = str(comment or "").strip()[:1000]
        clean_approver = str(approver or "").strip()[:60]
        now_iso = datetime.now(timezone.utc).isoformat()

        entry = {
            "decision": dec,
            "decision_label": SIGNOFF_DECISIONS[dec],
            "conditions": cond_list,
            "condition_items": condition_items,
            "comment": clean_comment,
            "approver": clean_approver,
            "timestamp_utc": now_iso,
        }

        with self._lock:
            data = self._read(principal)
            prev = data.get(rid) or {}
            history = list(prev.get("history") or [])
            history.append(entry)
            record = {
                "review_id": rid,
                "decision": dec,
                "decision_label": SIGNOFF_DECISIONS[dec],
                "conditions": cond_list,
                "condition_items": condition_items,
                "comment": clean_comment,
                "approver": clean_approver,
                "updated_at_utc": now_iso,
                "history": history[-30:],
            }
            data[rid] = record
            self._write(principal, data)
            return dict(record)


def _badge_class(decision: str) -> str:
    if decision == "approve":
        return "od-signoff-badge-approve"
    if decision == "conditional_approve":
        return "od-signoff-badge-conditional"
    if decision in {"revise", "reject"}:
        return "od-signoff-badge-reject"
    return "od-signoff-badge-pending"


def render_signoff_panel_html(record: dict[str, Any], *, filename: str = "") -> str:
    """将审批签核记录渲染为报告页卡片与历史时间线。"""
    dec = str(record.get("decision") or "pending")
    label = str(record.get("decision_label") or SIGNOFF_DECISIONS.get(dec, "待审批"))
    approver = str(record.get("approver") or "未指定")
    updated = str(record.get("updated_at_utc") or "")[:19].replace("T", " ") or "尚未签核"
    conditions = record.get("conditions") or []
    cond_items = record.get("condition_items")
    if isinstance(cond_items, list) and cond_items:
        cond_list_items = [
            f'<li><span class="od-signoff-badge {"od-signoff-badge-approve" if row.get("status") == "fulfilled" else "od-signoff-badge-conditional"}">'
            f'{"已完成" if row.get("status") == "fulfilled" else "待办"}</span> {html.escape(str(row.get("text") or ""))}</li>'
            for row in cond_items
            if isinstance(row, dict) and str(row.get("text") or "").strip()
        ]
    else:
        cond_list_items = [
            f'<li><span class="od-signoff-badge od-signoff-badge-conditional">待办</span> {html.escape(str(c))}</li>'
            for c in conditions
        ]
    comment = str(record.get("comment") or "").strip()
    history = list(reversed(record.get("history") or []))

    cond_html = (
        '<ul class="od-signoff-conds">' + "".join(cond_list_items) + "</ul>"
        if cond_list_items
        else '<p class="od-action-meta">暂无额外签署前置条件。</p>'
    )
    hist_html = (
        '<ul class="od-signoff-history">'
        + "".join(
            f'<li><span class="od-signoff-badge {_badge_class(str(h.get("decision") or ""))}">'
            f'{html.escape(str(h.get("decision_label") or ""))}</span>'
            f'<strong>{html.escape(str(h.get("approver") or ""))}</strong> '
            f'<span class="od-action-meta">({html.escape(str(h.get("timestamp_utc") or "")[:19].replace("T", " "))})</span>'
            + (f' — {html.escape(str(h.get("comment") or ""))}' if h.get("comment") else "")
            + "</li>"
            for h in history[:8]
        )
        + "</ul>"
        if history
        else '<p class="od-action-meta">尚无历史审批签核记录。</p>'
    )
    return (
        '<div class="od-signoff-card" data-testid="report-signoff-panel">'
        '<div class="od-panel-head">'
        f'<h3>当前审批结论：<span class="od-signoff-badge {_badge_class(dec)}">{html.escape(label)}</span></h3>'
        f'<span>{html.escape(filename or "")} · 审批人：{html.escape(approver)} · 时间：{html.escape(updated)}</span>'
        "</div>"
        f'<div><strong>签署前置条件：</strong>{cond_html}</div>'
        f'<div style="margin-top:6px"><strong>审批意见备注：</strong>{html.escape(comment or "无")}</div>'
        f'<div style="margin-top:10px"><strong>签核历史留痕（最近 {min(len(history), 8)} 条）：</strong>{hist_html}</div>'
        "</div>"
    )


def render_signoff_document_html(record: dict[str, Any], review_payload: dict[str, Any]) -> str:
    """生成独立《合同审批签核决策单》离线 HTML（可打印或打入归档 ZIP）。"""
    fname = str(review_payload.get("filename") or record.get("review_id") or "未命名合同")
    rid = str(review_payload.get("review_id") or record.get("review_id") or "")
    rule = review_payload.get("rule_result") if isinstance(review_payload.get("rule_result"), dict) else {}
    scenario = str(rule.get("scenario") or "未确定")
    panel = render_signoff_panel_html(record, filename=fname)
    return (
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
        f"<title>合同审批签核决策单 - {html.escape(fname)}</title>"
        "<style>"
        "body{font-family:'Microsoft YaHei',sans-serif;max-width:860px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.6;}"
        ".od-signoff-card{border:1px solid #cbd5e1;border-radius:10px;padding:18px;background:#f8fafc;}"
        ".od-signoff-badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:600;}"
        ".od-signoff-badge-approve{background:#dcfce7;color:#166534;}"
        ".od-signoff-badge-conditional{background:#fef3c7;color:#92400e;}"
        ".od-signoff-badge-reject{background:#fee2e2;color:#991b1b;}"
        ".od-signoff-badge-pending{background:#e2e8f0;color:#334155;}"
        ".od-action-meta{color:#64748b;font-size:12px;}"
        "</style></head><body>"
        "<h1>合同合规审批签核决策单</h1>"
        f"<p>合同名称：<strong>{html.escape(fname)}</strong> · 审查标识：<code>{html.escape(rid)}</code> · 识别场景：{html.escape(scenario)}</p>"
        f"{panel}"
        "</body></html>"
    )


def build_signoff_docx(record: dict[str, Any], review_payload: dict[str, Any]) -> bytes:
    """生成《合同审批签核决策单.docx》字节流。"""
    fname = str(review_payload.get("filename") or record.get("review_id") or "未命名合同")
    rid = str(review_payload.get("review_id") or record.get("review_id") or "")
    rule = review_payload.get("rule_result") if isinstance(review_payload.get("rule_result"), dict) else {}
    scenario = str(rule.get("scenario") or "未确定")

    doc = Document()
    doc.add_heading("合同合规审批签核决策单", level=1)
    doc.add_paragraph(f"合同文件：{fname}")
    doc.add_paragraph(f"审查标识：{rid}    |    审查场景：{scenario}")
    doc.add_paragraph(
        f"当前审批结论：{record.get('decision_label') or '待审批'}    |    审批人：{record.get('approver') or '未指定'}"
    )
    doc.add_paragraph(f"最近更新时间：{str(record.get('updated_at_utc') or '尚未签核')[:19].replace('T', ' ')}")

    doc.add_heading("一、签署前置条件", level=2)
    conditions = record.get("conditions") or []
    cond_items = record.get("condition_items")
    if isinstance(cond_items, list) and cond_items:
        for row in cond_items:
            if not isinstance(row, dict):
                continue
            txt = str(row.get("text") or "").strip()
            if not txt:
                continue
            tag = "[已完成]" if row.get("status") == "fulfilled" else "[待办]"
            doc.add_paragraph(f"{tag} {txt}", style="List Bullet")
    elif conditions:
        for cond in conditions:
            doc.add_paragraph(f"[待办] {cond}", style="List Bullet")
    else:
        doc.add_paragraph("无额外签署前置条件。")

    doc.add_heading("二、审批意见备注", level=2)
    doc.add_paragraph(str(record.get("comment") or "无"))

    doc.add_heading("三、审批签核历史时间线", level=2)
    history = list(reversed(record.get("history") or []))
    if history:
        table = doc.add_table(rows=1, cols=4)
        hdr = table.rows[0].cells
        hdr[0].text = "时间 (UTC)"
        hdr[1].text = "审批结论"
        hdr[2].text = "审批人"
        hdr[3].text = "备注"
        for h in history:
            row = table.add_row().cells
            row[0].text = str(h.get("timestamp_utc") or "")[:19].replace("T", " ")
            row[1].text = str(h.get("decision_label") or "")
            row[2].text = str(h.get("approver") or "")
            row[3].text = str(h.get("comment") or "")
    else:
        doc.add_paragraph("暂无签核历史记录。")

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
