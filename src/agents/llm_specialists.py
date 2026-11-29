"""大模型多 Agent 协同审查与确定性原文护栏模块。

包含三个专业大模型 Agent：
1. llm_semantic_risk：语义风险深审专家（识别规则难以覆盖的隐蔽商事风险）
2. llm_stance_redline：立场改写专家（结合我方立场、风险与缺失项生成可替换中文条款与退让底线）
3. llm_critic_judge：质检辩论与交叉仲裁专家（综合规则、完备性与双专家初稿生成仲裁结论）

所有模型输出必须经过 verify_llm_multi_agent_outputs 确定性护栏校验：
- 原文连续子串对齐拦截（ungrounded_evidence）
- 候选法条 record_id 白名单校验（剥离编造引用）
- 越权违法断言柔化替换
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
import re
import time
from typing import Any, Mapping

import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, run_coro_safely


AGENT_LLM_DISCLAIMER = (
    "大模型多 Agent 输出经规则与 RAG 原文护栏校验，仍仅作辅助参考、待人工最终确认；"
    "不构成正式法律效力认定。"
)

MAX_TEXT_BUDGET_CHARS = 18000
MAX_CHUNKS = 4
MAX_SEMANTIC_FINDINGS = 6
MAX_REWRITES = 5


def _partition_clauses_for_chunks(
    normalized_items: list[dict[str, Any]],
    *,
    budget_chars: int = MAX_TEXT_BUDGET_CHARS,
    max_chunks: int = MAX_CHUNKS,
) -> list[list[dict[str, Any]]]:
    """按原文顺序切分超长合同条款为多块（未超单块预算时仅返回单块以兼容既有调用数）。"""
    total_chars = sum(len(str(item.get("text") or "")) for item in normalized_items)
    if total_chars <= budget_chars or not normalized_items:
        return [list(normalized_items)] if normalized_items else []

    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0
    for item in normalized_items:
        orig_text = str(item.get("text") or "")
        entry_len = len(orig_text)
        if current and used + entry_len > budget_chars:
            chunks.append(current)
            if len(chunks) >= max_chunks:
                break
            current = []
            used = 0
        remaining = max(0, budget_chars - used)
        if entry_len <= remaining:
            current.append(item)
            used += entry_len
        elif remaining >= 80 or not current:
            current.append({**item, "text": orig_text[:max(remaining, 80)]})
            used += min(entry_len, max(remaining, 80))
            chunks.append(current)
            current = []
            used = 0
            if len(chunks) >= max_chunks:
                break
    if current and len(chunks) < max_chunks:
        chunks.append(current)
    return chunks


def _merge_chunk_semantic_findings(
    chunk_lists: list[list[dict[str, Any]]],
    *,
    limit: int = MAX_SEMANTIC_FINDINGS * 2,
) -> list[dict[str, Any]]:
    """合并多分块语义风险并按风险等级排序去重。"""
    rank = {"高": 0, "中": 1, "低": 2}
    merged: list[dict[str, Any]] = []
    seen: set[tuple[Any, str]] = set()
    for rows in chunk_lists:
        for item in rows:
            if not isinstance(item, dict):
                continue
            key = (item.get("clause_index"), re.sub(r"\s+", "", str(item.get("evidence") or ""))[:40])
            if key in seen:
                continue
            seen.add(key)
            merged.append(item)
    merged.sort(key=lambda r: (rank.get(str(r.get("risk_level") or "中"), 1), int(r.get("clause_index") or 0)))
    return merged[:limit]


def _aggregate_sem_responses(responses: list[dict[str, Any]]) -> dict[str, Any]:
    """将多个分块的语义深审响应聚合成统一的 llm_semantic_risk 记录。"""
    if len(responses) == 1:
        return responses[0]
    ok_resps = [r for r in responses if r.get("ok")]
    prompt_vals = [r["usage"]["prompt_tokens"] for r in responses if isinstance(r.get("usage"), dict) and isinstance(r["usage"].get("prompt_tokens"), int)]
    comp_vals = [r["usage"]["completion_tokens"] for r in responses if isinstance(r.get("usage"), dict) and isinstance(r["usage"].get("completion_tokens"), int)]
    tot_vals = [r["usage"]["total_tokens"] for r in responses if isinstance(r.get("usage"), dict) and isinstance(r["usage"].get("total_tokens"), int)]
    last_err = next((r for r in responses if not r.get("ok")), {})
    return {
        "ok": bool(ok_resps),
        "data": None,
        "model": next((r.get("model") for r in ok_resps if r.get("model")), None),
        "usage": {
            "prompt_tokens": sum(prompt_vals) if prompt_vals else None,
            "completion_tokens": sum(comp_vals) if comp_vals else None,
            "total_tokens": sum(tot_vals) if tot_vals else None,
        },
        "elapsed_seconds": round(max((float(r.get("elapsed_seconds") or 0.0) for r in responses), default=0.0), 6),
        "provider_response_calls": sum(int(r.get("provider_response_calls") or 0) for r in responses),
        "external_requests": sum(int(r.get("external_requests") or 0) for r in responses),
        "chunk_count": len(responses),
        "chunk_success_count": len(ok_resps),
        "error_code": None if ok_resps else last_err.get("error_code"),
        "error_detail": None if ok_resps else last_err.get("error_detail"),
    }

_ALLOWED_CLAUSE_TYPES = {
    "法律适用",
    "争议解决",
    "违约责任",
    "保密",
    "付款",
    "期限终止",
    "标的交付",
    "权利义务",
    "其他",
}
_ALLOWED_RISK_LEVELS = {"高", "中", "低"}
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|100[%％]|绝对违法|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高法律风险（待人工/法务复核）"
_LEGACY_JUDGMENT_RE = re.compile(r"违法|无效|应当承担")

_STANCE_PROMPT_LABELS = {
    "neutral": "中立审查（平衡双方核心权利义务与常见商事风险）",
    "party_a": "我方为甲方（重点防范乙方免责、交付不清、违约金不足与解约受限）",
    "party_b": "我方为乙方（重点防范无限连带/赔付无上限、苛刻付款前置、单方任意解约）",
}

SEMANTIC_RISK_SYSTEM_PROMPT = """你是资深商事合同语义风险深审专家（Agent 1: llm_semantic_risk）。
请只返回一个合法 JSON 对象，不要输出任何额外解释或 Markdown 文本。
你的职责是补充规则引擎难以命中的隐蔽商事风险，重点关注：
1. 隐性无限连带或无上限连带赔付责任；
2. 模糊或由单方主观掌握的验收/交付标准；
3. 知识产权归属失衡（含背景成果、衍生改造、源码授权）；
4. 单方随时无条件解约、任意变更或无上限扣款机制；
5. 隐性自动续约或默认顺延锁定期；
6. 付款前置苛刻条件（如背靠背付款、无限期暂扣尾款）。

