"""个人工作区资产配置一体化备份与恢复（ZIP，零数据库结构变动，含安全性校验）。

覆盖 4 类主体隔离资产：
1. custom_rules.json（自定义红线清单）
2. clause_library.json（标准条款库）
3. playbooks.json（用户自建审查策略包，不含内置策略）
4. contract_tags.json（合同自定义标签与备注）
"""

from __future__ import annotations

from datetime import datetime, timezone
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from typing import Any
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from src.services.clause_library import MAX_CLAUSES_PER_PRINCIPAL, normalize_clause_import
from src.services.custom_rules import MAX_RULES_PER_PRINCIPAL, normalize_rule_import
from src.services.library_search import ContractTagStore, MAX_NOTE_LEN
from src.services.playbooks import MAX_CUSTOM_PLAYBOOKS_PER_PRINCIPAL, normalize_playbook_import
from src.services.review import MAX_FILE_BYTES, ReviewError


BACKUP_SCHEMA_VERSION = "w90_config_backup_v1"
MAX_BACKUP_MEMBER_BYTES = 2 * 1024 * 1024
MAX_BACKUP_MEMBERS = 20

CATEGORY_LABELS = {
    "custom_rules": "自定义红线", "clause_library": "标准条款",
    "playbooks": "自建策略", "contract_tags": "合同标签与备注",
}
STATUS_LABELS = {
    "new": "可新增", "existing": "已存在", "conflict": "冲突 · 保留现有记录",
    "unowned": "当前身份无可关联的合同", "invalid": "格式错误", "limit": "容量不足",
    "imported": "已写入", "failed": "写入失败", "pending": "尚未写入",
}


