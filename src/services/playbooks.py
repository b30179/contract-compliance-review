"""企业审查策略包（Playbook）存储与一键参数套用模块。"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import threading
from typing import Any
import uuid

from src.agents.scenario import allowed_scenario_labels
from src.runtime import ROOT
from src.services.custom_rules import INDUSTRY_CUSTOM_RULE_PACKS


MAX_CUSTOM_PLAYBOOKS_PER_PRINCIPAL = 30
MAX_PLAYBOOK_NAME_LEN = 60
VALID_STANCES: tuple[str, ...] = ("neutral", "party_a", "party_b")
VALID_ORCHESTRATIONS: tuple[str, ...] = ("multi_specialist", "sequential")


def _normalize_principal(principal: Any) -> tuple[str, str]:
    kind = ""
    pid = ""
    if principal is None:
        raise ValueError("principal 不能为空。")
    if hasattr(principal, "kind") and hasattr(principal, "id"):
        kind = str(getattr(principal, "kind") or "").strip()
        pid = str(getattr(principal, "id") or "").strip()
    elif isinstance(principal, dict):
        kind = str(principal.get("kind") or "").strip()
        pid = str(principal.get("id") or "").strip()
    elif isinstance(principal, (tuple, list)) and len(principal) == 2:
        kind = str(principal[0] or "").strip()
        pid = str(principal[1] or "").strip()
    elif isinstance(principal, str):
        raw = principal.strip()
        if ":" in raw:
            left, right = raw.split(":", 1)
            kind, pid = left.strip(), right.strip()
        elif raw:
            kind, pid = "principal", raw
    if not kind or not pid:
        raise ValueError("无效的 principal 身份标识。")
    return kind, pid


def _compute_scope_hash(principal: Any) -> str:
    kind, pid = _normalize_principal(principal)
    return hashlib.sha256(f"{kind}:{pid}".encode("utf-8")).hexdigest()


# 对齐 src/agents/scenario.py DEFAULT_SCENARIO_LABELS：销售/采购/服务/雇佣/合作/租赁/...
BUILTIN_PLAYBOOKS: tuple[dict[str, Any], ...] = (
    {
        "id": "builtin-procurement-buyer",
        "name": "采购买方风控策略（内置）",
        "description": "面向设备/物资/项目采购，以甲方视角严控单方涨价、默认验收合格、长期质保压款与违规分包，并自动加载采购红线包与 RAG 主题校准。",
        "scenario": "采购",
        "stance": "party_a",
        "orchestration": "multi_specialist",
        "rag_calibrate": True,
        "custom_rule_pack": "procurement",
        "load_presets": False,
        "is_builtin": True,
    },
    {
        "id": "builtin-saas-client",
        "name": "SaaS／软件委托方安全策略（内置）",
        "description": "面向软件开发、SaaS 订阅与数据服务，以甲方视角排查知产归属、业务数据用于模型训练与 SLA 免责，并自动加载 SaaS 红线包。",
        "scenario": "技术开发",
        "stance": "party_a",
        "orchestration": "multi_specialist",
        "rag_calibrate": True,
        "custom_rule_pack": "saas_tech",
        "load_presets": False,
        "is_builtin": True,
    },
    {
        "id": "builtin-supplier-seller",
        "name": "供方／乙方收款保护策略（内置）",
        "description": "面向产品销售与服务交付乙方，聚焦账期超 60 天、无封顶违约金、异地管辖风险并加载 4 条商事预设红线。",
        "scenario": "销售",
        "stance": "party_b",
        "orchestration": "multi_specialist",
        "rag_calibrate": True,
        "custom_rule_pack": "",
        "load_presets": True,
        "is_builtin": True,
    },
    {
        "id": "builtin-employment-hr",
        "name": "劳动用工合规策略（内置）",
        "description": "面向劳动合同、竞业限制与保密协议，中立合规重点排查无补偿竞业、末位淘汰及单方调岗风险，并自动加载用工红线包。",
        "scenario": "雇佣",
        "stance": "neutral",
        "orchestration": "multi_specialist",
        "rag_calibrate": True,
        "custom_rule_pack": "employment",
        "load_presets": False,
        "is_builtin": True,
    },
)


def _valid_scenarios() -> set[str]:
    return {"auto", *allowed_scenario_labels()}


def normalize_playbook_import(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise ValueError("策略包元素必须为对象。")
    name = str(row.get("name") or "").strip()
    if not (1 <= len(name) <= MAX_PLAYBOOK_NAME_LEN):
        raise ValueError(f"策略包名称长度需在 1 到 {MAX_PLAYBOOK_NAME_LEN} 个字符之间。")
    scenario = str(row.get("scenario") or "auto").strip() or "auto"
    stance = str(row.get("stance") or "neutral").strip() or "neutral"
    orchestration = str(row.get("orchestration") or "multi_specialist").strip() or "multi_specialist"
    pack = str(row.get("custom_rule_pack") or "").strip()
    if scenario not in _valid_scenarios():
        raise ValueError("审查场景无效。")
    if stance not in VALID_STANCES:
        raise ValueError("审查立场无效。")
    if orchestration not in VALID_ORCHESTRATIONS:
        raise ValueError("编排模式无效。")
    if pack and pack not in INDUSTRY_CUSTOM_RULE_PACKS:
        raise ValueError("行业红线包无效。")
    return {"name": name, "scenario": scenario, "stance": stance, "orchestration": orchestration,
            "custom_rule_pack": pack, "description": str(row.get("description") or "").strip()[:240],
            "rag_calibrate": bool(row.get("rag_calibrate")), "load_presets": bool(row.get("load_presets"))}


class PlaybookStore:
    """按主体隔离持久化自定义审查策略包（与 4 套内置企业策略统一提供）。"""

    def __init__(self, storage_dir: Path | str | None = None) -> None:
        base = Path(storage_dir) if storage_dir is not None else (ROOT / ".runtime/playbooks")
        resolved = base.resolve()
        raw_dir = (ROOT / "data/raw").resolve()
        if not resolved.is_relative_to(ROOT) or resolved.is_relative_to(raw_dir):
            raise ValueError("策略包存储目录必须位于项目目录内且不能是 data/raw。")
        self.storage_dir = resolved
        self._lock = threading.RLock()

    def _scope_file(self, principal: Any) -> Path:
        scope_hash = _compute_scope_hash(principal)
        target = (self.storage_dir / f"{scope_hash}.json").resolve()
        if not target.is_relative_to(self.storage_dir):
            raise ValueError("策略包路径超出允许存储目录。")
        return target

    def _read_custom_unlocked(self, path: Path) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("自定义策略包存储损坏，无法解析。") from exc
        rows = payload.get("playbooks") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
        return [dict(r) for r in (rows or []) if isinstance(r, dict)]

    def _write_custom_unlocked(self, path: Path, principal: Any, playbooks: list[dict[str, Any]]) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        kind, pid = _normalize_principal(principal)
        payload = {
            "scope": f"{kind}:{pid}",
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "playbooks": [dict(r) for r in playbooks],
        }
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def list_playbooks(self, principal: Any) -> list[dict[str, Any]]:
        with self._lock:
            custom = self._read_custom_unlocked(self._scope_file(principal))
        return [*[dict(pb) for pb in BUILTIN_PLAYBOOKS], *custom]

    def get_playbook(self, principal: Any, playbook_id: str) -> dict[str, Any] | None:
        clean_id = str(playbook_id or "").strip()
        if not clean_id:
            return None
        for pb in self.list_playbooks(principal):
            if str(pb.get("id") or "") == clean_id:
                return dict(pb)
        return None

    def add_playbook(
        self,
        principal: Any,
        name: str,
        *,
        scenario: str = "auto",
        stance: str = "neutral",
        orchestration: str = "multi_specialist",
        rag_calibrate: bool = False,
        custom_rule_pack: str = "",
        load_presets: bool = False,
        description: str = "",
    ) -> dict[str, Any]:
        normalized = normalize_playbook_import({
            "name": name, "scenario": scenario, "stance": stance, "orchestration": orchestration,
            "rag_calibrate": rag_calibrate, "custom_rule_pack": custom_rule_pack,
            "load_presets": load_presets, "description": description,
        })

        with self._lock:
            path = self._scope_file(principal)
            custom = self._read_custom_unlocked(path)
            if len(custom) >= MAX_CUSTOM_PLAYBOOKS_PER_PRINCIPAL:
                raise ValueError(f"单个身份最多保存 {MAX_CUSTOM_PLAYBOOKS_PER_PRINCIPAL} 套自定义策略包。")
            item = {
                "id": f"pb-{uuid.uuid4().hex[:12]}",
                **normalized,
                "is_builtin": False,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            custom.append(item)
            self._write_custom_unlocked(path, principal, custom)
            return dict(item)

    def delete_playbook(self, principal: Any, playbook_id: str) -> bool:
        clean_id = str(playbook_id or "").strip()
        if not clean_id:
            return False
        if any(pb["id"] == clean_id for pb in BUILTIN_PLAYBOOKS):
            raise ValueError("系统内置审查策略包不可删除。")
        with self._lock:
            path = self._scope_file(principal)
            custom = self._read_custom_unlocked(path)
            kept = [pb for pb in custom if str(pb.get("id") or "") != clean_id]
            if len(kept) == len(custom):
                return False
            self._write_custom_unlocked(path, principal, kept)
            return True