严格约束：
- 只允许引用输入 clauses 中真实出现的 clause_index（整数）。
- 每条 semantic_findings 的 evidence 必须是对应条款 text 中的连续原文子串，严禁改写、拼接或编造原文。
- law_record_ids 只允许填写该条款 candidates 中真实出现的 record_id；无匹配候选时填空数组 []，严禁编造法条编号。
- risk_level 只能为 "高"、"中" 或 "低"。
- analysis 应客观分析商业与法律风险，严禁输出“必然违法”“肯定无效”“必定败诉”“100%”“绝对违法”“构成犯罪”等越权定性词。
- 最多输出 6 条高价值发现；若无可靠证据则返回空数组。

输出 JSON 格式：
{
  "semantic_findings": [
    {
      "clause_index": 0,
      "risk_title": "风险标题",
      "risk_level": "高",
      "category": "违约责任|付款|标的交付|期限终止|权利义务|保密|争议解决|法律适用|其他",
      "evidence": "从原条款连续复制的原文片段",
      "analysis": "风险机理与潜藏商业影响分析",
      "law_record_ids": [],
      "negotiation_note": "谈判关注要点"
    }
  ]
}"""

STANCE_REDLINE_SYSTEM_PROMPT = """你是商事合同立场改写与谈判红线专家（Agent 2: llm_stance_redline）。
请只返回一个合法 JSON 对象，不要输出任何额外解释或 Markdown 文本。
请结合指定审查立场（party_a / party_b / neutral）、规则命中风险以及必备条款完备性缺失清单，产出可直接复制替换的中文修改条款与谈判退让底线。

严格约束：
- 针对既有条款修改时，clause_index 必须为对应条款的整数索引，且 original_excerpt 必须是该条款原文的连续子串；
- 针对完备性缺失条款建议新增补充时，clause_index 设为 null，original_excerpt 置为空字符串 ""；
- proposed_clause 应为规范、可直接落地的完整中文合同条款；
- fallback_compromise 应明确双方博弈时可接受的退让底线；
- rationale 严禁使用“必然违法”“肯定无效”“必定败诉”“100%”“绝对违法”“构成犯罪”等绝对定性词；
- 最多输出 5 条最核心改写建议。

输出 JSON 格式：
{
  "rewrites": [
    {
      "clause_index": 0,
      "target_label": "修改目标或补充条款名称",
      "original_excerpt": "针对既有条款修改时填写连续原文片段，新增条款时为空字符串",
      "proposed_clause": "可直接复制替换的中文合同条款文本",
      "rationale": "结合我方立场的修改理由",
      "fallback_compromise": "谈判退让底线方案"
    }
  ]
}"""

CRITIC_JUDGE_SYSTEM_PROMPT = """你是合同合规审查质检辩论与交叉仲裁专家（Agent 3: llm_critic_judge）。
请只返回一个合法 JSON 对象，不要输出任何额外解释或 Markdown 文本。
请综合规则引擎命中结果、自定义红线扫描、必备条款完备性缺失以及双专家（语义风险深审、立场改写）初步产出，完成去伪存真与交叉仲裁。

严格约束：
- 对规则与大模型视角存在差异的焦点问题，在 disagreements 中明确对比 rule_view 与 llm_view，并给出务实的 resolution；
- top_priorities 按紧急程度排序，最多列出 5 条最值得业务/法务优先处理的动作；
- executive_summary 与 negotiation_strategy 严禁输出“必然违法”“肯定无效”“必定败诉”“100%”“绝对违法”“构成犯罪”等绝对化违法定性词。

