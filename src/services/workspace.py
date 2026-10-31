"""Shared owner-scoped W4 use cases for both HTTP and native Gradio callbacks."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from pathlib import Path
import threading
import time
from typing import Any

from src.runtime import ROOT
from src.auth.service import AuthService, Principal
from src.persistence.database import Database, StoreError
from src.persistence.repository import Repository
from src.services.review import ReviewError, ReviewService, MAX_FILE_BYTES, _validate_container

ANON_COOKIE = "contract_anon"
AUTH_COOKIE = "contract_auth"


class WorkspaceFacade:
    def __init__(self, review_service: ReviewService, database: Database):
        self.service = review_service
        self.database = database
        self.repository = Repository(database)
        self.auth = AuthService(database)
        self._lock = threading.RLock()
        self._owners: dict[str, Principal] = {}
        self._recent: dict[Principal, list[str]] = {}
        self._pending: dict[str, dict] = {}
        self.persistence_metrics: dict[str, dict] = {}

    @staticmethod
    def _cookies(request) -> dict:
        # The middleware and endpoint may receive different Request instances.
        # Gradio keeps the underlying Starlette request in .request.
        underlying = getattr(request, "request", None) or request
        state = getattr(underlying, "state", None)
        established = getattr(state, "workspace_cookies", None)
        if isinstance(established, dict):
            return dict(established)
        return dict(getattr(request, "cookies", {}) or {})

    def anonymous(self, request) -> Principal:
        raw = self._cookies(request).get(ANON_COOKIE)
        if not raw:
            raise StoreError(401, "anonymous_session_missing", "请刷新页面以建立本次匿名会话。")
        return self.auth.anonymous_principal(raw)

    def principal(self, request, *, allow_fallback=False) -> Principal:
        cookie = self._cookies(request).get(AUTH_COOKIE)
        if cookie:
            try:
                return self.auth.authenticate(cookie)
            except StoreError as error:
                if not allow_fallback or error.status_code != 503:
                    raise
        return self.anonymous(request)

    def identity(self, request) -> dict:
        try:
            principal = self.principal(request, allow_fallback=True)
            user = self.auth.public_user(principal) if principal.kind == "user" else {}
            identity = {"kind": principal.kind, "id": principal.id,
                        "email": user.get("email") or user.get("login"),
                        "message": "注册后可显式认领本浏览器匿名记录。" if principal.kind == "anonymous" else "已登录，资料按当前用户隔离。"}
            if principal.kind == "user":
                try:
                    identity["claimable_contracts"] = len(self.repository.list(self.anonymous(request)))
                except StoreError:
                    identity["claimable_contracts"] = None
            return identity
        except StoreError as error:
            return {"kind": "unavailable", "id": None, "email": None, "message": error.message}

    def _record(self, result: dict, principal: Principal, contract_id=None) -> None:
        identifier = result["review_id"]
        # Keep the persisted owner and fallback owner atomic with respect to claim().
        with self._lock:
            self._owners[identifier] = principal
            self._recent.setdefault(principal, []).append(identifier)
            started = time.perf_counter()
            try:
                saved = self.repository.save_review(result, principal, contract_id=contract_id)
                info = {"status": "saved", "database_seconds": round(time.perf_counter() - started, 6),
                        "contract": saved, "message": "本次结果已入库。"}
            except StoreError as error:
                if principal.kind != "anonymous" or error.status_code != 503:
                    # The original successful rule result is still downloadable by its owner.
                    info = {"status": "not_saved", "database_seconds": round(time.perf_counter() - started, 6),
                            "message": error.message, "error_code": error.code}
                else:
                    info = {"status": "pending", "database_seconds": round(time.perf_counter() - started, 6),
                            "message": "数据库不可用；本次匿名规则结果已保存，当前会话仍可查看和下载。"}
                    self._pending[identifier] = {"result": deepcopy(result), "principal": principal,
                                                 "contract_id": contract_id}
            self.persistence_metrics[identifier] = info

    def _flush_pending(self, principal):
        with self._lock:
            pending = [(key, value) for key, value in self._pending.items() if value["principal"] == principal]
        for identifier, item in pending:
            self.repository.save_review(item["result"], principal, contract_id=item["contract_id"])
            with self._lock:
                self._pending.pop(identifier, None)
                self.persistence_metrics[identifier] = {"status": "saved_after_recovery",
                                                         "message": "数据库恢复，当前会话记录已幂等补入。"}

    def upload(self, request, path, mode="rule_based", contract_id=None, on_progress=None,
               scenario_override=""):
        principal = self.principal(request, allow_fallback=True)
        if contract_id:
            self.repository.get(contract_id, principal)  # Check ownership before running expensive rules.
        result = self.service.review_path(path, mode=mode, on_progress=on_progress,
                                          scenario_override=scenario_override)
        self._record(result, principal, contract_id or None)
        if on_progress:
            on_progress(self.persistence_metrics[result["review_id"]]["message"])
        return result

    def review_bytes(self, request, data, filename, mode="rule_based", contract_id=None,
                     scenario_override=""):
        principal = self.principal(request, allow_fallback=True)
        if contract_id:
            self.repository.get(contract_id, principal)
        result = self.service.review_bytes(data, filename, mode=mode,
                                           scenario_override=scenario_override)
        self._record(result, principal, contract_id or None)
        return result

    def get_review(self, request, review_id):
        principal = self.principal(request, allow_fallback=True)
        try:
            self._flush_pending(principal)
            return self.repository.get_review(review_id, principal)
        except StoreError as error:
            # A denied/missing DB row must never be bypassed by the file fallback.
            if error.status_code != 503:
                raise
        with self._lock:
            allowed = self._owners.get(review_id) == principal
        if not allowed:
            raise StoreError(404, "review_not_found", "未找到属于当前身份的审查记录。")
        return self.service.get(review_id)

    def latest_review(self, request):
        principal = self.principal(request, allow_fallback=True)
        with self._lock:
            recent = list(self._recent.get(principal, []))
        for identifier in reversed(recent):
            try:
                return self.get_review(request, identifier)
            except StoreError as error:
                if error.status_code != 404:
                    raise
        # An unavailable database is a read failure, not evidence of no reviews.
        reviews = self.repository.list_reviews(principal)
        if reviews:
            latest = max(reviews, key=lambda value: value.get("created_at_utc") or "")
            return self.repository.get_review(latest["review_id"], principal)
        return None

    def library(self, request, query="", contract_type="", date_from="", date_to=""):
        health = self.database.health()
        try:
            principal = self.principal(request)
            self._flush_pending(principal)
            items = self.repository.list(principal, title=query or None, contract_type=contract_type or None,
                                         date_from=date_from or None, date_to=date_to or None)
            return {"items": items, "identity": self.identity(request), "db_status": health,
                    "message": "当前身份真实入库资料；不含无归属历史隔离记录。"}
        except StoreError as error:
            return {"items": [], "identity": self.identity(request), "db_status": health,
                    "message": error.message}

    def analytics(self, request):
        from src.services.analytics import build_analytics
        health = self.database.health()
        try:
            reviews = self.repository.list_reviews(self.principal(request))
            return {**build_analytics(reviews), "db_status": health}
        except StoreError as error:
            return {"charts": [], "summary": {}, "db_status": health, "message": error.message}

    def obligations(self, request):
        from src.notify.service import threshold_for
        health = self.database.health()
        try:
            principal = self.principal(request)
            items = self.repository.list_obligations(principal)
            counts = {"within_30": 0, "within_60": 0, "within_90": 0, "expired": 0}
            from zoneinfo import ZoneInfo
            from datetime import datetime
            today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
            for item in items:
                if item.get("status") != "open":
                    continue
                value = item.get("due_date")
                if not value:
                    continue
                due = date.fromisoformat(str(value)[:10])
                days = (due - today).days
                if days < 0:
                    counts["expired"] += 1
                else:
                    for limit in (30, 60, 90):
                        counts[f"within_{limit}"] += int(days <= limit)
            return {"items": items, "notifications": self.repository.list_notifications(principal),
                    "contracts": self.repository.list(principal), "metrics": counts,
                    "identity": self.identity(request), "db_status": health,
                    "message": "日期仅来自有依据的人工录入；30/60/90天卡为累计范围，不可相加。"}
        except StoreError as error:
            return {"items": [], "notifications": [], "contracts": [],
                    "metrics": {key: None for key in ("within_30", "within_60", "within_90", "expired")},
                    "identity": self.identity(request), "db_status": health, "message": error.message}

    def add_obligation(self, request, contract_id, description, due_date, source_note):
        return self.repository.save_obligation(self.principal(request), contract_id, description,
                                               due_date, source_note)

    def due_date_candidate(self, request, contract_id, review_id=None):
        """Read a scoped review's original text; extraction never saves an obligation."""
        from src.services.due_dates import extract_due_date
        contract = self.repository.get(contract_id, self.principal(request))
        selected = review_id or contract.get("latest_review_id")
        if not selected or selected not in {row["review_id"] for row in contract["reviews"]}:
            raise StoreError(404, "review_not_found", "未找到所选合同下属于当前身份的审查正文。")
        review = self.get_review(request, selected)
        return {**extract_due_date((review.get("rule_result") or {}).get("text") or ""),
                "contract_id": contract["id"], "review_id": selected,
                "input_sha256": review["input_sha256"], "source": "review.rule_result.text",
                "selection": "specified_review" if review_id else "latest_review",
                "persisted": False, "confirmation_required": True}

    def run_reminders(self, request):
        from src.notify.service import ReminderService
        return ReminderService(self.repository).run_once(principal=self.principal(request), actor="manual")

    def claim(self, request):
        user = self.principal(request)
        if user.kind != "user":
            raise StoreError(401, "login_required", "请先注册或登录，再显式认领当前匿名记录。")
        anonymous = self.anonymous(request)
        with self._lock:
            self._flush_pending(anonymous)
            result = self.repository.claim_anon(anonymous, user)
            for identifier, owner in list(self._owners.items()):
                if owner == anonymous:
                    self._owners[identifier] = user
                    self._recent.setdefault(user, []).append(identifier)
            self._recent.pop(anonymous, None)
        return result

    def delete_contract(self, request, contract_id, confirmed=False):
        if confirmed is not True:
            raise StoreError(422, "confirmation_required", "请先勾选确认；仅归档业务记录，不删除原始文件。")
        return self.repository.archive(contract_id, self.principal(request))

    def export_link(self, request, contract_id, confirmed=False):
        if confirmed is not True:
            raise StoreError(422, "confirmation_required", "导出前请再次确认当前合同。")
        self.repository.get(contract_id, self.principal(request))
        return "/api/contracts/" + str(contract_id) + "/export?confirmed=true"

    def compare(self, request, left_id="", right_id="", left_path=None, right_path=None):
        from src.version_diff.service import compare_files, compare_reviews
        if left_id and right_id:
            return compare_reviews(self.get_review(request, left_id), self.get_review(request, right_id))
        if not left_path or not right_path:
            raise StoreError(422, "comparison_inputs_missing", "请选择两份真实文件或两次属于当前身份的审查。")
        for value in (left_path, right_path):
            path = Path(value).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file():
                raise StoreError(422, "invalid_comparison_path", "对比文件必须是本项目受控上传文件。")
            if path.stat().st_size > MAX_FILE_BYTES:
                raise StoreError(413, "file_too_large", "对比文件超过5 MiB。")
            _validate_container(path.read_bytes(), path.suffix.lower())
        return compare_files(Path(left_path), Path(right_path))

    def overview(self, request):
        analytics = self.analytics(request)
        library = self.library(request)
        obligations = self.obligations(request)
        summary = analytics.get("summary") or {}
        metrics = {name: summary.get(name) for name in
                   ("reviewed_contracts", "review_count", "today_review_count", "high_risk_contracts")}
        metrics["due_within_90"] = obligations["metrics"].get("within_90") if obligations["items"] else None
        metrics["notification_count"] = len(obligations["notifications"]) if obligations["items"] else None
        return {"identity": self.identity(request), "db_status": self.database.health(), "metrics": metrics,
                "contracts": library["items"][:5], "message": library["message"],
                "review_status": self.service.readiness()}
