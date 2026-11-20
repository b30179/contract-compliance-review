"""单步调试与状态回放。

每一步记录输入快照、节点输出、状态变更键与实测耗时。
回放用存档输入和原编排重新执行规则链路，再与存档结果比对。
"""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any

from .rule_basis import enrich_findings
from .state import AgentState

NODE_ORDER = ("supervisor", "clause_extractor", "compliance_checker", "aggregate",
              "report_generator", "finalize")
LIST_KEYS = ("events", "errors", "timings", "retry_events")
STATE_ONLY_KEYS = ("text", "mode", "orchestration", "review_date", "laws_path", "rag_index_path", "top_k",
                   "contract_id", "title", "record_id", "record_kind", "source", "language",
                   "type", "original_type", "type_method", "type_reason", "input_attribution_method",
                   "input_path", "input_format", "input_sha256", "input_warnings",
                   "input_text_source", "input_ocr_pages", "input_ocr_tables",
                   "input_unreviewed_pages", "structure_lost", "scenario_override",
                   "document_status", "classification_override")
WATCHED_KEYS = ("scenario", "scenario_method", "scenario_confidence", "clauses",
                "extraction_result", "compliance_result", "review_summary", "report_result",
                "risk_score", "law_ref", "events", "errors")
VOLATILE_KEYS = {"timings", "elapsed_seconds", "started_at_utc", "attempts",
                 "duration_seconds", "generated_at_utc", "timestamp", "query_seconds"}
TIMING_LINE_PREFIX = "耗时明细"
TIMING_MARKERS = ("耗时", "perf_counter", "elapsed")


def node_functions(mode: str = "rule_based") -> dict[str, Any]:
    """Return the node callables of the given graph mode.

    ``rule_based`` uses the guarded specialists, so a failing node degrades
    explicitly instead of aborting the chain, exactly like the compiled graph.
    """
    from . import supervisor as supervisor_module

    if mode == "offline_stub":
        return {
            "supervisor": supervisor_module.supervisor,
            "clause_extractor": supervisor_module.clause_extractor,
            "compliance_checker": supervisor_module.compliance_checker,
            "report_generator": supervisor_module.report_generator,
        }
    if mode != "rule_based":
        raise ValueError("Unsupported mode: " + mode)
    return {
        "supervisor": supervisor_module._real_supervisor,
        "clause_extractor": supervisor_module._guard("clause_extractor", supervisor_module.clause_extractor),
        "compliance_checker": supervisor_module._guard("compliance_checker", supervisor_module.compliance_checker),
        "aggregate": supervisor_module.aggregate,
        "report_generator": supervisor_module._guard("report_generator", supervisor_module.report_generator),
        "finalize": supervisor_module.finalize,
    }