输出 JSON 格式：
{
  "executive_summary": "整体审查执行摘要",
  "top_priorities": ["优先级事项1", "优先级事项2"],
  "disagreements": [
    {
      "topic": "分歧或焦点议题",
      "rule_view": "规则/确定性检查视角",
      "llm_view": "语义深审/立场改写视角",
      "resolution": "交叉仲裁建议结论"
    }
  ],
  "negotiation_strategy": "分步谈判与签约风控策略"
}"""


def _extract_findings_from_result(result: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(result, dict):
        return []
    compliance = result.get("compliance_result")
    if isinstance(compliance, dict) and isinstance(compliance.get("findings"), list):
        return [item for item in compliance["findings"] if isinstance(item, dict)]
    findings = result.get("findings")
    if isinstance(findings, list):
        return [item for item in findings if isinstance(item, dict)]
    return []


def _normalize_candidate(candidate: Mapping[str, Any]) -> dict[str, Any] | None:
    record_id = candidate.get("record_id")
    if not isinstance(record_id, str) or not record_id.strip():
        return None
    return {
        "record_id": record_id.strip(),
        "law_title": str(candidate.get("law_title") or "")[:120],
        "article_number": str(candidate.get("article_number") or "")[:60],
        "text": str(candidate.get("text") or "")[:280],
    }


def prepare_llm_review_context(
    raw_result: dict[str, Any],
    *,
    displayed_result: dict[str, Any] | None = None,
    budget_chars: int = MAX_TEXT_BUDGET_CHARS,
) -> dict[str, Any]:
    """安全切片提取条款、合法候选法条 ID 集合与原文映射（总预算默认 18000 字符）。"""
    raw_findings = _extract_findings_from_result(raw_result)
    displayed_findings = _extract_findings_from_result(displayed_result)
    primary_findings = displayed_findings or raw_findings

    clause_text_map: dict[int, str] = {}
    valid_record_ids: set[str] = set()

    for source_list in (raw_findings, displayed_findings):
        for item in source_list:
            idx = item.get("clause_index")
            text = item.get("text")
            if isinstance(idx, int) and not isinstance(idx, bool) and idx >= 0 and isinstance(text, str):
                if idx not in clause_text_map or len(text) > len(clause_text_map[idx]):
                    clause_text_map[idx] = text
            for cand in item.get("candidates") or []:
                if isinstance(cand, Mapping):
                    rid = cand.get("record_id")
                    if isinstance(rid, str) and rid.strip():
                        valid_record_ids.add(rid.strip())

    normalized_items: list[dict[str, Any]] = []
    seen_indices: set[int] = set()
    for item in primary_findings:
        idx = item.get("clause_index")
        if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0 or idx in seen_indices:
            continue
        text = item.get("text")
        if not isinstance(text, str):
            continue
        seen_indices.add(idx)
        matched_rules = [
            {
                "rule_id": str(rule.get("rule_id") or ""),
                "risk_level": str(rule.get("risk_level") or ""),
                "description": str(rule.get("description") or "")[:160],
            }
            for rule in (item.get("matched_rules") or [])
            if isinstance(rule, Mapping)
        ]
        candidates: list[dict[str, Any]] = []
        for cand in (item.get("candidates") or [])[:4]:
            if isinstance(cand, Mapping):
                norm_cand = _normalize_candidate(cand)
                if norm_cand is not None:
                    candidates.append(norm_cand)
                    valid_record_ids.add(norm_cand["record_id"])
        normalized_items.append(
            {
                "clause_index": idx,
                "text": text,
                "clause_type": str(item.get("clause_type") or "其他"),
                "matched_rules": matched_rules,
                "candidates": candidates,
            }
        )

    # 优先保留规则命中条，再补充前序核心商务条
    hit_items = [item for item in normalized_items if item["matched_rules"]]
    non_hit_items = [item for item in normalized_items if not item["matched_rules"]]
    ordered_priority = hit_items + non_hit_items

    selected: list[dict[str, Any]] = []
    truncated_indices: list[int] = []
    used_chars = 0
    selected_indices: set[int] = set()

    for item in ordered_priority:
        if used_chars >= budget_chars:
            break
        remaining = budget_chars - used_chars
        orig_text = item["text"]
        if len(orig_text) <= remaining:
            slice_text = orig_text
        else:
            if remaining < 80 and selected:
                continue
            slice_text = orig_text[:remaining]
            truncated_indices.append(item["clause_index"])
        used_chars += len(slice_text)
        selected_indices.add(item["clause_index"])
        selected.append({**item, "text": slice_text})

    selected.sort(key=lambda entry: entry["clause_index"])
    omitted_indices = [item["clause_index"] for item in normalized_items if item["clause_index"] not in selected_indices]
    chunks = _partition_clauses_for_chunks(normalized_items, budget_chars=budget_chars, max_chunks=MAX_CHUNKS)
    covered_indices = {c["clause_index"] for chunk in chunks for c in chunk}

    full_text = ""
    for container in (displayed_result, raw_result):
        if isinstance(container, dict) and isinstance(container.get("text"), str) and container["text"].strip():
            full_text = container["text"]
            break

    coverage = {
        "total_clauses": len(normalized_items),
        "provided_clauses": len(selected),
        "provided_clause_indices": [item["clause_index"] for item in selected],
        "covered_clauses": len(covered_indices),
        "omitted_clause_indices": omitted_indices,
        "truncated_clause_indices": sorted(set(truncated_indices)),
        "total_clause_characters": sum(len(item["text"]) for item in normalized_items),
        "provided_clause_characters": used_chars,
        "budget_characters": budget_chars,
        "chunked": len(chunks) > 1,
        "chunk_count": len(chunks),
        "meaning": (
            f"已启用长合同分块并发深审（共 {len(chunks)} 块覆盖 {len(covered_indices)}/{len(normalized_items)} 条）。"
            if len(chunks) > 1
            else "优先提供规则命中条与前序核心条款，正文预算上限 18000 字符；超出预算条款未纳入本次模型输入。"
        ),
    }
    return {
        "clauses": selected,
        "chunks": chunks,
        "coverage": coverage,
        "valid_record_ids": valid_record_ids,
        "clause_text_map": clause_text_map,
        "full_text": full_text,
    }


def _strip_all_ws(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _is_contiguous_match(excerpt: str, source_text: str) -> bool:
    """检查摘录是否为源文本的连续子串（支持去除多余空白后对齐）。"""
    if not isinstance(excerpt, str) or not isinstance(source_text, str):
        return False
    if not excerpt.strip() or not source_text:
        return False
    if excerpt in source_text:
        return True
    collapsed_excerpt = _collapse_ws(excerpt)
    if collapsed_excerpt and collapsed_excerpt in _collapse_ws(source_text):
        return True
    compact_excerpt = _strip_all_ws(excerpt)
    if len(compact_excerpt) >= 2 and compact_excerpt in _strip_all_ws(source_text):
        return True
    return False


def _soften_overreach(text: Any) -> tuple[str, int]:
    """检测并柔化越权违法断言，返回（柔化后文本, 命中次数）。"""
    if not isinstance(text, str) or not text:
        return ("" if text is None else str(text), 0)
    return _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)


def _normalize_semantic_findings(raw_data: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_data, dict):
        return []
    items = raw_data.get("semantic_findings")
    if not isinstance(items, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in items[:MAX_SEMANTIC_FINDINGS]:
        if not isinstance(item, dict):
            continue
        idx = item.get("clause_index")
        if isinstance(idx, bool) or not isinstance(idx, int):
            continue
        risk_level = str(item.get("risk_level") or "中").strip()
        if risk_level not in _ALLOWED_RISK_LEVELS:
            risk_level = "中"
        raw_ids = item.get("law_record_ids")
        law_ids = (
            [str(rid).strip() for rid in raw_ids if isinstance(rid, str) and rid.strip()]
            if isinstance(raw_ids, list)
            else []
        )
        normalized.append(
            {
                "clause_index": idx,
                "risk_title": str(item.get("risk_title") or "未命名风险点").strip(),
                "risk_level": risk_level,
                "category": str(item.get("category") or "其他").strip(),
                "evidence": str(item.get("evidence") or ""),
                "analysis": str(item.get("analysis") or "").strip(),
                "law_record_ids": law_ids,
                "negotiation_note": str(item.get("negotiation_note") or "").strip(),
            }
        )
    return normalized


def _normalize_rewrites(raw_data: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_data, dict):
        return []
    items = raw_data.get("rewrites")
    if not isinstance(items, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in items[:MAX_REWRITES]:
        if not isinstance(item, dict):
            continue
        raw_idx = item.get("clause_index")
        if raw_idx is None:
            clause_idx: int | None = None
        elif isinstance(raw_idx, int) and not isinstance(raw_idx, bool):
            clause_idx = raw_idx
        else:
            continue
        normalized.append(
            {
                "clause_index": clause_idx,
                "target_label": str(item.get("target_label") or "条款优化建议").strip(),
                "original_excerpt": str(item.get("original_excerpt") or ""),
                "proposed_clause": str(item.get("proposed_clause") or "").strip(),
                "rationale": str(item.get("rationale") or "").strip(),
                "fallback_compromise": str(item.get("fallback_compromise") or "").strip(),
            }
        )
    return normalized


def _normalize_critic_output(raw_data: Any) -> dict[str, Any] | None:
    if not isinstance(raw_data, dict):
        return None
    raw_priorities = raw_data.get("top_priorities")
    top_priorities = (
        [str(item).strip() for item in raw_priorities if str(item or "").strip()][:6]
        if isinstance(raw_priorities, list)
        else []
    )
    raw_disagreements = raw_data.get("disagreements")
    disagreements: list[dict[str, str]] = []
    if isinstance(raw_disagreements, list):
        for entry in raw_disagreements[:6]:
            if not isinstance(entry, dict):
                continue
            disagreements.append(
                {
                    "topic": str(entry.get("topic") or "").strip(),
                    "rule_view": str(entry.get("rule_view") or "").strip(),
                    "llm_view": str(entry.get("llm_view") or "").strip(),
                    "resolution": str(entry.get("resolution") or "").strip(),
                }
            )
    return {
        "executive_summary": str(raw_data.get("executive_summary") or "").strip(),
        "top_priorities": top_priorities,
        "disagreements": disagreements,
        "negotiation_strategy": str(raw_data.get("negotiation_strategy") or "").strip(),
    }


def _empty_guardrail_audit() -> dict[str, Any]:
    return {
        "total_raw_items": 0,
        "verified_items": 0,
        "rejected_count": 0,
        "stripped_citations_count": 0,
        "softened_overreaches_count": 0,
        "grounding_pass_rate": 1.0,
        "rejected_items": [],
        "stripped_citations": [],
    }


def verify_llm_multi_agent_outputs(
    semantic_findings: list[dict[str, Any]] | None,
    rewrites: list[dict[str, Any]] | None,
    critic_output: dict[str, Any] | None,
    *,
    clause_text_map: Mapping[int, str],
    valid_record_ids: set[str] | frozenset[str],
    full_text: str = "",
) -> dict[str, Any]:
    """确定性护栏校验器：原文对齐拦截、法条 ID 白名单过滤、越权断言柔化。"""
    raw_findings = list(semantic_findings or [])
    raw_rewrites = list(rewrites or [])

    verified_findings: list[dict[str, Any]] = []
    verified_rewrites: list[dict[str, Any]] = []
    rejected_items: list[dict[str, Any]] = []
    stripped_citations: list[dict[str, Any]] = []
    softened_count = 0

    for item in raw_findings:
        if not isinstance(item, dict):
            continue
        clause_idx = item.get("clause_index")
        evidence = str(item.get("evidence") or "")
        target_text = (
            clause_text_map.get(clause_idx, "")
            if isinstance(clause_idx, int) and not isinstance(clause_idx, bool)
            else ""
        )
        if not target_text and not clause_text_map:
            target_text = full_text
        if not _is_contiguous_match(evidence, target_text):
            rejected_items.append(
                {
                    "item_type": "semantic_finding",
                    "clause_index": clause_idx,
                    "title": str(item.get("risk_title") or ""),
                    "evidence": evidence[:180],
                    "reason": "ungrounded_evidence",
                }
            )
            continue

        kept_ids: list[str] = []
        seen_ids: set[str] = set()
        for rid in item.get("law_record_ids") or []:
            rid_str = str(rid).strip()
            if not rid_str:
                continue
            if rid_str in valid_record_ids:
                if rid_str not in seen_ids:
                    seen_ids.add(rid_str)
                    kept_ids.append(rid_str)
            else:
                stripped_citations.append(
                    {
                        "clause_index": clause_idx,
                        "record_id": rid_str,
                        "risk_title": str(item.get("risk_title") or ""),
                    }
                )

        analysis_text, analysis_hits = _soften_overreach(item.get("analysis") or "")
        softened_count += analysis_hits

        verified_findings.append(
            {
                **item,
                "analysis": analysis_text,
                "law_record_ids": kept_ids,
                "verified_citations": list(kept_ids),
            }
        )

    for item in raw_rewrites:
        if not isinstance(item, dict):
            continue
        clause_idx = item.get("clause_index")
        if clause_idx is not None:
            if isinstance(clause_idx, bool) or not isinstance(clause_idx, int):
                rejected_items.append(
                    {
                        "item_type": "rewrite",
                        "clause_index": clause_idx,
                        "title": str(item.get("target_label") or ""),
                        "evidence": str(item.get("original_excerpt") or "")[:180],
                        "reason": "ungrounded_evidence",
                    }
                )
                continue
            target_text = clause_text_map.get(clause_idx, "")
            if not target_text and not clause_text_map:
                target_text = full_text
            excerpt = str(item.get("original_excerpt") or "")
            if not _is_contiguous_match(excerpt, target_text):
                rejected_items.append(
                    {
                        "item_type": "rewrite",
                        "clause_index": clause_idx,
                        "title": str(item.get("target_label") or ""),
                        "evidence": excerpt[:180],
                        "reason": "ungrounded_evidence",
                    }
                )
                continue

        rationale_text, rationale_hits = _soften_overreach(item.get("rationale") or "")
        softened_count += rationale_hits
        verified_rewrites.append({**item, "rationale": rationale_text})

    verified_critic: dict[str, Any] | None = None
    if isinstance(critic_output, dict):
        exec_summary, exec_hits = _soften_overreach(critic_output.get("executive_summary") or "")
        strategy_text, strategy_hits = _soften_overreach(critic_output.get("negotiation_strategy") or "")
        softened_count += exec_hits + strategy_hits
        verified_critic = {
            **critic_output,
            "executive_summary": exec_summary,
            "negotiation_strategy": strategy_text,
        }

    total_raw_items = len(raw_findings) + len(raw_rewrites)
    verified_items = len(verified_findings) + len(verified_rewrites)
    grounding_pass_rate = round(verified_items / total_raw_items, 4) if total_raw_items > 0 else 1.0

    guardrail_audit = {
        "total_raw_items": total_raw_items,
        "verified_items": verified_items,
        "rejected_count": len(rejected_items),
        "stripped_citations_count": len(stripped_citations),
        "softened_overreaches_count": softened_count,
        "grounding_pass_rate": grounding_pass_rate,
        "rejected_items": rejected_items,
        "stripped_citations": stripped_citations,
    }
    return {
        "semantic_findings": verified_findings,
        "rewrites": verified_rewrites,
        "critic": verified_critic,
        "guardrail_audit": guardrail_audit,
    }


def _summarize_rule_signals(clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for clause in clauses:
        rules = clause.get("matched_rules") or []
        if not rules:
            continue
        hits.append(
            {
                "clause_index": clause["clause_index"],
                "clause_type": clause.get("clause_type", "其他"),
                "matched_rules": rules,
                "excerpt": clause["text"][:200],
            }
        )
    return hits


def _summarize_completeness(completeness_result: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(completeness_result, dict):
        return {"status": "unknown", "missing_labels": [], "missing_items": []}
    missing_items = [
        {
            "key": str(item.get("key") or ""),
            "label": str(item.get("label") or ""),
            "risk_hint": str(item.get("risk_hint") or ""),
            "suggestion": str(item.get("suggestion") or ""),
        }
        for item in (completeness_result.get("items") or [])
        if isinstance(item, dict) and item.get("status") == "missing"
    ]
    return {
        "status": completeness_result.get("status", "unknown"),
        "scenario": completeness_result.get("scenario", ""),
        "missing_labels": list(completeness_result.get("missing_labels") or []),
        "missing_items": missing_items,
        "summary": str(completeness_result.get("summary") or ""),
    }


def _summarize_stance(stance_result: dict[str, Any] | None, stance: str) -> dict[str, Any]:
    if not isinstance(stance_result, dict):
        return {
            "stance": stance,
            "stance_label": _STANCE_PROMPT_LABELS.get(stance, stance),
            "asymmetry_alerts": [],
            "summary": "",
        }
    return {
        "stance": stance,
        "stance_label": str(stance_result.get("stance_label") or _STANCE_PROMPT_LABELS.get(stance, stance)),
        "parties": stance_result.get("parties") or {},
        "high_priority_count": stance_result.get("high_priority_count", 0),
        "asymmetry_alerts": list(stance_result.get("asymmetry_alerts") or [])[:6],
        "summary": str(stance_result.get("summary") or ""),
    }


def _summarize_custom_rules(custom_rules_result: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(custom_rules_result, dict):
        return {"status": "skipped", "matched_count": 0, "matches": []}
    return {
        "status": custom_rules_result.get("status", "skipped"),
        "matched_count": custom_rules_result.get("matched_count", 0),
        "matches": list(custom_rules_result.get("matches") or [])[:8],
        "summary": str(custom_rules_result.get("summary") or ""),
    }


def _aggregate_usage(agent_records: Mapping[str, dict[str, Any]]) -> dict[str, int | None]:
    aggregated: dict[str, int | None] = {}
    for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
        values = [
            rec["usage"][field]
            for rec in agent_records.values()
            if isinstance(rec.get("usage"), dict) and isinstance(rec["usage"].get(field), int)
        ]
        aggregated[field] = sum(values) if values else None
    return aggregated


def _agent_meta(resp: dict[str, Any], *, status: str | None = None) -> dict[str, Any]:
    return {
        "status": status or ("success" if resp.get("ok") else "failed"),
        "elapsed_seconds": resp.get("elapsed_seconds", 0.0),
        "model": resp.get("model"),
        "usage": resp.get("usage") or {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
        "provider_response_calls": resp.get("provider_response_calls", 0),
        "external_requests": resp.get("external_requests", 0),
        "error_code": resp.get("error_code"),
        "error_detail": resp.get("error_detail"),
    }


async def _execute_multi_agent_async(
    context: dict[str, Any],
    *,
    stance: str,
    completeness_result: dict[str, Any] | None,
    stance_result: dict[str, Any] | None,
    custom_rules_result: dict[str, Any] | None,
    llm_client: LLMJsonClient,
) -> dict[str, Any]:
    started = time.perf_counter()
    clauses = context["clauses"]
    rule_hits = _summarize_rule_signals(clauses)
    comp_summary = _summarize_completeness(completeness_result)
    stance_summary = _summarize_stance(stance_result, stance)
    custom_summary = _summarize_custom_rules(custom_rules_result)

    semantic_payload = {
        "stance": stance,
        "stance_description": _STANCE_PROMPT_LABELS.get(stance, stance),
        "clauses": clauses,
        "rule_hits": rule_hits,
        "completeness_missing": comp_summary["missing_labels"],
    }
    redline_payload = {
        "stance": stance,
        "stance_description": _STANCE_PROMPT_LABELS.get(stance, stance),
        "stance_analysis": stance_summary,
        "clauses": clauses,
        "rule_hits": rule_hits,
        "completeness_missing": comp_summary["missing_items"],
        "custom_rule_matches": custom_summary["matches"],
    }

    async def _call_safe(system_prompt: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return await llm_client.chat_json(system_prompt, payload)
        except Exception as exc:  # pragma: no cover - 防御性兜底
            return {
                "ok": False,
                "data": None,
                "model": None,
                "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
                "elapsed_seconds": 0.0,
                "provider_response_calls": 0,
                "external_requests": 0,
                "error_code": type(exc).__name__,
                "error_detail": str(exc),
            }

    chunks = context.get("chunks") or ([clauses] if clauses else [])
    if len(chunks) > 1:
        chunk_resps = await asyncio.gather(
            *(
                _call_safe(
                    SEMANTIC_RISK_SYSTEM_PROMPT,
                    {**semantic_payload, "clauses": chunk, "chunk_index": idx + 1, "chunk_count": len(chunks)},
                )
                for idx, chunk in enumerate(chunks)
            ),
            return_exceptions=False,
        )
        red_resp = await _call_safe(STANCE_REDLINE_SYSTEM_PROMPT, redline_payload)
        sem_resp = _aggregate_sem_responses(list(chunk_resps))
        raw_semantic = _merge_chunk_semantic_findings(
            [_normalize_semantic_findings(r.get("data")) for r in chunk_resps if r.get("ok")],
            limit=MAX_SEMANTIC_FINDINGS * 2,
        )
    else:
        sem_resp, red_resp = await asyncio.gather(
            _call_safe(SEMANTIC_RISK_SYSTEM_PROMPT, semantic_payload),
            _call_safe(STANCE_REDLINE_SYSTEM_PROMPT, redline_payload),
        )
        raw_semantic = _normalize_semantic_findings(sem_resp.get("data")) if sem_resp.get("ok") else []

    agents: dict[str, dict[str, Any]] = {
        "llm_semantic_risk": _agent_meta(sem_resp),
        "llm_stance_redline": _agent_meta(red_resp),
    }

    raw_rewrites = _normalize_rewrites(red_resp.get("data")) if red_resp.get("ok") else []

    experts_ok = sum(1 for item in (sem_resp, red_resp) if item.get("ok"))
    can_call_critic = experts_ok >= 1 and llm_client.config.max_calls_per_review >= 3

    critic_resp: dict[str, Any] | None = None
    if can_call_critic:
        critic_payload = {
            "stance": stance,
            "stance_analysis": stance_summary,
            "rule_hits": rule_hits,
            "completeness_summary": comp_summary,
            "custom_rules_summary": custom_summary,
            "agent1_semantic_findings": raw_semantic,
            "agent2_rewrites": raw_rewrites,
        }
        critic_resp = await _call_safe(CRITIC_JUDGE_SYSTEM_PROMPT, critic_payload)
        agents["llm_critic_judge"] = _agent_meta(critic_resp)
    else:
        skip_reason = "双专家均失败，已跳过仲裁专家。" if experts_ok == 0 else "受限于单次审查调用上限，跳过仲裁专家。"
        agents["llm_critic_judge"] = {
            "status": "skipped",
            "elapsed_seconds": 0.0,
            "model": None,
            "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
            "provider_response_calls": 0,
            "external_requests": 0,
            "error_code": "skipped",
            "error_detail": skip_reason,
        }

    raw_critic = _normalize_critic_output(critic_resp.get("data")) if critic_resp and critic_resp.get("ok") else None

    verified = verify_llm_multi_agent_outputs(
        raw_semantic,
        raw_rewrites,
        raw_critic,
        clause_text_map=context["clause_text_map"],
        valid_record_ids=context["valid_record_ids"],
        full_text=context["full_text"],
    )
    audit = verified["guardrail_audit"]
    agents["llm_semantic_risk"]["role"] = "语义风险深审 Agent"
    agents["llm_stance_redline"]["role"] = "立场改写 Agent"
    agents["llm_critic_judge"]["role"] = "质检辩论仲裁 Agent"
    agents["rag_evidence_guardrail"] = {
        "role": "规则/RAG 护栏校验",
        "status": "success",
        "elapsed_ms": 0.0,
        "summary": (
            f"校验通过 {audit['verified_items']}/{audit['total_raw_items']} 项，"
            f"拦截幻觉 {audit['rejected_count']} 项，剥离编造法条 {audit['stripped_citations_count']} 条"
        ),
    }

    llm_only_agents = {k: v for k, v in agents.items() if k != "rag_evidence_guardrail"}
    attempted_calls = sum(1 for rec in llm_only_agents.values() if rec["status"] != "skipped")
    successful_calls = sum(1 for rec in llm_only_agents.values() if rec["status"] == "success")
    provider_response_calls = sum(int(rec.get("provider_response_calls") or 0) for rec in llm_only_agents.values())
    external_requests = sum(int(rec.get("external_requests") or 0) for rec in llm_only_agents.values())
    usage = _aggregate_usage(llm_only_agents)
    actual_model = next(
        (rec["model"] for rec in llm_only_agents.values() if rec.get("status") == "success" and rec.get("model")),
        None,
    )

    if successful_calls == 3:
        overall_status = "success"
        fallback_reason = None
    elif experts_ok >= 1:
        overall_status = "partial"
        failed_names = [name for name, rec in llm_only_agents.items() if rec["status"] != "success"]
        fallback_reason = f"部分大模型 Agent 降级或失败（{', '.join(failed_names)}），已保留其余可用结果。"
    else:
        overall_status = "failed"
        fallback_reason = "大模型多 Agent 调用全部失败，已安全降级保留离线规则与确定性协作结果。"

    mode_labels = {
        "success": "大模型驱动多 Agent + 规则/RAG 护栏（待人工确认）",
        "partial": "大模型驱动多 Agent + 规则/RAG 护栏（部分降级，待人工确认）",
        "failed": "真实规则版（多Agent大模型失败降级）",
    }
    return {
        "enabled": True,
        "status": overall_status,
        "mode_label": mode_labels[overall_status],
        "provider": llm_client.config.provider,
        "model": actual_model,
        "configured_model": llm_client.config.model,
        "stance": stance,
        "stance_label": _STANCE_PROMPT_LABELS.get(stance, stance),
        "elapsed_seconds": round(time.perf_counter() - started, 6),
        "attempted_calls": attempted_calls,
        "successful_calls": successful_calls,
        "provider_response_calls": provider_response_calls,
        "external_requests": external_requests,
        "usage": usage,
        "coverage": context["coverage"],
        "agents": agents,
        "semantic_findings": verified["semantic_findings"],
        "rewrites": verified["rewrites"],
        "critic": verified["critic"],
        "judge_summary": verified["critic"],
        "guardrail_audit": audit,
        "disclaimer": AGENT_LLM_DISCLAIMER,
        "fallback_reason": fallback_reason,
    }


def run_llm_multi_agent_pipeline(
    raw_result: dict[str, Any],
    *,
    displayed_result: dict[str, Any] | None = None,
    stance: str = "neutral",
    completeness_result: dict[str, Any] | None = None,
    stance_result: dict[str, Any] | None = None,
    custom_rules_result: dict[str, Any] | None = None,
    config: LLMRuntimeConfig | None = None,
    client: LLMJsonClient | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """大模型多 Agent 协同主入口（同步封装，异常安全降级，不向外抛出网络/解析异常）。"""
    effective_client = client
    if effective_client is not None:
        effective_config = config or effective_client.config
        if config is not None and config != effective_client.config:
            effective_client = LLMJsonClient(config, transport=effective_client.transport)
    else:
        effective_config = config or LLMRuntimeConfig.from_environment()
        effective_client = LLMJsonClient(effective_config, transport=transport)

    if not effective_config.enabled or not (effective_config.api_key or "").strip():
        reason = (
            "大模型多 Agent 开关未启用（CONTRACT_REVIEW_AGENT_LLM_ENABLED!=1）。"
            if not effective_config.enabled
            else "未配置大模型 API Key，未发起外部请求。"
        )
        return {
            "enabled": False,
            "status": "disabled",
            "mode_label": "真实离线规则版",
            "provider": effective_config.provider,
            "model": None,
            "configured_model": effective_config.model,
            "stance": stance,
            "stance_label": _STANCE_PROMPT_LABELS.get(stance, stance),
            "elapsed_seconds": 0.0,
            "attempted_calls": 0,
            "successful_calls": 0,
            "provider_response_calls": 0,
            "external_requests": 0,
            "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
            "coverage": {},
            "agents": {},
            "semantic_findings": [],
            "rewrites": [],
            "critic": None,
            "judge_summary": None,
            "guardrail_audit": _empty_guardrail_audit(),
            "disclaimer": AGENT_LLM_DISCLAIMER,
            "fallback_reason": reason,
        }

    try:
        context = prepare_llm_review_context(raw_result, displayed_result=displayed_result)
        if not context["clauses"]:
            return {
                "enabled": True,
                "status": "failed",
                "provider": effective_config.provider,
                "model": None,
                "configured_model": effective_config.model,
                "stance": stance,
                "elapsed_seconds": 0.0,
                "attempted_calls": 0,
                "successful_calls": 0,
                "provider_response_calls": 0,
                "external_requests": 0,
                "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
                "coverage": context["coverage"],
                "agents": {},
                "semantic_findings": [],
                "rewrites": [],
                "critic": None,
                "guardrail_audit": _empty_guardrail_audit(),
                "disclaimer": AGENT_LLM_DISCLAIMER,
                "fallback_reason": "未提取到可审查条款，未发起大模型多 Agent 请求。",
            }

        min_calls = max(2, len(context.get("chunks") or []) + 2)
        if effective_config.max_calls_per_review < min_calls:
            effective_config = replace(effective_config, max_calls_per_review=min_calls)
            effective_client = LLMJsonClient(effective_config, transport=effective_client.transport)

        return run_coro_safely(
            _execute_multi_agent_async(
                context,
                stance=stance,
                completeness_result=completeness_result,
                stance_result=stance_result,
                custom_rules_result=custom_rules_result,
                llm_client=effective_client,
            )
        )
    except Exception as exc:  # pragma: no cover - 最终兜底保护
        return {
            "enabled": True,
            "status": "failed",
            "mode_label": "真实规则版（多Agent大模型失败降级）",
            "provider": effective_config.provider,
            "model": None,
            "configured_model": effective_config.model,
            "stance": stance,
            "stance_label": _STANCE_PROMPT_LABELS.get(stance, stance),
            "elapsed_seconds": 0.0,
            "attempted_calls": 0,
            "successful_calls": 0,
            "provider_response_calls": 0,
            "external_requests": 0,
            "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
            "coverage": {},
            "agents": {},
            "semantic_findings": [],
            "rewrites": [],
            "critic": None,
            "judge_summary": None,
            "guardrail_audit": _empty_guardrail_audit(),
            "disclaimer": AGENT_LLM_DISCLAIMER,
            "fallback_reason": f"大模型多 Agent 流水线异常降级（{type(exc).__name__}）。",
        }


def _safe_legacy_opinion(risk_title: str, analysis: str, negotiation_note: str) -> str:
    parts = [part for part in (risk_title, analysis, negotiation_note) if part]
    combined = "；".join(parts) if parts else "请结合上下文与业务实际人工核对。"
    combined = _OVERREACH_RE.sub(_SOFTENED_REPLACEMENT, combined)
    combined = _LEGACY_JUDGMENT_RE.sub("相关法律风险", combined)
    opinion = f"建议人工核对：{combined}"
    return opinion[:580]


def build_compatible_llm_result(ma_result: dict[str, Any]) -> dict[str, Any]:
    """将多 Agent 大模型输出映射为兼容旧版 llm_result 的结构。"""
    raw_status = str((ma_result or {}).get("status") or "disabled")
    if raw_status in {"success", "partial"}:
        compat_status = "success"
    elif raw_status == "failed":
        compat_status = "failed"
    else:
        compat_status = "skipped"

    mode_labels = {
        "success": "真实规则 + 多Agent大模型深度复核（待人工确认）",
        "partial": "真实规则 + 多Agent大模型部分复核（待人工确认）",
        "failed": "真实规则版（多Agent大模型失败降级）",
        "disabled": "真实离线规则版",
        "skipped": "真实离线规则版",
    }

    suggestions: list[dict[str, Any]] = []
    for item in (ma_result or {}).get("semantic_findings") or []:
        if not isinstance(item, dict):
            continue
        category = str(item.get("category") or "其他").strip()
        suggested_type = category if category in _ALLOWED_CLAUSE_TYPES else "其他"
        risk_level = str(item.get("risk_level") or "未判定").strip()
        if risk_level not in {"高", "中", "低", "未判定"}:
            risk_level = "未判定"
        suggestions.append(
            {
                "clause_index": item.get("clause_index"),
                "suggested_type": suggested_type,
                "risk_level": risk_level,
                "evidence": str(item.get("evidence") or ""),
                "opinion": _safe_legacy_opinion(
                    str(item.get("risk_title") or ""),
                    str(item.get("analysis") or ""),
                    str(item.get("negotiation_note") or ""),
                ),
                "law_record_ids": list(item.get("law_record_ids") or []),
            }
        )

    usage = (ma_result or {}).get("usage") or {
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
    }
    return {
        "status": compat_status,
        "mode_label": mode_labels.get(raw_status, "真实离线规则版"),
        "configured_provider": (ma_result or {}).get("provider"),
        "configured_model": (ma_result or {}).get("configured_model"),
        "model": (ma_result or {}).get("model"),
        "usage": usage,
        "suggestions": suggestions,
        "coverage": (ma_result or {}).get("coverage") or {},
        "disclaimer": (ma_result or {}).get("disclaimer") or AGENT_LLM_DISCLAIMER,
        "attempted_calls": (ma_result or {}).get("attempted_calls", 0),
        "successful_calls": (ma_result or {}).get("successful_calls", 0),
        "provider_response_calls": (ma_result or {}).get("provider_response_calls", 0),
        "fallback_reason": (ma_result or {}).get("fallback_reason"),
    }


def render_llm_multi_agent_markdown(ma_result: dict[str, Any]) -> str:
    """将多 Agent 大模型审查结果与护栏审计信息渲染为 Markdown 章节。"""
    if not isinstance(ma_result, dict):
        return ""
    status = ma_result.get("status", "disabled")
    usage = ma_result.get("usage") or {}
    tokens = " / ".join(
        str(usage.get(name)) if usage.get(name) is not None else "未知"
        for name in ("prompt_tokens", "completion_tokens", "total_tokens")
    )

    lines: list[str] = [
        "## 大模型多 Agent 深度复核与谈判辅助",
        "",
        f"- 运行状态：`{status}`；实际模型：`{ma_result.get('model') or '未调用或无响应'}`；"
        f"调用统计（尝试/成功/HTTP200/外部请求）："
        f"{ma_result.get('attempted_calls', 0)}/{ma_result.get('successful_calls', 0)}/"
        f"{ma_result.get('provider_response_calls', 0)}/{ma_result.get('external_requests', 0)}",
        f"- Token 用量（输入/输出/合计）：{tokens}",
        f"- 免责声明：{ma_result.get('disclaimer') or AGENT_LLM_DISCLAIMER}",
        "",
    ]
    if ma_result.get("fallback_reason"):
        lines.extend([f"> 降级/状态说明：{ma_result['fallback_reason']}", ""])

    critic = ma_result.get("critic")
    if isinstance(critic, dict):
        lines.append("### 交叉仲裁与执行摘要（Agent 3）")
        lines.append("")
        if critic.get("executive_summary"):
            lines.append(f"**执行摘要**：{critic['executive_summary']}")
            lines.append("")
        priorities = critic.get("top_priorities") or []
        if priorities:
            lines.append("**优先处理事项**：")
            for idx, item in enumerate(priorities, start=1):
                lines.append(f"{idx}. {item}")
            lines.append("")
        disagreements = critic.get("disagreements") or []
        if disagreements:
            lines.append("**规则与语义焦点对比**：")
            for entry in disagreements:
                lines.append(
                    f"- **{entry.get('topic', '焦点议题')}**：规则视角={entry.get('rule_view', '无')}；"
                    f"模型视角={entry.get('llm_view', '无')}；仲裁建议={entry.get('resolution', '待人工确认')}"
                )
            lines.append("")
        if critic.get("negotiation_strategy"):
            lines.append(f"**谈判策略**：{critic['negotiation_strategy']}")
            lines.append("")

    findings = ma_result.get("semantic_findings") or []
    if findings:
        lines.append("### 语义风险深审发现（Agent 1）")
        lines.append("")
        for item in findings:
            c_idx = item.get("clause_index")
            idx_label = f"条款 {c_idx + 1}（clause_index={c_idx}）" if isinstance(c_idx, int) else "未知条款"
            lines.extend(
                [
                    f"#### {idx_label} · {item.get('risk_title', '风险点')}（风险等级：{item.get('risk_level', '中')}）",
                    "",
                    f"- **分类**：{item.get('category', '其他')}",
                    f"- **原文证据**：{item.get('evidence', '')}",
                    f"- **深度分析**：{item.get('analysis', '')}",
                    f"- **已核验法条 ID**：{'、'.join(item.get('law_record_ids') or []) or '无'}",
                    f"- **谈判提示**：{item.get('negotiation_note', '无')}",
                    "",
                ]
            )

    rewrites = ma_result.get("rewrites") or []
    if rewrites:
        lines.append("### 立场改写与谈判退让底线（Agent 2）")
        lines.append("")
        for item in rewrites:
            c_idx = item.get("clause_index")
            loc = f"条款 {c_idx + 1}（clause_index={c_idx}）" if isinstance(c_idx, int) else "补充缺失条款"
            lines.extend(
                [
                    f"#### {loc} · {item.get('target_label', '改写建议')}",
                    "",
                    f"- **原句摘录**：{item.get('original_excerpt') or '（新增建议条款，无原句）'}",
                    f"- **建议改写条款**：{item.get('proposed_clause', '')}",
                    f"- **修改理由**：{item.get('rationale', '')}",
                    f"- **退让底线**：{item.get('fallback_compromise', '')}",
                    "",
                ]
            )

    audit = ma_result.get("guardrail_audit") or {}
    if audit:
        lines.extend(
            [
                "### 确定性护栏核验审计",
                "",
                f"- 原始生成条目：{audit.get('total_raw_items', 0)}；通过原文对齐：{audit.get('verified_items', 0)}；"
                f"拦截未对齐条目：{audit.get('rejected_count', 0)}；"
                f"剥离编造法条 ID：{audit.get('stripped_citations_count', 0)}；"
                f"柔化越权断言：{audit.get('softened_overreaches_count', 0)}；"
                f"原文对齐通过率：{audit.get('grounding_pass_rate', 1.0)}",
                "",
            ]
        )

    return "\n".join(lines)
