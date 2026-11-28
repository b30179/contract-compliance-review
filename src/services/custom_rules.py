"""轻量级自定义红线规则存储与安全子串匹配模块。"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from typing import Any
import uuid

from src.runtime import ROOT


MAX_RULES_PER_PRINCIPAL = 30
MAX_KEYWORDS_PER_RULE = 12
MAX_RULE_NAME_LEN = 60
VALID_RISK_LEVELS = ("高", "中", "低")
_KEYWORD_SPLIT_RE = re.compile(r"[,，、\r\n]+")

PRESET_CUSTOM_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "preset-payment-over-60d",
        "name": "账期超过 60 天预警",
        "keywords": ["90天", "120天", "90日", "120日", "半年后付款"],
        "risk_level": "中",
        "advice": "建议核对收付款账期，争取将账期缩短至 60 日以内或约定分期预付款与逾期利息。",
    },
    {
        "id": "preset-non-local-jurisdiction",
        "name": "非我方所在地管辖预警",
        "keywords": ["被告所在地", "原告所在地", "对方所在地", "北京仲裁委员会", "上海仲裁委员会"],
        "risk_level": "中",
        "advice": "建议评估异地诉讼或仲裁的差旅与维权成本，尽量争取由我方所在地法院管辖或约定双方均认可的仲裁机构。",
    },
    {
        "id": "preset-uncapped-penalty",
        "name": "违约金无封顶预警",
        "keywords": ["不设上限", "全部损失", "一切直接和间接损失", "无限责任"],
        "risk_level": "高",
        "advice": "建议明确赔偿责任上限（如不超过合同总价款），并排除间接损失、利润损失等不可控赔偿责任。",
    },
    {
        "id": "preset-auto-renewal",
        "name": "自动续约默认顺延预警",
        "keywords": ["自动续期", "自动续约", "自动顺延", "期满自动延长"],
        "risk_level": "低",
        "advice": "建议将自动顺延修改为双方书面确认后续签，或明确到期前书面异议终止机制及通知期限。",
    },
)

INDUSTRY_CUSTOM_RULE_PACKS: dict[str, dict[str, Any]] = {
    "procurement": {
        "key": "procurement",
        "label": "采购与供应链行业红线包（4条）",
        "description": "面向设备/物资采购，重点监控口头验收、长期质保金压款、单方涨价与供方免责。",
        "rules": (
            {
                "id": "pack-proc-retention",
                "name": "质保金长期压款预警",
                "keywords": ["质保金24个月", "质保期满两年", "5%质保金", "10%质保金"],
                "risk_level": "中",
                "advice": "建议明确质保金比例上限与到期无异议自动退还期限，防止尾款长期滞留。",
            },
            {
                "id": "pack-proc-price-adjust",
                "name": "单方调价或最低限价风险",
                "keywords": ["单方调整价格", "市场行情上调价格", "有权变更单价", "按发货当日牌价"],
                "risk_level": "高",
                "advice": "建议锁定固定含税总价或约定调价触发阈值及双方书面确认前置。",
            },
            {
                "id": "pack-proc-deemed-accept",
                "name": "默认视为验收合格风险",
                "keywords": ["视为验收合格", "未提出书面异议即视为合格", "签收即视为质量合格"],
                "risk_level": "中",
                "advice": "建议延长异议验收期并保留隐蔽瑕疵追索权，明确签收仅确认数量外观。",
            },
            {
                "id": "pack-proc-subcontract",
                "name": "擅自转包分包风险",
                "keywords": ["有权自行分包", "委托第三方供货", "转包全部或部分"],
                "risk_level": "中",
                "advice": "建议要求任何转包或关键分包须经买方事先书面同意，且卖方承担连带责任。",
            },
        ),
    },
    "saas_tech": {
        "key": "saas_tech",
        "label": "SaaS／软件技术与知产红线包（4条）",
        "description": "面向软件开发、SaaS 订阅与数据服务，重点核查成果归属、数据合规与 SLA 责任上限。",
        "rules": (
            {
                "id": "pack-saas-ip-ownership",
                "name": "定制成果知识产权归属不明",
                "keywords": ["知识产权仍归乙方", "仅授予非独占许可", "成果著作权归开发方"],
                "risk_level": "高",
                "advice": "若系定制开发项目，建议约定全部定制软件著作权与文档在付款后归委托方所有。",
            },
            {
                "id": "pack-saas-data-training",
                "name": "客户业务数据用于模型训练风险",
                "keywords": ["用于训练或优化模型", "脱敏后商业使用", "收集使用客户业务数据"],
                "risk_level": "高",
                "advice": "建议禁止服务商将我方业务数据、合同文本用于第三方模型训练或对外复用。",
            },
            {
                "id": "pack-saas-sla-cap",
                "name": "SLA 服务可用性赔偿过低",
                "keywords": ["仅退还当月服务费", "不承担数据丢失责任", "不对系统中断承担赔偿"],
                "risk_level": "中",
                "advice": "建议明确年度可用率承诺、核心故障响应时限及实质性违约补偿口径。",
            },
            {
                "id": "pack-saas-lockin",
                "name": "终止合作数据迁移与停服风险",
                "keywords": ["终止后立即清除数据", "不提供数据导出协助", "单方停止提供云服务"],
                "risk_level": "中",
                "advice": "建议增加终止后至少 30 日过渡迁移期与免费完整数据导出配合义务。",
            },
        ),
    },
    "employment": {
        "key": "employment",
        "label": "劳动用工与竞业限制红线包（3条）",
        "description": "面向劳动合同、保密与竞业协议，重点排查单方调岗、未给付经济补偿竞业及末位淘汰。",
        "rules": (
            {
                "id": "pack-emp-unilateral-transfer",
                "name": "无条件单方调岗降薪风险",
                "keywords": ["随时调整工作岗位", "按调整后岗位降薪", "无条件服从调动"],
                "risk_level": "中",
                "advice": "建议限定调岗须基于客观业务变化与合理必要性，且薪酬不低于原标准合理范围。",
            },
            {
                "id": "pack-emp-noncompete-no-pay",
                "name": "无经济补偿竞业限制风险",
                "keywords": ["工资中已包含竞业补偿", "不再另行支付竞业补偿", "离职后无偿履行竞业义务"],
                "risk_level": "高",
                "advice": "建议按月在离职后单独约定竞业限制经济补偿标准及免除竞业通知方式。",
            },
            {
                "id": "pack-emp-elimination",
                "name": "末位淘汰或考核不胜任直接辞退风险",
                "keywords": ["末位淘汰", "考核不合格直接解除", "无经济补偿解除劳动合同"],
                "risk_level": "高",
                "advice": "建议严格核对《劳动合同法》法定解除与培训/调岗前置程序，避免违法解除风险。",
            },
        ),
    },
}


def _normalize_principal(principal: Any) -> tuple[str, str]:
    """将 Principal 对象、字典、二元组或字符串规范化为 (kind, id)。"""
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
            kind = left.strip()
            pid = right.strip()
        elif raw:
            kind = "principal"
            pid = raw
    if not kind or not pid:
        raise ValueError("无效的 principal 身份标识。")
    return kind, pid


def _compute_scope_hash(principal: Any) -> str:
    """计算身份隔离使用的 SHA-256 哈希。"""
    kind, pid = _normalize_principal(principal)
    return hashlib.sha256(f"{kind}:{pid}".encode("utf-8")).hexdigest()


def _normalize_keywords(keywords: list[str] | tuple[str, ...] | str) -> list[str]:
    """将关键词字符串或列表规范化为非空去重列表并校验数量上限。"""
    if isinstance(keywords, str):
        raw_items = _KEYWORD_SPLIT_RE.split(keywords)
    elif isinstance(keywords, (list, tuple, set)):
        raw_items = [str(item) if item is not None else "" for item in keywords]
    else:
        raise ValueError("keywords 必须为非空字符串或字符串列表。")

    deduped: list[str] = []
    seen_lower: set[str] = set()
    for item in raw_items:
        kw = item.strip()
        if not kw:
            continue
        key = kw.lower()
        if key in seen_lower:
            continue
        seen_lower.add(key)
        deduped.append(kw)

    if not deduped:
        raise ValueError("至少需要提供 1 个有效关键词。")
    if len(deduped) > MAX_KEYWORDS_PER_RULE:
        raise ValueError(f"单条规则最多支持 {MAX_KEYWORDS_PER_RULE} 个关键词。")
    return deduped


def _copy_rule(rule: dict[str, Any]) -> dict[str, Any]:
    """返回规则字典的独立副本，避免调用方修改污染内部状态。"""
    return {
        **rule,
        "keywords": list(rule.get("keywords") or []),
    }


class CustomRuleStore:
    """按身份隔离存储并管理用户自定义红线规则。"""

    def __init__(self, root: Path = ROOT) -> None:
        resolved_root = Path(root).resolve()
        raw_dir = (ROOT / "data/raw").resolve()
        if not resolved_root.is_relative_to(ROOT) or resolved_root.is_relative_to(raw_dir):
            raise ValueError("自定义规则目录必须位于本项目内且不能是 data/raw。")
        self.root = resolved_root
        self.storage_dir = (self.root / "data/custom_rules").resolve()
        if not self.storage_dir.is_relative_to(self.root) or self.storage_dir.is_relative_to(raw_dir):
            raise ValueError("自定义规则存储路径必须位于项目内且不能是 data/raw。")
        self._lock = threading.RLock()

    def _rule_file(self, principal: Any) -> Path:
        scope_hash = _compute_scope_hash(principal)
        target = (self.storage_dir / f"{scope_hash}.json").resolve()
        if not target.is_relative_to(self.storage_dir):
            raise ValueError("规则文件路径超出允许的存储目录。")
        return target

    def _read_rules_unlocked(self, path: Path) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("自定义规则存储文件损坏，无法解析。") from exc
        if isinstance(payload, dict):
            rows = payload.get("rules") or []
        elif isinstance(payload, list):
            rows = payload
        else:
            rows = []
        return [_copy_rule(row) for row in rows if isinstance(row, dict)]

    def _write_rules_unlocked(self, path: Path, principal: Any, rules: list[dict[str, Any]]) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        kind, pid = _normalize_principal(principal)
        payload = {
            "scope": f"{kind}:{pid}",
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "rules": [_copy_rule(row) for row in rules],
        }
        tmp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    def list_rules(self, principal: Any) -> list[dict[str, Any]]:
        """列出指定身份下的全部自定义红线规则。"""
        with self._lock:
            path = self._rule_file(principal)
            return self._read_rules_unlocked(path)

    def add_rule(
        self,
        principal: Any,
        name: str,
        keywords: list[str] | str,
        risk_level: str = "中",
        advice: str = "",
    ) -> dict[str, Any]:
        """校验并新增一条自定义红线规则。"""
        clean_name = str(name or "").strip() if isinstance(name, str) else ""
        if not (1 <= len(clean_name) <= MAX_RULE_NAME_LEN):
            raise ValueError(f"规则名称长度需在 1 到 {MAX_RULE_NAME_LEN} 个字符之间。")

        clean_risk = str(risk_level or "").strip()
        if clean_risk not in VALID_RISK_LEVELS:
            raise ValueError("risk_level 仅支持 '高'、'中'、'低'。")

        clean_keywords = _normalize_keywords(keywords)
        clean_advice = str(advice or "").strip()

        with self._lock:
            path = self._rule_file(principal)
            rules = self._read_rules_unlocked(path)
            if len(rules) >= MAX_RULES_PER_PRINCIPAL:
                raise ValueError(f"单个身份最多保存 {MAX_RULES_PER_PRINCIPAL} 条自定义红线规则。")

            new_rule: dict[str, Any] = {
                "id": f"custom-{uuid.uuid4().hex[:12]}",
                "name": clean_name,
                "keywords": clean_keywords,
                "risk_level": clean_risk,
                "advice": clean_advice,
                "is_preset": False,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            rules.append(new_rule)
            self._write_rules_unlocked(path, principal, rules)
            return _copy_rule(new_rule)

    def add_presets(self, principal: Any) -> list[dict[str, Any]]:
        """按规则名称幂等导入商事预设红线，并遵守 30 条上限。"""
        with self._lock:
            path = self._rule_file(principal)
            rules = self._read_rules_unlocked(path)
            existing_names = {str(item.get("name") or "").strip() for item in rules}
            changed = False
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

            for preset in PRESET_CUSTOM_RULES:
                if len(rules) >= MAX_RULES_PER_PRINCIPAL:
                    break
                preset_name = str(preset.get("name") or "").strip()
                if not preset_name or preset_name in existing_names:
                    continue
                rules.append({
                    "id": str(preset.get("id") or f"preset-{uuid.uuid4().hex[:10]}"),
                    "name": preset_name,
                    "keywords": list(preset.get("keywords") or []),
                    "risk_level": str(preset.get("risk_level") or "中"),
                    "advice": str(preset.get("advice") or ""),
                    "is_preset": True,
                    "created_at": now_iso,
                })
                existing_names.add(preset_name)
                changed = True

            if changed:
                self._write_rules_unlocked(path, principal, rules)
            return [_copy_rule(item) for item in rules]

    def delete_rule(self, principal: Any, rule_id: str) -> bool:
        """按 rule_id 删除当前身份下的一条规则。"""
        target_id = str(rule_id or "").strip()
        if not target_id:
            return False
        with self._lock:
            path = self._rule_file(principal)
            rules = self._read_rules_unlocked(path)
            if not rules:
                return False
            kept = [item for item in rules if str(item.get("id") or "").strip() != target_id]
            if len(kept) == len(rules):
                return False
            self._write_rules_unlocked(path, principal, kept)
            return True

    def list_industry_packs(self) -> list[dict[str, Any]]:
        """返回系统内置行业自定义红线包清单。"""
        return [
            {
                "key": key,
                "label": pack["label"],
                "description": pack["description"],
                "rule_count": len(pack["rules"]),
            }
            for key, pack in INDUSTRY_CUSTOM_RULE_PACKS.items()
        ]

    def add_industry_pack(self, principal: Any, pack_key: str) -> list[dict[str, Any]]:
        """按行业包键幂等导入预设红线规则（严格受 30 条上限保护）。"""
        clean_key = str(pack_key or "").strip()
        if clean_key not in INDUSTRY_CUSTOM_RULE_PACKS:
            raise ValueError(f"未知行业红线包：{clean_key}。")
        pack = INDUSTRY_CUSTOM_RULE_PACKS[clean_key]
        with self._lock:
            path = self._rule_file(principal)
            rules = self._read_rules_unlocked(path)
            existing_names = {str(item.get("name") or "").strip() for item in rules}
            changed = False
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for preset in pack["rules"]:
                if len(rules) >= MAX_RULES_PER_PRINCIPAL:
                    break
                pname = str(preset.get("name") or "").strip()
                if not pname or pname in existing_names:
                    continue
                rules.append({
                    "id": str(preset.get("id") or f"pack-{uuid.uuid4().hex[:10]}"),
                    "name": pname,
                    "keywords": list(preset.get("keywords") or []),
                    "risk_level": str(preset.get("risk_level") or "中"),
                    "advice": str(preset.get("advice") or ""),
                    "is_preset": True,
                    "pack_key": clean_key,
                    "created_at": now_iso,
                })
                existing_names.add(pname)
                changed = True
            if changed:
                self._write_rules_unlocked(path, principal, rules)
            return [_copy_rule(item) for item in rules]

    def export_rules_payload(self, principal: Any) -> dict[str, Any]:
        """导出当前身份下的自定义红线规则 JSON 载荷（不含身份密钥）。"""
        rules = self.list_rules(principal)
        return {
            "version": 1,
            "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "rule_count": len(rules),
            "rules": [
                {
                    "id": str(r.get("id") or ""),
                    "name": str(r.get("name") or ""),
                    "keywords": list(r.get("keywords") or []),
                    "risk_level": str(r.get("risk_level") or "中"),
                    "advice": str(r.get("advice") or ""),
                }
                for r in rules
            ],
        }

    def import_rules_payload(self, principal: Any, payload: Any) -> dict[str, Any]:
        """导入并合并外部 JSON 自定义红线包（严格格式校验与按名称去重）。"""
        raw = payload
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("导入内容不是合法 JSON。") from exc
        if isinstance(raw, dict):
            rows = raw.get("rules")
        elif isinstance(raw, list):
            rows = raw
        else:
            raise ValueError("导入格式须为规则数组或含 rules 字段的 JSON 对象。")
        if not isinstance(rows, list):
            raise ValueError("rules 字段必须为规则列表。")

        with self._lock:
            path = self._rule_file(principal)
            rules = self._read_rules_unlocked(path)
            existing_names = {str(item.get("name") or "").strip() for item in rules}
            imported = 0
            skipped = 0
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("规则列表元素必须为对象。")
                cname = str(row.get("name") or "").strip()
                if not (1 <= len(cname) <= MAX_RULE_NAME_LEN):
                    raise ValueError(f"规则名称长度需在 1 到 {MAX_RULE_NAME_LEN} 个字符之间。")
                crisk = str(row.get("risk_level") or "中").strip()
                if crisk not in VALID_RISK_LEVELS:
                    raise ValueError(f"规则 {cname} 的 risk_level 仅支持 '高'、'中'、'低'。")
                ckws = _normalize_keywords(row.get("keywords"))
                cadvice = str(row.get("advice") or "").strip()
                if cname in existing_names or len(rules) >= MAX_RULES_PER_PRINCIPAL:
                    skipped += 1
                    continue
                rules.append({
                    "id": f"import-{uuid.uuid4().hex[:10]}",
                    "name": cname,
                    "keywords": ckws,
                    "risk_level": crisk,
                    "advice": cadvice,
                    "is_preset": False,
                    "created_at": now_iso,
                })
                existing_names.add(cname)
                imported += 1
            if imported > 0:
                self._write_rules_unlocked(path, principal, rules)
            return {
                "imported": imported,
                "skipped": skipped,
                "items": [_copy_rule(item) for item in rules],
            }


def evaluate_custom_rules(text: str, rules: list[dict[str, Any]] | None) -> dict[str, Any]:
    """使用忽略大小写的安全子串查找扫描合同正文中的自定义红线。"""
    rule_list = [item for item in (rules or []) if isinstance(item, dict)]
    total_rules = len(rule_list)
    if not rule_list or not isinstance(text, str) or not text.strip():
        summary = "未配置自定义红线规则，跳过扫描。" if not rule_list else "合同正文为空，跳过自定义红线扫描。"
        return {
            "status": "skipped",
            "total_rules": total_rules,
            "matched_count": 0,
            "matches": [],
            "summary": summary,
        }

    lower_text = text.lower()
    matches: list[dict[str, Any]] = []

    for rule in rule_list:
        raw_keywords = rule.get("keywords") or []
        if isinstance(raw_keywords, str):
            keywords = [kw.strip() for kw in _KEYWORD_SPLIT_RE.split(raw_keywords) if kw.strip()]
        elif isinstance(raw_keywords, (list, tuple, set)):
            keywords = [str(kw).strip() for kw in raw_keywords if str(kw or "").strip()]
        else:
            keywords = []

        best_hit: tuple[int, int, str] | None = None
        for kw in keywords:
            pos = lower_text.find(kw.lower())
            if pos >= 0:
                end = pos + len(kw)
                if best_hit is None or pos < best_hit[0]:
                    best_hit = (pos, end, kw)

        if best_hit is None:
            continue

        start_offset, end_offset, matched_kw = best_hit
        ctx_start = max(0, start_offset - 24)
        ctx_end = min(len(text), end_offset + 36)
        excerpt = re.sub(r"\s+", " ", text[ctx_start:ctx_end]).strip()
        matches.append({
            "rule_id": str(rule.get("id") or rule.get("rule_id") or ""),
            "name": str(rule.get("name") or "未命名规则"),
            "risk_level": str(rule.get("risk_level") or "中"),
            "matched_keyword": matched_kw,
            "excerpt": excerpt,
            "start_offset": start_offset,
            "end_offset": end_offset,
            "advice": str(rule.get("advice") or ""),
        })

    summary = (
        f"自定义红线扫描完成：共核对 {total_rules} 条规则，命中 {len(matches)} 项。"
        if matches
        else f"自定义红线扫描完成：共核对 {total_rules} 条规则，未发现命中项。"
    )
    return {
        "status": "success",
        "total_rules": total_rules,
        "matched_count": len(matches),
        "matches": matches,
        "summary": summary,
    }
