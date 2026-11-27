"""质检反思专家（Critic）与四方交叉仲裁矩阵构建模块（纯离线规则逻辑）。"""
from __future__ import annotations

import re
from typing import Any

from .state import AgentState


_OVERREACH_PATTERN = re.compile(
    r"必然违法|肯定无效|必定败诉|100[%％]|绝对违法|构成犯罪|直接认定无效"
)
_HUMAN_FALLBACK_PATTERN = re.compile(r"人工|核对|核查|复核|确认")
_HIGH_RISK_RULE_IDS = frozenset({"R-ABSOLUTE-EXEMPTION", "R-DAILY-PENALTY"})
_RISK_LEVELS = frozenset({"高", "中", "低", "未判定"})
_RISK_RANK = {"高": 3, "中": 2, "低": 1, "未判定": 0}


def _as_dict(value: Any) -> dict[str, Any]:
    """将任意输入安全规范化为字典。"""
    return value if isinstance(value, dict) else {}


def _as_dict_list(value: Any) -> list[dict[str, Any]]:
    """过滤非字典元素，安全返回字典列表。"""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _is_valid_int(value: Any) -> bool:
    """判断是否为非布尔整数。"""
    return isinstance(value, int) and not isinstance(value, bool)


def _extract_rule_containers(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """从完整审查 result 或 AgentState 中提取合规校验结果、抽取结果与条款列表。"""
    display_rule = _as_dict(payload.get("display_rule_result"))
    raw_rule = _as_dict(payload.get("rule_result"))

    compliance: dict[str, Any] = {}
    for container in (payload, display_rule, raw_rule):
        candidate = _as_dict(container.get("compliance_result"))
        if candidate and (
            "findings" in candidate or "status" in candidate or "risk_score" in candidate
        ):
            compliance = candidate
            break

    extraction: dict[str, Any] = {}
    for container in (payload, display_rule, raw_rule):
        candidate = _as_dict(container.get("extraction_result"))
        if candidate and ("clauses" in candidate or "status" in candidate):
            extraction = candidate
            break

    clauses: list[dict[str, Any]] = []
    for raw_clauses in (
        payload.get("clauses"),
        extraction.get("clauses"),
        display_rule.get("clauses"),
        raw_rule.get("clauses"),
    ):
        parsed = _as_dict_list(raw_clauses)
        if parsed:
            clauses = parsed
            break

    return compliance, extraction, clauses


def _extract_display_findings(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """按 display_rule_result -> rule_result -> 顶层 compliance_result 顺序提取规则条款结论。"""
    display_rule = _as_dict(payload.get("display_rule_result"))
    raw_rule = _as_dict(payload.get("rule_result"))
    for container in (display_rule, raw_rule, payload):
        comp = _as_dict(container.get("compliance_result"))
        parsed = _as_dict_list(comp.get("findings"))
        if parsed:
            return parsed
    return []


def _completeness_is_active(completeness: dict[str, Any]) -> bool:
    """判断完备性检查结果是否包含有效审查产出。"""
    if not completeness:
        return False
    status = completeness.get("status")
    if status in {"skipped", "error"}:
        return False
    if status == "success":
        return True
    return bool(completeness.get("items") or completeness.get("missing_labels"))


def _matched_rule_ids(finding: dict[str, Any]) -> list[str]:
    """提取单条规则结论中命中的规则 ID 列表。"""
    matched = _as_dict_list(finding.get("matched_rules"))
    ids: list[str] = []
    for item in matched:
        rule_id = str(item.get("rule_id") or "").strip()
        if rule_id:
            ids.append(rule_id)
    return ids


def _suggestion_text_for_overreach(suggestion: dict[str, Any]) -> str:
    """拼接待检测越权断言的建议文本字段（不扫描原始引文 evidence）。"""
    parts: list[str] = []
    for key in ("opinion", "suggestion", "summary", "reason", "comment", "message"):
        val = suggestion.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    return "\n".join(parts)


def critique_review(payload: dict[str, Any] | None) -> dict[str, Any]:
    """对多专家审查结果与 LLM 辅助建议执行纯离线质检与一致性反思。"""
    data = _as_dict(payload)
    compliance, _extraction, clauses = _extract_rule_containers(data)
    findings = _as_dict_list(compliance.get("findings"))
    if not findings:
        findings = _extract_display_findings(data)

    completeness = _as_dict(data.get("completeness_result"))
    stance = _as_dict(data.get("stance_result"))
    custom_rules = _as_dict(data.get("custom_rules_result"))
    llm_result = _as_dict(data.get("llm_result"))
    suggestions = _as_dict_list(llm_result.get("suggestions"))

    if (
        compliance.get("status") in {"skipped", "error"}
        and not _completeness_is_active(completeness)
        and not suggestions
    ):
        msg = "前置合规校验跳过或失败，且无完备性或模型建议产出，已跳过质检反思。"
        return {
            "status": "skipped",
            "checked_count": 0,
            "flags": [],
            "quality_verdict": "通过核验",
            "summary": msg,
            "message": msg,
        }

    flags: list[dict[str, Any]] = []
    finding_by_idx: dict[int, dict[str, Any]] = {}
    for finding in findings:
        idx = finding.get("clause_index")
        if _is_valid_int(idx) and idx >= 0:
            finding_by_idx[idx] = finding

    suggestion_by_idx: dict[int, dict[str, Any]] = {}
    for item in suggestions:
        idx = item.get("clause_index")
        idx_int = idx if _is_valid_int(idx) else None
        if idx_int is not None and idx_int >= 0 and idx_int not in suggestion_by_idx:
            suggestion_by_idx[idx_int] = item

        # 1. 检查越权绝对化断言
        claim_text = _suggestion_text_for_overreach(item)
        matched_overreach = _OVERREACH_PATTERN.findall(claim_text)
        if matched_overreach:
            joined = "、".join(dict.fromkeys(matched_overreach))
            flags.append({
                "kind": "overreach_claim",
                "severity": "高",
                "clause_index": idx_int,
                "message": f"模型建议包含越权绝对化断言（{joined}），超出辅助复核边界。",
                "suggestion": "请将该条建议降级为人工复核参考，改写为“建议结合事实与法律依据人工核实”，严禁直接作违法/无效定性。",
            })

        # 2. 检查 clause_index 缺失/越界或 evidence 原文缺失
        idx_ok = idx_int is not None and idx_int >= 0 and (not clauses or idx_int < len(clauses))
        evidence = item.get("evidence")
        evidence_ok = isinstance(evidence, str) and bool(evidence.strip())
        if not idx_ok or not evidence_ok:
            reasons: list[str] = []
            if not idx_ok:
                if idx_int is None or idx_int < 0:
                    reasons.append("clause_index 缺失或非法")
                else:
                    reasons.append(f"clause_index={idx_int} 越界（总条款数 {len(clauses)}）")
            if not evidence_ok:
                reasons.append("缺失 evidence 原文片段")
            flags.append({
                "kind": "missing_or_invalid_evidence",
                "severity": "中",
                "clause_index": idx_int,
                "message": f"模型建议溯源要素不完整：{'；'.join(reasons)}。",
                "suggestion": "补充有效条款索引（clause_index）及对应合同原文引文（evidence）后再供人工采纳。",
            })

    # 3. 检查规则与 LLM 等级分歧，以及高危规则兜底提示
    missing_labels = completeness.get("missing_labels") or []
    focused_findings = _as_dict_list(stance.get("focused_findings"))
    has_direct_stance = any(row.get("impact") == "direct_risk" for row in focused_findings)
    has_completeness_gap = bool(missing_labels) or any(
        item.get("status") == "missing" for item in _as_dict_list(completeness.get("items"))
    )

    seen_divergence_idx: set[int] = set()
    for idx, finding in finding_by_idx.items():
        rule_level = str(finding.get("risk_level") or "未判定").strip()
        rule_ids = _matched_rule_ids(finding)
        llm_item = suggestion_by_idx.get(idx)
        if llm_item is not None:
            llm_level = str(llm_item.get("risk_level") or "").strip()
            has_rule_signal = bool(rule_ids) or rule_level in {"高", "中", "低"}
            if llm_level in _RISK_LEVELS and rule_level in _RISK_LEVELS:
                # 规则判“高”而模型判“低/未判定/中”，或同条款风险等级存在显著/明确分歧
                if (has_rule_signal and rule_level != llm_level) or (
                    rule_level == "未判定" and llm_level == "高"
                ):
                    seen_divergence_idx.add(idx)
                    flags.append({
                        "kind": "rule_llm_divergence",
                        "severity": "中",
                        "clause_index": idx,
                        "message": f"条款 #{idx} 规则判定（{rule_level}）与模型建议（{llm_level}）存在风险等级分歧。",
                        "suggestion": "保留规则引擎与模型各自依据，列为分歧待裁项并由法务人员结合上下文最终定级。",
                    })

        # 高危规则命中（含 R-ABSOLUTE-EXEMPTION / R-DAILY-PENALTY），若无缺失提示且无立场直指提示，检查是否缺失人工兜底确认提醒
        is_high_rule = rule_level == "高" or bool(set(rule_ids) & _HIGH_RISK_RULE_IDS)
        if is_high_rule and not has_completeness_gap and not has_direct_stance:
            notice_sources = [
                str(finding.get("opinion") or ""),
                str(compliance.get("message") or ""),
                str(llm_result.get("disclaimer") or ""),
                str((llm_item or {}).get("opinion") or ""),
            ]
            if not any(_HUMAN_FALLBACK_PATTERN.search(text) for text in notice_sources):
                flags.append({
                    "kind": "missing_human_fallback_notice",
                    "severity": "中",
                    "clause_index": idx,
                    "message": (
                        f"条款 #{idx} 命中高关注规则（{'、'.join(rule_ids) or rule_level}），"
                        "但完备性与立场视角未触发额外告警且缺少人工兜底确认提醒。"
                    ),
                    "suggestion": "补充人工复核确认提示，避免因单一视角未告警而遗漏关键红线复核。",
                })

    # 若 LLM 对未入 finding_by_idx 的有效条款标“高”风险，补充交叉核对检查
    for idx, llm_item in suggestion_by_idx.items():
        if idx in seen_divergence_idx or idx in finding_by_idx:
            continue
        if clauses and idx >= len(clauses):
            continue
        llm_level = str(llm_item.get("risk_level") or "").strip()
        if llm_level == "高" and findings:
            flags.append({
                "kind": "rule_llm_divergence",
                "severity": "中",
                "clause_index": idx,
                "message": f"条款 #{idx} 规则未形成对应高危命中，但模型建议给出“高”风险提示。",
                "suggestion": "建议人工核对原文语境，确认模型识别的风险点是否属于规则未覆盖情形。",
            })

    custom_matches = _as_dict_list(custom_rules.get("matches"))
    asymmetry_alerts = _as_dict_list(stance.get("asymmetry_alerts"))
    checked_count = (
        len(findings)
        + len(suggestions)
        + len(custom_matches)
        + len(missing_labels)
        + len(focused_findings)
        + len(asymmetry_alerts)
    )
    if checked_count == 0 and clauses:
        checked_count = len(clauses)

    verdict = "通过核验" if not flags else "存在分歧需人工裁决"
    if not flags:
        summary = f"质检反思完成：共核验 {checked_count} 项信号，未发现越权断言、溯源缺失或等级分歧（{verdict}）。"
    else:
        summary = f"质检反思完成：共核验 {checked_count} 项信号，检出 {len(flags)} 项异常或分歧（{verdict}）。"

    return {
        "status": "success",
        "checked_count": checked_count,
        "flags": flags,
        "quality_verdict": verdict,
        "summary": summary,
        "message": summary,
    }


def critic_auditor(state: AgentState) -> dict[str, Any]:
    """LangGraph 包装节点：对当前审查状态执行质检反思并输出 critic_result。"""
    result = critique_review(dict(state) if isinstance(state, dict) else {})
    return {"critic_result": result, "events": ["critic_auditor"]}


def _custom_rule_label(match: dict[str, Any]) -> str:
    """提取自定义红线命中条目的可读名称或编号。"""
    for key in ("name", "title", "rule_name", "rule_id", "id", "pattern_name"):
        val = str(match.get(key) or "").strip()
        if val:
            return val
    return "自定义红线规则"


def _custom_rule_risk(match: dict[str, Any]) -> str:
    """提取自定义红线命中条目的风险等级。"""
    for key in ("risk_level", "severity", "priority"):
        val = str(match.get(key) or "").strip()
        if val:
            return val
    return "中"


def build_arbitration_matrix(result: dict[str, Any] | None) -> dict[str, Any]:
    """汇聚规则、完备性、立场及自定义/质检/LLM 四方信号，构建交叉仲裁矩阵。"""
    data = _as_dict(result)
    findings = _extract_display_findings(data)
    completeness = _as_dict(data.get("completeness_result"))
    stance = _as_dict(data.get("stance_result"))
    custom_rules = _as_dict(data.get("custom_rules_result"))
    llm_result = _as_dict(data.get("llm_result"))

    critic = _as_dict(data.get("critic_result"))
    if "flags" not in critic:
        critic = critique_review(data)

    finding_by_idx: dict[int, dict[str, Any]] = {}
    rule_redline_indices: set[int] = set()
    for finding in findings:
        idx = finding.get("clause_index")
        if not (_is_valid_int(idx) and idx >= 0):
            continue
        finding_by_idx[idx] = finding
        rule_ids = _matched_rule_ids(finding)
        risk_level = str(finding.get("risk_level") or "未判定").strip()
        if (rule_ids and risk_level in {"高", "中"}) or (
            "matched_rules" not in finding and risk_level in {"高", "中"}
        ):
            rule_redline_indices.add(idx)

    stance_by_idx: dict[int, dict[str, Any]] = {}
    for row in _as_dict_list(stance.get("focused_findings")):
        idx = row.get("clause_index")
        if _is_valid_int(idx) and idx >= 0 and idx not in stance_by_idx:
            stance_by_idx[idx] = row

    llm_by_idx: dict[int, dict[str, Any]] = {}
    for item in _as_dict_list(llm_result.get("suggestions")):
        idx = item.get("clause_index")
        if _is_valid_int(idx) and idx >= 0 and idx not in llm_by_idx:
            llm_by_idx[idx] = item

    custom_matches = _as_dict_list(custom_rules.get("matches"))
    custom_by_idx: dict[int, list[dict[str, Any]]] = {}
    unindexed_custom: list[dict[str, Any]] = []
    for match in custom_matches:
        idx = match.get("clause_index")
        if _is_valid_int(idx) and idx >= 0:
            custom_by_idx.setdefault(idx, []).append(match)
        else:
            unindexed_custom.append(match)

    # 1. 共同标红（consensus_high_priority）
    consensus_high_priority: list[dict[str, Any]] = []
    for idx in sorted(rule_redline_indices):
        finding = finding_by_idx[idx]
        rule_level = str(finding.get("risk_level") or "").strip()
        rule_ids = _matched_rule_ids(finding)
        stance_row = stance_by_idx.get(idx) or {}
        stance_impact = str(stance_row.get("impact") or "").strip()
        llm_item = llm_by_idx.get(idx) or {}
        llm_level = str(llm_item.get("risk_level") or "").strip()
        matched_custom = custom_by_idx.get(idx) or []

        is_direct_stance = stance_impact == "direct_risk"
        is_llm_high = llm_level == "高"
        is_custom_hit = bool(matched_custom)
        if not (is_direct_stance or is_llm_high or is_custom_hit):
            continue

        signals = [
            f"规则红线({rule_level}：{'、'.join(rule_ids) if rule_ids else '命中条款'})"
        ]
        if is_direct_stance:
            signals.append("立场聚焦(direct_risk)")
        if is_custom_hit:
            labels = "、".join(_custom_rule_label(m) for m in matched_custom)
            signals.append(f"自定义红线({labels})")
        if is_llm_high:
            signals.append("模型复核(高风险)")

        dims = ["规则红线"]
        if is_direct_stance:
            dims.append("我方立场")
        if is_custom_hit:
            dims.append("自定义红线")
        if is_llm_high:
            dims.append("模型复核")

        excerpt = str(finding.get("text") or stance_row.get("excerpt") or "")[:120]
        consensus_high_priority.append({
            "clause_index": idx,
            "risk_level": rule_level,
            "rule_ids": rule_ids,
            "stance_impact": stance_impact,
            "custom_rule_ids": [_custom_rule_label(m) for m in matched_custom],
            "llm_risk_level": llm_level,
            "dimension": " × ".join(dims),
            "target": f"条款 #{idx}",
            "excerpt": excerpt,
            "signals": signals,
            "verdict": "多方专家共同标红，属重点关注条款",
            "action": str(stance_row.get("negotiation_tip") or finding.get("opinion") or "优先谈判修订并由法务复核确认。"),
        })

    # 2. 互补补漏（complementary_gaps）
    complementary_gaps: list[dict[str, Any]] = []
    seen_missing_labels: set[str] = set()
    for item in _as_dict_list(completeness.get("items")):
        if item.get("status") != "missing":
            continue
        label = str(item.get("label") or item.get("key") or "未命名必备条款").strip()
        seen_missing_labels.add(label)
        complementary_gaps.append({
            "source": "completeness_auditor",
            "dimension": "必备条款缺失",
            "key": str(item.get("key") or ""),
            "label": label,
            "target": label,
            "signals": [f"完备性缺失：{label}"],
            "verdict": str(item.get("risk_hint") or f"合同未检出「{label}」对应条款"),
            "action": str(item.get("suggestion") or f"建议补充「{label}」相关条款。"),
        })
    for raw_label in completeness.get("missing_labels") or []:
        label = str(raw_label or "").strip()
        if not label or label in seen_missing_labels:
            continue
        seen_missing_labels.add(label)
        complementary_gaps.append({
            "source": "completeness_auditor",
            "dimension": "必备条款缺失",
            "key": "",
            "label": label,
            "target": label,
            "signals": [f"完备性缺失：{label}"],
            "verdict": f"合同未检出「{label}」对应条款",
            "action": f"建议补充「{label}」相关条款并核对交易安排。",
        })

    for alert in _as_dict_list(stance.get("asymmetry_alerts")):
        title = str(alert.get("title") or "违约责任对等性提示").strip()
        priority = str(alert.get("priority") or "中").strip()
        complementary_gaps.append({
            "source": "stance_auditor",
            "dimension": "违约对等性",
            "priority": priority,
            "target": title,
            "signals": [f"立场对等性告警({priority})：{title}"],
            "verdict": str(alert.get("detail") or title),
            "action": str(alert.get("suggestion") or "建议补充双方对等违约责任条款。"),
        })

    for idx in sorted(custom_by_idx):
        if idx in rule_redline_indices:
            continue
        for match in custom_by_idx[idx]:
            label = _custom_rule_label(match)
            c_risk = _custom_rule_risk(match)
            complementary_gaps.append({
                "source": "custom_rules",
                "dimension": "自定义红线",
                "clause_index": idx,
                "rule_id": label,
                "risk_level": c_risk,
                "target": f"条款 #{idx}（{label}）",
                "signals": [f"自定义红线命中({c_risk})：{label}"],
                "verdict": str(match.get("description") or match.get("message") or f"内置规则未标红，自定义红线命中 {label}"),
                "action": str(match.get("suggestion") or match.get("opinion") or "请按企业内部红线要求人工复核该条款。"),
            })
    for match in unindexed_custom:
        label = _custom_rule_label(match)
        c_risk = _custom_rule_risk(match)
        complementary_gaps.append({
            "source": "custom_rules",
            "dimension": "自定义红线",
            "clause_index": None,
            "rule_id": label,
            "risk_level": c_risk,
            "target": label,
            "signals": [f"自定义红线命中({c_risk})：{label}"],
            "verdict": str(match.get("description") or match.get("message") or f"自定义红线命中 {label}"),
            "action": str(match.get("suggestion") or match.get("opinion") or "请按企业内部红线要求人工复核。"),
        })

    # 3. 分歧待裁（conflicts_for_human）
    conflicts_for_human: list[dict[str, Any]] = []
    covered_divergence_idx: set[int] = set()
    for flag in _as_dict_list(critic.get("flags")):
        kind = str(flag.get("kind") or "critic_flag").strip()
        severity = str(flag.get("severity") or "中").strip()
        idx = flag.get("clause_index")
        idx_int = idx if _is_valid_int(idx) and idx >= 0 else None
        if kind == "rule_llm_divergence" and idx_int is not None:
            covered_divergence_idx.add(idx_int)
        target = f"条款 #{idx_int}" if idx_int is not None else "模型建议（无有效条款号）"
        conflicts_for_human.append({
            "source": "critic_auditor",
            "kind": kind,
            "severity": severity,
            "clause_index": idx_int,
            "dimension": "质检反思与分歧",
            "target": target,
            "signals": [f"Critic质检({kind}/{severity})"],
            "verdict": str(flag.get("message") or "存在质检异常或专家分歧"),
            "action": str(flag.get("suggestion") or "交由人工裁决并核对原文依据。"),
        })

    # 兜底补充：即使上游传入的 critic_result 未包含分歧 flag，也显式核对规则与 LLM 等级不一致
    for idx, finding in sorted(finding_by_idx.items()):
        if idx in covered_divergence_idx:
            continue
        llm_item = llm_by_idx.get(idx)
        if not llm_item:
            continue
        rule_level = str(finding.get("risk_level") or "未判定").strip()
        llm_level = str(llm_item.get("risk_level") or "").strip()
        has_rule_signal = bool(_matched_rule_ids(finding)) or rule_level in {"高", "中", "低"}
        if (
            rule_level in _RISK_LEVELS
            and llm_level in _RISK_LEVELS
            and ((has_rule_signal and rule_level != llm_level) or (rule_level == "未判定" and llm_level == "高"))
        ):
            conflicts_for_human.append({
                "source": "rule_vs_llm",
                "kind": "rule_llm_divergence",
                "severity": "中" if abs(_RISK_RANK[rule_level] - _RISK_RANK[llm_level]) >= 1 else "低",
                "clause_index": idx,
                "dimension": "规则 × 模型等级分歧",
                "target": f"条款 #{idx}",
                "signals": [f"规则({rule_level}) vs 模型({llm_level})"],
                "verdict": f"条款 #{idx} 规则等级（{rule_level}）与模型等级（{llm_level}）不一致。",
                "action": "人工对比规则触发原文与模型依据后确认最终风险关注级别。",
            })

    rows: list[dict[str, Any]] = []
    for item in consensus_high_priority:
        rows.append({
            "dimension": item["dimension"],
            "category": "共同标红",
            "target": item["target"],
            "signals": list(item["signals"]),
            "verdict": item["verdict"],
            "action": item["action"],
        })
    for item in complementary_gaps:
        rows.append({
            "dimension": item["dimension"],
            "category": "互补补漏",
            "target": item["target"],
            "signals": list(item["signals"]),
            "verdict": item["verdict"],
            "action": item["action"],
        })
    for item in conflicts_for_human:
        rows.append({
            "dimension": item["dimension"],
            "category": "分歧待裁",
            "target": item["target"],
            "signals": list(item["signals"]),
            "verdict": item["verdict"],
            "action": item["action"],
        })

    c_high = len(consensus_high_priority)
    c_gap = len(complementary_gaps)
    c_conf = len(conflicts_for_human)
    total = c_high + c_gap + c_conf
    counts = {
        "consensus_high_priority": c_high,
        "complementary_gaps": c_gap,
        "conflicts_for_human": c_conf,
        "total": total,
    }
    if total == 0:
        summary = "四方交叉仲裁完成：未发现共同标红、互补补漏缺项或专家分歧。"
    else:
        summary = (
            f"四方交叉仲裁完成：共归集 {total} 项复核事项"
            f"（共同标红 {c_high} 项、互补补漏 {c_gap} 项、分歧待裁 {c_conf} 项）。"
        )

    return {
        "consensus_high_priority": consensus_high_priority,
        "complementary_gaps": complementary_gaps,
        "conflicts_for_human": conflicts_for_human,
        "rows": rows,
        "counts": counts,
        "summary": summary,
    }
