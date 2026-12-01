"""Owner-scoped business operations; old review files are always read-only."""
from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import re
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from sqlalchemy import and_, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased, defer

from src.agents.rule_basis import advisory_basis, finding_basis
from src.runtime import ROOT
from .database import Database, StoreError, utc_now
from .models import Contract, Notification, Obligation, ObligationAudit, Review, ReviewFinding
from .review_workflow import FindingReview, ReviewComparison


@dataclass(frozen=True)
class Principal:
    kind: str
    id: str

    def __post_init__(self):
        if self.kind not in {"anonymous", "user", "legacy"} or not self.id or len(self.id) > 64:
            raise ValueError("Invalid principal")


LEGACY = Principal("legacy", "legacy-import")


def _not_found():
    return StoreError(404, "record_not_found", "未找到属于当前身份的记录。")


def _digest(result):
    return hashlib.sha256(json.dumps(result, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _canonical_uuid(value):
    try:
        if str(UUID(value)) != value:
            raise ValueError()
    except (TypeError, ValueError, AttributeError):
        raise StoreError(422, "invalid_review", "审查结果标识无效。") from None


def candidate_obligation_id(contract_id, candidate_key):
    return str(uuid5(NAMESPACE_URL, contract_id + ":" + candidate_key))


class Repository:
    def __init__(self, database: Database):
        self.db = database

    @staticmethod
    def scope(statement, principal, contract_model=Contract, include_archived=False):
        if not isinstance(principal, Principal):
            raise StoreError(401, "identity_required", "请先取得匿名会话或登录。")
        statement = statement.where(contract_model.owner_kind == principal.kind,
                                    contract_model.owner_id == principal.id)
        if not include_archived:
            statement = statement.where(contract_model.archived_at_utc.is_(None))
        return statement

    def _contract(self, session, contract_id, principal, *, include_archived=False, lock=False):
        statement = self.scope(select(Contract).where(Contract.id == contract_id),
                               principal, include_archived=include_archived)
        row = session.scalar(statement.with_for_update() if lock else statement)
        if row is None:
            raise _not_found()
        return row

    @staticmethod
    def _review_meta(review):
        return {"review_id": review.id, "contract_id": review.contract_id,
                "review_sequence": review.review_sequence,
                "sequence_meaning": "同一文件实体中的审查序号，不代表签订或修订版本事实",
                "filename": review.filename, "input_sha256": review.input_sha256,
                "created_at_utc": review.created_at_utc, "mode": review.mode,
                "status": review.status, "elapsed_seconds": review.elapsed_seconds,
                "imported_legacy": review.imported_legacy}

    def _contract_dict(self, session, row):
        reviews = list(session.scalars(select(Review).where(Review.contract_id == row.id)
                                      .options(defer(Review.result_json))
                                      .order_by(Review.review_sequence)))
        return {"id": row.id, "title": row.title, "contract_type": row.contract_type,
                "type_method": row.type_method, "input_sha256": row.input_sha256,
                "created_at_utc": row.created_at_utc, "updated_at_utc": row.updated_at_utc,
                "archived_at_utc": row.archived_at_utc, "review_count": len(reviews),
                "ownership_kind": row.owner_kind,
                "latest_review_id": reviews[-1].id if reviews else None,
                "reviews": [self._review_meta(review) for review in reviews],
                "distinct_input_count": len({r.input_sha256 for r in reviews}),
                "entity_meaning": "同一身份下按输入SHA去重的文件实体；不同载体不自动合并为同一语义合同"}

    def save_review(self, result, principal, contract_id=None, *, _legacy_folder=None):
        if not isinstance(result, dict):
            raise StoreError(422, "invalid_review", "审查结果必须为真实结果对象。")
        # Candidates are transient review output, not saved business facts.
        # Keep the original file result/caller intact; owned reads rebuild them.
        result = copy.deepcopy(result)
        result.pop('obligation_candidates', None)
        _canonical_uuid(result.get("review_id"))
        sha = result.get("input_sha256", "")
        if not re.fullmatch(r"[a-f0-9]{64}", str(sha)):
            raise StoreError(422, "invalid_review", "审查结果缺少有效的真实输入摘要。")
        if not isinstance(principal, Principal):
            raise StoreError(401, "identity_required", "缺少当前会话身份。")
        rule = result.get("rule_result", {})
        if not isinstance(rule, dict) or not isinstance(result.get("created_at_utc"), str):
            raise StoreError(422, "invalid_review", "审查结果缺少原始结果或创建时间。")
        with self.db.write_lock:
            for attempt in range(3):
                try:
                    return self._save_review(result, principal, contract_id, _legacy_folder)
                except StoreError as error:
                    if error.code != "database_write_conflict" or attempt == 2:
                        raise

    def _save_review(self, result, principal, contract_id, legacy_folder):
        rule = result.get("rule_result", {})
        sha = result["input_sha256"]
        with self.db.session() as session:
            selector = select(Contract)
            if contract_id:
                selector = selector.where(Contract.id == contract_id)
            else:
                selector = selector.where(Contract.input_sha256 == sha).order_by(Contract.created_at_utc, Contract.id)
                origin = result.get("version_origin")
                if isinstance(origin, dict) and origin.get("association") == "standalone" and origin.get("source_contract_id"):
                    selector = selector.where(Contract.id != origin["source_contract_id"])
            # Acquire the MySQL contract lock before the first snapshot read.
            # A waiter then calculates its sequence from the last committed version.
            contract = session.scalar(self.scope(selector, principal, include_archived=True)
                                      .limit(1).with_for_update())
            old = session.get(Review, result["review_id"])
            if old is not None:
                existing_contract = self._contract(session, old.contract_id, principal, include_archived=True)
                if old.result_sha256 != _digest(result):
                    raise StoreError(409, "review_conflict", "同一审查标识对应不同结果，未覆盖原记录。")
                return {**self._contract_dict(session, existing_contract), "review_id": old.id,
                        "review_sequence": old.review_sequence, "already_saved": True}
            if contract_id and (contract is None or contract.archived_at_utc is not None):
                raise _not_found()
            created = result["created_at_utc"]
            if contract is None:
                contract = Contract(id=str(uuid4()), owner_kind=principal.kind, owner_id=principal.id,
                                    title=str(rule.get("title") or result.get("filename") or "未命名合同")[:255],
                                    contract_type=str(rule.get("type") or "未判定")[:40],
                                    type_method=str(rule.get("type_method") or "原审查结果未记录分类方法")[:100],
                                    input_sha256=sha, created_at_utc=created, updated_at_utc=created)
                session.add(contract)
                session.flush()
            else:
                contract.archived_at_utc = None  # A new explicit upload reopens its identical file entity.
                contract.updated_at_utc = max(contract.updated_at_utc, created)
            sequence = (session.scalar(select(func.max(Review.review_sequence))
                                       .where(Review.contract_id == contract.id)) or 0) + 1
            elapsed = result.get("elapsed_seconds")
            if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)):
                elapsed = None
            saved = Review(id=result["review_id"], contract_id=contract.id, review_sequence=sequence,
                           filename=str(result.get("filename", ""))[:255], input_sha256=sha,
                           created_at_utc=created, mode=str(result.get("mode", ""))[:40],
                           status=str(result.get("status", ""))[:40], elapsed_seconds=elapsed,
                           result_json=result, result_sha256=_digest(result),
                           source_folder=str(legacy_folder) if legacy_folder else None,
                           imported_legacy=bool(legacy_folder))
            session.add(saved)
            session.flush()
            findings = rule.get("compliance_result", {}).get("findings", [])
            for finding in findings:
                session.add(ReviewFinding(review_id=saved.id, clause_index=int(finding["clause_index"]),
                    origin="rule", clause_type=str(finding.get("clause_type", "未判定"))[:40],
                    risk_level=str(finding.get("risk_level", "未判定"))[:16],
                    text=str(finding.get("text", "")), start_offset=finding.get("start_offset"),
                    end_offset=finding.get("end_offset"),
                    detail_json=copy.deepcopy({**finding, "basis": finding_basis(finding)})))
            for suggestion in result.get("llm_result", {}).get("suggestions", []):
                session.add(ReviewFinding(review_id=saved.id, clause_index=int(suggestion["clause_index"]),
                    origin="llm", clause_type=str(suggestion.get("suggested_type", "未判定"))[:40],
                    risk_level=str(suggestion.get("risk_level", "未判定"))[:16],
                    text=str(suggestion.get("evidence", "")),
                    detail_json=copy.deepcopy({**suggestion, "basis": advisory_basis()})))
            session.flush()
            return {**self._contract_dict(session, contract), "review_id": saved.id,
                    "review_sequence": sequence, "already_saved": False}

    def previous_same_content(self, principal, input_sha256, *, contract_id=None):
        """Read metadata from a review in the file entity a new review would use."""
        if not re.fullmatch(r"[a-f0-9]{64}", str(input_sha256)):
            return None
        entity = self.scope(select(Contract.id, Contract.archived_at_utc).where(
            Contract.input_sha256 == input_sha256), principal, include_archived=True)
        if contract_id:
            entity = entity.where(Contract.id == contract_id)
        with self.db.session() as session:
            contract = session.execute(entity.order_by(Contract.created_at_utc).limit(1)).first()
            if contract is None or contract.archived_at_utc is not None:
                return None
            assessment = Review.result_json["assessment_status"].as_string()
            # Sorting a query that reads a JSON column can exhaust MySQL's sort
            # buffer even if the projection only contains metadata.
            rows = session.execute(select(Review.id, Review.created_at_utc, Review.review_sequence,
                                          Review.result_sha256, assessment.label("assessment_status")).where(
                Review.contract_id == contract.id, Review.input_sha256 == input_sha256,
                Review.status == "success",
            ))
            row = max((candidate for candidate in rows if candidate.assessment_status != "attachment_context_only"),
                      key=lambda candidate: (candidate.created_at_utc, candidate.review_sequence), default=None)
            if row is None or not re.fullmatch(r"[a-f0-9]{64}", row.result_sha256 or ""):
                return None
            return {"review_id": row.id, "created_at_utc": row.created_at_utc,
                    "result_sha256_prefix": row.result_sha256[:12]}

    def list(self, principal, title=None, contract_type=None, date_from=None, date_to=None, *,
             archived=False, scenario=None, with_latest_scenario=False):
        statement = self.scope(select(Contract), principal, include_archived=archived)
        if archived:
            statement = statement.where(Contract.archived_at_utc.is_not(None))
        if title:
            # contains(autoescape) treats % and _ as user text, never SQL wildcard commands.
            statement = statement.where(Contract.title.contains(str(title), autoescape=True))
        if contract_type:
            statement = statement.where(Contract.contract_type == contract_type)
        for value in (date_from, date_to):
            if value:
                try:
                    date.fromisoformat(value)
                except (ValueError, TypeError):
                    raise StoreError(422, "invalid_date_filter", "筛选日期须为 YYYY-MM-DD。") from None
        if date_from:
            statement = statement.where(Contract.created_at_utc >= date_from)
        if date_to:
            statement = statement.where(Contract.created_at_utc < date_to + "T99")
        statement = statement.order_by(Contract.updated_at_utc.desc())
        with self.db.session() as session:
            contracts = list(session.scalars(statement))
            if not (with_latest_scenario or scenario):
                return [self._contract_dict(session, row) for row in contracts]
            # 先完成元字段排序再按主键读取最新审查的场景标量，避免 MySQL 排序与 JSON 子查询混用触发 1038。
            scenario_value = Review.result_json["rule_result"]["scenario"].as_string()
            items = []
            for row in contracts:
                latest_review_id = session.scalar(
                    select(Review.id)
                    .where(Review.contract_id == row.id)
                    .order_by(Review.review_sequence.desc())
                    .limit(1)
                )
                label = (
                    session.scalar(select(scenario_value).where(Review.id == latest_review_id))
                    if latest_review_id
                    else None
                )
                if scenario and label != scenario:
                    continue
                items.append({**self._contract_dict(session, row), "latest_review_scenario": label or None})
            return items

    def get(self, contract_id, principal, *, include_archived=False):
        with self.db.session() as session:
            row = self._contract(session, contract_id, principal, include_archived=include_archived)
            return self._contract_dict(session, row)

    @staticmethod
    def _review_payload(row):
        return {**copy.deepcopy(row.result_json), "db_contract_id": row.contract_id, "filename": row.filename}

    def get_review(self, review_id, principal, *, include_archived=False, archived_only=False):
        with self.db.session() as session:
            statement = self.scope(select(Review).join(Contract, Review.contract_id == Contract.id)
                                   .where(Review.id == review_id), principal,
                                   include_archived=include_archived or archived_only)
            if archived_only:
                statement = statement.where(Contract.archived_at_utc.is_not(None))
            row = session.scalar(statement)
            if row is None:
                raise _not_found()
            return self._review_payload(row)

    def _review_contract_id(self, session, review_id, principal, *, archived_only=False):
        query = self.scope(select(Review.contract_id).join(Contract).where(Review.id == review_id),
                           principal, include_archived=archived_only)
        if archived_only:
            query = query.where(Contract.archived_at_utc.is_not(None))
        identifier = session.scalar(query)
        if identifier is None:
            raise _not_found()
        return identifier

    def get_comparison(self, principal, left_id=None, right_id=None):
        """Return one ordered pair, or the most recent saved pair for the owner."""
        right = aliased(Review)
        with self.db.session() as session:
            if not self.db.review_workflow_ready(session):
                return None
            statement = self.scope(
                select(ReviewComparison.left_review_id, ReviewComparison.right_review_id)
                .join(Review, ReviewComparison.left_review_id == Review.id).join(Contract)
                .join(right, and_(right.id == ReviewComparison.right_review_id,
                                  right.contract_id == Review.contract_id)), principal)
            if left_id is not None or right_id is not None:
                statement = statement.where(ReviewComparison.left_review_id == left_id,
                                            ReviewComparison.right_review_id == right_id)
            saved = session.execute(statement.order_by(ReviewComparison.created_at_utc.desc(),
                                    ReviewComparison.left_review_id, ReviewComparison.right_review_id).limit(1)).first()
            if saved is None:
                return None
            return copy.deepcopy(session.get(ReviewComparison, tuple(saved)).result_json)

    def save_comparison(self, principal, left_id, right_id, result):
        with self.db.write_lock, self.db.session() as session:
            if not self.db.review_workflow_ready(session):
                return None
            contract_id = self._review_contract_id(session, left_id, principal)
            self._contract(session, contract_id, principal, lock=True)
            reviewed = set(session.scalars(select(Review.id).where(
                Review.contract_id == contract_id, Review.id.in_((left_id, right_id))).with_for_update()))
            if reviewed != {left_id, right_id} or left_id == right_id:
                raise _not_found()
            saved = session.get(ReviewComparison, (left_id, right_id), with_for_update=True)
            if saved is not None:
                return copy.deepcopy(saved.result_json)
            stamp = utc_now()
            payload = {**result, "comparison_saved": True, "comparison_saved_at_utc": stamp}
            session.add(ReviewComparison(left_review_id=left_id, right_review_id=right_id,
                                         result_json=copy.deepcopy(payload), created_at_utc=stamp))
            return payload

    def _finding_review_contract(self, session, review_id, principal, *, archived_only=False):
        if principal.kind != "user":
            raise StoreError(401, "login_required", "请登录后复核审查条款。")
        contract_id = self._review_contract_id(session, review_id, principal, archived_only=archived_only)
        if not self.db.review_workflow_ready(session):
            raise StoreError(503, "review_workflow_migration_required", "审查工作流表尚未初始化，请按项目启动方式执行迁移。")
        return contract_id

    @staticmethod
    def _finding_review_dict(finding, reviewed):
        return {"finding_id": finding.id, "clause_index": finding.clause_index, "origin": finding.origin,
                "clause_type": finding.clause_type, "text": finding.text,
                "status": "reviewed" if reviewed else "pending", "note": reviewed.note if reviewed else "",
                "reviewer_user_id": reviewed.reviewer_user_id if reviewed else None,
                "reviewed_at_utc": reviewed.updated_at_utc if reviewed else None}

    @staticmethod
    def _finding_review_rows():
        return (select(ReviewFinding, FindingReview).outerjoin(FindingReview)
                .options(defer(ReviewFinding.detail_json)).order_by(ReviewFinding.clause_index, ReviewFinding.id))

    def list_finding_reviews(self, principal, review_id, *, archived_only=False):
        with self.db.session() as session:
            self._finding_review_contract(session, review_id, principal, archived_only=archived_only)
            rows = session.execute(self._finding_review_rows().where(ReviewFinding.review_id == review_id))
            return [self._finding_review_dict(finding, reviewed) for finding, reviewed in rows]

    def pending_risk_findings(self, principal):
        if principal.kind != "user":
            return {}
        with self.db.session() as session:
            if not self.db.review_workflow_ready(session):
                raise StoreError(503, "review_workflow_migration_required", "待复核状态暂不可读，请核对审查工作流迁移。")
            statement = self.scope(
                select(ReviewFinding.review_id, ReviewFinding.id, ReviewFinding.risk_level)
                .join(Review, Review.id == ReviewFinding.review_id)
                .join(Contract, Contract.id == Review.contract_id)
                .outerjoin(FindingReview, FindingReview.finding_id == ReviewFinding.id), principal,
            ).where(ReviewFinding.risk_level.in_(("高", "中")), FindingReview.finding_id.is_(None))
            grouped = {}
            for review_id, finding_id, level in session.execute(statement.order_by(ReviewFinding.clause_index, ReviewFinding.id)):
                grouped.setdefault(review_id, []).append({"finding_id": finding_id, "risk_level": level})
            return grouped

    def save_finding_review(self, principal, review_id, finding_id, note, *, confirmed=False):
        if confirmed is not True or not isinstance(note, str) or not note.strip() or len(note.strip()) > 4000:
            raise StoreError(422, "invalid_finding_review", "请填写不超过 4000 字的人工意见，并确认已核对条款。")
        note = note.strip()
        with self.db.write_lock, self.db.session() as session:
            contract_id = self._finding_review_contract(session, review_id, principal)
            self._contract(session, contract_id, principal, lock=True)
            finding = session.scalar(select(ReviewFinding).options(defer(ReviewFinding.detail_json))
                                     .where(ReviewFinding.review_id == review_id,
                                            ReviewFinding.id == finding_id))
            if finding is None:
                raise _not_found()
            reviewed = session.get(FindingReview, finding_id, with_for_update=True)
            if reviewed is None:
                stamp = utc_now()
                reviewed = FindingReview(finding_id=finding_id, reviewer_user_id=principal.id, note=note,
                                         created_at_utc=stamp, updated_at_utc=stamp)
                session.add(reviewed)
            elif reviewed.note != note:
                reviewed.note, reviewed.updated_at_utc = note, utc_now()
            return self._finding_review_dict(finding, reviewed)

    def list_reviews(self, principal):
        # W4 fix (pit 6): defer the huge result_json column so MySQL does not
        # materialize it while sorting (MySQL 1038 on big JSON + ORDER BY).
        with self.db.session() as session:
            rows = list(session.scalars(self.scope(select(Review).join(Contract, Review.contract_id == Contract.id),
                                               principal).options(defer(Review.result_json)).order_by(Review.created_at_utc)))
            out = []
            for row in rows:
                payload = copy.deepcopy(row.result_json)
                if payload is None:
                    session.refresh(row, ["result_json"])
                    payload = copy.deepcopy(row.result_json)
                out.append({**payload, "db_contract_id": row.contract_id, "review_sequence": row.review_sequence})
            return out

    def archive(self, contract_id, principal):
        with self.db.write_lock, self.db.session() as session:
            row = self._contract(session, contract_id, principal)
            row.archived_at_utc = utc_now()
            return {"id": row.id, "archived": True, "files_deleted": False,
                    "message": "已归档，可在「已归档」回看历史审查。未完成事项停止生成新提醒。"}

    def export(self, contract_id, principal):
        with self.db.session() as session:
            contract = self._contract(session, contract_id, principal, include_archived=True)
            detail = self._contract_dict(session, contract)
            snapshots = {row.id: row for row in session.scalars(select(Review).where(Review.contract_id == contract.id))}
            identifiers = [r['review_id'] for r in detail['reviews']]
            reviews = [self._review_payload(snapshots[identifier]) for identifier in identifiers]
            workflow_status = 'login_required' if principal.kind != 'user' else 'unavailable'
            grouped = {}
            if principal.kind == 'user' and self.db.review_workflow_ready(session):
                workflow_status = 'available'
                grouped = {identifier: [] for identifier in identifiers}
                query = self._finding_review_rows().where(ReviewFinding.review_id.in_(identifiers))
                for finding, reviewed in session.execute(query):
                    grouped[finding.review_id].append(self._finding_review_dict(finding, reviewed))
            return {"contract": detail, "reviews": reviews,
                    "finding_reviews": {"status": workflow_status,
                                        "reviews": [{"review_id": identifier, "items": items}
                                                    for identifier, items in grouped.items()]},
                    "source": "current_owner_database", "exported_at_utc": utc_now()}

    def claim_anon(self, anonymous_principal, user_principal):
        if anonymous_principal.kind != "anonymous" or user_principal.kind != "user":
            raise StoreError(422, "invalid_claim", "只能将本匿名会话记录认领至已登录用户。")
        with self.db.write_lock, self.db.session() as session:
            rows = list(session.scalars(self.scope(select(Contract), anonymous_principal, include_archived=True)))
            review_count = 0
            for row in rows:
                # Keep explicit user grouping; do not silently merge independently grouped versions.
                row.owner_kind, row.owner_id, row.updated_at_utc = "user", user_principal.id, utc_now()
                review_count += session.scalar(select(func.count()).select_from(Review)
                                               .where(Review.contract_id == row.id))
            return {"claimed_contracts": len(rows), "claimed_reviews": review_count}

    def import_legacy(self, root=ROOT):
        root = Path(root).resolve()
        if not root.is_relative_to(ROOT):
            raise ValueError("旧记录导入只允许本项目目录。")
        storage = (root / "data/reviews").resolve()
        report = {"imported": 0, "skipped": 0, "errors": [], "source": "read_only_legacy_files",
                  "owner_kind": "legacy", "files_modified": 0, "manifest": []}
        if not storage.is_dir():
            return {**report, "distinct_input_count": 0, "complete_result_count": 0}
        hashes = set()
        for folder in sorted(storage.iterdir()):
            if not folder.is_dir():
                continue
            try:
                _canonical_uuid(folder.name)
                if not folder.resolve().is_relative_to(storage) or folder.is_symlink():
                    raise ValueError("unsafe_directory")
                path = folder / "result.json"
                before = path.read_bytes()
                result = json.loads(before.decode("utf-8"))
                if result.get("review_id") != folder.name:
                    raise ValueError("identifier_mismatch")
                inputs = list(folder.glob("input.*"))
                if len(inputs) != 1 or inputs[0].is_symlink():
                    raise ValueError("missing_or_ambiguous_input")
                input_hash = hashlib.sha256(inputs[0].read_bytes()).hexdigest()
                if input_hash != result.get("input_sha256"):
                    raise ValueError("input_digest_mismatch")
                report_path = folder / "report.md"
                if report_path.is_symlink() or report_path.read_text(encoding="utf-8") != result.get("report_markdown"):
                    raise ValueError("report_mismatch")
                saved = self.save_review(result, LEGACY, _legacy_folder=folder)
                report["skipped" if saved["already_saved"] else "imported"] += 1
                hashes.add(input_hash)
                report["manifest"].append({"review_id": folder.name, "contract_id": saved["id"],
                    "input_sha256": input_hash, "result_sha256": hashlib.sha256(before).hexdigest(),
                    "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest()})
                if path.read_bytes() != before:
                    raise ValueError("source_changed_during_import")
            except (StoreError, OSError, ValueError, TypeError, KeyError) as error:
                # Never expose database credentials or the source's confidential contents.
                report["errors"].append({"review_id": folder.name,
                    "code": error.code if isinstance(error, StoreError) else type(error).__name__})
        report.update(distinct_input_count=len(hashes), complete_result_count=len(report["manifest"]))
        return report

    @staticmethod
    def _obligation_dict(row, contract):
        return {"id": row.id, "contract_id": row.contract_id, "contract_title": contract.title,
                "content": row.content, "due_date": row.due_date.isoformat(),
                "source_kind": row.source_kind, "source_note": row.source_note,
                "status": row.status, "revision": row.revision,
                "owner_kind": contract.owner_kind, "owner_id": contract.owner_id,
                "created_at_utc": row.created_at_utc, "updated_at_utc": row.updated_at_utc}

    def _audit_obligation(self, session, row, contract, principal, before, now, *, evidence=None):
        session.flush()
        after = self._obligation_dict(row, contract)
        if evidence:
            after["source_evidence"] = evidence
        session.add(ObligationAudit(obligation_id=row.id, revision=row.revision,
            actor_kind=principal.kind, actor_id=principal.id, changed_at_utc=now,
            before_json=before, after_json=copy.deepcopy(after)))
        return after

    def save_obligation(self, principal, contract_id, content, due_date, source_note, *,
                        source_kind="manual", obligation_id=None, status="open", candidate_key=None, evidence=None):
        try:
            due = date.fromisoformat(due_date) if isinstance(due_date, str) else due_date
            if not isinstance(due, date):
                raise ValueError()
        except (ValueError, TypeError):
            raise StoreError(422, "invalid_due_date", "请录入真实到期日，格式为 YYYY-MM-DD。") from None
        if (source_kind != "manual" or status not in {"open", "completed", "cancelled"}
                or not str(content).strip() or not str(source_note).strip()
                or len(str(content)) > 4000 or len(str(source_note)) > 4000):
            raise StoreError(422, "invalid_obligation", "请填写义务及来源说明；当前只支持有说明的人工录入。")
        content, source_note = str(content).strip(), str(source_note).strip()
        with self.db.write_lock, self.db.session() as session:
            contract = self._contract(session, contract_id, principal, lock=True)
            candidate_id = candidate_obligation_id(contract_id, candidate_key) if candidate_key else None
            if candidate_id:
                existing = session.get(Obligation, candidate_id)
                if existing is not None:
                    return {**self._obligation_dict(existing, contract), 'already_saved': True}
            elif not obligation_id and status == "open":
                matches = session.scalars(select(Obligation).where(
                    Obligation.contract_id == contract_id, Obligation.status == "open",
                    Obligation.due_date == due, Obligation.source_kind == source_kind,
                    Obligation.content == content, Obligation.source_note == source_note)
                    .order_by(Obligation.created_at_utc, Obligation.id))
                for existing in matches:
                    if existing.content == content and existing.source_note == source_note:
                        return {**self._obligation_dict(existing, contract), "already_saved": True,
                                "message": "已有相同的待履约事项，沿用既有记录。"}
            row = session.get(Obligation, obligation_id, with_for_update=True) if obligation_id else None
            if obligation_id and (row is None or row.contract_id != contract_id):
                raise _not_found()
            before = self._obligation_dict(row, contract) if row else None
            now = utc_now()
            if row is None:
                row = Obligation(id=candidate_id or str(uuid4()), contract_id=contract_id, content=content,
                                 due_date=due, source_kind=source_kind, source_note=source_note,
                                 status=status, revision=1, created_at_utc=now, updated_at_utc=now)
                if candidate_id:
                    try:
                        with session.begin_nested():
                            session.add(row)
                            session.flush()
                    except IntegrityError:
                        existing = session.get(Obligation, candidate_id)
                        if existing is None:
                            raise
                        return {**self._obligation_dict(existing, contract), 'already_saved': True}
                else:
                    session.add(row)
            else:
                row.content, row.due_date = content, due
                row.source_kind, row.source_note = source_kind, source_note
                row.status, row.revision, row.updated_at_utc = status, row.revision + 1, now
            return self._audit_obligation(session, row, contract, principal, before, now, evidence=evidence)

    def change_obligation(self, principal, obligation_id, *, action, expected_revision, due_date=None, source_note=None):
        """Update an open, owned item with an optimistic revision check and an audit row."""
        terminal_status = {"complete": "completed", "cancel": "cancelled"}
        if not isinstance(action, str) or action not in ("reschedule", "complete", "cancel"):
            raise StoreError(422, "invalid_obligation_action", "请选择更正日期、标记完成或取消。")
        if type(expected_revision) is not int or expected_revision < 1:
            raise StoreError(422, "invalid_obligation_revision", "请重新选择履约事项后提交。")
        if action == "reschedule":
            try:
                due = date.fromisoformat(due_date)
                if due.isoformat() != due_date:
                    raise ValueError()
            except (ValueError, TypeError):
                raise StoreError(422, "invalid_due_date", "请录入真实到期日，格式为 YYYY-MM-DD。") from None
            if not isinstance(source_note, str) or not source_note.strip() or len(source_note.strip()) > 4000:
                raise StoreError(422, "invalid_obligation", "请填写更正后的日期依据（最多 4,000 字符）。")
            note = source_note.strip()
        with self.db.write_lock, self.db.session() as session:
            statement = self.scope(select(Obligation, Contract)
                .join(Contract, Obligation.contract_id == Contract.id)
                .where(Obligation.id == obligation_id), principal)
            pair = session.execute(statement.with_for_update()).one_or_none()
            if pair is None:
                raise _not_found()
            row, contract = pair
            if row.revision != expected_revision:
                raise StoreError(409, "obligation_changed", "此事项已更新，请刷新列表后重新选择。")
            if row.status != "open":
                raise StoreError(409, "obligation_closed", "已完成或取消的事项不能再修改。")
            before = self._obligation_dict(row, contract)
            if action == "reschedule":
                if row.due_date == due and row.source_note == note:
                    return before
                row.due_date, row.source_note = due, note
            else:
                row.status = terminal_status[action]
            now = utc_now()
            row.revision += 1
            row.updated_at_utc = now
            return self._audit_obligation(session, row, contract, principal, before, now)

    def list_obligations(self, principal):
        return self._list_obligations(principal, active_only=False)

    def list_active_obligations(self, principal=None):
        return self._list_obligations(principal, active_only=True)

    def _obligation_statement(self, principal, *, active_only):
        statement = select(Obligation, Contract).join(Contract, Obligation.contract_id == Contract.id)
        if principal is not None:
            statement = self.scope(statement, principal)
        else:
            # Internal scheduler only: legacy imports have no confirmed user/date and are excluded.
            statement = statement.where(Contract.archived_at_utc.is_(None), Contract.owner_kind != "legacy")
        if active_only:
            statement = statement.where(Obligation.status == "open")
        return statement

    def _list_obligations(self, principal, *, active_only):
        statement = self._obligation_statement(principal, active_only=active_only)
        with self.db.session() as session:
            items = [self._obligation_dict(row, contract) for row, contract in
                     session.execute(statement.order_by(Obligation.due_date))]
            if active_only or not items:
                return items
            source_query = self.scope(
                select(ObligationAudit.obligation_id, ObligationAudit.after_json)
                .join(Obligation, Obligation.id == ObligationAudit.obligation_id)
                .join(Contract, Contract.id == Obligation.contract_id)
                .where(ObligationAudit.revision == 1), principal,
            )
            sources = {identifier: snapshot["source_evidence"] for identifier, snapshot in session.execute(source_query)
                       if isinstance(snapshot, dict) and isinstance(snapshot.get("source_evidence"), dict)}
            for item in items:
                if item["id"] in sources:
                    item["source_evidence"] = sources[item["id"]]
            return items

    def due_obligation_window(self, principal=None, *, today):
        """SQL bounds materialization; total active count preserves reminder metrics."""
        statement = self._obligation_statement(principal, active_only=True)
        bounded = statement.where(Obligation.due_date <= today + timedelta(days=90),
                                  Obligation.source_kind == "manual", func.trim(Obligation.source_note) != "")
        with self.db.session() as session:
            total = session.scalar(statement.with_only_columns(func.count(), maintain_column_froms=True)) or 0
            items = [self._obligation_dict(row, contract) for row, contract in
                     session.execute(bounded.order_by(Obligation.due_date))]
        return {"items": items, "active_count": int(total)}

    def obligation_metrics(self, principal, *, today):
        statement = self._obligation_statement(principal, active_only=True)
        expressions = [func.coalesce(func.sum(case((and_(Obligation.due_date >= today,
                       Obligation.due_date <= today + timedelta(days=limit)), 1), else_=0)), 0).label(f"within_{limit}")
                       for limit in (30, 60, 90)]
        expressions.append(func.coalesce(func.sum(case((Obligation.due_date < today, 1), else_=0)), 0).label("expired"))
        with self.db.session() as session:
            row = session.execute(statement.with_only_columns(*expressions, maintain_column_froms=True)).mappings().one()
            return {key: int(value) for key, value in row.items()}

    def insert_notification_if_absent(self, obligation_id, revision, threshold,
                                      channel="in_app", message=None):
        if channel != "in_app" or type(threshold) is not int or threshold not in {-1, 30, 60, 90}:
            raise StoreError(422, "invalid_notification", "提醒窗口只支持30/60/90天或已逾期（持久值-1）。")
        with self.db.write_lock:
            try:
                with self.db.session() as session:
                    obligation = session.get(Obligation, obligation_id, with_for_update=True)
                    if obligation is None or obligation.revision != revision or obligation.status != "open":
                        return False
                    contract = session.get(Contract, obligation.contract_id)
                    if (contract is None or contract.archived_at_utc or contract.owner_kind == "legacy"
                            or obligation.source_kind != "manual" or not obligation.source_note.strip()):
                        return False
                    existing = session.scalar(select(Notification.id).where(
                        Notification.obligation_id == obligation_id, Notification.revision == revision,
                        Notification.threshold == threshold, Notification.channel == channel))
                    if existing:
                        return False
                    try:
                        with session.begin_nested():
                            session.add(Notification(id=str(uuid4()), obligation_id=obligation_id,
                                revision=revision, threshold=threshold, channel=channel,
                                status="created_in_app", message=str(message or "合同义务临期，请核对已录入的真实到期日。")[:4000],
                                created_at_utc=utc_now()))
                            session.flush()
                    except IntegrityError:
                        return False
                    return True
            except StoreError as error:
                # The per-process lock prevents local races; a DB unique key handles other processes.
                # A transient DB failure is not mislabeled a successful/duplicate notification.
                raise error

    def reserve_email_notification(self, obligation_id, revision, threshold, *, message):
        """Reserve one attempt per channel/key; recipients come only from a verified owner.

        Pending or failed attempts remain reserved after a process/network failure;
        an automatic retry could deliver the same message twice. No raw address is
        returned to API callers; the reminder runner uses it only in memory.
        """
        from src.auth.models import AuthUserState
        from src.auth.security import auth_security_health
        from .models import User

        if type(threshold) is not int or threshold not in {-1, 30, 60, 90}:
            raise StoreError(422, "invalid_notification", "无效的提醒窗口。")
        if not auth_security_health(self.db)["enabled"]:
            return {"status": "unverified", "reason": "认证v2未就绪，邮件收件邮箱未经验证，仅保留站内提醒。"}
        with self.db.write_lock, self.db.session() as session:
            obligation = session.get(Obligation, obligation_id, with_for_update=True)
            if (obligation is None or obligation.revision != revision or obligation.status != "open"
                    or obligation.source_kind != "manual" or not obligation.source_note.strip()):
                return {"status": "changed"}
            contract = session.get(Contract, obligation.contract_id)
            if contract is None or contract.archived_at_utc or contract.owner_kind != "user":
                return {"status": "unverified", "reason": "匿名或无有效归属记录仅保留站内提醒。"}
            user = session.get(User, contract.owner_id)
            state = session.get(AuthUserState, contract.owner_id)
            if (user is None or state is None or not state.email_verified_at_utc
                    or state.verified_email != user.email):
                return {"status": "unverified", "reason": "合同所属账户的当前邮箱未经验证，仅保留站内提醒。"}
            existing = session.scalar(select(Notification.id).where(
                Notification.obligation_id == obligation_id, Notification.revision == revision,
                Notification.threshold == threshold, Notification.channel == "email"))
            if existing:
                return {"status": "duplicate"}
            identifier = str(uuid4())
            try:
                with session.begin_nested():
                    session.add(Notification(id=identifier, obligation_id=obligation_id,
                        revision=revision, threshold=threshold, channel="email", status="pending",
                        message=str(message)[:4000], created_at_utc=utc_now()))
                    session.flush()
            except IntegrityError:
                return {"status": "duplicate"}
            return {"status": "reserved", "notification_id": identifier,
                    "recipient": user.email, "message": str(message)[:4000]}

    def finish_email_notification(self, notification_id, *, accepted, failure_reason=None):
        """SMTP acceptance is not inbox delivery; failed/unknown attempts never auto-retry."""
        with self.db.write_lock, self.db.session() as session:
            notice = session.scalar(select(Notification).where(Notification.id == notification_id).with_for_update())
            if notice is None or notice.channel != "email" or notice.status != "pending":
                return False
            notice.status = "accepted_by_smtp" if accepted is True else "failed_not_retried"
            if accepted is not True:
                from src.notify.mail import safe_mail_failure_reason
                reason = safe_mail_failure_reason(outcome={'message': failure_reason})
                notice.message += '（发送失败：' + reason + '）'
            return True

    @staticmethod
    def _notification_due_date(notice, obligation, snapshot):
        if notice.revision == obligation.revision:
            return obligation.due_date.isoformat()
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("due_date"), str):
            return None
        try:
            return date.fromisoformat(snapshot["due_date"]).isoformat()
        except ValueError:
            return None

    def list_notifications(self, principal, *, include_archived=False):
        # 按通知的修订号取审计快照，历史日期缺失时保留未知；先排序再按主键取 JSON 快照，避免 MySQL 1038 溢出。
        statement = self.scope(select(Notification, Obligation, Contract)
            .join(Obligation, Notification.obligation_id == Obligation.id)
            .join(Contract, Obligation.contract_id == Contract.id), principal, include_archived=include_archived)
        with self.db.session() as session:
            rows = list(session.execute(statement.order_by(Notification.created_at_utc.desc())))
            items = []
            for notice, obligation, contract in rows:
                snapshot = None
                if notice.revision != obligation.revision:
                    audit_id = session.scalar(
                        select(ObligationAudit.id)
                        .where(ObligationAudit.obligation_id == notice.obligation_id,
                               ObligationAudit.revision == notice.revision)
                        .order_by(ObligationAudit.id.desc())
                        .limit(1)
                    )
                    if audit_id is not None:
                        snapshot = session.scalar(
                            select(ObligationAudit.after_json).where(ObligationAudit.id == audit_id)
                        )
                items.append({"id": notice.id, "obligation_id": notice.obligation_id,
                    "contract_id": contract.id, "contract_title": contract.title,
                    "revision": notice.revision, "threshold": notice.threshold,
                    "threshold_days": "已逾期（持久值-1）" if notice.threshold == -1 else notice.threshold,
                    "channel": notice.channel, "status": notice.status, "message": notice.message,
                    "due_date": self._notification_due_date(notice, obligation, snapshot),
                    "created_at_utc": notice.created_at_utc})
                if contract.archived_at_utc:
                    items[-1]["contract_archived"] = True
            return items
