"""Shared owner-scoped W4 use cases for both HTTP and native Gradio callbacks."""
from __future__ import annotations

from collections import OrderedDict
from contextlib import ExitStack
from copy import deepcopy
from functools import cached_property
from pathlib import Path
import threading
import time
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from src.agents.obligation_candidates import (
    OCR_CONFIRMATION_MESSAGE, input_uses_ocr, review_obligation_candidates,
)
from src.runtime import ROOT
from src.auth.service import AuthService, Principal
from src.notify.service import ReminderService, reminder_run_summary
from src.persistence.database import Database, StoreError
from src.persistence.repository import Repository, candidate_obligation_id
from src.services.review import ReviewError, ReviewService, MAX_FILE_BYTES, _validate_container

ANON_COOKIE = "contract_anon"
AUTH_COOKIE = "contract_auth"
MEMORY_RETENTION_NOTICE = "暂存于本次会话内存，进程重启即失效；如需长期保留请登录后再审一次。"
MAX_MANUAL_REMINDER_SUMMARIES = 128


class WorkspaceFacade:
    def __init__(self, review_service: ReviewService, database: Database):
        self.service = review_service
        self.database = database
        self.repository = Repository(database)
        self.reminders = ReminderService(self.repository)
        self.auth = AuthService(database)
        self._lock = threading.RLock()
        self._owners: dict[str, Principal] = {}
        self._recent: dict[Principal, list[str]] = {}
        self._pending: dict[str, dict] = {}
        self._manual_reminder_runs: OrderedDict[Principal, dict] = OrderedDict()
        self.persistence_metrics: dict[str, dict] = {}
        self.human_review_store = None
        self.direction_service = None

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
                info = {"status": "saved", "persisted": True, "database_seconds": round(time.perf_counter() - started, 6),
                        "contract": saved, "message": "本次结果已入库。"}
            except StoreError as error:
                if principal.kind != "anonymous" or error.status_code != 503:
                    # The original successful rule result is still downloadable by its owner.
                    info = {"status": "not_saved", "persisted": False, "database_seconds": round(time.perf_counter() - started, 6),
                            "message": error.message, "error_code": error.code}
                else:
                    info = {"status": "pending", "persisted": False, "database_seconds": round(time.perf_counter() - started, 6),
                            "message": "数据库不可用；本次匿名规则结果" + MEMORY_RETENTION_NOTICE + "当前会话仍可查看和下载。"}
                    self._pending[identifier] = {"result": deepcopy(result), "principal": principal,
                                                 "contract_id": contract_id}
            self.persistence_metrics[identifier] = info

    def _flush_pending(self, principal):
        failures, saved_count = [], 0
        with self._lock:
            pending = [(key, value) for key, value in self._pending.items() if value["principal"] == principal]
            for identifier, item in pending:
                try:
                    self.repository.save_review(item["result"], principal, contract_id=item["contract_id"])
                except (StoreError, SQLAlchemyError) as error:
                    failure = {"review_id": identifier,
                               "error_code": error.code if isinstance(error, StoreError) else "database_unavailable",
                               "message": (error.message if isinstance(error, StoreError) else "项目数据库暂不可用。")
                                          + " " + MEMORY_RETENTION_NOTICE}
                    failures.append(failure)
                    self.persistence_metrics[identifier] = {**failure, "status": "pending", "persisted": False}
                    continue
                self._pending.pop(identifier, None)
                saved_count += 1
                self.persistence_metrics[identifier] = {"status": "saved_after_recovery", "persisted": True,
                                                         "message": "数据库恢复，当前会话记录已幂等补入。"}
        return {"saved_count": saved_count, "failures": failures}

    def _history_lookup(self, principal, contract_id=None):
        def lookup(input_sha256):
            try:
                return self.repository.previous_same_content(principal, input_sha256, contract_id=contract_id)
            except (StoreError, SQLAlchemyError):
                # The optional lookup never blocks this review or its normal persistence path.
                return None

        return lookup

    @cached_property
    def _config_stores(self):
        from src.services.clause_library import ClauseLibraryStore
        from src.services.custom_rules import CustomRuleStore
        from src.services.library_search import ContractTagStore
        from src.services.playbooks import PlaybookStore

        root = self.service.root
        return {
            "custom_rules": CustomRuleStore(root),
            "clause_library": ClauseLibraryStore(storage_dir=root / ".runtime/clause-library"),
            "playbooks": PlaybookStore(storage_dir=root / ".runtime/playbooks"),
            "contract_tags": ContractTagStore(root=root),
        }

    def _custom_rules_store(self):
        return self._config_stores["custom_rules"]

    def list_custom_rules(self, request):
        principal = self.principal(request, allow_fallback=True)
        return {"items": self._custom_rules_store().list_rules(principal)}

    def add_custom_rule(self, request, name: str, keywords, risk_level: str = "中", advice: str = ""):
        principal = self.principal(request, allow_fallback=True)
        try:
            rule = self._custom_rules_store().add_rule(principal, name, keywords, risk_level=risk_level, advice=advice)
        except ValueError as error:
            raise StoreError(422, "invalid_custom_rule", str(error)) from None
        return {"item": rule, "items": self._custom_rules_store().list_rules(principal)}

    def add_custom_rule_presets(self, request):
        principal = self.principal(request, allow_fallback=True)
        try:
            items = self._custom_rules_store().add_presets(principal)
        except ValueError as error:
            raise StoreError(422, "invalid_custom_rule", str(error)) from None
        return {"items": items}

    def delete_custom_rule(self, request, rule_id: str):
        principal = self.principal(request, allow_fallback=True)
        deleted = self._custom_rules_store().delete_rule(principal, rule_id)
        if not deleted:
            raise StoreError(404, "custom_rule_not_found", "未找到当前身份下的该条自定义红线。")
        return {"deleted": True, "items": self._custom_rules_store().list_rules(principal)}

    def _revision_origin(self, principal, contract_id, base_review_id):
        if not base_review_id:
            return None
        base = self.repository.get_review(base_review_id, principal)
        if base["db_contract_id"] != contract_id:
            raise StoreError(422, "revision_source_mismatch", "所选基准审查须属于要上传修订版的合同。")
        return {"kind": "revision", "association": "linked", "source_review_id": base["review_id"],
                "source_contract_id": contract_id}

    def upload(self, request, path, mode="rule_based", contract_id=None, on_progress=None,
               scenario_override="", stance="neutral", orchestration="", rag_calibrate: bool = False,
               base_review_id=None):
        principal = self.principal(request, allow_fallback=True)
        origin = self._revision_origin(principal, contract_id, base_review_id)
        if contract_id:
            self.repository.get(contract_id, principal)  # Check ownership before running expensive rules.
        custom_rules = self._custom_rules_store().list_rules(principal)
        result = self.service.review_path(path, mode=mode, on_progress=on_progress,
                                          scenario_override=scenario_override,
                                          stance=stance, orchestration=orchestration,
                                          custom_rules=custom_rules,
                                          rag_calibrate=bool(rag_calibrate),
                                          history_lookup=self._history_lookup(principal, contract_id))
        if origin:
            result["version_origin"] = origin
        self._record(result, principal, contract_id or None)
        if on_progress:
            on_progress(self.persistence_metrics[result["review_id"]]["message"])
        return result

    def review_bytes(self, request, data, filename, mode="rule_based", contract_id=None,
                     scenario_override="", stance="neutral", orchestration="", rag_calibrate: bool = False,
                     audit_action: str = "review_submit", base_review_id=None, version_origin=None):
        principal = self.principal(request, allow_fallback=True)
        origin = version_origin or self._revision_origin(principal, contract_id, base_review_id)
        if contract_id:
            self.repository.get(contract_id, principal)
        custom_rules = self._custom_rules_store().list_rules(principal)
        result = self.service.review_bytes(data, filename, mode=mode,
                                           scenario_override=scenario_override,
                                           stance=stance, orchestration=orchestration,
                                           custom_rules=custom_rules,
                                           rag_calibrate=bool(rag_calibrate),
                                           history_lookup=self._history_lookup(principal, contract_id))
        if origin:
            result["version_origin"] = origin
        self._record(result, principal, contract_id or None)
        self._audit(
            principal,
            audit_action,
            target_id=str(result.get("review_id") or ""),
            target_name=str(result.get("filename") or filename),
            detail=f"模式={result.get('mode')}，立场={stance}",
        )
        return result

    def review_pasted_text(
        self,
        request,
        text: str,
        *,
        title: str = "",
        mode: str = "rule_based",
        contract_id: str | None = None,
        scenario_override: str = "",
        stance: str = "neutral",
        orchestration: str = "",
        rag_calibrate: bool = False,
        audit_action: str = "paste_review",
        base_review_id: str | None = None,
        version_origin: dict | None = None,
    ) -> dict[str, Any]:
        content = str(text or "").strip()
        if not content:
            raise ReviewError(422, "empty_text", "请先粘贴要审查的合同文本内容。")
        raw_bytes = content.encode("utf-8")
        if len(raw_bytes) > MAX_FILE_BYTES:
            raise ReviewError(413, "file_too_large", "粘贴文本体积超过系统允许上限。")
        clean_title = Path(str(title or "").strip()).name
        for bad in ("<", ">", ":", '"', "/", "\\", "|", "?", "*"):
            clean_title = clean_title.replace(bad, "_")
        if not clean_title:
            clean_title = "粘贴文本审查.txt"
        elif not clean_title.lower().endswith(".txt"):
            clean_title = f"{clean_title}.txt"
        return self.review_bytes(
            request,
            raw_bytes,
            clean_title,
            mode=mode,
            contract_id=contract_id or None,
            scenario_override=scenario_override,
            stance=stance,
            orchestration=orchestration,
            rag_calibrate=bool(rag_calibrate),
            audit_action=audit_action,
            base_review_id=base_review_id,
            version_origin=version_origin,
        )

    def get_review(self, request, review_id, *, flush_pending=True):
        principal = self.principal(request, allow_fallback=True)
        try:
            if flush_pending:
                self._flush_pending(principal)
            result = self.repository.get_review(review_id, principal)
        except StoreError as error:
            # A denied/missing DB row must never be bypassed by the file fallback.
            if error.status_code != 503:
                raise
            with self._lock:
                allowed = self._owners.get(review_id) == principal
            if not allowed:
                raise StoreError(404, "review_not_found", "未找到属于当前身份的审查记录。")
            result = self.service.get(review_id)
            if not input_uses_ocr(result.get('rule_result') or {}):
                return result
        return {**result, 'obligation_candidates': review_obligation_candidates(result.get('rule_result') or {})}

    def archived_review(self, request, review_id):
        return self.repository.get_review(review_id, self.principal(request), archived_only=True)

    def finding_reviews(self, request, review_id, *, archived=False):
        return {"review_id": review_id,
                "items": self.repository.list_finding_reviews(self.principal(request), review_id, archived_only=archived)}

    def save_finding_review(self, request, review_id, finding_id, note, *, confirmed=False):
        return self.repository.save_finding_review(self.principal(request), review_id, finding_id, note,
                                                    confirmed=confirmed)

    def direction_annotations(self, request, review_id):
        # Read the same saved, owner-scoped candidates. No retrieval or review rerun.
        payload = self.get_review(request, review_id)
        from .direction import DirectionAnnotator, DirectionError
        try:
            return (self.direction_service or DirectionAnnotator()).annotate(payload)
        except DirectionError:
            raise ReviewError(422, 'direction_source_unavailable', '当前候选的原文定位不完整，方向标注暂不可用。') from None

    def review_batch(self, request, files, roles=None, *, inspect_only=False,
                     stance: str = "neutral", rag_calibrate: bool = False):
        from src.services.batch_review import inspect_batch, review_batch
        principal = self.principal(request, allow_fallback=True)
        if inspect_only:
            items = inspect_batch(files, roles)
            return {'items': [{key: row[key] for key in ('filename', 'role', 'inferred', 'page_count', 'error')}
                              for row in items], 'review_started': False}

        def record(result):
            self._record(result, principal)
            return self.persistence_metrics[result['review_id']]

        return review_batch(self.service, files, roles, on_result=record,
                            history_lookup=self._history_lookup(principal),
                            stance=stance, rag_calibrate=rag_calibrate)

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

    def _adoption_store(self):
        if self.human_review_store is None:
            from src.services.human_review import HumanReviewStore
            self.human_review_store = HumanReviewStore()
        return self.human_review_store

    def adoption_history(self, request, review_id):
        self.get_review(request, review_id)
        actor = self.principal(request, allow_fallback=True)
        if actor.kind != 'user':
            return {'records': [], 'revision': 'login_required', 'skipped_rows': [],
                    'human_review_completed': False, 'message': '登录后可回看和导出自己的建议采纳台账。'}
        return self._adoption_store().read_adoptions(actor, review_id)

    def save_adoption(self, request, review_id, suggestion_id, decision):
        from src.services.llm import LLMConfig
        config = LLMConfig.from_environment(read_key=False)
        if not config.enabled or not config.approved or config.approval_problem():
            raise StoreError(403, 'llm_adoption_disabled', 'LLM未启用或授权配置不满足要求，未写入建议采纳台账。')
        result = self.get_review(request, review_id)
        actor = self.principal(request, allow_fallback=True)
        try:
            return self._adoption_store().save_adoption(result, suggestion_id, decision, actor, config=config)
        except ValueError as error:
            raise StoreError(422, 'adoption_invalid', str(error)) from None
        except OSError:
            raise StoreError(503, 'adoption_unavailable', '采纳台账暂不可写；结果未确认，请刷新核对，未将未知结果标为成功。') from None

    def export_adoptions(self, request, review_id):
        self.get_review(request, review_id)
        actor = self.principal(request, allow_fallback=True)
        if actor.kind != 'user':
            raise StoreError(401, 'adoption_login_required', '请登录后导出自己的建议采纳台账。')
        return self._adoption_store().export_adoptions(actor, review_id)

    def library(self, request, query="", contract_type="", date_from="", date_to="", *, archived=False, scenario=""):
        health = self.database.health()
        try:
            principal = self.principal(request)
            if not archived:
                self._flush_pending(principal)
            items = self.repository.list(principal, title=query or None, contract_type=contract_type or None,
                                         date_from=date_from or None, date_to=date_to or None, archived=archived,
                                         scenario=scenario or None, with_latest_scenario=True)
            return {"items": items, "identity": self.identity(request), "db_status": health,
                    "message": "当前身份真实入库资料；不含无归属历史隔离记录。"}
        except StoreError as error:
            return {"items": [], "identity": self.identity(request), "db_status": health,
                    "message": error.message}

    @staticmethod
    def _parse_iso_date_range(start_date: str | None, end_date: str | None):
        from datetime import date as _date

        def _one(val: str | None):
            raw = str(val or "").strip()
            if not raw:
                return None
            try:
                return _date.fromisoformat(raw[:10])
            except ValueError as err:
                raise ReviewError(422, "invalid_date_range", "日期格式须为 YYYY-MM-DD，且开始日期不能晚于结束日期。") from err

        s_d = _one(start_date)
        e_d = _one(end_date)
        if s_d and e_d and s_d > e_d:
            raise ReviewError(422, "invalid_date_range", "日期格式须为 YYYY-MM-DD，且开始日期不能晚于结束日期。")
        return s_d, e_d

    def analytics(self, request, *, start_date: str | None = None, end_date: str | None = None):
        from src.services.analytics import build_analytics
        from src.services.counterparty_profile import build_hot_rules_drilldown, render_hot_rules_html

        start_d, end_d = self._parse_iso_date_range(start_date, end_date)
        start_iso = start_d.isoformat() if start_d else None
        end_iso = end_d.isoformat() if end_d else None
        health = self.database.health()
        try:
            reviews = self.repository.list_reviews(self.principal(request))
            payload = build_analytics(reviews, start_date=start_d, end_date=end_d)
            hot_rules = build_hot_rules_drilldown(reviews, start_date=start_iso, end_date=end_iso)
            return {
                **payload,
                "hot_rules": hot_rules,
                "hot_rules_html": render_hot_rules_html(hot_rules, start_date=start_iso, end_date=end_iso),
                "db_status": health,
            }
        except StoreError as error:
            return {
                "charts": [],
                "summary": {},
                "hot_rules": [],
                "hot_rules_html": render_hot_rules_html([], start_date=start_iso, end_date=end_iso),
                "db_status": health,
                "message": error.message,
            }

    def obligations(self, request):
        from datetime import datetime
        from src.notify.service import SHANGHAI, summarize_obligations

        health = self.database.health()
        last_manual_run = None
        try:
            principal = self.principal(request)
            with self._lock:
                last_manual_run = deepcopy(self._manual_reminder_runs.get(principal))
            items = self.repository.list_obligations(principal)
            today = datetime.now(SHANGHAI).date()
            counts = self.repository.obligation_metrics(principal, today=today)
            return {"items": items, "notifications": self.repository.list_notifications(principal, include_archived=True),
                    "contracts": self.repository.list(principal), "metrics": counts,
                    "expiring_contracts": summarize_obligations(items, today=today)["expiring_contracts"],
                    "identity": self.identity(request), "db_status": health,
                    "last_manual_run": last_manual_run, "scheduler": self.reminders.status(),
                    "message": "日期仅来自有依据的人工录入；30/60/90天卡为累计范围，不可相加。"}
        except StoreError as error:
            return {"items": [], "notifications": [], "contracts": [],
                    "metrics": {key: None for key in ("within_30", "within_60", "within_90", "expired")},
                    "identity": self.identity(request), "db_status": health, "message": error.message,
                    "last_manual_run": last_manual_run, "scheduler": self.reminders.status()}

    def add_obligation(self, request, contract_id, description, due_date, source_note, *, source_review_id=None,
                       source_clause_index=None):
        from src.services.source_evidence import evidence_at

        principal = self.principal(request)
        evidence = None
        if source_review_id:
            review = self.repository.get_review(source_review_id, principal)
            if review["db_contract_id"] != contract_id:
                raise StoreError(422, "obligation_source_mismatch", "履约原文须属于所选合同。")
            evidence = {"review_id": review["review_id"]}
            if source_clause_index is not None:
                rule = review.get("rule_result") or {}
                clauses = (rule.get("extraction_result") or {}).get("clauses") or rule.get("clauses") or []
                if type(source_clause_index) is not int or not 0 <= source_clause_index < len(clauses):
                    raise StoreError(422, "invalid_obligation_evidence", "未找到当前版本的来源条款。")
                clause = clauses[source_clause_index]
                evidence = evidence_at(review, clause.get("start_offset"), clause.get("end_offset"))
                if not evidence or evidence.get("clause_index") != source_clause_index:
                    raise StoreError(422, "invalid_obligation_evidence", "当前版本缺少可核对的条款位置。")
        return self.repository.save_obligation(principal, contract_id, description, due_date, source_note, evidence=evidence)

    def change_obligation(self, request, obligation_id, *, action, expected_revision, due_date=None, source_note=None):
        return self.repository.change_obligation(self.principal(request), obligation_id,
            action=action, expected_revision=expected_revision, due_date=due_date, source_note=source_note)

    def obligation_candidates(self, request, review_id):
        result = self.get_review(request, review_id)
        candidates = result['obligation_candidates']
        contracts = self.repository.list(self.principal(request))
        contract = next((row for row in contracts if review_id in {r['review_id'] for r in row['reviews']}), None)
        if contract is None:
            raise StoreError(409, 'candidate_review_not_saved', '本次审查尚未入库，请先保存合同再加入履约。')
        existing = {row["id"] for row in self.repository.list_obligations(self.principal(request))
                    if row["contract_id"] == contract["id"]}
        for item in candidates['items']:
            item['saved'] = candidate_obligation_id(contract['id'], item['id']) in existing
        return {**candidates, 'review_id': review_id, 'contract_id': contract['id'], 'persisted': False}

    def add_obligation_candidates(self, request, review_id, selections):
        # Serialize validation/read/write for simultaneous selection callbacks;
        # the existing primary key additionally prevents cross-process duplicates.
        with self.database.write_lock:
            return self._add_obligation_candidates(request, review_id, selections)

    def _add_obligation_candidates(self, request, review_id, selections):
        from datetime import date
        from src.services.source_evidence import evidence_at
        candidates = self.obligation_candidates(request, review_id)
        if not isinstance(selections, list) or len(selections) > candidates['count']:
            raise StoreError(422, 'invalid_candidates', '请提交勾选的候选及确认后的日期。')
        if selections and candidates.get('requires_image_review'):
            raise StoreError(422, 'ocr_candidate_needs_manual_entry', OCR_CONFIRMATION_MESSAGE)
        by_id = {item['id']: item for item in candidates['items']}
        validated = {}
        for selection in selections:
            if not isinstance(selection, dict) or selection.get('id') not in by_id:
                raise StoreError(422, 'invalid_candidates', '候选不属于当前审查。')
            try:
                due = selection.get('due_date')
                if not isinstance(due, str) or date.fromisoformat(due).isoformat() != due:
                    raise ValueError()
            except (ValueError, TypeError):
                raise StoreError(422, 'invalid_due_date', '每条勾选候选都需人工确认 YYYY-MM-DD 日期；未填写的未入库。') from None
            item = by_id[selection['id']]
            if len(item['evidence']) > 4000:
                raise StoreError(422, 'candidate_too_long', '候选原文过长，请对照原文手工拆分录入。')
            validated[item['id']] = (item, due)
        saved = []
        original = self.get_review(request, review_id, flush_pending=False) if validated else {}
        for item, due in validated.values():
            saved.append(self.repository.save_obligation(self.principal(request), candidates['contract_id'],
                item['evidence'], due,
                f"candidate:{item['id']}；review:{review_id}；原文[{item['evidence_start']},{item['evidence_end']})；人工勾选并确认日期；{item['basis']}",
                candidate_key=item['id'],
                evidence=evidence_at(original, item['evidence_start'], item['evidence_end'])))
        return {'items': saved, 'count': len(saved), 'created': sum(not row.get('already_saved') for row in saved),
                'message': '仅保存已勾选且日期已确认的事项；重复候选不覆盖已入库事项，请到履约页编辑。'}

    def due_date_candidate(self, request, contract_id, review_id=None):
        """Read a scoped review's original text; extraction never saves an obligation."""
        from src.services.due_dates import extract_due_date
        contract = self.repository.get(contract_id, self.principal(request))
        selected = review_id or contract.get("latest_review_id")
        if not selected or selected not in {row["review_id"] for row in contract["reviews"]}:
            raise StoreError(404, "review_not_found", "未找到所选合同下属于当前身份的审查正文。")
        review = self.get_review(request, selected)
        rule = review.get("rule_result") or {}
        candidate = extract_due_date(rule.get("text") or "")
        if input_uses_ocr(rule):
            candidate.update(due_date=None, requires_image_review=True,
                             message=OCR_CONFIRMATION_MESSAGE + " 识别片段可在「日期抽取依据与详情」中查看。")
            if candidate["status"] == "extracted":
                candidate["status"] = "needs_review"
        return {**candidate,
                "contract_id": contract["id"], "review_id": selected,
                "input_sha256": review["input_sha256"], "source": "review.rule_result.text",
                "selection": "specified_review" if review_id else "latest_review",
                "persisted": False, "confirmation_required": True}

    def run_reminders(self, request):
        principal = self.principal(request)
        result = ReminderService(self.repository).run_once(principal=principal, actor="manual")
        with self._lock:
            previous = self._manual_reminder_runs.get(principal)
            if previous is None or result["completed_at_utc"] >= previous["completed_at_utc"]:
                self._manual_reminder_runs[principal] = reminder_run_summary(result)
                self._manual_reminder_runs.move_to_end(principal)
                if len(self._manual_reminder_runs) > MAX_MANUAL_REMINDER_SUMMARIES:
                    self._manual_reminder_runs.popitem(last=False)
        return result

    def claim(self, request):
        user = self.principal(request)
        if user.kind != "user":
            raise StoreError(401, "login_required", "请先注册或登录，再显式认领当前匿名记录。")
        anonymous = self.anonymous(request)
        with self._lock:
            flushed = self._flush_pending(anonymous)
            if flushed["failures"]:
                return {"status": "pending", "claimed_contracts": 0, "claimed_reviews": 0,
                        "persisted": False, "errors": flushed["failures"],
                        "message": "匿名结果补写失败，尚未认领；会话内存记录与归属保持不变，请稍后重试。"}
            try:
                result = self.repository.claim_anon(anonymous, user)
            except StoreError as error:
                if error.status_code != 503:
                    raise
                return {"status": "not_claimed", "claimed_contracts": 0, "claimed_reviews": 0,
                        "errors": [{"error_code": error.code, "message": error.message}],
                        "message": "数据库暂不可用，尚未认领；原匿名归属保持不变，请稍后重试。"}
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
        self.repository.get(contract_id, self.principal(request), include_archived=True)
        return "/api/contracts/" + str(contract_id) + "/export?confirmed=true"

    def saved_comparison(self, request, left_id=None, right_id=None):
        from src.version_diff.service import record_comparability

        principal = self.principal(request, allow_fallback=True)
        saved = self.repository.get_comparison(principal, left_id, right_id)
        if saved and "risk_comparable" not in saved:
            left = self.repository.get_review(saved["left"]["review_id"], principal, include_archived=True)
            right = self.repository.get_review(saved["right"]["review_id"], principal, include_archived=True)
            return record_comparability(saved, left, right)
        return saved

    def compare(self, request, left_id="", right_id="", left_path=None, right_path=None):
        from src.version_diff.service import ComparisonInputError, compare_files, compare_reviews
        if left_id and right_id:
            try:
                saved = self.saved_comparison(request, left_id, right_id)
            except StoreError as error:
                if error.status_code != 503:
                    raise
                saved = None
            if saved is not None:
                return saved
            left, right = self.get_review(request, left_id), self.get_review(request, right_id)
            result = compare_reviews(left, right)
            if left.get("db_contract_id") and right.get("db_contract_id"):
                try:
                    saved = self.repository.save_comparison(self.principal(request), left_id, right_id, result)
                except StoreError as error:
                    if error.status_code != 503:
                        raise
                else:
                    if saved is not None:
                        return saved
            return {**result, "comparison_saved": False,
                    "comparison_save_message": "本次比较结果暂未保存。请核对原审查的入库状态和数据库迁移。"}
        if not left_path or not right_path:
            raise StoreError(422, "comparison_inputs_missing", "请选择两份真实文件或两次属于当前身份的审查。")
        # Native Gradio uploads and review archives are separate from source/config files.
        roots = [ROOT / "data/uploads", ROOT / ".runtime/gradio", self.service.storage]
        roots = [Path(root).resolve() for root in roots]
        paths = []
        for value in (left_path, right_path):
            path = Path(value).resolve()
            if not any(path.is_relative_to(root) for root in roots) or not path.is_file():
                raise StoreError(422, "invalid_comparison_path", "对比文件必须位于受控上传目录或审查归档目录。")
            if path.stat().st_size > MAX_FILE_BYTES:
                raise StoreError(413, "file_too_large", "对比文件超过5 MiB。")
            _validate_container(path.read_bytes(), path.suffix.lower())
            paths.append(path)
        from src.data_loader.documents import DocumentOcrPreparing
        try:
            return compare_files(*paths)
        except DocumentOcrPreparing as error:
            raise StoreError(503, "comparison_ocr_preparing", str(error)) from None
        except ComparisonInputError as error:
            raise StoreError(422, "invalid_comparison_inputs", str(error)) from None
        except ValueError:
            raise StoreError(422, "comparison_file_unreadable", "请核对两个文件的正文、格式和扫描件 OCR 状态。") from None

    def analyze_comparison_llm(
        self,
        request,
        *,
        left_id: str = "",
        right_id: str = "",
        left_path: str | None = None,
        right_path: str | None = None,
        stance: str = "neutral",
    ) -> dict[str, Any]:
        """按需对已保存或新上传的两份合同比较结果调用大模型解读商业实质让步与新陷阱。"""
        comparison = self.compare(
            request,
            left_id=left_id,
            right_id=right_id,
            left_path=left_path,
            right_path=right_path,
        )
        left_review = right_review = None
        if left_id and right_id:
            try:
                left_review = self.get_review(request, left_id, flush_pending=False)
                right_review = self.get_review(request, right_id, flush_pending=False)
            except StoreError:
                pass
        from src.agents.revision_llm import analyze_revision_business_impact
        from src.services.llm_engine import LLMRuntimeConfig
        from src.version_diff.revision_report import build_revision_impact

        impact = build_revision_impact(comparison, left_review=left_review, right_review=right_review)
        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        return analyze_revision_business_impact(comparison, impact=impact, stance=stance or "neutral", config=cfg)

    def ask_review_question(
        self,
        request,
        review_id: str,
        question: str,
        *,
        clause_index: int | None = None,
        stance: str = "neutral",
        history: list | None = None,
    ):
        """对指定审查合同按需执行交互式大模型法务追问（强制校验当前身份归属）。"""
        payload = self.get_review(request, review_id)
        from src.agents.contract_qa_llm import MAX_QA_QUESTION_CHARS, ask_contract_question
        from src.services.llm_engine import LLMRuntimeConfig

        clean_q = str(question or "").strip()
        if not clean_q:
            raise StoreError(422, "invalid_qa_question", "请输入要追问的合同问题。")
        if len(clean_q) > MAX_QA_QUESTION_CHARS:
            raise StoreError(422, "invalid_qa_question", f"单次追问请控制在 {MAX_QA_QUESTION_CHARS} 字以内。")
        parsed_clause: int | None = None
        if clause_index is not None and str(clause_index).strip() != "":
            try:
                parsed_clause = int(clause_index)
            except (TypeError, ValueError):
                raise StoreError(422, "invalid_qa_question", "条款索引必须为有效整数。") from None
            if parsed_clause < 0:
                raise StoreError(422, "invalid_qa_question", "条款索引不能为负数。")
        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        return ask_contract_question(
            payload,
            clean_q,
            clause_index=parsed_clause,
            stance=stance or "neutral",
            history=history,
            config=cfg,
        )

    def analyze_batch_conflicts(
        self,
        request,
        review_ids: list[str],
        roles: dict | None = None,
        *,
        stance: str = "neutral",
    ):
        """基于多份已入库/已审查记录按需运行跨文档冲突深审（强制逐件校验当前身份归属）。"""
        if not isinstance(review_ids, list):
            raise StoreError(422, "invalid_batch_conflict_input", "review_ids 必须为审查编号列表。")
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_id in review_ids:
            if not isinstance(raw_id, str) or not raw_id.strip():
                raise StoreError(422, "invalid_batch_conflict_input", "审查编号列表存在空值或非法项。")
            clean_id = raw_id.strip()
            if clean_id not in seen:
                seen.add(clean_id)
                ordered_ids.append(clean_id)
        if not (2 <= len(ordered_ids) <= 20):
            raise StoreError(422, "invalid_batch_conflict_input", "跨文档冲突深审须至少包含 2 份、至多 20 份有效审查记录。")

        documents = []
        role_map = roles if isinstance(roles, dict) else {}
        for rid in ordered_ids:
            review_payload = self.get_review(request, rid)
            rule_res = review_payload.get("rule_result") or {}
            text = str(rule_res.get("text") or "").strip()
            if not text:
                continue
            fname = str(review_payload.get("filename") or rid[:8]).strip()
            role = str(
                role_map.get(rid)
                or role_map.get(fname)
                or review_payload.get("package_role")
                or (review_payload.get("package_context") or {}).get("role")
                or "attachment"
            ).strip()
            documents.append({"review_id": rid, "filename": fname, "role": role, "text": text})

        from src.agents.batch_conflict_llm import analyze_batch_conflicts, render_batch_conflicts_html
        from src.services.llm_engine import LLMRuntimeConfig

        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        res = analyze_batch_conflicts(documents, stance=stance or "neutral", config=cfg)
        return {**res, "html": render_batch_conflicts_html(res)}

    def extract_contract_obligations_llm(
        self,
        request,
        contract_id: str,
        review_id: str | None = None,
    ):
        """按需调用大模型拆解合同里程碑与条件型履约义务（只读候选，绝不写库）。"""
        principal = self.principal(request)
        contract = self.repository.get(contract_id, principal)
        target_rid = str(review_id or "").strip() or contract.get("latest_review_id")
        if not target_rid or target_rid not in {item["review_id"] for item in contract["reviews"]}:
            raise StoreError(404, "review_not_found", "当前合同暂无可拆解的审查记录。")
        payload = self.get_review(request, target_rid)
        from src.agents.obligation_llm import extract_obligations_llm, render_obligation_llm_html
        from src.services.llm_engine import LLMRuntimeConfig

        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        res = extract_obligations_llm(payload, config=cfg)
        from src.services.source_evidence import evidence_at

        rule = payload.get("rule_result") or {}
        original = rule.get("text") or ""
        for item in res.get("items") or []:
            excerpt = item.get("source_excerpt") or ""
            offset = original.find(excerpt) if excerpt else -1
            if offset >= 0 and original.find(excerpt, offset + 1) < 0:
                evidence = evidence_at(payload, offset, offset + len(excerpt))
                item["source_clause_index"] = evidence.get("clause_index")
            if input_uses_ocr(rule):
                item["suggested_due_date"] = None
        return {**res, "contract_id": contract_id, "review_id": target_rid, "html": render_obligation_llm_html(res)}

    def add_custom_rule_pack(self, request, pack_key: str):
        principal = self.principal(request, allow_fallback=True)
        try:
            items = self._custom_rules_store().add_industry_pack(principal, pack_key)
        except ValueError as error:
            raise StoreError(422, "invalid_custom_rule", str(error)) from None
        return {"pack_key": pack_key, "items": items}

    def export_custom_rules(self, request):
        principal = self.principal(request, allow_fallback=True)
        return self._custom_rules_store().export_rules_payload(principal)

    def import_custom_rules(self, request, payload):
        principal = self.principal(request, allow_fallback=True)
        try:
            return self._custom_rules_store().import_rules_payload(principal, payload)
        except ValueError as error:
            raise StoreError(422, "invalid_custom_rule", str(error)) from None

    def draft_missing_clauses(self, request, review_id: str, *, target_labels=None, stance: str = "neutral"):
        """为当前审查合同按需起草缺失必备条款，并附带原文空白槽位清单。"""
        payload = self.get_review(request, review_id)
        from src.agents.clause_draft_llm import draft_missing_clauses, render_clause_draft_html
        from src.services.llm_engine import LLMRuntimeConfig

        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        res = draft_missing_clauses(
            payload,
            target_labels=target_labels,
            stance=stance or "neutral",
            config=cfg,
        )
        return {**res, "review_id": review_id, "html": render_clause_draft_html(res)}

    def export_completed_docx(
        self,
        request,
        review_id: str,
        *,
        selected_rewrite_indices=None,
        blank_fills: dict | None = None,
        drafted_clauses: list | None = None,
        rewrite_overrides: dict | None = None,
    ) -> bytes:
        """导出融合勾选改写 + 空白填补 + 缺失补全条款的完整签约版 Word (.docx)。"""
        payload = self.get_review(request, review_id)
        from src.services.docx_export import build_completed_docx

        original = self.service.original_input_bytes(review_id, payload.get("input_sha256"))
        source_docx = original[1] if original and original[0] == ".docx" else None
        return build_completed_docx(
            payload,
            source_docx_bytes=source_docx,
            selected_rewrite_indices=selected_rewrite_indices,
            blank_fills=blank_fills,
            drafted_clauses=drafted_clauses,
            rewrite_overrides=rewrite_overrides,
        )

    def preview_docx_rewrites(self, payload, selected_rewrite_indices=None, rewrite_overrides=None):
        from src.services.docx_export import preview_docx_rewrites

        original = self.service.original_input_bytes(payload.get("review_id"), payload.get("input_sha256"))
        return preview_docx_rewrites(
            payload, source_docx_bytes=original[1] if original and original[0] == ".docx" else None,
            selected_rewrite_indices=selected_rewrite_indices, rewrite_overrides=rewrite_overrides,
        )

    def export_revised_docx_with_overrides(
        self,
        request,
        review_id: str,
        *,
        selected_rewrite_indices=None,
        rewrite_overrides: dict | None = None,
        variant: str = "revised",
    ) -> bytes:
        """导出带用户行内微调覆盖的定制批注稿或修订二稿 Word (.docx)。"""
        clean_variant = str(variant or "revised").strip().lower()
        if clean_variant not in {"annotated", "revised"}:
            raise StoreError(422, "invalid_docx_variant", "Word 导出类型仅支持 annotated 或 revised。")
        payload = self.get_review(request, review_id)
        from src.services.docx_export import build_annotated_docx, build_revised_docx

        original = self.service.original_input_bytes(review_id, payload.get("input_sha256"))
        source_docx = original[1] if original and original[0] == ".docx" else None
        if clean_variant == "annotated":
            try:
                human_items = self.finding_reviews(request, review_id).get("items")
            except StoreError:
                human_items = None
            return build_annotated_docx(
                payload,
                source_docx_bytes=source_docx,
                finding_reviews=human_items,
                selected_rewrite_indices=selected_rewrite_indices,
                rewrite_overrides=rewrite_overrides,
            )
        return build_revised_docx(
            payload,
            source_docx_bytes=source_docx,
            selected_rewrite_indices=selected_rewrite_indices,
            rewrite_overrides=rewrite_overrides,
        )

    def _brief_cache_map(self) -> dict[tuple[str, str], dict]:
        with self._lock:
            cache = getattr(self, "_executive_briefs", None)
            if cache is None:
                cache = {}
                self._executive_briefs = cache
            return cache

    def generate_executive_brief(self, request):
        """基于当前身份已入库合同统计按需生成大模型管理层组合风控简报并隔离缓存。"""
        principal = self.principal(request)
        analytics_payload = self.analytics(request)
        reviews = self.repository.list_reviews(principal)
        from src.agents.portfolio_brief_llm import generate_portfolio_brief, render_portfolio_brief_html
        from src.services.llm_engine import LLMRuntimeConfig

        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        brief = generate_portfolio_brief(analytics_payload, reviews, config=cfg)
        enriched = {**brief, "html": render_portfolio_brief_html(brief, standalone=False)}
        with self._lock:
            self._brief_cache_map()[(principal.kind, principal.id)] = enriched
        return enriched

    def get_cached_executive_brief(self, request) -> dict:
        """读取当前身份最近一次生成的管理层简报，未生成则返回 404。"""
        principal = self.principal(request)
        with self._lock:
            cached = self._brief_cache_map().get((principal.kind, principal.id))
        if cached is None:
            raise StoreError(404, "executive_brief_not_found", "当前身份尚未生成管理层组合风控简报，请先点击生成。")
        return cached

    def _negotiation_cache_map(self) -> dict[tuple[str, str, str], dict]:
        with self._lock:
            cache = getattr(self, "_negotiation_letters", None)
            if cache is None:
                cache = {}
                self._negotiation_letters = cache
            return cache

    def generate_negotiation_letter(
        self,
        request,
        review_id: str,
        *,
        stance: str = "neutral",
        tone: str = "balanced",
        counterparty_name: str = "",
        selected_rewrite_indices=None,
        drafted_clauses=None,
    ) -> dict:
        """基于当前身份有权限查看的审查结果生成对外谈判沟通函并隔离缓存。"""
        principal = self.principal(request)
        payload = self.get_review(request, review_id)
        from src.agents.negotiation_letter_llm import generate_negotiation_letter, render_negotiation_letter_html
        from src.services.llm_engine import LLMRuntimeConfig

        cfg = getattr(self.service, "llm_runtime_config", None) or LLMRuntimeConfig.from_environment()
        res = generate_negotiation_letter(
            payload,
            stance=stance or "neutral",
            tone=tone or "balanced",
            counterparty_name=counterparty_name or "",
            selected_rewrite_indices=selected_rewrite_indices,
            drafted_clauses=drafted_clauses,
            config=cfg,
        )
        enriched = {**res, "review_id": review_id, "html": render_negotiation_letter_html(res)}
        if res.get("status") == "success":
            with self._lock:
                self._negotiation_cache_map()[(principal.kind, principal.id, review_id)] = enriched
        return enriched

    def get_cached_negotiation_letter(self, request, review_id: str) -> dict:
        """读取当前身份已缓存的谈判沟通函，越权或未生成返回 404。"""
        self.get_review(request, review_id, flush_pending=False)
        principal = self.principal(request)
        with self._lock:
            cached = self._negotiation_cache_map().get((principal.kind, principal.id, review_id))
        if cached is None:
            raise StoreError(404, "negotiation_letter_not_found", "尚未为本次审查生成对外谈判沟通函，请先点击生成。")
        return cached

    def library_ledger(self, request, *, query: str = "", scenario: str = "", risk_level: str = "") -> dict:
        """提取当前身份未归档合同的最新核心商业要素结构化台账。"""
        from src.agents.key_terms import extract_key_terms, render_key_terms_table_html

        principal = self.principal(request)
        lib = self.library(request, query=query, scenario=scenario)
        reviews = self.repository.list_reviews(principal)
        by_review_id = {
            str(r.get("review_id") or ""): r
            for r in reviews
            if isinstance(r, dict) and r.get("review_id")
        }
        rows: list[dict] = []
        clean_risk = str(risk_level or "").strip()
        for contract in lib.get("items") or []:
            rid = str(contract.get("latest_review_id") or "").strip()
            if not rid:
                continue
            rev = by_review_id.get(rid)
            if rev is None:
                try:
                    rev = self.get_review(request, rid, flush_pending=False)
                except StoreError:
                    continue
            term_row = extract_key_terms(rev, contract_id=str(contract.get("id") or ""))
            if clean_risk and not str(term_row.get("risk_level") or "").startswith(clean_risk):
                continue
            rows.append(term_row)
        return {
            "items": rows,
            "count": len(rows),
            "html": render_key_terms_table_html(rows, compact=False),
            "compact_html": render_key_terms_table_html(rows, compact=True),
        }

    def export_library_ledger_csv(self, request, *, query: str = "", scenario: str = "", risk_level: str = "") -> bytes:
        """导出带公式注入防护及 UTF-8 BOM 的合同核心要素 CSV 台账。"""
        from src.agents.key_terms import build_library_ledger_csv

        ledger = self.library_ledger(request, query=query, scenario=scenario, risk_level=risk_level)
        return build_library_ledger_csv(ledger["items"])

    def _clause_library_store(self):
        return self._config_stores["clause_library"]

    def list_clause_library(self, request, *, query: str = "", category: str = "") -> dict:
        principal = self.principal(request, allow_fallback=True)
        try:
            items = self._clause_library_store().list_clauses(principal, query=query, category=category)
        except ValueError as error:
            raise StoreError(422, "invalid_clause_library", str(error)) from None
        return {"items": items, "count": len(items)}

    def add_clause_library_item(
        self,
        request,
        title: str,
        content: str,
        *,
        category: str = "通用条款",
        tags=None,
        source_note: str = "",
    ) -> dict:
        principal = self.principal(request, allow_fallback=True)
        store = self._clause_library_store()
        try:
            item = store.add_clause(principal, title, content, category=category, tags=tags, source_note=source_note)
        except ValueError as error:
            raise StoreError(422, "invalid_clause_library", str(error)) from None
        return {"item": item, "items": store.list_clauses(principal)}

    def delete_clause_library_item(self, request, clause_id: str) -> dict:
        principal = self.principal(request, allow_fallback=True)
        store = self._clause_library_store()
        if not store.delete_clause(principal, clause_id):
            raise StoreError(404, "clause_library_not_found", "未找到当前身份下的该条标准条款。")
        return {"deleted": True, "items": store.list_clauses(principal)}

    def add_clause_library_presets(self, request) -> dict:
        principal = self.principal(request, allow_fallback=True)
        try:
            items = self._clause_library_store().add_presets(principal)
        except ValueError as error:
            raise StoreError(422, "invalid_clause_library", str(error)) from None
        return {"items": items, "count": len(items)}

    def export_clause_library(self, request) -> dict:
        principal = self.principal(request, allow_fallback=True)
        return self._clause_library_store().export_payload(principal)

    def import_clause_library(self, request, payload) -> dict:
        principal = self.principal(request, allow_fallback=True)
        try:
            return self._clause_library_store().import_payload(principal, payload)
        except ValueError as error:
            raise StoreError(422, "invalid_clause_library", str(error)) from None

    def export_obligations_ics(self, request, *, contract_id: str | None = None, include_closed: bool = False) -> bytes:
        """导出当前身份名下履约事项的标准 iCalendar (.ics) 日历文件。"""
        from src.services.obligation_calendar import build_obligations_ics

        principal = self.principal(request)
        items = self.repository.list_obligations(principal)
        clean_cid = str(contract_id or "").strip()
        if clean_cid:
            items = [row for row in items if str(row.get("contract_id") or "") == clean_cid]
        return build_obligations_ics(items, include_closed=bool(include_closed))

    def batch_change_obligations(
        self,
        request,
        obligation_ids: list[str],
        *,
        action: str,
        shift_days: int | None = None,
        source_note: str | None = None,
    ) -> dict:
        """批量标记完成、取消或按天数顺延到期日（逐条保留乐观锁与审计日志）。"""
        from datetime import date, timedelta

        clean_action = str(action or "").strip().lower()
        if clean_action not in {"complete", "cancel", "shift_days"}:
            raise StoreError(422, "invalid_obligation_action", "批量操作仅支持 complete、cancel 或 shift_days。")
        if not isinstance(obligation_ids, list) or not obligation_ids:
            raise StoreError(422, "invalid_batch_obligations", "请至少勾选一条待履约事项。")

        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_id in obligation_ids:
            if not isinstance(raw_id, str) or not raw_id.strip():
                raise StoreError(422, "invalid_batch_obligations", "履约事项标识存在空值或非法项。")
            cid = raw_id.strip()
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)
        if len(ordered_ids) > 50:
            raise StoreError(422, "invalid_batch_obligations", "单次批量维护最多支持 50 条履约事项。")

        clean_note = str(source_note or "").strip()
        delta_days = 0
        if clean_action == "shift_days":
            if isinstance(shift_days, bool) or not isinstance(shift_days, int) or shift_days == 0 or not (-365 <= shift_days <= 365):
                raise StoreError(422, "invalid_shift_days", "顺延天数须为 -365 至 365 之间的非零整数。")
            if not clean_note or len(clean_note) > 4000:
                raise StoreError(422, "invalid_obligation", "批量顺延到期日时必须填写变更依据（最多 4,000 字符）。")
            delta_days = shift_days

        principal = self.principal(request)
        existing_map = {
            str(row.get("id") or ""): row
            for row in self.repository.list_obligations(principal)
            if isinstance(row, dict) and row.get("id")
        }

        updated: list[dict] = []
        skipped: list[dict] = []
        for oid in ordered_ids:
            row = existing_map.get(oid)
            if row is None:
                skipped.append({"id": oid, "reason": "not_found_or_unauthorized"})
                continue
            if str(row.get("status") or "") != "open":
                skipped.append({"id": oid, "reason": "already_closed"})
                continue
            if clean_action == "shift_days":
                try:
                    new_due = (date.fromisoformat(str(row.get("due_date") or "")) + timedelta(days=delta_days)).isoformat()
                except (ValueError, OverflowError):
                    skipped.append({"id": oid, "reason": "invalid_existing_due_date"})
                    continue
                fields = {"action": "reschedule", "due_date": new_due, "source_note": clean_note}
            else:
                fields = {"action": clean_action}
            try:
                res = self.repository.change_obligation(
                    principal, oid, expected_revision=int(row["revision"]), **fields,
                )
            except StoreError as error:
                skipped.append({"id": oid, "reason": error.code, "message": error.message})
                continue
            updated.append(res)

        if not updated and skipped and all(item.get("reason") == "not_found_or_unauthorized" for item in skipped):
            raise StoreError(404, "obligations_not_found", "未找到当前身份可维护的履约事项。")

        action_label = {"complete": "批量标记完成", "cancel": "批量取消", "shift_days": f"批量顺延 {delta_days:+d} 天"}[clean_action]
        return {
            "action": clean_action,
            "updated_count": len(updated),
            "skipped_count": len(skipped),
            "updated": updated,
            "skipped": skipped,
            "message": f"{action_label}已执行：成功更新 {len(updated)} 条，跳过 {len(skipped)} 条。",
        }

    def export_batch_dossier_zip(
        self,
        request,
        review_ids: list[str],
        *,
        roles: dict | None = None,
        conflict_analysis: dict | None = None,
        batch_overview: dict | None = None,
    ) -> bytes:
        """打包当前身份名下合同包的汇总 Word、要素 CSV 台账与全部单件批注稿。"""
        from src.services.batch_review import build_batch_dossier_zip

        if not isinstance(review_ids, list) or not review_ids:
            raise StoreError(422, "invalid_batch_export", "请提供至少 1 个有效的审查标识列表。")
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_id in review_ids:
            if not isinstance(raw_id, str) or not raw_id.strip():
                raise StoreError(422, "invalid_batch_export", "review_ids 包含非法空值。")
            clean_id = raw_id.strip()
            if clean_id not in seen:
                seen.add(clean_id)
                ordered_ids.append(clean_id)
        if not (1 <= len(ordered_ids) <= 20):
            raise StoreError(422, "invalid_batch_export", "合同包导出最多支持 20 份有效审查记录。")

        reviews_by_id: dict[str, dict] = {}
        source_docx_by_id: dict[str, bytes | None] = {}
        for rid in ordered_ids:
            payload = self.get_review(request, rid, flush_pending=False)
            reviews_by_id[rid] = payload
            orig = self.service.original_input_bytes(rid, payload.get("input_sha256"))
            source_docx_by_id[rid] = orig[1] if orig and orig[0] == ".docx" else None

        return build_batch_dossier_zip(
            ordered_ids,
            reviews_by_id=reviews_by_id,
            source_docx_by_id=source_docx_by_id,
            roles_by_id=roles if isinstance(roles, dict) else None,
            conflict_analysis=conflict_analysis if isinstance(conflict_analysis, dict) else None,
            batch_overview=batch_overview if isinstance(batch_overview, dict) else None,
        )

    def _playbook_store(self):
        return self._config_stores["playbooks"]

    def list_playbooks(self, request) -> dict:
        principal = self.principal(request, allow_fallback=True)
        items = self._playbook_store().list_playbooks(principal)
        return {"items": items, "count": len(items)}

    def add_playbook(
        self,
        request,
        name: str,
        *,
        scenario: str = "auto",
        stance: str = "neutral",
        orchestration: str = "multi_specialist",
        rag_calibrate: bool = False,
        custom_rule_pack: str = "",
        load_presets: bool = False,
        description: str = "",
    ) -> dict:
        principal = self.principal(request, allow_fallback=True)
        store = self._playbook_store()
        try:
            pb = store.add_playbook(
                principal,
                name,
                scenario=scenario,
                stance=stance,
                orchestration=orchestration,
                rag_calibrate=rag_calibrate,
                custom_rule_pack=custom_rule_pack,
                load_presets=load_presets,
                description=description,
            )
        except ValueError as error:
            raise StoreError(422, "invalid_playbook", str(error)) from None
        return {"item": pb, "items": store.list_playbooks(principal)}

    def delete_playbook(self, request, playbook_id: str) -> dict:
        principal = self.principal(request, allow_fallback=True)
        store = self._playbook_store()
        try:
            deleted = store.delete_playbook(principal, playbook_id)
        except ValueError as error:
            raise StoreError(422, "invalid_playbook", str(error)) from None
        if not deleted:
            raise StoreError(404, "playbook_not_found", "未找到当前身份下的该套自定义审查策略包。")
        return {"deleted": True, "items": store.list_playbooks(principal)}

    def apply_playbook(self, request, playbook_id: str) -> dict:
        principal = self.principal(request, allow_fallback=True)
        pb = self._playbook_store().get_playbook(principal, playbook_id)
        if pb is None:
            raise StoreError(404, "playbook_not_found", "未找到所选审查策略包。")
        pack_key = str(pb.get("custom_rule_pack") or "").strip()
        if pack_key:
            try:
                self._custom_rules_store().add_industry_pack(principal, pack_key)
            except ValueError as error:
                raise StoreError(422, "invalid_custom_rule", str(error)) from None
        if pb.get("load_presets"):
            self._custom_rules_store().add_presets(principal)
        updated_rules = self._custom_rules_store().list_rules(principal)
        self._audit(
            principal,
            "playbook_apply",
            target_id=str(playbook_id),
            target_name=str(pb.get("name") or playbook_id),
            detail=f"场景={pb.get('scenario')}，立场={pb.get('stance')}",
        )
        return {
            "playbook": pb,
            "custom_rules": updated_rules,
            "message": f"已套用策略包「{pb.get('name')}」，同步配置审查参数与自定义红线（当前共 {len(updated_rules)} 条红线）。",
        }

    def contract_evolution(self, request, contract_id: str) -> dict:
        from src.services.version_evolution import build_contract_evolution, render_contract_evolution_html

        principal = self.principal(request)
        contract = self.repository.get(contract_id, principal)
        reviews = [
            rev for rev in self.repository.list_reviews(principal)
            if str(rev.get("db_contract_id") or "") == str(contract_id)
        ]
        evo = build_contract_evolution(contract, reviews)
        return {**evo, "html": render_contract_evolution_html(evo)}

    def export_single_review_archive_zip(
        self,
        request,
        review_id: str,
        *,
        archived: bool = False,
        citation_map_path: str | None = None,
    ) -> bytes:
        from src.services.archive_dossier import build_single_review_archive_zip

        principal = self.principal(request, allow_fallback=True)
        payload = self.archived_review(request, review_id) if archived else self.get_review(request, review_id, flush_pending=False)
        orig = self.service.original_input_bytes(review_id, payload.get("input_sha256"))
        source_docx = orig[1] if orig and orig[0] == ".docx" else None
        try:
            finding_items = self.finding_reviews(request, review_id, archived=archived).get("items")
        except StoreError:
            finding_items = None
        letter = None
        with self._lock:
            letter = self._negotiation_cache_map().get((principal.kind, principal.id, review_id))
        contract_id = str(payload.get("db_contract_id") or "").strip()
        obligations = []
        if contract_id:
            try:
                obligations = [
                    ob for ob in self.repository.list_obligations(principal)
                    if str(ob.get("contract_id") or "") == contract_id
                ]
            except StoreError:
                obligations = []
        signoff_record = self._signoff_store().get(principal, review_id)
        zip_data = build_single_review_archive_zip(
            payload,
            source_docx_bytes=source_docx,
            finding_reviews=finding_items,
            negotiation_letter=letter,
            obligations=obligations,
            citation_map_path=citation_map_path,
            signoff=signoff_record,
        )
        self._audit(
            principal,
            "archive_zip_export",
            target_id=str(review_id),
            target_name=str(payload.get("filename") or review_id),
            detail=f"字节={len(zip_data)}，含签核={signoff_record.get('decision') != 'pending'}",
        )
        return zip_data

    def export_library_risk_bundle_zip(
        self,
        request,
        *,
        query: str = "",
        scenario: str = "",
        risk_level: str = "",
    ) -> bytes:
        from src.services.archive_dossier import build_library_risk_bundle_zip

        principal = self.principal(request)
        ledger = self.library_ledger(request, query=query, scenario=scenario, risk_level=risk_level)
        selected_rids = {str(r.get("review_id") or "") for r in ledger["items"] if r.get("review_id")}
        reviews = [
            rev for rev in self.repository.list_reviews(principal)
            if not selected_rids or str(rev.get("review_id") or "") in selected_rids
        ]
        obligations = self.repository.list_obligations(principal)
        return build_library_risk_bundle_zip(
            ledger["items"],
            reviews=reviews,
            obligations=obligations,
        )

    def overview(self, request):
        analytics = self.analytics(request)
        library = self.library(request)
        obligations = self.obligations(request)
        summary = analytics.get("summary") or {}
        metrics = {name: summary.get(name) for name in
                   ("reviewed_contracts", "review_count", "today_review_count", "high_risk_contracts")}
        metrics["due_within_90"] = obligations.get("expiring_contracts") if obligations["items"] else None
        metrics["due_obligations_within_90"] = obligations["metrics"].get("within_90") if obligations["items"] else None
        metrics["notification_count"] = len(obligations["notifications"]) if obligations["items"] else None
        return {"identity": self.identity(request), "db_status": self.database.health(), "metrics": metrics,
                "contracts": library["items"][:5], "message": library["message"],
                "review_status": self.service.readiness()}

    def _scoped_reviews_and_obligations(self, request) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
        principal = self.principal(request, allow_fallback=True)
        by_id: dict[str, dict[str, Any]] = {}
        msg: str | None = None
        if principal.kind == "user":
            try:
                for rev in self.repository.list_reviews(principal):
                    rid = str(rev.get("review_id") or "")
                    if rid:
                        by_id[rid] = rev
            except StoreError as error:
                msg = error.message
        with self._lock:
            recent_ids = list(self._recent.get(principal, []))
        for rid in reversed(recent_ids):
            if rid in by_id:
                continue
            try:
                by_id[rid] = self.get_review(request, rid, flush_pending=False)
            except (StoreError, ReviewError):
                continue
        obligations: list[dict[str, Any]] = []
        try:
            obligations = self.repository.list_obligations(principal)
        except StoreError as error:
            if msg is None:
                msg = error.message
        return list(by_id.values()), obligations, msg

    def action_center(self, request) -> dict[str, Any]:
        from src.services.action_center import build_action_center, render_action_center_html

        principal = self.principal(request, allow_fallback=True)
        reviews, obligations, msg = self._scoped_reviews_and_obligations(request)
        signoffs = self._signoff_store().get_all(principal)
        pending_message = "登录后可查看版本待复核条款。" if principal.kind != "user" else ""
        try:
            pending = self.repository.pending_risk_findings(principal)
        except StoreError as error:
            pending, pending_message = {}, error.message
        payload = build_action_center(reviews, obligations, signoffs=signoffs, pending_findings=pending)
        if pending_message:
            payload["pending_message"] = pending_message
        payload["html"] = render_action_center_html(payload)
        if msg:
            payload["message"] = msg
        return payload

    def counterparty_profiles(
        self,
        request,
        *,
        query: str = "",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        from src.services.counterparty_profile import (
            build_counterparty_profiles,
            build_hot_rules_drilldown,
            render_counterparty_profiles_html,
            render_hot_rules_html,
        )

        start_d, end_d = self._parse_iso_date_range(start_date, end_date)
        start_iso = start_d.isoformat() if start_d else None
        end_iso = end_d.isoformat() if end_d else None
        health = self.database.health()
        reviews, obligations, msg = self._scoped_reviews_and_obligations(request)
        profiles = build_counterparty_profiles(
            reviews,
            obligations,
            query=query,
            start_date=start_iso,
            end_date=end_iso,
        )
        hot_rules = build_hot_rules_drilldown(reviews, start_date=start_iso, end_date=end_iso)
        return {
            **profiles,
            "html": render_counterparty_profiles_html(profiles),
            "hot_rules": hot_rules,
            "hot_rules_html": render_hot_rules_html(hot_rules, start_date=start_iso, end_date=end_iso),
            "db_status": health,
            **({"message": msg} if msg else {}),
        }

    def preview_redaction(
        self,
        request,
        review_id: str,
        *,
        categories: list[str] | tuple[str, ...] | None = None,
        custom_text: str | None = None,
    ) -> dict[str, Any]:
        from src.services.redaction import redact_contract_text, render_redaction_preview_html

        payload = self.get_review(request, review_id, flush_pending=False)
        preview = redact_contract_text(payload, categories=categories, custom_text=custom_text)
        preview["html"] = render_redaction_preview_html(preview)
        return preview

    def export_redacted_contract(
        self,
        request,
        review_id: str,
        *,
        export_format: str = "docx",
        categories: list[str] | tuple[str, ...] | None = None,
        custom_text: str | None = None,
    ) -> tuple[bytes, str, str, dict[str, Any]]:
        from src.services.redaction import build_redacted_docx, redact_contract_text

        principal = self.principal(request, allow_fallback=True)
        payload = self.get_review(request, review_id, flush_pending=False)
        preview = redact_contract_text(payload, categories=categories, custom_text=custom_text)
        fmt = str(export_format or "docx").strip().lower()
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        if fmt == "txt":
            data = str(preview.get("redacted_text") or "").encode("utf-8")
            self._audit(
                principal,
                "redacted_export",
                target_id=str(review_id),
                target_name=str(payload.get("filename") or review_id),
                detail=f"格式=txt，脱敏={preview.get('total_hits', 0)}处",
            )
            return data, f"redacted-{safe_id}.txt", "text/plain; charset=utf-8", preview
        if fmt == "docx":
            data = build_redacted_docx(preview)
            self._audit(
                principal,
                "redacted_export",
                target_id=str(review_id),
                target_name=str(payload.get("filename") or review_id),
                detail=f"格式=docx，脱敏={preview.get('total_hits', 0)}处",
            )
            return (
                data,
                f"redacted-{safe_id}.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                preview,
            )
        raise ReviewError(422, "unsupported_redaction_format", "仅支持导出 docx 或 txt 格式脱敏文档。")

    # ---- W89：全库条款检索、合同标签、审批签核、标准范本、操作审计日志 ----

    def _tag_store(self):
        return self._config_stores["contract_tags"]

    def _signoff_store(self):
        from src.services.signoff import SignoffStore
        return SignoffStore(root=self.service.root)

    def _audit_store(self):
        from src.services.audit_log import AuditLogStore
        return AuditLogStore(root=self.service.root)

    def _audit(
        self,
        principal,
        action: str,
        *,
        target_id: str = "",
        target_name: str = "",
        detail: str = "",
    ) -> None:
        try:
            self._audit_store().record(
                principal,
                action,
                target_id=target_id,
                target_name=target_name,
                detail=detail,
            )
        except Exception:
            pass

    def search_library_clauses(
        self,
        request,
        *,
        query: str = "",
        risk_level: str = "",
    ) -> dict[str, Any]:
        from src.services.library_search import render_clause_search_html, search_clauses_across_reviews

        reviews, _, msg = self._scoped_reviews_and_obligations(request)
        res = search_clauses_across_reviews(reviews, query, risk_level=risk_level)
        res["html"] = render_clause_search_html(res)
        if msg:
            res["message"] = msg
        return res

    def list_contract_tags(self, request, *, tag: str = "") -> dict[str, Any]:
        from src.services.library_search import render_contract_tags_html

        principal = self.principal(request, allow_fallback=True)
        tag_map = self._tag_store().get_all(principal)
        tag_counts = self._tag_store().list_tag_counts(principal)
        contracts: list[dict[str, Any]] = []
        if principal.kind == "user":
            try:
                contracts = self.repository.list(principal)
            except StoreError:
                contracts = []
        return {
            "items": tag_map,
            "tag_counts": tag_counts,
            "active_tag": str(tag or "").strip(),
            "html": render_contract_tags_html(contracts, tag_map, active_tag=tag),
        }

    def save_contract_tags(
        self,
        request,
        contract_id: str,
        *,
        tags: list[str] | str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        principal = self.principal(request)
        contract = self.repository.get(contract_id, principal)
        entry = self._tag_store().set_tags(principal, contract_id, tags, note=note)
        self._audit(
            principal,
            "contract_tags_update",
            target_id=str(contract_id),
            target_name=str(contract.get("title") or contract_id),
            detail="标签=" + "、".join(entry.get("tags") or ["(已清空)"]),
        )
        refreshed = self.list_contract_tags(request)
        return {**entry, "summary_html": refreshed["html"], "tag_counts": refreshed["tag_counts"]}

    def get_signoff(self, request, review_id: str) -> dict[str, Any]:
        from src.services.signoff import render_signoff_panel_html

        principal = self.principal(request, allow_fallback=True)
        payload = self.get_review(request, review_id, flush_pending=False)
        record = self._signoff_store().get(principal, review_id)
        record["html"] = render_signoff_panel_html(record, filename=str(payload.get("filename") or ""))
        return record

    def save_signoff(
        self,
        request,
        review_id: str,
        *,
        decision: str,
        conditions: list[str] | str | None = None,
        comment: str = "",
        approver: str = "",
    ) -> dict[str, Any]:
        from src.services.signoff import render_signoff_panel_html

        principal = self.principal(request, allow_fallback=True)
        payload = self.get_review(request, review_id, flush_pending=False)
        record = self._signoff_store().save(
            principal,
            review_id,
            decision=decision,
            conditions=conditions,
            comment=comment,
            approver=approver,
        )
        record["html"] = render_signoff_panel_html(record, filename=str(payload.get("filename") or ""))
        self._audit(
            principal,
            "signoff_save",
            target_id=str(review_id),
            target_name=str(payload.get("filename") or review_id),
            detail=f"结论={record['decision_label']}，审批人={record['approver']}",
        )
        return record

    def export_signoff_document(
        self,
        request,
        review_id: str,
        *,
        export_format: str = "docx",
    ) -> tuple[bytes, str, str]:
        from src.services.signoff import build_signoff_docx, render_signoff_document_html

        principal = self.principal(request, allow_fallback=True)
        payload = self.get_review(request, review_id, flush_pending=False)
        record = self._signoff_store().get(principal, review_id)
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        fmt = str(export_format or "docx").strip().lower()
        if fmt == "html":
            html_str = render_signoff_document_html(record, payload)
            return html_str.encode("utf-8"), f"signoff-{safe_id}.html", "text/html; charset=utf-8"
        if fmt == "docx":
            data = build_signoff_docx(record, payload)
            return (
                data,
                f"signoff-{safe_id}.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        raise ReviewError(422, "unsupported_signoff_format", "仅支持导出 docx 或 html 格式签核单。")

    def list_contract_templates(self) -> dict[str, Any]:
        from src.services.contract_templates import list_contract_templates

        items = list_contract_templates()
        return {"items": items, "count": len(items)}

    def render_contract_template(
        self,
        request,
        template_id: str,
        *,
        fields: dict[str, Any] | None = None,
        output_format: str = "json",
        mode: str = "rule_based",
        stance: str = "neutral",
        orchestration: str = "",
        rag_calibrate: bool = False,
    ) -> dict[str, Any] | tuple[bytes, str, str]:
        from src.services.contract_templates import build_template_docx, render_contract_template

        principal = self.principal(request, allow_fallback=True)
        rendered = render_contract_template(template_id, fields=fields)
        fmt = str(output_format or "json").strip().lower()
        if fmt == "docx":
            docx_bytes = build_template_docx(rendered)
            self._audit(
                principal,
                "template_export",
                target_id=str(template_id),
                target_name=str(rendered["filename"]),
                detail=f"范本={rendered['template_name']}",
            )
            return (
                docx_bytes,
                f"{template_id}.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        if fmt == "review":
            review_res = self.review_pasted_text(
                request,
                rendered["text"],
                title=rendered["filename"],
                mode=mode,
                scenario_override=rendered["scenario"],
                stance=stance,
                orchestration=orchestration,
                rag_calibrate=bool(rag_calibrate),
                audit_action="template_review",
            )
            return {**rendered, "review_result_payload": review_res, "review_id": review_res["review_id"]}
        if fmt == "json":
            return rendered
        raise ReviewError(422, "unsupported_template_format", "output_format 仅支持 json / docx / review。")

    def list_audit_logs(self, request, *, action: str = "", limit: int = 100) -> dict[str, Any]:
        from src.services.audit_log import render_audit_log_html

        principal = self.principal(request, allow_fallback=True)
        items = self._audit_store().list_events(principal, action=action, limit=limit)
        return {
            "items": items,
            "count": len(items),
            "action": str(action or "").strip(),
            "html": render_audit_log_html(items, action_filter=action),
        }

    def export_audit_logs_csv(self, request, *, action: str = "") -> bytes:
        principal = self.principal(request, allow_fallback=True)
        return self._audit_store().export_csv(principal, action=action)

    # ---- W90：多合同横向比选、补充/续签协议、本地法规快查、个人资产一键备份/恢复 ----

    def compare_contracts_matrix(
        self,
        request,
        review_ids: list[str],
        *,
        export_format: str = "json",
    ) -> dict[str, Any] | tuple[bytes, str, str]:
        from src.services.contract_matrix import (
            build_contract_matrix,
            build_contract_matrix_csv,
            render_contract_matrix_html,
        )

        principal = self.principal(request, allow_fallback=True)
        dedup_ids: list[str] = []
        seen: set[str] = set()
        for raw_rid in review_ids or []:
            rid = str(raw_rid or "").strip()
            if rid and rid not in seen:
                seen.add(rid)
                dedup_ids.append(rid)

        reviews = [self.get_review(request, rid, flush_pending=False) for rid in dedup_ids]
        signoffs = self._signoff_store().get_all(principal)
        matrix = build_contract_matrix(reviews, signoffs=signoffs)
        fmt = str(export_format or "json").strip().lower()
        if fmt == "csv":
            csv_bytes = build_contract_matrix_csv(matrix)
            self._audit(
                principal,
                "matrix_compare",
                target_name=f"{matrix['contract_count']}份合同CSV比选",
                detail=f"差异项={matrix['diff_count']}",
            )
            return csv_bytes, "contract-compare-matrix.csv", "text/csv; charset=utf-8"
        if fmt == "json":
            matrix["html"] = render_contract_matrix_html(matrix)
            self._audit(
                principal,
                "matrix_compare",
                target_name=f"{matrix['contract_count']}份合同横向比选",
                detail=f"差异项={matrix['diff_count']}",
            )
            return matrix
        raise ReviewError(422, "unsupported_matrix_format", "仅支持 json 或 csv 格式导出横向比选矩阵。")

    def generate_amendment(
        self,
        request,
        review_id: str,
        *,
        doc_type: str = "supplement",
        extend_months: int | None = None,
        effective_date: str = "",
        custom_clauses: str = "",
        facts: dict[str, str] | None = None,
        facts_confirmed: bool = False,
        output_format: str = "json",
        mode: str = "rule_based",
        association: str = "standalone",
    ) -> dict[str, Any] | tuple[bytes, str, str]:
        from src.services.amendment_builder import build_amendment_docx, build_amendment_document

        principal = self.principal(request, allow_fallback=True)
        payload = self.get_review(request, review_id, flush_pending=False)
        signoff = self._signoff_store().get(principal, review_id)
        rendered = build_amendment_document(
            payload,
            doc_type=doc_type,
            signoff=signoff,
            extend_months=extend_months,
            effective_date=effective_date,
            custom_clauses=custom_clauses,
            facts=facts,
            facts_confirmed=facts_confirmed,
        )
        fmt = str(output_format or "json").strip().lower()
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        if fmt == "docx":
            data = build_amendment_docx(rendered)
            self._audit(
                principal,
                "amendment_generate",
                target_id=str(review_id),
                target_name=rendered["doc_type_label"],
                detail=f"格式=docx，带入条件={len(rendered['conditions_used'])}条",
            )
            return (
                data,
                f"{rendered['doc_type']}-{safe_id}.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        if fmt == "review":
            if association not in {"linked", "standalone"}:
                raise ReviewError(422, "invalid_amendment_association", "请选择关联原合同或单独立项。")
            source_contract = payload.get("db_contract_id")
            if association == "linked" and not source_contract:
                raise ReviewError(409, "amendment_source_unavailable", "原审查入库后才可关联原合同。")
            origin = {"kind": rendered["doc_type"], "association": association,
                      "source_review_id": payload["review_id"], "source_contract_id": source_contract}
            rev_res = self.review_pasted_text(
                request,
                rendered["text"],
                title=rendered["filename"],
                mode=mode,
                audit_action="amendment_generate",
                contract_id=source_contract if association == "linked" else None,
                version_origin=origin,
            )
            return {**rendered, "review_result_payload": rev_res, "review_id": rev_res["review_id"]}
        if fmt == "json":
            self._audit(
                principal,
                "amendment_generate",
                target_id=str(review_id),
                target_name=rendered["doc_type_label"],
                detail=f"预览，带入条件={len(rendered['conditions_used'])}条",
            )
            return rendered
        raise ReviewError(422, "unsupported_amendment_format", "output_format 仅支持 json / docx / review。")

    def search_statutes(
        self,
        request,
        *,
        query: str = "",
        law_filter: str = "",
        limit: int = 20,
    ) -> dict[str, Any]:
        from src.services.statute_lookup import render_statute_lookup_html, search_local_statutes

        self.principal(request, allow_fallback=True)
        res = search_local_statutes(query, root=self.service.root, law_filter=law_filter, limit=limit)
        res["html"] = render_statute_lookup_html(res)
        return res

    def export_workspace_config_backup(self, request) -> bytes:
        from src.services.workspace_backup import export_workspace_config_zip

        principal = self.principal(request)
        if principal.kind != "user":
            raise StoreError(403, "config_backup_login_required", "导出个人配置备份需登录正式账号。")
        rules_payload = self._custom_rules_store().export_rules_payload(principal)
        clauses_payload = self._clause_library_store().export_payload(principal)
        playbooks = self._playbook_store().list_playbooks(principal)
        tags = self._tag_store().get_all(principal)
        zip_bytes = export_workspace_config_zip(
            custom_rules_payload=rules_payload,
            clause_library_payload=clauses_payload,
            playbooks=playbooks,
            contract_tags=tags,
        )
        self._audit(
            principal,
            "config_backup",
            target_name="workspace-config-backup.zip",
            detail=(
                f"红线={len(rules_payload.get('rules') or [])}，"
                f"条款={len(clauses_payload.get('clauses') or [])}，"
                f"标签={len(tags)}"
            ),
        )
        return zip_bytes

    def preview_workspace_config_backup(self, request, zip_bytes: bytes) -> dict[str, Any]:
        return self._process_config_restore(request, zip_bytes, preview=True)

    def restore_workspace_config_backup(self, request, zip_bytes: bytes, *, preview_token=None) -> dict[str, Any]:
        return self._process_config_restore(request, zip_bytes, preview=False, preview_token=preview_token)

    def _process_config_restore(self, request, zip_bytes, *, preview, preview_token=None):
        from src.services.workspace_backup import (
            apply_config_restore, build_config_restore_plan, config_restore_summary,
            config_restore_token, parse_workspace_config_zip,
        )

        principal = self.principal(request)
        parsed = parse_workspace_config_zip(zip_bytes)
        stores = self._config_stores
        with ExitStack() as stack:
            for store in stores.values():
                stack.enter_context(store._lock)
            try:
                current = {
                    "custom_rules": self._custom_rules_store().list_rules(principal),
                    "clause_library": self._clause_library_store().list_clauses(principal),
                    "playbooks": self._playbook_store().list_playbooks(principal),
                    "contract_tags": self._tag_store().get_all(principal, strict=True),
                }
                owned_contracts = {}
                if principal.kind == "user" and parsed["contract_tags"]:
                    for archived_flag in (False, True):
                        for contract in self.repository.list(principal, archived=archived_flag):
                            cid = str(contract["id"])
                            if cid in parsed["contract_tags"] and cid not in owned_contracts:
                                owned_contracts[cid] = str(contract.get("title") or cid)
                plan = build_config_restore_plan(parsed, current, owned_contracts)
            except (ValueError, OSError) as error:
                raise ReviewError(422, "config_store_unreadable", "当前配置无法读取，请检查配置存储。") from error
            token = config_restore_token(zip_bytes, principal, current, owned_contracts)
            if not preview and preview_token is not None and preview_token != token:
                raise ReviewError(409, "config_preview_changed", "备份或当前配置已变化，请重新预检。")
            entries = [entry for section in plan.values() for entry in section]
            if any(entry["status"] == "invalid" for entry in entries):
                return {**config_restore_summary(plan), "status": "blocked", "can_apply": False, "preview_token": ""}
            if preview:
                return {**config_restore_summary(plan), "status": "preview", "preview_token": token,
                        "can_apply": any(entry["status"] == "new" for entry in entries)}

            status = apply_config_restore(
                plan, stores, principal,
                lambda cid, owner: self.repository.get(cid, owner, include_archived=True),
            )
            summary = config_restore_summary(plan)

        self._audit(principal, "config_restore", target_name="workspace-config-backup.zip",
                    detail=f"状态={status}，写入={sum(item['imported'] for item in summary.values())}")
        return {**summary, "status": status, "can_apply": False, "preview_token": ""}

    def read_config_backup_upload(self, request, path: str) -> bytes:
        from gradio.utils import get_upload_folder

        self.principal(request)
        source = Path(path).resolve()
        upload_dir = Path(get_upload_folder()).resolve()
        if not source.is_relative_to(upload_dir) or not source.is_relative_to(self.service.root) or not source.is_file():
            raise ReviewError(422, "invalid_config_backup", "请重新选择配置备份 ZIP 文件。")
        with source.open("rb") as stream:
            return stream.read(MAX_FILE_BYTES + 1)

    def law_sync_status(self, request) -> dict[str, Any]:
        from src.services.law_sync import inspect_local_laws_status, render_law_sync_html

        self.principal(request, allow_fallback=True)
        readiness = self.service.readiness(start_if_needed=False)
        data = {
            **inspect_local_laws_status(self.service.root, index_readiness=readiness),
            "status": "status",
        }
        return {**data, "html": render_law_sync_html(data)}

    def check_law_updates(self, request, *, confirmed_online: bool = False, transport=None) -> dict[str, Any]:
        from src.services.law_sync import check_online_law_updates, render_law_sync_html

        self.principal(request, allow_fallback=True)
        if confirmed_online is not True:
            raise StoreError(
                422,
                "online_sync_confirmation_required",
                "请先勾选确认本次允许连接官方权威法规上游，再检测法规更新。",
            )
        readiness = self.service.readiness(start_if_needed=False)
        res = check_online_law_updates(
            self.service.root,
            transport=transport,
            index_readiness=readiness,
        )
        return {**res, "html": render_law_sync_html(res)}

    def sync_online_laws(self, request, *, confirmed_online: bool = False, transport=None) -> dict[str, Any]:
        from src.services.law_sync import (
            LawSyncBusyError,
            LawSyncValidationError,
            render_law_sync_html,
            sync_online_laws as _sync_online_laws,
        )

        principal = self.principal(request)
        if principal.kind != "user":
            raise StoreError(
                403,
                "law_sync_login_required",
                "在线同步法规库需登录正式账号，匿名游客仅可查看本地法规状态。",
            )
        if confirmed_online is not True:
            raise StoreError(
                422,
                "online_sync_confirmation_required",
                "请先勾选确认本次允许连接官方权威法规上游，再执行在线法规同步。",
            )

        def _trigger_index_refresh():
            lock = getattr(self.service, "_state_lock", None)
            if lock is not None:
                with lock:
                    if hasattr(self.service, "_source_stamp"):
                        self.service._source_stamp = None
            elif hasattr(self.service, "_source_stamp"):
                self.service._source_stamp = None
            if callable(getattr(self.service, "start_preparation", None)):
                self.service.start_preparation()
            return self.service.readiness(start_if_needed=False)

        readiness = self.service.readiness(start_if_needed=False)
        try:
            res = _sync_online_laws(
                self.service.root,
                transport=transport,
                on_updated=_trigger_index_refresh,
                index_readiness=readiness,
            )
        except LawSyncBusyError as error:
            raise StoreError(409, "law_sync_busy", str(error)) from None
        except LawSyncValidationError as error:
            raise StoreError(422, "law_sync_invalid", str(error)) from None

        if res.get("status") == "updated":
            diff = res.get("diff") or {}
            self._audit(
                principal,
                "law_sync",
                target_name="data/processed/laws.jsonl",
                detail=(
                    f"新增={int(diff.get('added_articles') or 0)}，"
                    f"更新={int(diff.get('updated_articles') or 0)}，"
                    f"移除={int(diff.get('removed_articles') or 0)}"
                ),
            )
        return {**res, "html": render_law_sync_html(res)}