def merge_state(state: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    """Apply one node update with the same reducers the compiled graph uses."""
    merged = dict(state)
    for key, value in update.items():
        if key in LIST_KEYS and isinstance(value, list):
            merged[key] = list(merged.get(key) or []) + list(value)
        else:
            merged[key] = value
    return merged


def summarize(value: Any, limit: int = 160) -> Any:
    """Compact, JSON friendly view of a node output value."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        text = str(value)
        return text if len(text) <= limit else text[:limit] + "…"
    if isinstance(value, list):
        return {"items": len(value), "sample": summarize(value[0], limit) if value else None}
    if isinstance(value, dict):
        if "status" in value:
            return {"status": value.get("status"), "keys": sorted(value.keys())}
        return {"keys": sorted(value.keys())}
    return str(value)


def strip_volatile(value: Any) -> Any:
    """Drop run dependent fields (timings, timestamps) before comparing."""
    if isinstance(value, dict):
        return {key: strip_volatile(item) for key, item in value.items() if key not in VOLATILE_KEYS}
    if isinstance(value, list):
        return [strip_volatile(item) for item in value]
    return value


def stable_markdown(markdown: Any) -> str:
    """Drop measurement lines; every run writes its own timing numbers there."""
    kept = []
    for line in str(markdown or "").splitlines():
        lowered = line.lower()
        if line.startswith(TIMING_LINE_PREFIX) or any(marker in lowered for marker in TIMING_MARKERS):
            continue
        kept.append(line)
    return "\n".join(kept).rstrip()


def diff_lines(left: Any, right: Any, limit: int = 5) -> list[str]:
    """First differing lines of two payloads, so a mismatch explains itself."""
    if left == right:
        return []
    if isinstance(left, dict) and isinstance(right, dict) and (left.get("markdown") != right.get("markdown")):
        left_lines = str(left.get("markdown", "")).splitlines()
        right_lines = str(right.get("markdown", "")).splitlines()
    elif isinstance(left, dict) and isinstance(right, dict):
        return ["字段 " + key for key in sorted(left.keys() | right.keys())
                if key not in left or key not in right or left[key] != right[key]][:limit]
    else:
        left_lines = str(left).splitlines()
        right_lines = str(right).splitlines()
    notes: list[str] = []
    for index in range(max(len(left_lines), len(right_lines))):
        first = left_lines[index] if index < len(left_lines) else "<缺失>"
        second = right_lines[index] if index < len(right_lines) else "<缺失>"
        if first != second:
            notes.append("第%d行 存档=%r 回放=%r" % (index + 1, first, second))
        if len(notes) >= limit:
            break
    return notes


def stable_payload(key: str, value: Any) -> Any:
    """Comparable view of one state field; the report body keeps its timing lines out."""
    if key == "report_result" and isinstance(value, dict):
        return {"status": value.get("status"), "message": value.get("message"),
                "markdown": stable_markdown(value.get("markdown"))}
    return strip_volatile(value)


def snapshot(state: dict[str, Any]) -> dict[str, Any]:
    """Small readable picture of the shared state between two steps."""
    extraction = state.get("extraction_result") or {}
    compliance = state.get("compliance_result") or {}
    report = state.get("report_result") or {}
    return {
        "scenario": state.get("scenario"),
        "scenario_method": state.get("scenario_method"),
        "clauses": len(state.get("clauses") or []),
        "extraction_status": extraction.get("status"),
        "compliance_status": compliance.get("status"),
        "findings": len(compliance.get("findings") or []),
        "risk_score": state.get("risk_score"),
        "report_status": report.get("status"),
        "events": list(state.get("events") or []),
        "errors": len(state.get("errors") or []),
    }


def _trace_step(index, name, before, update, after, elapsed, error=None):
    return {
        "index": index,
        "node": name,
        "status": "error" if error else "ok",
        "elapsed_seconds": elapsed,
        "changed_keys": sorted(key for key, value in update.items()
                               if before.get(key) != value or key in LIST_KEYS),
        "output": {key: summarize(value) for key, value in update.items()},
        "snapshot_before": snapshot(before),
        "snapshot_after": snapshot(after),
        "error": error,
    }


def _run_parallel_state(initial: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from .supervisor import build_graph

    state = initial
    steps = []
    graph = build_graph("rule_based", orchestration="parallel")
    for channel, payload in graph.stream(initial, stream_mode=["updates", "values"]):
        if channel == "values":
            state = payload
        else:
            for name, update in payload.items():
                if not isinstance(update, dict):
                    continue
                elapsed = next((row["elapsed_seconds"] for row in update.get("timings", [])
                                if row.get("stage") == name), None)
                # Both parallel branches see the same committed pre-branch snapshot.
                steps.append(_trace_step(len(steps), name, state, update,
                                         merge_state(state, update), elapsed))
    return steps, state


def run_stepwise_state(initial: dict[str, Any], mode: str = "rule_based",
                       nodes: tuple[str, ...] = NODE_ORDER) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Observe individual node updates, using the archived execution plan."""
    state: dict[str, Any] = {"events": [], "errors": [], "timings": [], "retry_events": []}
    state.update({key: value for key, value in initial.items() if value is not None})
    if mode == "rule_based" and state.get("orchestration") == "parallel":
        if nodes != NODE_ORDER:
            raise ValueError("并行回放需要执行完整拓扑。")
        return _run_parallel_state(state)
    functions = node_functions(mode)
    steps: list[dict[str, Any]] = []
    for index, name in enumerate(nodes):
        function = functions.get(name)
        if function is None:
            continue
        before = state
        started = time.monotonic()
        error: dict[str, Any] | None = None
        try:
            update = function(state) or {}
        except Exception as failure:  # pragma: no cover - guarded nodes should not raise
            error = {"type": type(failure).__name__, "message": str(failure)}
            update = {}
        elapsed = round(time.monotonic() - started, 6)
        state = merge_state(state, update)
        steps.append(_trace_step(index, name, before, update, state, elapsed, error))
    return steps, state


def run_stepwise(initial: dict[str, Any], mode: str = "rule_based",
                 nodes: tuple[str, ...] = NODE_ORDER) -> list[dict[str, Any]]:
    """Run the chain node by node and record one trace entry per step."""
    steps, _ = run_stepwise_state(initial, mode=mode, nodes=nodes)
    return steps


def render_trace(steps: list[dict[str, Any]]) -> str:
    """Human readable table of one stepwise run."""
    lines = ["# 单步调试轨迹", "",
             "| # | 节点 | 状态 | 耗时(s) | 变更键 |",
             "| --- | --- | --- | --- | --- |"]
    for step in steps:
        changed = ", ".join(step["changed_keys"]) or "-"
        elapsed = step["elapsed_seconds"]
        duration = "—" if elapsed is None else f"{elapsed:.4f}"
        lines.append("| %d | %s | %s | %s | %s |" % (
            step["index"], step["node"], step["status"], duration, changed))
    return "\n".join(lines)


def load_review_state(path: str | Path) -> dict[str, Any]:
    """Load the stored agent state of one saved review (data/reviews/*/result.json)."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    stored = payload.get("rule_result") or {}
    if not stored:
        raise ValueError("存档缺少 rule_result，无法回放。")
    state = {key: stored.get(key) for key in STATE_ONLY_KEYS if stored.get(key) is not None}
    state["mode"] = stored.get("mode") or "rule_based"
    return {"meta": {"review_id": payload.get("review_id"), "mode": payload.get("mode"),
                     "orchestration": state.get("orchestration") or "sequential",
                     "created_at_utc": payload.get("created_at_utc"),
                     "elapsed_seconds": payload.get("elapsed_seconds"),
                     "source": str(path)},
            "state": state,
            "stored": stored}


def compare_states(stored: dict[str, Any], replayed: dict[str, Any],
                   keys: tuple[str, ...] = WATCHED_KEYS) -> list[dict[str, Any]]:
    """Compare the archived output of each node with the replayed output."""
    rows: list[dict[str, Any]] = []
    for key in keys:
        left = stable_payload(key, stored.get(key))
        right = stable_payload(key, replayed.get(key))
        rows.append({"key": key, "equal": left == right,
                     "stored": summarize(left), "replayed": summarize(right),
                     "diff_lines": diff_lines(left, right)})
    return rows


def replay_review(path: str | Path, mode: str = "rule_based") -> dict[str, Any]:
    """Replay one archived review and compare node by node with the archive."""
    loaded = load_review_state(path)
    steps, replayed = run_stepwise_state(loaded["state"], mode=mode)
    # Older archives predate one or both postprocessors. Match their schema
    # while deriving current provenance from the replayed rules and candidates.
    stored_findings = (loaded["stored"].get("compliance_result") or {}).get("findings") or []
    enrich_findings(replayed, include_basis=any("basis" in finding for finding in stored_findings),
                    include_statute_basis=any("statute_basis" in finding for finding in stored_findings))
    comparison = compare_states(loaded["stored"], replayed)
    return {"meta": loaded["meta"], "steps": steps, "comparison": comparison,
            "identical": all(row["equal"] for row in comparison),
            "trace_text": render_trace(steps),
            "final_snapshot": snapshot(replayed)}