def export_workspace_config_zip(
    *,
    custom_rules_payload: dict[str, Any],
    clause_library_payload: dict[str, Any],
    playbooks: list[dict[str, Any]],
    contract_tags: dict[str, dict[str, Any]],
) -> bytes:
    """将当前主体的全部自定义资产配置打包为单一 ZIP 字节流。"""
    custom_playbooks = [
        pb for pb in (playbooks or [])
        if isinstance(pb, dict) and not pb.get("is_builtin")
    ]
    manifest = {
        "schema_version": BACKUP_SCHEMA_VERSION,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "custom_rules": len(custom_rules_payload.get("rules") or []),
            "clause_library": len(clause_library_payload.get("clauses") or []),
            "custom_playbooks": len(custom_playbooks),
            "contract_tags": len(contract_tags or {}),
        },
    }
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("custom_rules.json", json.dumps(custom_rules_payload, ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("clause_library.json", json.dumps(clause_library_payload, ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("playbooks.json", json.dumps({"items": custom_playbooks}, ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("contract_tags.json", json.dumps({"items": contract_tags or {}}, ensure_ascii=False, indent=2).encode("utf-8"))
    return buf.getvalue()


def parse_workspace_config_zip(zip_bytes: bytes) -> dict[str, Any]:
    """安全校验并解析上传的工作区配置备份 ZIP（含 Zip Bomb 防护）。"""
    if not zip_bytes:
        raise ReviewError(422, "invalid_config_backup", "备份文件不能为空。")
    if len(zip_bytes) > MAX_FILE_BYTES:
        raise ReviewError(413, "backup_too_large", "备份包超过 5 MiB 体积上限。")
    try:
        zf = ZipFile(BytesIO(zip_bytes), "r")
    except BadZipFile as err:
        raise ReviewError(422, "invalid_config_backup", "上传文件不是有效的 ZIP 备份包。") from err

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_BACKUP_MEMBERS:
            raise ReviewError(422, "invalid_config_backup", "备份包内条目数异常，拒绝导入。")
        names = {info.filename: info for info in infos}
        if len(names) != len(infos):
            raise ReviewError(422, "invalid_config_backup", "备份包内包含重名文件。")

        def read_json(name: str) -> dict:
            info = names.get(name)
            if info is None:
                raise ReviewError(422, "invalid_config_backup", f"备份包缺少 {name}。")
            if info.file_size > MAX_BACKUP_MEMBER_BYTES:
                raise ReviewError(413, "backup_member_too_large", f"{name} 超出单文件体积上限。")
            try:
                with zf.open(info) as member:
                    raw = member.read(MAX_BACKUP_MEMBER_BYTES + 1)
                if len(raw) > MAX_BACKUP_MEMBER_BYTES:
                    raise ReviewError(413, "backup_member_too_large", f"{name} 解压体积超限。")
                obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
                if not isinstance(obj, dict):
                    raise ValueError("JSON 根节点必须为对象。")
                return obj
            except (ValueError, BadZipFile, RuntimeError, NotImplementedError, RecursionError) as err:
                raise ReviewError(422, "invalid_config_backup", f"{name} JSON 格式无效。") from err

        manifest = read_json("manifest.json")
        if manifest.get("schema_version") != BACKUP_SCHEMA_VERSION:
            raise ReviewError(422, "invalid_config_backup", "不支持的备份包版本，请使用最新导出格式。")

        rows = {}
        for key, field, expected in (
            ("custom_rules", "rules", list), ("clause_library", "clauses", list),
            ("playbooks", "items", list), ("contract_tags", "items", dict),
        ):
            name = key + ".json"
            rows[key] = read_json(name).get(field)
            if not isinstance(rows[key], expected):
                raise ReviewError(422, "invalid_config_backup", f"{name} 的 {field} 字段格式无效。")
        return rows


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON 包含重名字段。")
    return result


def _validate_fields(row, strings, lists=(), booleans=()):
    if not isinstance(row, dict):
        raise ValueError("条目须为 JSON 对象。")
    if any(field in row and not isinstance(row[field], str) for field in strings):
        raise ValueError("文本字段须为字符串。")
    for field in strings:
        row.get(field, "").encode("utf-8")
    for field in lists:
        value = row.get(field, [])
        if not (isinstance(value, str) or isinstance(value, list) and all(isinstance(item, str) for item in value)):
            raise ValueError("关键词和标签须为字符串或字符串列表。")
        for item in [value] if isinstance(value, str) else value:
            item.encode("utf-8")
    if any(field in row and not isinstance(row[field], bool) for field in booleans):
        raise ValueError("开关字段须为布尔值。")


def _normalize_tags(meta):
    _validate_fields(meta, ("note",), ("tags",))
    payload = {"tags": ContractTagStore.sanitize_tags(meta.get("tags")),
               "note": meta.get("note", "").strip()[:MAX_NOTE_LEN]}
    if not (payload["tags"] or payload["note"]):
        raise ValueError("标签和备注至少填一项。")
    return payload


def _plan_rows(rows, current, key_field, normalize, remaining, strings, lists=(), booleans=()):
    existing = defaultdict(list)
    for row in current:
        item = normalize(row)
        existing[item[key_field]].append(item)

    entries, incoming = [], defaultdict(list)
    for index, row in enumerate(rows, 1):
        try:
            _validate_fields(row, strings, lists, booleans)
            item = normalize(row)
        except ValueError as err:
            entries.append({"label": f"第 {index} 项", "status": "invalid", "reason": str(err)})
        else:
            entry = {"label": item[key_field], "status": "new", "payload": item}
            entries.append(entry)
            incoming[item[key_field]].append(entry)

    for key, group in incoming.items():
        first = group[0]
        if key in existing:
            for entry in group:
                entry["status"] = "existing" if entry["payload"] in existing[key] else "conflict"
        elif any(entry["payload"] != first["payload"] for entry in group):
            for entry in group:
                entry.update(status="conflict", reason="备份内有同名的不同内容。")
        else:
            first["status"] = "new" if remaining > 0 else "limit"
            remaining -= first["status"] == "new"
            for entry in group[1:]:
                entry.update(status="existing" if first["status"] == "new" else "limit",
                             reason="同一备份中内容重复。")
    return entries


def build_config_restore_plan(parsed, current, owned_contracts):
    plan = {
        "custom_rules": _plan_rows(
            parsed["custom_rules"], current["custom_rules"], "name", normalize_rule_import,
            MAX_RULES_PER_PRINCIPAL - len(current["custom_rules"]),
            ("name", "risk_level", "advice"), ("keywords",),
        ),
        "clause_library": _plan_rows(
            parsed["clause_library"], current["clause_library"], "title", normalize_clause_import,
            MAX_CLAUSES_PER_PRINCIPAL - len(current["clause_library"]),
            ("title", "content", "category", "source_note"), ("tags",),
        ),
        "playbooks": _plan_rows(
            parsed["playbooks"], current["playbooks"], "name", normalize_playbook_import,
            MAX_CUSTOM_PLAYBOOKS_PER_PRINCIPAL - sum(not row.get("is_builtin") for row in current["playbooks"]),
            ("name", "scenario", "stance", "orchestration", "description", "custom_rule_pack"),
            booleans=("rag_calibrate", "load_presets"),
        ),
        "contract_tags": [],
    }
    for index, (contract_id, meta) in enumerate(parsed["contract_tags"].items(), 1):
        entry = {"label": f"合同关联第 {index} 项", "status": "new"}
        try:
            payload = _normalize_tags(meta)
            if not contract_id or contract_id != contract_id.strip():
                raise ValueError("合同标识无效。")
        except ValueError as err:
            entry.update(status="invalid", reason=str(err))
        else:
            if contract_id not in owned_contracts:
                entry["status"] = "unowned"
            else:
                entry["label"] = owned_contracts[contract_id]
                entry["payload"] = {"contract_id": contract_id, **payload}
                if contract_id in current["contract_tags"]:
                    existing = current["contract_tags"][contract_id]
                    unchanged = existing.get("tags") == payload["tags"] and existing.get("note", "") == payload["note"]
                    entry["status"] = "existing" if unchanged else "conflict"
        plan["contract_tags"].append(entry)
    return plan


def config_restore_token(zip_bytes, principal, current, owned_contracts):
    snapshot = json.dumps([principal.kind, principal.id, current, owned_contracts], sort_keys=True, default=str)
    return sha256(sha256(zip_bytes).digest() + snapshot.encode("utf-8")).hexdigest()


def config_restore_summary(plan):
    result = {}
    for key, entries in plan.items():
        counts = Counter(entry["status"] for entry in entries)
        result[key] = {
            **dict(counts),
            "imported": counts["imported"],
            "skipped": sum(counts[status] for status in ("existing", "conflict", "unowned", "limit")),
            "items": [{field: value for field, value in entry.items() if field != "payload"} for entry in entries],
        }
    return result


def apply_config_restore(plan, stores, principal, require_owned_contract):
    from src.persistence.database import StoreError

    failed = False
    for key, entries in plan.items():
        pending = [entry for entry in entries if entry["status"] == "new"]
        if failed:
            for entry in pending:
                entry["status"] = "pending"
            continue
        if not pending:
            continue
        store = stores[key]
        batches = [pending] if key in ("custom_rules", "clause_library") else [[entry] for entry in pending]
        for batch in batches:
            if failed:
                for entry in batch:
                    entry["status"] = "pending"
                continue
            values = [entry["payload"] for entry in batch]
            try:
                if key == "custom_rules":
                    store.import_rules_payload(principal, values)
                elif key == "clause_library":
                    store.import_payload(principal, values, default_source_note="")
                elif key == "playbooks":
                    store.add_playbook(principal, **values[0])
                else:
                    require_owned_contract(values[0]["contract_id"], principal)
                    store.set_tags(principal, **values[0])
            except (OSError, ValueError, StoreError):
                failed = True
                for entry in batch:
                    entry.update(status="failed", reason="存储或合同归属校验失败。")
            else:
                for entry in batch:
                    entry["status"] = "imported"
    return "partial" if failed else "applied"


def render_config_restore(result):
    title = {
        "blocked": "预检发现格式错误，请修正备份后重试。",
        "partial": "恢复遇到写入错误。请排查存储，再用原备份预检重试。",
        "applied": "配置恢复操作已结束。",
        "preview": "预检已完成。确认后仅写入可新增项。",
    }[result["status"]]
    parts = [f'<p role="status">{escape(title)}</p>']
    for key, label in CATEGORY_LABELS.items():
        items = result[key]["items"]
        parts.append(f"<h4>{label}</h4>")
        counts = Counter(item["status"] for item in items)
        if not counts:
            parts.append("<p>备份无条目。</p>")
            continue
        totals = " · ".join(f"{STATUS_LABELS[status]} {count}" for status, count in counts.items())
        parts.append(f"<details><summary>{totals}</summary><ul>")
        for item in items:
            status = STATUS_LABELS[item["status"]]
            reason = item.get("reason")
            details = " · " + escape(reason) if reason else ""
            parts.append(f"<li>{escape(item['label'])} · {status}{details}</li>")
        parts.append("</ul></details>")
    return "".join(parts)
