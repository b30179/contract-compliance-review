"""Supervisor and specialists for sequential or partially parallel rule review."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Callable

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .clause_extractor import clause_extractor
from .completeness_auditor import completeness_auditor
from .compliance_checker import compliance_checker
from .report_generator import failure_markdown, report_generator
from .scenario import SCENARIO_UNRESOLVED, classify_scenario, policy_for
from .stance_auditor import normalize_stance, stance_auditor
from .state import AgentState
from .template_blank import TEMPLATE_BLANK_NOTICE


def supervisor(state: AgentState) -> dict:
    """Dispatch one immutable input snapshot to all three specialists."""
    return {"mode": "offline_stub", "events": ["supervisor"]}


ROOT = Path(__file__).resolve().parents[2]
ORCHESTRATIONS = ("sequential", "parallel", "multi_specialist")
ORCHESTRATION_ENV = "CONTRACT_REVIEW_AGENT_ORCHESTRATION"
RESULT_KEYS = {
    "clause_extractor": "extraction_result",
    "compliance_checker": "compliance_result",
    "completeness_auditor": "completeness_result",
    "stance_auditor": "stance_result",
    "report_generator": "report_result",
}


def _error_update(name: str, error: Exception) -> dict:
    message = str(error)
    result: dict = {"status": "error", "message": message}
    if name == "clause_extractor":
        result["clauses"] = []
    elif name == "compliance_checker":
        result.update(findings=[], risk_score=None, risk_score_scale=None, law_ref=[])
    elif name == "completeness_auditor":
        result.update(items=[], missing_labels=[], total_items=0, present_count=0, missing_count=0)
    elif name == "stance_auditor":
        result.update(focused_findings=[], asymmetry_alerts=[], high_priority_count=0)
    else:
        result["markdown"] = None
    update = {RESULT_KEYS[name]: result, "events": [name],
              "errors": [{"stage": name, "error_type": type(error).__name__, "message": message}]}
    if name == "clause_extractor":
        update["clauses"] = []
    return update


def _retry_settings() -> tuple[int, float]:
    """Read the node-level retry policy: attempts per stage and backoff seconds.

    CONTRACT_REVIEW_AGENT_RETRY_ATTEMPTS (default 2) counts the total attempts of
    one specialist call; CONTRACT_REVIEW_AGENT_RETRY_BACKOFF_SECONDS (default
    0.05) is the pause between attempts. A value of 1 disables retrying.
    """
    attempts = 2
    backoff = 0.05
    raw_attempts = os.environ.get("CONTRACT_REVIEW_AGENT_RETRY_ATTEMPTS", "").strip()
    if raw_attempts:
        try:
            attempts = max(1, int(raw_attempts))
        except ValueError:
            attempts = 2
    raw_backoff = os.environ.get("CONTRACT_REVIEW_AGENT_RETRY_BACKOFF_SECONDS", "").strip()
    if raw_backoff:
        try:
            backoff = max(0.0, float(raw_backoff))
        except ValueError:
            backoff = 0.05
    return attempts, backoff


def _guard(name: str, function: Callable) -> Callable:
    """Contain a specialist exception and append real, per-stage timings.

    A specialist call is retried up to the configured number of attempts. The
    last failure still degrades explicitly through `_error_update`, so retrying
    never turns into a silent success.
    """
    attempts, backoff = _retry_settings()

    def run(state: AgentState) -> dict:
        started = time.perf_counter()
        began_at = datetime.now(timezone.utc).isoformat()
        retry_events: list[dict] = []
        attempt = 0
        try:
            if name == "compliance_checker" and state.get("extraction_result", {}).get("status") == "error":
                update = {"compliance_result": {"status": "skipped", "findings": [], "risk_score": None,
                          "risk_score_scale": None, "law_ref": [], "message": "条款抽取失败，未运行合规校验。"},
                          "events": [name]}
            elif name == "compliance_checker" and (state.get("extraction_result", {}).get("template_blank") or {}).get("is_mostly_blank"):
                update = {"compliance_result": {"status": "skipped", "findings": [], "risk_score": None,
                          "risk_score_scale": None, "law_ref": [], "total_clauses": 0,
                          "risk_distribution": {}, "rag": {"queried_clause_count": 0, "candidate_count": 0},
                          "message": TEMPLATE_BLANK_NOTICE, "summary": TEMPLATE_BLANK_NOTICE}, "events": [name]}
            else:
                while True:
                    attempt += 1
                    try:
                        update = function(state)
                        break
                    except Exception as error:
                        if attempt >= attempts:
                            raise
                        retry_events.append({"stage": name, "attempt": attempt,
                                             "error_type": type(error).__name__, "message": str(error)})
                        if backoff:
                            time.sleep(backoff)
            result = update[RESULT_KEYS[name]]
            if result.get("status") not in {"success", "empty", "skipped", "error"}:
                raise ValueError("A real-mode specialist returned an invalid or stub status")
            if name == "clause_extractor":
                clauses = result.get("clauses", [])
                previous_end = 0
                for clause in clauses:
                    start, end = clause["start_offset"], clause["end_offset"]
                    if (not isinstance(start, int) or not isinstance(end, int) or start < previous_end
                            or not 0 <= start < end <= len(state["text"])
                            or state["text"][start:end] != clause["text"]):
                        raise ValueError("Extracted clause offsets do not match the original text")
                    previous_end = end
                update["clauses"] = clauses
            if result.get("status") == "error" and name != "report_generator" and not update.get("errors"):
                update["errors"] = [{"stage": name, "error_type": "StageError", "message": result.get("message", "阶段失败")}]
        except Exception as error:
            update = _error_update(name, error)
        update["timings"] = [{"stage": name, "started_at_utc": began_at,
                              "elapsed_seconds": round(time.perf_counter() - started, 6),
                              "attempts": attempt}]
        if retry_events:
            update["retry_events"] = retry_events
        return update
    return run


def _source_override_label(state: AgentState) -> str:
    """Return a source-side human-reviewed label, if the input already carries one."""
    override = state.get("classification_override")
    if not isinstance(override, dict):
        return ""
    label = override.get("type")
    return str(label).strip() if label else ""


def configured_orchestration() -> str:
    plan = os.environ.get(ORCHESTRATION_ENV, "").strip().lower() or "sequential"
    if plan not in ORCHESTRATIONS:
        raise ValueError(f"{ORCHESTRATION_ENV} 必须为 sequential、parallel 或 multi_specialist。")
    return plan


def _initial_rule_state(orchestration: str) -> dict:
    return {"mode": "rule_based", "orchestration": orchestration, "clauses": [], "risk_score": None,
            "risk_score_scale": None, "law_ref": [], "events": ["supervisor"]}


def _resolve_scenario(state: AgentState, *, stage: str) -> dict:
    """Select review policy while preserving the original source category."""
    update: dict = {}
    try:
        llm_requested = (os.environ.get("CONTRACT_REVIEW_SCENARIO_LLM") == "1"
                         and not state.get("scenario_override")
                         and not _source_override_label(state))
        if llm_requested:
            from .scenario_llm import classify_scenario_with_llm
            decision = classify_scenario_with_llm(state.get("text", ""))
        else:
            decision = classify_scenario(
                state.get("text", ""),
                override=state.get("scenario_override") or "",
                source_override=_source_override_label(state),
            )
    except Exception as error:
        update["scenario"] = SCENARIO_UNRESOLVED
        update["scenario_method"] = "classification_error"
        update["scenario_confidence"] = 0.0
        update["scenario_evidence"] = []
        update["scenario_reason"] = ("场景分类异常（%s）：已按通用政策继续审查，未使用场景特化结论。"
                                     % type(error).__name__)
        update["scenario_policy"] = policy_for(SCENARIO_UNRESOLVED)
        update["errors"] = [{"stage": stage, "error_type": type(error).__name__,
                             "message": "场景分类失败：%s" % error}]
        return update
    update["scenario"] = decision.get("label", "")
    update["scenario_method"] = decision.get("method", "")
    update["scenario_confidence"] = decision.get("confidence", 0.0)
    update["scenario_evidence"] = decision.get("evidence", [])
    update["scenario_reason"] = decision.get("reason", "")
    update["scenario_policy"] = decision.get("policy", {})
    update["scenario_llm"] = decision.get("llm") or {}
    update["scenario_fallback_reason"] = decision.get("fallback_reason") or ""
    return update


def _real_supervisor(state: AgentState) -> dict:
    return {**_initial_rule_state("sequential"), **_resolve_scenario(state, stage="supervisor")}


def _parallel_supervisor(_state: AgentState) -> dict:
    return _initial_rule_state("parallel")


def _multi_specialist_supervisor(_state: AgentState) -> dict:
    return _initial_rule_state("multi_specialist")


def _scenario_router(state: AgentState) -> dict:
    started = time.perf_counter()
    began_at = datetime.now(timezone.utc).isoformat()
    update = _resolve_scenario(state, stage="scenario_router")
    update["events"] = ["scenario_router"]
    update["timings"] = [{"stage": "scenario_router", "started_at_utc": began_at,
                          "elapsed_seconds": round(time.perf_counter() - started, 6)}]
    return update


_SPECIALIST_ROLES = (
    ("clause_extractor", "条款结构化抽取"),
    ("scenario_router", "合同场景路由与视角选择"),
    ("completeness_auditor", "必备条款缺失核查"),
    ("compliance_checker", "红线规则校验与法规检索"),
    ("stance_auditor", "我方立场聚焦与对等性分析"),
    ("report_generator", "溯源证据报告汇总"),
)


def build_collaboration_summary(state: dict, extra_timings: list[dict] | None = None,
                                extra_errors: list[dict] | None = None,
                                llm_multi_agent: dict | None = None) -> dict:
    """汇总多 Agent 并行调度、容错隔离与交叉印证产出。"""
    timings = list(state.get("timings") or []) + list(extra_timings or [])
    timing_map: dict[str, dict] = {}
    for row in timings:
        stage = row.get("stage")
        if stage:
            timing_map[stage] = row
    extraction = state.get("extraction_result") or {}
    compliance = state.get("compliance_result") or {}
    completeness = state.get("completeness_result") or {}
    stance = state.get("stance_result") or {}
    report = state.get("report_result") or {}
    findings = compliance.get("findings") or []
    rule_hit_count = sum(1 for item in findings if item.get("matched_rules"))
    specialists: list[dict] = []
    for stage, role in _SPECIALIST_ROLES:
        t_info = timing_map.get(stage, {})
        elapsed_ms = round(float(t_info.get("elapsed_seconds", 0.0)) * 1000.0, 2) if t_info else None
        attempts = t_info.get("attempts")
        if stage == "clause_extractor":
            status = extraction.get("status") or ("success" if state.get("clauses") else "pending")
            summary_text = f"切分 {len(extraction.get('clauses') or [])} 个条款"
        elif stage == "scenario_router":
            status = "error" if state.get("scenario_method") == "classification_error" else (
                "success" if state.get("scenario") else "inline"
            )
            summary_text = f"识别场景「{state.get('scenario') or '通用'}」（{state.get('scenario_method') or '内联路由'}）"
        elif stage == "completeness_auditor":
            status = completeness.get("status") or "pending"
            summary_text = completeness.get("summary") or "未执行完备性核查"
        elif stage == "compliance_checker":
            status = compliance.get("status") or "pending"
            summary_text = f"核验 {len(findings)} 段，命中红线 {rule_hit_count} 段"
        elif stage == "stance_auditor":
            status = stance.get("status") or "pending"
            summary_text = stance.get("summary") or "未执行立场分析"
        else:
            status = report.get("status") or "pending"
            summary_text = "已生成溯源证据报告" if report.get("markdown") else "未生成报告"
        specialists.append({
            "stage": stage,
            "role": role,
            "status": status,
            "elapsed_ms": elapsed_ms,
            "attempts": attempts,
            "summary": summary_text,
        })
    errors = list(state.get("errors") or []) + list(extra_errors or [])
    custom_res = state.get("custom_rules_result")
    if isinstance(custom_res, dict):
        ct = timing_map.get("custom_rules", {})
        specialists.append({
            "stage": "custom_rules",
            "role": "自定义红线扫描",
            "status": custom_res.get("status") or "skipped",
            "elapsed_ms": round(float(ct.get("elapsed_seconds", 0.0)) * 1000.0, 2) if ct else None,
            "attempts": ct.get("attempts"),
            "summary": custom_res.get("summary") or "未配置自定义红线",
        })
    critic_res = state.get("critic_result")
    if isinstance(critic_res, dict):
        crt = timing_map.get("critic_auditor", {})
        specialists.append({
            "stage": "critic_auditor",
            "role": "质检反思与冲突核验",
            "status": critic_res.get("status") or "skipped",
            "elapsed_ms": round(float(crt.get("elapsed_seconds", 0.0)) * 1000.0, 2) if crt else None,
            "attempts": crt.get("attempts"),
            "summary": critic_res.get("summary") or "未执行质检核验",
        })
    ma = llm_multi_agent if isinstance(llm_multi_agent, dict) else state.get("llm_multi_agent")
    llm_semantic_count = 0
    llm_rewrite_count = 0
    guardrail_rejected_count = 0
    if isinstance(ma, dict) and ma.get("enabled"):
        agents_map = ma.get("agents") or {}
        for stage_key in ("llm_semantic_risk", "llm_stance_redline", "llm_critic_judge", "rag_evidence_guardrail"):
            node = agents_map.get(stage_key)
            if isinstance(node, dict):
                specialists.append({
                    "stage": stage_key,
                    "role": node.get("role") or stage_key,
                    "status": node.get("status") or "skipped",
                    "elapsed_ms": node.get("elapsed_ms"),
                    "attempts": 1,
                    "summary": node.get("summary") or "",
                })
        llm_semantic_count = len(ma.get("semantic_findings") or [])
        llm_rewrite_count = len(ma.get("rewrites") or [])
        guardrail_rejected_count = int((ma.get("guardrail_audit") or {}).get("rejected_count") or 0)
    missing_count = int(completeness.get("missing_count") or 0)
    high_priority = int(stance.get("high_priority_count") or 0)
    asymmetry_count = len(stance.get("asymmetry_alerts") or [])
    custom_hit_count = int((custom_res or {}).get("matched_count") or 0)
    critic_flag_count = len((critic_res or {}).get("flags") or [])
    orchestration = str(state.get("orchestration") or "sequential")
    cross_check = {
        "extracted_clauses": len(extraction.get("clauses") or []),
        "rule_hit_clauses": rule_hit_count,
        "missing_essential_clauses": missing_count,
        "direct_stance_risks": high_priority,
        "asymmetry_alerts": asymmetry_count,
        "custom_rule_hits": custom_hit_count,
        "critic_flags": critic_flag_count,
        "isolated_stage_errors": len(errors),
        "llm_semantic_risks": llm_semantic_count,
        "llm_rewrites": llm_rewrite_count,
        "guardrail_rejected": guardrail_rejected_count,
    }
    advantages = [
        f"职责拆解：{len(specialists)} 类专职节点分担切分、场景路由、缺失排查、规则/RAG 校验、立场聚焦、红线复核与汇总，状态互不串写。",
        f"真并行与容错：条款抽取、场景路由与必备条款缺失排查可独立并发，单节点异常由 _guard 退回显式降级而不崩溃整单（本单异常节点 {len(errors)} 个）。",
        f"交叉印证：规则红线命中 {rule_hit_count} 处之外，完备性专家检出漏项 {missing_count} 项、立场专家聚焦直指我方风险 {high_priority} 项及失衡提示 {asymmetry_count} 项（自定义红线命中 {custom_hit_count} 项，质检分歧 {critic_flag_count} 项）。",
    ]
    return {
        "orchestration": orchestration,
        "parallel_branches": ["clause_extractor", "scenario_router", "completeness_auditor"] if orchestration == "multi_specialist" else (
            ["clause_extractor", "scenario_router"] if orchestration == "parallel" else []
        ),
        "specialists": specialists,
        "cross_check": cross_check,
        "advantages": advantages,
    }


def _run_isolated_post_stage(name: str, fn: Callable[[dict], dict], state_view: dict) -> tuple[dict, list[dict], list[dict]]:
    """使用 monotonic 计时执行图外补全节点，避免干扰外层对 time.perf_counter 的单元测试桩。"""
    started = time.monotonic()
    began_at = datetime.now(timezone.utc).isoformat()
    try:
        update = fn(state_view)
        errors: list[dict] = []
    except Exception as error:
        if name in RESULT_KEYS:
            update = _error_update(name, error)
            errors = list(update.get("errors") or [])
        else:
            message = str(error)
            errors = [{"stage": name, "error_type": type(error).__name__, "message": message}]
            update = {"errors": errors, "status": "error", "message": message}
    timings = [{
        "stage": name,
        "started_at_utc": began_at,
        "elapsed_seconds": round(max(0.0, time.monotonic() - started), 6),
        "attempts": 1,
    }]
    return update, timings, errors


def run_specialist_collaboration(
    raw_result: dict,
    *,
    stance: str = "neutral",
    custom_rules: list[dict] | None = None,
    llm_result: dict | None = None,
    llm_multi_agent: dict | None = None,
) -> dict:
    """在保留原始 rule_result 契约不变的前提下，运行并补充完备性、立场、自定义红线、质检与交叉仲裁结果。"""
    from src.agents.critic_auditor import build_arbitration_matrix, critique_review
    from src.services.custom_rules import evaluate_custom_rules

    normalized_stance = normalize_stance(stance)
    state_view = dict(raw_result)
    state_view["stance"] = normalized_stance
    if llm_result is not None:
        state_view["llm_result"] = llm_result
    if llm_multi_agent is not None:
        state_view["llm_multi_agent"] = llm_multi_agent
    extra_timings: list[dict] = []
    extra_errors: list[dict] = []

    completeness = raw_result.get("completeness_result")
    if not isinstance(completeness, dict):
        comp_update, t_list, e_list = _run_isolated_post_stage("completeness_auditor", completeness_auditor, state_view)
        completeness = comp_update["completeness_result"]
        state_view["completeness_result"] = completeness
        extra_timings.extend(t_list)
        extra_errors.extend(e_list)

    stance_res = raw_result.get("stance_result")
    if not isinstance(stance_res, dict) or stance_res.get("stance") != normalized_stance:
        stance_update, t_list, e_list = _run_isolated_post_stage("stance_auditor", stance_auditor, state_view)
        stance_res = stance_update["stance_result"]
        state_view["stance_result"] = stance_res
        extra_timings.extend(t_list)
        extra_errors.extend(e_list)

    template_blank = ((raw_result.get("extraction_result") or {}).get("template_blank") or {}).get("is_mostly_blank")
    if template_blank:
        custom_res = {"status": "skipped", "total_rules": len(custom_rules or []), "matched_count": 0,
                      "matches": [], "summary": "空白模板，跳过自定义红线检查。"}
    else:
        custom_res, t_list, e_list = _run_isolated_post_stage(
            "custom_rules",
            lambda s: evaluate_custom_rules(str(s.get("text") or ""), custom_rules or []),
            state_view,
        )
        if custom_res.get("status") == "error":
            custom_res = {"status": "error", "total_rules": len(custom_rules or []), "matched_count": 0,
                          "matches": [], "summary": f"自定义红线执行异常：{custom_res.get('message', '')}"}
        extra_timings.extend(t_list)
        extra_errors.extend(e_list)
    state_view["custom_rules_result"] = custom_res

    critic_res, t_list, e_list = _run_isolated_post_stage(
        "critic_auditor",
        lambda s: critique_review(s),
        state_view,
    )
    if critic_res.get("status") == "error" and "quality_verdict" not in critic_res:
        critic_res = {"status": "error", "checked_count": 0, "flags": [], "quality_verdict": "存在分歧需人工裁决",
                      "summary": f"质检反思执行异常：{critic_res.get('message', '')}", "message": critic_res.get("message", "")}
    extra_timings.extend(t_list)
    extra_errors.extend(e_list)
    state_view["critic_result"] = critic_res

    arbitration = build_arbitration_matrix({
        "rule_result": raw_result,
        "completeness_result": completeness,
        "stance_result": stance_res,
        "custom_rules_result": custom_res,
        "critic_result": critic_res,
        "llm_result": llm_result or {},
    })
    state_view["arbitration_matrix"] = arbitration

    summary = build_collaboration_summary(
        state_view,
        extra_timings=extra_timings,
        extra_errors=extra_errors,
        llm_multi_agent=llm_multi_agent,
    )
    return {
        "stance": normalized_stance,
        "completeness_result": completeness,
        "stance_result": stance_res,
        "custom_rules_result": custom_res,
        "critic_result": critic_res,
        "arbitration_matrix": arbitration,
        "collaboration_summary": summary,
    }


def aggregate(state: AgentState) -> dict:
    """Join dependent results; never promote incomplete coverage to success."""
    extraction = state.get("extraction_result", {})
    compliance = state.get("compliance_result", {})
    findings = compliance.get("findings", [])
    clauses = extraction.get("clauses", [])
    update: dict = {"risk_score": compliance.get("risk_score"),
                    "risk_score_scale": compliance.get("risk_score_scale"),
                    "law_ref": compliance.get("law_ref", []), "events": ["aggregate"],
                    "review_summary": {"extracted_clauses": len(clauses), "checked_clauses": len(findings),
                                       "risk_distribution": dict(Counter(x.get("risk_level", "未判定") for x in findings)),
                                       "extraction_status": extraction.get("status"),
                                       "compliance_status": compliance.get("status")}}
    if compliance.get("status") == "success" and len(findings) != len(clauses):
        update["errors"] = [{"stage": "aggregate", "error_type": "IncompleteCoverage",
                              "message": "抽取条款数与校验条款数不一致，不能视为完成审查。"}]
        update["risk_score"] = None
        update["compliance_result"] = {**compliance, "status": "error", "risk_score": None,
                                       "message": "条款校验覆盖不完整。"}
        update["review_summary"]["compliance_status"] = "error"
    if "completeness_result" in state or "stance_result" in state:
        merged = {**state, **update}
        update["collaboration_summary"] = build_collaboration_summary(merged)
    return update


def finalize(state: AgentState) -> dict:
    result = state.get("report_result", {})
    update: dict = {"events": ["finalize"]}
    if not result.get("markdown"):
        update["report_result"] = {"status": "error", "markdown": failure_markdown(state),
                                   "message": "报告节点失败，已生成独立故障兜底报告。"}
    return update


def build_graph(mode: str = "offline_stub", *, orchestration: str = "sequential") -> CompiledStateGraph:
    if mode not in {"offline_stub", "rule_based"}:
        raise ValueError("Unsupported mode: " + mode)
    if orchestration not in ORCHESTRATIONS:
        raise ValueError("Unsupported rule orchestration: " + orchestration)
    parallel = mode == "rule_based" and orchestration == "parallel"
    multi_specialist = mode == "rule_based" and orchestration == "multi_specialist"
    supervisor_node = supervisor if mode == "offline_stub" else _real_supervisor
    if parallel:
        supervisor_node = _parallel_supervisor
    elif multi_specialist:
        supervisor_node = _multi_specialist_supervisor
    builder = StateGraph(AgentState)
    builder.add_node("supervisor", supervisor_node)
    builder.add_edge(START, "supervisor")
    for name, node in (("clause_extractor", clause_extractor),
                       ("compliance_checker", compliance_checker),
                       ("report_generator", report_generator)):
        builder.add_node(name, node if mode == "offline_stub" else _guard(name, node))
        if mode == "offline_stub":
            builder.add_edge("supervisor", name)
            builder.add_edge(name, END)
    if mode == "rule_based":
        builder.add_node("aggregate", aggregate)
        builder.add_node("finalize", finalize)
        builder.add_edge("supervisor", "clause_extractor")
        if multi_specialist:
            builder.add_node("scenario_router", _scenario_router)
            builder.add_node("completeness_auditor", _guard("completeness_auditor", completeness_auditor))
            builder.add_node("stance_auditor", _guard("stance_auditor", stance_auditor))
            builder.add_edge("supervisor", "scenario_router")
            builder.add_edge("supervisor", "completeness_auditor")
            builder.add_edge(["clause_extractor", "scenario_router"], "compliance_checker")
            builder.add_edge(["compliance_checker", "completeness_auditor"], "stance_auditor")
            order = ["stance_auditor", "aggregate", "report_generator", "finalize", END]
        elif parallel:
            builder.add_node("scenario_router", _scenario_router)
            builder.add_edge("supervisor", "scenario_router")
            builder.add_edge(["clause_extractor", "scenario_router"], "compliance_checker")
            order = ["compliance_checker", "aggregate", "report_generator", "finalize", END]
        else:
            builder.add_edge("clause_extractor", "compliance_checker")
            order = ["compliance_checker", "aggregate", "report_generator", "finalize", END]
        for previous, following in zip(order, order[1:]):
            builder.add_edge(previous, following)
    return builder.compile()


def draw_ascii(mode: str = "offline_stub", *, orchestration: str = "sequential") -> str:
    return build_graph(mode, orchestration=orchestration).get_graph().draw_ascii()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--mode", choices=["offline_stub", "rule_based"])
    parser.add_argument("--orchestration", choices=ORCHESTRATIONS,
                        help=f"规则编排，默认取 {ORCHESTRATION_ENV} 或 sequential。")
    parser.add_argument("--graph", action="store_true")
    parser.add_argument("--review-date", default=date.today().isoformat())
    parser.add_argument("--laws-path", type=Path, default=ROOT / "data/processed/laws.jsonl")
    parser.add_argument("--index-path", type=Path, default=ROOT / "data/indexes/laws-chroma")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/reports")
    args = parser.parse_args(argv)
    mode = args.mode or ("rule_based" if args.input else "offline_stub")
    try:
        orchestration = (args.orchestration or configured_orchestration()) if mode == "rule_based" else "sequential"
    except ValueError as error:
        parser.error(str(error))
    if args.graph or not args.input:
        if not args.graph and mode == "rule_based":
            parser.error("rule_based mode requires --input")
        print(draw_ascii(mode, orchestration=orchestration))
        return 0
    date.fromisoformat(args.review_date)
    if not 1 <= args.top_k <= 10:
        parser.error("--top-k must be between 1 and 10")
    for path in (args.index_path.resolve(), args.output_dir.resolve()):
        if not path.is_relative_to(ROOT) or path.is_relative_to(ROOT / "data/raw"):
            parser.error("Index and report outputs must stay inside this project and outside data/raw")
    started = time.perf_counter()
    try:
        from src.data_loader.documents import load_contract
        state = load_contract(args.input)
        state.update(mode=mode, review_date=args.review_date, top_k=args.top_k,
                     laws_path=str(args.laws_path.resolve()), rag_index_path=str(args.index_path.resolve()))
        result = build_graph(mode, orchestration=orchestration).invoke(state)
    except Exception as error:
        result = {"contract_id": args.input.name, "mode": mode, "review_date": args.review_date,
                  "errors": [{"stage": "input_or_graph", "error_type": type(error).__name__, "message": str(error)}]}
        result["report_result"] = {"status": "error", "markdown": failure_markdown(result), "message": "输入或编排失败。"}
    elapsed = round(time.perf_counter() - started, 6)
    result["run_elapsed_seconds"] = elapsed
    folder = args.output_dir.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^\w.-]+", "_", result.get("contract_id", "contract"))[:100]
    stem = slug + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    json_path, markdown_path = folder / (stem + ".json"), folder / (stem + ".md")
    with json_path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    markdown = result.get("report_result", {}).get("markdown")
    if markdown:
        with markdown_path.open("x", encoding="utf-8") as stream:
            stream.write(markdown)
    print(json.dumps({"mode": mode, "contract_id": result.get("contract_id"),
          "status": result.get("report_result", {}).get("status"), "elapsed_seconds": elapsed,
          "json_path": str(json_path), "markdown_path": str(markdown_path) if markdown else None}, ensure_ascii=False), flush=True)
    if markdown:
        print(markdown, flush=True)
    return 1 if result.get("errors") or result.get("report_result", {}).get("status") == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
