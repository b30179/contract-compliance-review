"""Idempotent, database-backed in-app obligation reminders; never sends email."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import threading
from typing import Protocol


SHANGHAI = timezone(timedelta(hours=8))
MAIL_STATUS = {"status": "not_enabled", "reason": "本轮仅站内提醒；SMTP未配置或未获明确发送授权，未发送邮件。"}


class ReminderRepository(Protocol):
    def list_active_obligations(self, principal=None) -> list[dict]: ...
    def insert_notification_if_absent(self, obligation_id, revision, threshold,
                                     channel="in_app", message=None) -> bool: ...


def _date(value: object) -> date | None:
    if isinstance(value, datetime):
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            return None
        return parsed if parsed.isoformat() == value else None
    return None


def threshold_for(due_date: date, *, today: date) -> str | None:
    """Disjoint buckets; 0 is due today, negative days are overdue."""
    days = (due_date - today).days
    if days < 0:
        return "overdue"
    for threshold in (30, 60, 90):
        if days <= threshold:
            return str(threshold)
    return None


def build_due_candidates(obligations: list[dict], *, today: date) -> list[dict]:
    """Only explicit open, manually sourced obligations with an audit note."""
    candidates = []
    for row in obligations:
        due = _date(row.get("due_date"))
        if (row.get("status") != "open" or row.get("source_kind") != "manual"
                or not str(row.get("source_note") or "").strip() or due is None):
            continue
        threshold = threshold_for(due, today=today)
        if threshold is None:
            continue
        days = (due - today).days
        title = row.get("contract_title") or str(row.get("contract_id") or "合同")
        phrase = f"已逾期{-days}天" if days < 0 else "今日到期" if days == 0 else f"距到期{days}天"
        candidates.append({"obligation_id": row["id"], "contract_id": row.get("contract_id"),
            "revision": row["revision"], "threshold": threshold,
            "days_remaining": days, "due_date": due.isoformat(),
            "source_kind": "manual", "source_note": row["source_note"],
            "owner_kind": row.get("owner_kind"), "owner_id": row.get("owner_id"),
            "message": f"{title}：{row.get('content') or '已录入履约义务'}，{phrase}（{due.isoformat()}）。日期为用户录入，未由原文自动核验。"})
    return candidates


def summarize_obligations(obligations: list[dict], *, today: date | None = None) -> dict:
    """Dashboard counts are cumulative windows, with unknown dates explicit."""
    today = today or datetime.now(SHANGHAI).date()
    active = [row for row in obligations if row.get("status") == "open"]
    known = [(row, _date(row.get("due_date"))) for row in active]
    valid = [(row, due) for row, due in known if due is not None]
    days = [(due - today).days for _, due in valid]
    return {"as_of": today.isoformat(), "open_count": len(active),
            "known_due_date_count": len(valid), "unknown_due_date_count": len(active) - len(valid),
            "within_30_days": sum(0 <= day <= 30 for day in days),
            "within_60_days": sum(0 <= day <= 60 for day in days),
            "within_90_days": sum(0 <= day <= 90 for day in days),
            "overdue_count": sum(day < 0 for day in days),
            "expiring_contracts": len({row["contract_id"] for row, due in valid if 0 <= (due - today).days <= 90}),
            "policy": "30/60/90天内为累计窗口，不可相加；已过期单列；未知日期不当作0天或未临期。",
            "source_obligation_ids": [row["id"] for row in active]}


class ReminderService:
    """Manual callers supply Principal; only internal cron may use None."""

    def __init__(self, repository: ReminderRepository, *, hour: int = 9):
        if type(hour) is not int or not 0 <= hour <= 23:
            raise ValueError("提醒小时必须在0到23之间。")
        self.repository = repository
        self.hour = hour
        self._scheduler = None
        self._lock = threading.Lock()
        self._last_run = None

    def run_once(self, *, principal=None, today: date | None = None,
                 actor: str = "scheduler") -> dict:
        today = today or datetime.now(SHANGHAI).date()
        with self._lock:
            result = {"status": "success", "as_of": today.isoformat(), "actor": actor,
                      "checked_count": 0, "candidate_count": 0, "created_count": 0,
                      "duplicate_or_changed_count": 0, "outside_window_or_unconfirmed_count": 0,
                      "channel": "in_app", "source": "database obligations",
                      "mail_status": dict(MAIL_STATUS), "created_obligation_ids": []}
            try:
                rows = self.repository.list_active_obligations(principal)
                result["checked_count"] = len(rows)
                candidates = build_due_candidates(rows, today=today)
                result["candidate_count"] = len(candidates)
                result["outside_window_or_unconfirmed_count"] = len(rows) - len(candidates)
                for candidate in candidates:
                    inserted = self.repository.insert_notification_if_absent(
                        candidate["obligation_id"], candidate["revision"], candidate["threshold"],
                        channel="in_app", message=candidate["message"])
                    if inserted:
                        result["created_count"] += 1
                        result["created_obligation_ids"].append(candidate["obligation_id"])
                    else:
                        result["duplicate_or_changed_count"] += 1
                result["message"] = "站内提醒检查已完成；重复通知未再次创建，未发送邮件。"
            except Exception:
                # Database exceptions can contain connection details. Do not
                # return their text through a public callback or evidence file.
                result["status"] = "partial" if result["created_count"] else "unavailable"
                result["message"] = "提醒检查未全部完成，数据库暂不可用；已写入站内通知保留，未发送邮件。"
            result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
            self._last_run = result
            return result

    def start(self) -> dict:
        """Cron runs only while this application process is running."""
        if self._scheduler is not None and self._scheduler.running:
            return self.status()
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
        scheduler.add_job(self.run_once, CronTrigger(hour=self.hour, minute=0, timezone="Asia/Shanghai"),
                          id="contract-review-in-app-obligations", replace_existing=True,
                          max_instances=1, coalesce=True, misfire_grace_time=3600)
        self.run_once(actor="startup_catchup")
        scheduler.start()
        self._scheduler = scheduler
        return self.status()

    def stop(self) -> None:
        if self._scheduler is not None and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        self._scheduler = None

    def status(self) -> dict:
        return {"running": bool(self._scheduler is not None and self._scheduler.running),
                "schedule": f"每日{self.hour:02d}:00 Asia/Shanghai；启动补检+手动触发；进程停止后不运行。",
                "last_run": self._last_run, "mail_status": dict(MAIL_STATUS)}
