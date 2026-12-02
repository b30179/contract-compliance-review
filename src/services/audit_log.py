"""合规操作审计日志台账（主体隔离 JSONL 追加存储 + 防注入 CSV 导出）。"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import html
from io import StringIO
import json
from pathlib import Path
import threading
from typing import Any
import uuid

from src.agents.key_terms import sanitize_csv_cell
from src.runtime import ROOT
from src.services.playbooks import _compute_scope_hash


MAX_AUDIT_EVENTS_PER_PRINCIPAL = 1000

ACTION_LABELS: dict[str, str] = {
    "review_submit": "文件上传审查",
    "paste_review": "粘贴文本直审",
    "playbook_apply": "应用审查策略包",
    "redacted_export": "导出脱敏合同",
    "archive_zip_export": "导出单合同归档包",
    "signoff_save": "提交审批签核决策",
    "contract_tags_update": "更新合同标签备注",
    "template_export": "导出标准合同范本",
    "template_review": "范本生成并直接送审",
    "matrix_compare": "多合同横向比选",
    "amendment_generate": "生成补充／续签协议",
    "config_backup": "导出个人工作区备份",
    "config_restore": "恢复个人工作区备份",
    "law_sync": "在线法规库同步",
}


class AuditLogStore:
    """按主体隔离保存合规操作审计日志（JSONL 追加，零改动数据库结构）。"""

    def __init__(self, root: str | Path | None = None) -> None:
        base = Path(root) if root is not None else ROOT
        self.base_dir = base / ".runtime" / "audit_logs"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, principal: Any) -> Path:
        return self.base_dir / f"{_compute_scope_hash(principal)}.jsonl"

    def record(
        self,
        principal: Any,
        action: str,
        *,
        target_id: str = "",
        target_name: str = "",
        detail: str = "",
        status: str = "success",
    ) -> dict[str, Any]:
        act = str(action or "").strip() or "unknown"
        event = {
            "event_id": uuid.uuid4().hex[:12],
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "action": act,
            "action_label": ACTION_LABELS.get(act, act),
            "target_id": str(target_id or "")[:80],
            "target_name": str(target_name or "")[:120],
            "detail": str(detail or "")[:300],
            "status": str(status or "success"),
        }
        path = self._path(principal)
        line = json.dumps(event, ensure_ascii=False)
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return event

    def list_events(
        self,
        principal: Any,
        *,
        action: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        path = self._path(principal)
        if not path.is_file():
            return []
        act_filter = str(action or "").strip()
        with self._lock:
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        events: list[dict[str, Any]] = []
        for raw in reversed(lines[-MAX_AUDIT_EVENTS_PER_PRINCIPAL:]):
            raw = raw.strip()
            if not raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            if act_filter and str(row.get("action") or "") != act_filter:
                continue
            events.append(row)
            if len(events) >= max(1, int(limit)):
                break
        return events

    def export_csv(self, principal: Any, *, action: str = "") -> bytes:
        events = self.list_events(principal, action=action, limit=MAX_AUDIT_EVENTS_PER_PRINCIPAL)
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(["event_id", "timestamp_utc", "action", "action_label", "target_id", "target_name", "detail", "status"])
        for row in events:
            writer.writerow(
                [
                    sanitize_csv_cell(row.get("event_id")),
                    sanitize_csv_cell(row.get("timestamp_utc")),
                    sanitize_csv_cell(row.get("action")),
                    sanitize_csv_cell(row.get("action_label")),
                    sanitize_csv_cell(row.get("target_id")),
                    sanitize_csv_cell(row.get("target_name")),
                    sanitize_csv_cell(row.get("detail")),
                    sanitize_csv_cell(row.get("status")),
                ]
            )
        return ("\ufeff" + buf.getvalue()).encode("utf-8")


def render_audit_log_html(events: list[dict[str, Any]] | None, *, action_filter: str = "") -> str:
    """将审计事件渲染为操作台账表格。"""
    rows = events or []
    note = f"筛选：{html.escape(ACTION_LABELS.get(action_filter, action_filter))}" if action_filter else "全部近期操作"
    if not rows:
        return (
            '<div class="od-audit-box" data-testid="analytics-audit-table">'
            f'<div class="od-panel-head"><h3>合规操作审计台账</h3><span>{note} · 共 0 条</span></div>'
            '<div class="od-action-empty">当前筛选条件下暂无操作记录（完成审查、签核、脱敏或导出后自动留痕）。</div></div>'
        )
    trs = []
    for ev in rows:
        ts = str(ev.get("timestamp_utc") or "")[:19].replace("T", " ")
        target_display = str(ev.get("target_name") or ev.get("target_id") or "—")
        trs.append(
            "<tr>"
            f"<td><code>{html.escape(ts)}</code></td>"
            f'<td><span class="od-action-badge od-action-badge-info">{html.escape(str(ev.get("action_label") or ""))}</span></td>'
            f"<td>{html.escape(target_display)}</td>"
            f"<td>{html.escape(str(ev.get('detail') or '—'))}</td>"
            f"<td>{html.escape(str(ev.get('status') or 'success'))}</td>"
            "</tr>"
        )
    return (
        '<div class="od-audit-box" data-testid="analytics-audit-table">'
        f'<div class="od-panel-head"><h3>合规操作审计台账</h3><span>{note} · 展示最近 {len(rows)} 条记录</span></div>'
        '<div class="od-table-wrap"><table class="od-table od-audit-table">'
        "<thead><tr><th>操作时间 (UTC)</th><th>事件类型</th><th>关联对象</th><th>详情摘要</th><th>状态</th></tr></thead>"
        f'<tbody>{"".join(trs)}</tbody>'
        "</table></div></div>"
    )
