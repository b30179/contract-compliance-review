"""Database-backed in-app reminders and explicitly enabled, verified-owner email."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import threading
from typing import Protocol

from src.notify.mail import safe_mail_failure_reason


SHANGHAI = timezone(timedelta(hours=8))
MAIL_STATUS = {"status": "not_enabled", "reason": "本轮仅站内提醒；SMTP未配置或未获明确发送授权，未发送邮件。"}
DAILY_REMINDER_JOB_ID = "contract-review-in-app-obligations"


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


def reminder_run_summary(result: dict | None) -> dict | None:
    """返回检查摘要，省略业务记录标识符。"""
    if not isinstance(result, dict):
        return None
    return {key: value for key, value in result.items() if key != "created_obligation_ids"}


class ReminderService:
    """Manual callers supply Principal; only internal cron may use None."""

    def __init__(self, repository: ReminderRepository, *, hour: int = 9, mailer=None):
        if type(hour) is not int or not 0 <= hour <= 23:
            raise ValueError("提醒小时必须在0到23之间。")
        self.repository = repository
        if mailer is None:
            from src.notify.mail import SMTPMailer
            mailer = SMTPMailer.from_environment()
        self.mailer = mailer
        self.hour = hour
        self._scheduler = None
        self._lock = threading.Lock()
        self._scheduled_run_lock = threading.Lock()
        self._last_run = None
        self._consecutive_partial_runs = 0

    def _mail_status(self):
        try:
            state = self.mailer.status()
            if isinstance(state, dict) and state.get("status") == "ready":
                return {"status": "ready", "reason": "SMTP已配置；仅向合同所属账户已验证的当前邮箱发送。"}
            return {"status": "not_enabled", "reason": "SMTP未配置、配置无效或未获明确发送授权；降级为站内提醒，未发送邮件。"}
        except Exception:
            return {"status": "unavailable", "reason": "无法核验SMTP配置；降级为站内提醒，未发送邮件。"}

    def run_once(self, *, principal=None, today: date | None = None,
                 actor: str = "scheduler") -> dict:
        today = today or datetime.now(SHANGHAI).date()
        with self._lock:
            result = {"status": "success", "as_of": today.isoformat(), "actor": actor,
                      "checked_count": 0, "candidate_count": 0, "created_count": 0,
                      "duplicate_or_changed_count": 0, "outside_window_or_unconfirmed_count": 0,
                      "channel": "in_app", "source": "database obligations",
                      "mail_status": self._mail_status(), "created_obligation_ids": [],
                      "email_accepted_count": 0, "email_failed_count": 0,
                      "email_duplicate_or_changed_count": 0, "email_unverified_count": 0,
                      "threshold_policy": "分段窗口30/60/90；逾期单列，持久值-1；同义务/修订/窗口/渠道只预留一次发送。"}
            try:
                # Explicit class capability avoids mistaking dynamic mock attributes for SQL support.
                if callable(getattr(type(self.repository), "due_obligation_window", None)):
                    window = self.repository.due_obligation_window(principal, today=today)
                    rows = window["items"]
                    result["checked_count"] = window["active_count"]
                else:
                    rows = self.repository.list_active_obligations(principal)
                    result["checked_count"] = len(rows)
                candidates = build_due_candidates(rows, today=today)
                result["candidate_count"] = len(candidates)
                result["outside_window_or_unconfirmed_count"] = result["checked_count"] - len(candidates)
                for candidate in candidates:
                    threshold = -1 if candidate["threshold"] == "overdue" else int(candidate["threshold"])
                    inserted = self.repository.insert_notification_if_absent(
                        candidate["obligation_id"], candidate["revision"], threshold,
                        channel="in_app", message=candidate["message"])
                    if inserted:
                        result["created_count"] += 1
                        result["created_obligation_ids"].append(candidate["obligation_id"])
                    else:
                        result["duplicate_or_changed_count"] += 1
                    if result["mail_status"]["status"] == "ready":
                        reserved = self.repository.reserve_email_notification(
                            candidate["obligation_id"], candidate["revision"], threshold,
                            message=candidate["message"])
                        if reserved["status"] == "unverified":
                            result["email_unverified_count"] += 1
                        elif reserved["status"] != "reserved":
                            result["email_duplicate_or_changed_count"] += 1
                        else:
                            try:
                                sent = self.mailer.send(reserved["recipient"], "合同履约到期提醒", reserved["message"])
                                accepted = (isinstance(sent, dict) and sent.get("status") == "sent"
                                            and sent.get("accepted", True) is True)
                                failure_reason = None if accepted else safe_mail_failure_reason(outcome=sent)
                            except Exception as error:
                                accepted = False
                                failure_reason = safe_mail_failure_reason(error=error)
                            self.repository.finish_email_notification(reserved["notification_id"], accepted=accepted,
                                                                      failure_reason=failure_reason)
                            result["email_accepted_count" if accepted else "email_failed_count"] += 1
                if result["mail_status"]["status"] != "ready":
                    mail_reason = result["mail_status"]["reason"]
                else:
                    mail_reason = (f"SMTP接受{result['email_accepted_count']}条（不代表收件箱投递），失败或结果未确认"
                                   f"{result['email_failed_count']}条不会自动重试；未经验证邮箱{result['email_unverified_count']}条仅保留站内提醒。")
                result["message"] = "站内提醒检查已完成；重复通知未再次创建。" + mail_reason
            except Exception:
                # Database exceptions can contain connection details. Do not
                # return their text through a public callback or evidence file.
                # 已去重也代表本轮处理了候选。后续写入仍失败时继续部分失败的退避。
                processed = result["created_count"] or result["duplicate_or_changed_count"]
                result["status"] = "partial" if processed else "unavailable"
                result["message"] = ("提醒检查未全部完成，数据库或通知记账暂不可用；已写入站内通知保留。"
                                     "邮件可能已尝试发送，待人工核对，不自动重试；不将未知结果记为成功。")
            result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
            if result["status"] == "partial":
                self._consecutive_partial_runs += 1
            else:
                self._consecutive_partial_runs = 0
            self._last_run = result
            return result

    def retry_delay_seconds(self, *, base_seconds: float = 10, partial_base_seconds: float = 60,
                            partial_max_seconds: float = 600) -> float:
        """partial 状态下采用指数退避，避免按固定短周期重复扫描。"""
        if self._last_run and self._last_run.get("status") == "partial" and self._consecutive_partial_runs > 0:
            delay = partial_base_seconds
            for _ in range(self._consecutive_partial_runs - 1):
                if delay >= partial_max_seconds:
                    break
                delay *= 2
            return min(delay, partial_max_seconds)
        return base_seconds

    def _run_scheduled(self, scheduler):
        with self._scheduled_run_lock:
            if self._scheduler is not scheduler:
                return None
            result = self.run_once(actor="scheduler")
            if result["status"] in {"unavailable", "partial"} and self._scheduler is scheduler:
                # 只提前同一 Cron 作业的下次执行时间，继续由其限制单实例并恢复每日时刻。
                retry_at = datetime.now(timezone.utc) + timedelta(seconds=self.retry_delay_seconds())
                job = scheduler.get_job(DAILY_REMINDER_JOB_ID)
                if job is not None and job.next_run_time is not None and retry_at < job.next_run_time:
                    job.modify(next_run_time=retry_at)
            return result

    def start(self) -> dict:
        """Cron runs only while this application process is running."""
        if self._scheduler is not None and self._scheduler.running:
            return self.status()
        run_result = self.run_once(actor="startup_catchup")
        if run_result is not self._last_run:
            # 兼容直接 monkeypatch run_once 的外部测试探针，同步记录 partial 退避状态。
            self._last_run = run_result
            if isinstance(run_result, dict) and run_result.get("status") == "partial":
                self._consecutive_partial_runs += 1
            else:
                self._consecutive_partial_runs = 0
        if not isinstance(run_result, dict) or run_result.get("status") != "success":
            return self.status()
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
        scheduler.add_job(self._run_scheduled, CronTrigger(hour=self.hour, minute=0, timezone="Asia/Shanghai"),
                          args=(scheduler,), id=DAILY_REMINDER_JOB_ID, replace_existing=True,
                          max_instances=1, coalesce=True, misfire_grace_time=3600)
        self._scheduler = scheduler
        try:
            scheduler.start()
        except Exception:
            self.stop()
            raise
        return self.status()

    def stop(self) -> None:
        scheduler = self._scheduler
        self._scheduler = None
        if scheduler is not None and scheduler.running:
            # 已进入的补检可以完成本轮记账；后续回调会检查调度器归属并直接返回。
            with self._scheduled_run_lock:
                scheduler.shutdown(wait=False)

    def status(self) -> dict:
        return {"running": bool(self._scheduler is not None and self._scheduler.running),
                "schedule": f"每日{self.hour:02d}:00 Asia/Shanghai。支持启动补检、失败后补检和手动触发，关闭服务后停止。",
                "last_run": reminder_run_summary(self._last_run), "mail_status": self._mail_status(),
                "consecutive_partial_runs": self._consecutive_partial_runs}
