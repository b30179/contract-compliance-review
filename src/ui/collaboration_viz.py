"""多 Agent 协作拓扑看板、四方交叉仲裁矩阵与完备性/立场结果纯离线 HTML 渲染。"""
from __future__ import annotations

from html import escape
import inspect
import re
from typing import Any
from urllib.parse import urlencode


COLLAB_INTERACTION_JS = """
(() => {
  if (typeof element === "undefined" || !element || typeof document === "undefined") return;
  const highlightStage = (stage) => {
    const targetStage = String(stage || "").trim();
    if (!targetStage) return;
    document.querySelectorAll(".od-collab-card.is-highlighted").forEach((card) => {
      card.classList.remove("is-highlighted");
    });
    const escaped = typeof CSS !== "undefined" && typeof CSS.escape === "function"
      ? CSS.escape(targetStage)
      : targetStage.replace(/["\\\\]/g, "\\\\$&");
    const targetCard = document.querySelector(`.od-collab-card[data-stage="${escaped}"]`);
    if (!targetCard) return;
    targetCard.classList.add("is-highlighted");
    if (typeof targetCard.scrollIntoView === "function") {
      targetCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  };
  const resolveTrigger = (target) => {
    if (!target || typeof target.closest !== "function") return null;
    const trigger = target.closest("[data-stage-target], [data-locate-stage]");
    if (!trigger || !element.contains(trigger)) return null;
    return trigger;
  };
  const extractStage = (trigger) => (
    trigger.getAttribute("data-stage-target")
    || trigger.getAttribute("data-locate-stage")
    || ""
  );
  element.addEventListener("click", (event) => {
    const trigger = resolveTrigger(event.target);
    if (!trigger) return;
    highlightStage(extractStage(trigger));
  });
  element.addEventListener("keydown", (event) => {
    const isActivate = event.key === "Enter" || event.key === " " || event.key === "Spacebar";
    if (!isActivate) return;
    const trigger = resolveTrigger(event.target);
    if (!trigger) return;
    event.preventDefault();
    highlightStage(extractStage(trigger));
  });
})();
""".strip()


def _esc(value: Any) -> str:
    """对动态输出统一执行 HTML 转义，防止脚本注入。"""
    return escape(str(value if value is not None else ""), quote=True)


_HUMANIZE_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("R-OLD-CONTRACT-LAW", "旧《合同法》引用"),
    ("R-ABSOLUTE-EXEMPTION", "绝对免责条款"),
    ("R-UNILATERAL-DISCRETION", "单方解释或任意解除权"),
    ("R-DAILY-PENALTY", "日违约金偏高（>0.1%）"),
    ("R-TEMPLATE-BLANK", "合同关键字段留白未填"),
    ("multi_specialist", "多专家并发协同"),
    ("sequential", "顺序基线"),
    ("text_evidence_v1", "正文规则匹配"),
    ("text_evidence_v0", "正文规则匹配"),
    ("manual_selection", "人工选择场景"),
    ("direct_risk", "直指我方风险"),
    ("counterparty_side", "相对方侧重"),
    ("Critic质检(rule_llm_divergence/", "质检仲裁（规则与模型分歧·"),
    ("Critic调和(rule_llm_divergence/", "质检仲裁（规则与模型分歧·"),
)


def _humanize_collab_text(value: Any) -> str:
    """将协作面板中的内部规则编码、英文枚举和路由标签转换为中文业务表达。"""
    if value is None:
        return ""
    text = str(value)
    for raw, zh in _HUMANIZE_REPLACEMENTS:
        if raw in text:
            text = text.replace(raw, zh)
    if text.startswith("质检仲裁（") and text.endswith(")"):
        text = text[:-1] + "）"
    return text


def _status_badge(status: str) -> str:
    """渲染统一的状态徽章。"""
    mapping = {
        "success": ("已完成", "#0f766e", "#f0fdfa"),
        "skipped": ("已跳过", "#475569", "#f8fafc"),
        "error": ("故障隔离", "#b91c1c", "#fef2f2"),
        "inline": ("主路由执行", "#1d4ed8", "#eff6ff"),
        "present": ("已检出", "#0f766e", "#f0fdfa"),
        "missing": ("疑似缺失", "#b45309", "#fffbeb"),
        "pass": ("质检通过", "#0f766e", "#f0fdfa"),
        "passed": ("质检通过", "#0f766e", "#f0fdfa"),
        "revised": ("已修正复核", "#b45309", "#fffbeb"),
        "warn": ("需关注", "#b45309", "#fffbeb"),
        "warning": ("需关注", "#b45309", "#fffbeb"),
        "fail": ("存在分歧", "#b91c1c", "#fef2f2"),
        "failed": ("存在分歧", "#b91c1c", "#fef2f2"),
        "partial": ("部分完成", "#b45309", "#fffbeb"),
        "disabled": ("未启用", "#475569", "#f8fafc"),
        "pending": ("待运行", "#475569", "#f8fafc"),
    }
    normalized = str(status or "").strip().lower()
    label, color, bg = mapping.get(normalized, (str(status or "待运行"), "#334155", "#f8fafc"))
    return (
        f'<span class="od-collab-badge" style="display:inline-block;padding:2px 8px;border-radius:999px;'
        f'font-size:12px;font-weight:600;color:{color};background:{bg};border:1px solid {color}33;">'
        f'{_esc(label)}</span>'
    )


def _is_custom_rules_stage(stage: str, role: str = "") -> bool:
    """判断节点是否为自定义红线角色。"""
    s = stage.lower()
    return "custom_rule" in s or "自定义红线" in role


def _is_critic_stage(stage: str, role: str = "") -> bool:
    """判断节点是否为质检反思角色。"""
    s = stage.lower()
    return "critic" in s or "质检" in role or "反思" in role


def _svg_node(stage: str, label: str, rect_attrs: str, text_attrs: str) -> str:
    """将单个专职专家节点的图形与文字包裹为可交互、可聚焦的 SVG <g> 节点。"""
    esc_stage = _esc(stage)
    esc_label = _esc(label)
    return (
        f'<g class="od-svg-node" data-stage-target="{esc_stage}" tabindex="0" role="button" '
        f'aria-label="定位到{esc_label}">'
        f'<rect {rect_attrs}/>'
        f'<text {text_attrs}>{esc_label}</text>'
        '</g>'
    )


def _build_topology_svg(*, has_custom_rules: bool, has_critic: bool) -> str:
    """根据激活的角色数量动态生成无穿模的 6~8 角色 DAG 协作拓扑 SVG。"""
    width = 976 if has_critic else 814
    height = 186

    if has_custom_rules:
        compliance_y = 22
        compliance_mid_y = 41
        cross_start_y = 32
        custom_edges = (
            '<path d="M 294 47 C 324 47, 320 87, 346 87" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            '<path d="M 294 93 C 320 93, 322 95, 346 95" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            '<path d="M 484 93 L 536 93" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )
        custom_node = _svg_node(
            "custom_rules",
            "自定义红线",
            'x="348" y="75" width="136" height="36" rx="8" fill="#fdf2f8" stroke="#be185d"',
            'x="416" y="97" text-anchor="middle" font-size="11.5" font-weight="600" fill="#831843"',
        )
    else:
        compliance_y = 46
        compliance_mid_y = 65
        cross_start_y = 56
        custom_edges = ""
        custom_node = ""

    if has_critic:
        tail_edges = (
            # 顶部专用虚线走廊：完全绕开“立场对等专家”上边界（y=73）
            f'<path d="M 484 {cross_start_y} C 504 {cross_start_y}, 504 14, 526 14 L 668 14 C 688 14, 686 81, 704 81" '
            'fill="none" stroke="#94a3b8" stroke-width="1.3" stroke-dasharray="4 3" marker-end="url(#arrow-dash)"/>'
            '<path d="M 658 93 L 704 93" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            '<path d="M 830 93 L 868 93" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )
        tail_nodes = (
            _svg_node(
                "critic_auditor",
                "质检反思仲裁",
                'x="706" y="73" width="124" height="40" rx="8" fill="#ecfeff" stroke="#0891b2"',
                'x="768" y="97" text-anchor="middle" font-size="11.5" font-weight="600" fill="#164e63"',
            )
            + _svg_node(
                "report_generator",
                "聚合报告",
                'x="870" y="73" width="94" height="40" rx="8" fill="#f8fafc" stroke="#334155"',
                'x="917" y="97" text-anchor="middle" font-size="11.5" font-weight="600" fill="#0f172a"',
            )
        )
    else:
        tail_edges = '<path d="M 658 93 L 704 93" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        tail_nodes = _svg_node(
            "report_generator",
            "聚合报告",
            'x="706" y="73" width="96" height="40" rx="8" fill="#f8fafc" stroke="#334155"',
            'x="754" y="97" text-anchor="middle" font-size="11.5" font-weight="600" fill="#0f172a"',
        )

    edges_layer = (
        '<g class="od-svg-edges">'
        '<path d="M 114 93 C 138 93, 138 41, 164 41" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        '<path d="M 114 93 L 164 93" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        '<path d="M 114 93 C 138 93, 138 145, 164 145" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        f'<path d="M 294 41 C 320 41, 320 {compliance_mid_y - 6}, 346 {compliance_mid_y - 6}" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        f'<path d="M 294 93 C 320 93, 320 {compliance_mid_y + 6}, 346 {compliance_mid_y + 6}" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        f'{custom_edges}'
        f'<path d="M 484 {compliance_mid_y} C 510 {compliance_mid_y}, 510 83, 536 83" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        # 底部专用走廊：完全绕开“自定义红线”下边界（y=111）
        '<path d="M 294 145 L 496 145 C 516 145, 514 105, 536 105" fill="none" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        f'{tail_edges}'
        '</g>'
    )

    nodes_layer = (
        '<g class="od-svg-nodes">'
        '<rect x="10" y="73" width="104" height="40" rx="8" fill="#eff6ff" stroke="#2563eb"/>'
        '<text x="62" y="97" text-anchor="middle" font-size="12" font-weight="600" fill="#1e3a8a">Supervisor</text>'
        + _svg_node(
            "clause_extractor",
            "条款抽取专家",
            'x="166" y="24" width="128" height="34" rx="7" fill="#f0fdfa" stroke="#0d9488"',
            'x="230" y="45" text-anchor="middle" font-size="11.5" fill="#134e4a"',
        )
        + _svg_node(
            "scenario_router",
            "场景路由专家",
            'x="166" y="76" width="128" height="34" rx="7" fill="#f0fdfa" stroke="#0d9488"',
            'x="230" y="97" text-anchor="middle" font-size="11.5" fill="#134e4a"',
        )
        + _svg_node(
            "completeness_auditor",
            "完备性缺失专家",
            'x="166" y="128" width="128" height="34" rx="7" fill="#fffbeb" stroke="#d97706"',
            'x="230" y="149" text-anchor="middle" font-size="11.5" fill="#78350f"',
        )
        + _svg_node(
            "compliance_checker",
            "合规与RAG检索",
            f'x="348" y="{compliance_y}" width="136" height="38" rx="8" fill="#fef2f2" stroke="#dc2626"',
            f'x="416" y="{compliance_y + 23}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#7f1d1d"',
        )
        + custom_node
        + _svg_node(
            "stance_auditor",
            "立场对等专家",
            'x="538" y="73" width="120" height="40" rx="8" fill="#f5f3ff" stroke="#7c3aed"',
            'x="598" y="97" text-anchor="middle" font-size="11.5" font-weight="600" fill="#4c1d95"',
        )
        + tail_nodes
        + '</g>'
    )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img" aria-label="多 Agent 协作流程图" '
        f'style="display:block;max-width:{width}px;margin:0 auto 12px auto;">'
        '<defs>'
        '<marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">'
        '<polygon points="0 0, 8 3, 0 6" fill="#64748b"/></marker>'
        '<marker id="arrow-dash" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">'
        '<polygon points="0 0, 8 3, 0 6" fill="#94a3b8"/></marker>'
        '</defs>'
        f'{edges_layer}{nodes_layer}'
        '</svg>'
    )


_LLM_AGENT_STAGES: tuple[str, ...] = (
    "llm_semantic_risk",
    "llm_stance_redline",
    "llm_critic_judge",
    "rag_evidence_guardrail",
)

_LLM_AGENT_DEFAULT_ROLES: dict[str, str] = {
    "llm_semantic_risk": "语义风险深审 Agent",
    "llm_stance_redline": "立场改写 Agent",
    "llm_critic_judge": "质检辩论仲裁 Agent",
    "rag_evidence_guardrail": "规则/RAG 护栏校验",
}


def _collect_llm_topology_nodes(
    result: dict[str, Any],
    raw_specialists: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """提取大模型驱动多 Agent 与护栏校验节点，保持有序且去重。"""
    nodes_by_stage: dict[str, dict[str, Any]] = {}
    extra_order: list[str] = []

    for item in raw_specialists:
        stage = str(item.get("stage") or "").strip()
        if stage in _LLM_AGENT_STAGES:
            merged = dict(item)
            if not str(merged.get("role") or "").strip():
                merged["role"] = _LLM_AGENT_DEFAULT_ROLES[stage]
            nodes_by_stage[stage] = merged
            if stage not in extra_order:
                extra_order.append(stage)

    llm_ma = result.get("llm_multi_agent")
    if isinstance(llm_ma, dict) and llm_ma:
        ma_status = str(llm_ma.get("status") or "").strip().lower()
        agents_map = llm_ma.get("agents")
        if ma_status != "disabled" and isinstance(agents_map, dict):
            for stage, info in agents_map.items():
                stage_key = str(stage or "").strip()
                if stage_key not in _LLM_AGENT_STAGES or not isinstance(info, dict):
                    continue
                existing = nodes_by_stage.get(stage_key, {})
                merged = {
                    "stage": stage_key,
                    "role": str(info.get("role") or existing.get("role") or _LLM_AGENT_DEFAULT_ROLES[stage_key]),
                    "status": str(info.get("status") or existing.get("status") or "pending"),
                    "elapsed_ms": info.get("elapsed_ms") if info.get("elapsed_ms") is not None else existing.get("elapsed_ms"),
                    "attempts": info.get("attempts") if info.get("attempts") is not None else existing.get("attempts"),
                    "summary": info.get("summary") or existing.get("summary") or "",
                }
                nodes_by_stage[stage_key] = merged
                if stage_key not in extra_order:
                    extra_order.append(stage_key)

    ordered: list[dict[str, Any]] = []
    for stage in _LLM_AGENT_STAGES:
        if stage in nodes_by_stage:
            ordered.append(nodes_by_stage[stage])
    for stage in extra_order:
        if stage not in _LLM_AGENT_STAGES and stage in nodes_by_stage:
            ordered.append(nodes_by_stage[stage])
    return ordered


def _render_llm_flow_strip(llm_nodes: list[dict[str, Any]]) -> str:
    """当存在大模型多 Agent 节点时，在拓扑图下方渲染可交互定位的增强协作条。"""
    if not llm_nodes:
        return ""
    chips = []
    for node in llm_nodes:
        stage = str(node.get("stage") or "")
        role = str(node.get("role") or _LLM_AGENT_DEFAULT_ROLES.get(stage, stage))
        status = str(node.get("status") or "pending")
        chips.append(
            f'<button type="button" class="od-collab-llm-chip" data-locate-stage="{_esc(stage)}">'
            f'<span>{_esc(role)}</span>{_status_badge(status)}'
            '</button>'
        )
    return (
        '<div class="od-collab-llm-strip" aria-label="大模型多 Agent 增强协作链路">'
        '<span class="od-collab-llm-title">大模型深度审查与护栏链路：</span>'
        + "".join(chips)
        + '</div>'
    )


def render_collaboration_topology(result: dict[str, Any] | None) -> str:
    """渲染多 Agent 协作 DAG 拓扑图、分阶段耗时、状态卡片（底座最多 8 类角色 + 可选大模型扩展节点）与交叉印证要点。"""
    if not result:
        return (
            '<div class="od-panel od-collab-viz" style="padding:14px;border:1px dashed #cbd5e1;border-radius:10px;">'
            '<p style="margin:0;color:#475569;">上传并完成审查后，此处将展示多 Agent 协作拓扑图与交叉印证摘要。</p>'
            '</div>'
        )
    collab = result.get("collaboration_summary")
    if not isinstance(collab, dict):
        from src.agents.supervisor import run_specialist_collaboration
        collab = run_specialist_collaboration(
            result.get("rule_result") or {},
            stance=str(result.get("stance") or "neutral"),
        )["collaboration_summary"]

    raw_specialists = [node for node in (collab.get("specialists") or []) if isinstance(node, dict)]
    base_specialists = [
        node for node in raw_specialists
        if str(node.get("stage") or "").strip() not in _LLM_AGENT_STAGES
    ][:8]
    llm_nodes = _collect_llm_topology_nodes(result, raw_specialists)
    specialists = base_specialists + llm_nodes
    cross = collab.get("cross_check") or {}
    advantages = collab.get("advantages") or []

    has_custom_rules = any(
        _is_custom_rules_stage(str(n.get("stage") or ""), str(n.get("role") or ""))
        for n in base_specialists
    )
    has_critic = any(
        _is_critic_stage(str(n.get("stage") or ""), str(n.get("role") or ""))
        for n in base_specialists
    )

    cards_html = []
    for idx, node in enumerate(specialists, 1):
        stage = str(node.get("stage") or "")
        card_id = f"collab-card-{stage}" if stage else f"collab-card-stage-{idx}"
        role = str(node.get("role") or _LLM_AGENT_DEFAULT_ROLES.get(stage) or stage or f"专家 {idx}")
        status = str(node.get("status") or "")
        elapsed_val = node.get("elapsed_ms")
        if isinstance(elapsed_val, (int, float)) and not isinstance(elapsed_val, bool):
            elapsed = f"{elapsed_val:.1f} ms" if stage in _LLM_AGENT_STAGES else f"{elapsed_val} ms"
        elif elapsed_val is not None:
            elapsed = f"{elapsed_val} ms"
        else:
            elapsed = "同图内联"
        attempts = f" · 尝试 {node['attempts']} 次" if node.get("attempts") else ""
        cards_html.append(
            f'<article class="od-collab-card" id="{_esc(card_id)}" data-stage="{_esc(stage)}" data-status="{_esc(status)}" title="节点标识：{_esc(stage)}">'
            '<div class="od-collab-card-head">'
            f'<strong>{idx}. {_esc(role)}</strong>'
            f'{_status_badge(status)}</div>'
            f'<div class="od-collab-card-meta">耗时：{_esc(elapsed)}{_esc(attempts)}</div>'
            f'<div class="od-collab-card-summary">{_esc(_humanize_collab_text(node.get("summary")))}</div>'
            '</article>'
        )

    svg = _build_topology_svg(has_custom_rules=has_custom_rules, has_critic=has_critic)
    llm_strip = _render_llm_flow_strip(llm_nodes)
    adv_items = "".join(f"<li>{_esc(_humanize_collab_text(item))}</li>" for item in advantages)

    custom_hits = cross.get("custom_rule_hits", cross.get("custom_rules_hits"))
    custom_metric_html = (
        f'<span>｜ 自定义红线：<strong>{_esc(custom_hits)}</strong></span>'
        if custom_hits is not None else ""
    )
    metrics_bar = (
        '<div class="od-collab-metrics">'
        f'<span>编排模式：<strong>{_esc(_humanize_collab_text(collab.get("orchestration")))}</strong></span>'
        f'<span>｜ 切分条款：<strong>{_esc(cross.get("extracted_clauses", 0))}</strong></span>'
        f'<span>｜ 红线命中：<strong>{_esc(cross.get("rule_hit_clauses", 0))}</strong></span>'
        f'{custom_metric_html}'
        f'<span>｜ 缺失必备条款：<strong>{_esc(cross.get("missing_essential_clauses", 0))}</strong></span>'
        f'<span>｜ 我方高优项：<strong>{_esc(cross.get("direct_stance_risks", 0))}</strong></span>'
        f'<span>｜ 失衡提示：<strong>{_esc(cross.get("asymmetry_alerts", 0))}</strong></span>'
        '</div>'
    )
    return (
        '<section class="od-panel od-collab-viz" aria-label="多 Agent 协作拓扑">'
        '<h2 style="margin-top:0;">多 Agent 协同工作流与交叉印证</h2>'
        + svg
        + llm_strip
        + metrics_bar
        + '<div class="od-collab-cards">'
        + "".join(cards_html)
        + '</div>'
        + (
            f'<div class="od-collab-advantages"><strong>多 Agent 协作优势（本次实测）</strong><ul>{adv_items}</ul></div>'
            if adv_items else ""
        )
        + '</section>'
    )


def _compute_arbitration_matrix_fallback(result: dict[str, Any]) -> dict[str, Any]:
    """当结果未携带 arbitration_matrix 时，延迟调用 critic_auditor.build_arbitration_matrix 计算。"""
    try:
        from src.agents.critic_auditor import build_arbitration_matrix
    except ImportError:
        return {"summary": {}, "rows": []}

    rule_result = result.get("rule_result") if isinstance(result.get("rule_result"), dict) else {}
    context = {
        "result": result,
        "state": result,
        "rule_result": rule_result,
        "compliance_result": result.get("compliance_result") or rule_result.get("compliance_result") or {},
        "completeness_result": result.get("completeness_result") or {},
        "stance_result": result.get("stance_result") or {},
        "custom_rules_result": result.get("custom_rules_result") or {},
        "critic_result": result.get("critic_result") or {},
    }
    try:
        sig = inspect.signature(build_arbitration_matrix)
        params = list(sig.parameters.values())
    except (TypeError, ValueError):
        params = []

    if not params or any(p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD) for p in params):
        computed = build_arbitration_matrix(result)
    elif len(params) == 1 and params[0].name in {"result", "state", "payload", "data"}:
        computed = build_arbitration_matrix(result)
    else:
        kwargs = {p.name: context[p.name] for p in params if p.name in context}
        if kwargs:
            computed = build_arbitration_matrix(**kwargs)
        else:
            computed = build_arbitration_matrix(result)
    return computed if isinstance(computed, dict) else {"summary": {}, "rows": []}


def _format_signals(signals: Any) -> str:
    """将各专家信号结构归一化为可读字符串。"""
    if isinstance(signals, dict):
        parts = [f"{k}：{v}" for k, v in signals.items() if v not in (None, "")]
        return "；".join(parts) if parts else "—"
    if isinstance(signals, list):
        parts = [str(item) for item in signals if item not in (None, "")]
        return "；".join(parts) if parts else "—"
    if signals in (None, ""):
        return "—"
    return str(signals)


def _extract_arb_counts(matrix: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[int, int, int]:
    """提取或兜底统计共同标红、互补补漏、分歧待裁三类数量。"""
    stat_dicts: list[dict[str, Any]] = []
    for container_key in ("counts", "stats", "summary"):
        candidate = matrix.get(container_key)
        if isinstance(candidate, dict):
            stat_dicts.append(candidate)
    stat_dicts.append(matrix)

    def _pick_count(keys: tuple[str, ...]) -> int | None:
        for src in stat_dicts:
            for key in keys:
                val = src.get(key)
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    return int(val)
        return None

    consensus = _pick_count((
        "consensus_high_priority", "consensus_red", "joint_red",
        "shared_red", "agreed_red", "common_red", "both_red", "共同标红",
    ))
    complementary = _pick_count((
        "complementary_gaps", "complementary", "complement",
        "gap_fill", "supplemental", "single_source", "互补补漏",
    ))
    disputed = _pick_count((
        "conflicts_for_human", "disputed", "conflict",
        "divergence", "pending_arbitration", "needs_review", "分歧待裁",
    ))

    if consensus is None or complementary is None or disputed is None:
        c_calc = g_calc = d_calc = 0
        for row in rows:
            cat = str(row.get("category") or row.get("type") or row.get("classification") or row.get("consensus_type") or "")
            low = cat.lower()
            if "共同" in cat or "consensus" in low or "joint" in low or "shared" in low:
                c_calc += 1
            elif "互补" in cat or "补漏" in cat or "complement" in low or "gap" in low or "supplement" in low:
                g_calc += 1
            elif "分歧" in cat or "待裁" in cat or "disput" in low or "conflict" in low or "diverg" in low:
                d_calc += 1
        consensus = c_calc if consensus is None else consensus
        complementary = g_calc if complementary is None else complementary
        disputed = d_calc if disputed is None else disputed

    return consensus, complementary, disputed


_CLAUSE_INDEX_PATTERN = re.compile(r"条款\s*#?\s*(\d+)")
_KNOWN_ARB_STAGES = frozenset({
    "clause_extractor",
    "scenario_router",
    "completeness_auditor",
    "compliance_checker",
    "custom_rules",
    "stance_auditor",
    "critic_auditor",
    "report_generator",
})


def _infer_arb_stage(row: dict[str, Any], dim_text: str, signals_text: str) -> str:
    """从仲裁行显式字段或维度/信号描述推断对应的协作专家节点 stage。"""
    explicit = row.get("stage") or row.get("expert_stage")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()

    source = row.get("source")
    if isinstance(source, str) and source.strip():
        src = source.strip()
        if src in _KNOWN_ARB_STAGES:
            return src
        if src == "rule_vs_llm":
            return "critic_auditor"

    for candidate in (dim_text, signals_text):
        text_val = str(candidate or "")
        low = text_val.lower()
        if "自定义" in text_val or "custom_rule" in low or "custom" in low:
            return "custom_rules"
        if "质检" in text_val or "反思" in text_val or "分歧" in text_val or "critic" in low:
            return "critic_auditor"
        if "规则红线" in text_val:
            return "compliance_checker"
        if "必备" in text_val or "缺失" in text_val or "完备" in text_val or "completeness" in low:
            return "completeness_auditor"
        if "违约对等" in text_val or "对等" in text_val or "立场" in text_val or "stance" in low:
            return "stance_auditor"
        if "规则" in text_val or "合规" in text_val or "红线" in text_val or "compliance" in low:
            return "compliance_checker"
    return ""


def _extract_clause_index(row: dict[str, Any], target_text: str) -> int | None:
    """从仲裁行提取关联的条款序号（优先读取整数 clause_index，否则解析 target 文本）。"""
    raw_idx = row.get("clause_index")
    if isinstance(raw_idx, int) and not isinstance(raw_idx, bool) and raw_idx >= 0:
        return raw_idx
    match = _CLAUSE_INDEX_PATTERN.search(str(target_text or ""))
    if match:
        return int(match.group(1))
    return None


def _build_review_clause_link(review_id: Any, clause_idx: int | None) -> str:
    """当含有效 review_id 且涉及条款序号时，生成安全转义的原文核对超链接。"""
    if clause_idx is None or not isinstance(review_id, str):
        return ""
    rid = review_id.strip()
    if not rid:
        return ""
    href = "/ui/03-review/?" + urlencode({"review_id": rid, "clause_index": str(clause_idx)})
    return f'<a class="od-arb-locate-link" href="{_esc(href)}">核对原文</a>'


def render_arbitration_matrix(result: dict[str, Any] | None) -> str:
    """渲染四方交叉仲裁矩阵面板（顶部统计徽章 + 可横向滚动明细表 + 交互定位入口）。"""
    if not result:
        return (
            '<section class="od-panel od-arb-panel" aria-label="四方交叉仲裁矩阵">'
            '<h2 style="margin-top:0;">四方交叉仲裁矩阵</h2>'
            '<div class="od-empty"><p>上传并完成审查后，此处将展示合规规则、自定义红线、完备性与立场专家的交叉仲裁矩阵。</p></div>'
            '</section>'
        )

    matrix = result.get("arbitration_matrix")
    if not isinstance(matrix, dict):
        matrix = _compute_arbitration_matrix_fallback(result)

    raw_rows = matrix.get("rows") or matrix.get("items") or matrix.get("entries") or matrix.get("matrix") or []
    rows = [row for row in raw_rows if isinstance(row, dict)]
    consensus_count, complementary_count, disputed_count = _extract_arb_counts(matrix, rows)
    review_id = result.get("review_id")

    stats_html = (
        '<div class="od-arb-stats">'
        f'<div class="od-arb-stat" data-arb-kind="consensus"><span>共同标红</span><strong>{_esc(consensus_count)}</strong></div>'
        f'<div class="od-arb-stat" data-arb-kind="complementary"><span>互补补漏</span><strong>{_esc(complementary_count)}</strong></div>'
        f'<div class="od-arb-stat" data-arb-kind="disputed"><span>分歧待裁</span><strong>{_esc(disputed_count)}</strong></div>'
        '</div>'
    )

    body_rows = []
    for row in rows:
        dim = row.get("dimension") or row.get("dim") or row.get("aspect") or row.get("source") or "—"
        cat = row.get("category") or row.get("type") or row.get("classification") or row.get("consensus_type") or "—"
        target = row.get("target") or row.get("subject") or row.get("clause_label") or row.get("clause_title") or row.get("object") or row.get("item") or "—"
        signals_val = row.get("signals") if row.get("signals") is not None else (
            row.get("expert_signals") if row.get("expert_signals") is not None else (
                row.get("agents") if row.get("agents") is not None else row.get("opinions")
            )
        )
        signals = _format_signals(signals_val)
        verdict = row.get("verdict") or row.get("conclusion") or row.get("decision") or row.get("arbitration") or row.get("resolution") or "—"
        action = row.get("action") or row.get("suggestion") or row.get("recommended_action") or row.get("advice") or "—"

        actions: list[str] = []
        stage = _infer_arb_stage(row, str(dim), signals)
        if stage:
            actions.append(
                f'<button type="button" class="od-arb-locate-btn" data-locate-stage="{_esc(stage)}">定位专家</button>'
            )
        clause_link = _build_review_clause_link(review_id, _extract_clause_index(row, str(target)))
        if clause_link:
            actions.append(clause_link)
        actions_html = f'<div class="od-arb-target-actions">{"".join(actions)}</div>' if actions else ""

        body_rows.append(
            '<tr>'
            f'<td>{_esc(_humanize_collab_text(dim))}</td>'
            f'<td>{_esc(_humanize_collab_text(cat))}</td>'
            f'<td>{_esc(_humanize_collab_text(target))}{actions_html}</td>'
            f'<td>{_esc(_humanize_collab_text(signals))}</td>'
            f'<td>{_esc(_humanize_collab_text(verdict))}</td>'
            f'<td>{_esc(_humanize_collab_text(action))}</td>'
            '</tr>'
        )

    if not body_rows:
        body_rows.append(
            '<tr><td colspan="6" class="od-arb-empty-cell">当前审查暂无交叉仲裁明细项。</td></tr>'
        )

    table_html = (
        '<div class="od-arb-table-wrap">'
        '<table class="od-data-table od-arb-table">'
        '<thead><tr>'
        '<th>维度</th><th>类别</th><th>对象</th><th>各专家信号</th><th>裁决结论</th><th>建议动作</th>'
        '</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        '</table>'
        '</div>'
    )

    summary_note = matrix.get("summary_text") or matrix.get("note") or (
        matrix.get("summary") if isinstance(matrix.get("summary"), str) else ""
    )
    note_html = f'<p class="source-note" style="margin-bottom:8px;">{_esc(summary_note)}</p>' if summary_note else ""

    return (
        '<section class="od-panel od-arb-panel" aria-label="四方交叉仲裁矩阵">'
        '<h2 style="margin-top:0;">四方交叉仲裁矩阵</h2>'
        + note_html
        + stats_html
        + table_html
        + '</section>'
    )


def _render_custom_rules_summary(custom_rules: Any) -> str:
    """渲染自定义红线命中摘要区块。"""
    if not isinstance(custom_rules, dict) or not custom_rules:
        return ""
    status = str(custom_rules.get("status") or ("success" if custom_rules else "pending"))
    raw_hits = (
        custom_rules.get("matches")
        or custom_rules.get("hits")
        or custom_rules.get("matched_rules")
        or custom_rules.get("findings")
        or custom_rules.get("items")
        or []
    )
    hits = [h for h in raw_hits if isinstance(h, (dict, str))]
    hit_count = custom_rules.get("matched_count")
    if not isinstance(hit_count, int):
        hit_count = custom_rules.get("hit_count")
    if not isinstance(hit_count, int):
        hit_count = len(hits)
    checked_count = custom_rules.get("total_rules") or custom_rules.get("rule_count") or custom_rules.get("checked_count")
    summary_text = custom_rules.get("summary") or custom_rules.get("message") or (
        f"共命中 {hit_count} 条自定义红线。" if hit_count else "已完成自定义红线核查，本次未命中违规项。"
    )

    items_html = []
    for hit in hits:
        if isinstance(hit, str):
            items_html.append(f'<li>{_esc(hit)}</li>')
            continue
        title = hit.get("name") or hit.get("rule_name") or hit.get("title") or hit.get("rule_id") or hit.get("label") or "自定义红线"
        level = hit.get("risk_level") or hit.get("severity") or ""
        kw = hit.get("matched_keyword") or ""
        detail = hit.get("reason") or hit.get("excerpt") or hit.get("evidence") or hit.get("matched_text") or hit.get("text") or ""
        advice = hit.get("advice") or hit.get("suggestion") or ""
        level_part = f"（{_esc(level)}）" if level else ""
        kw_part = f" [关键词：{_esc(kw)}]" if kw else ""
        detail_part = f"：{_esc(detail)}" if detail else ""
        advice_part = f" ｜ 建议：{_esc(advice)}" if advice else ""
        items_html.append(f'<li><strong>{_esc(title)}{level_part}</strong>{kw_part}{detail_part}{advice_part}</li>')

    meta_parts = [f"命中 <strong>{_esc(hit_count)}</strong> 条"]
    if checked_count is not None:
        meta_parts.insert(0, f"配置规则 <strong>{_esc(checked_count)}</strong> 条")

    return (
        '<div class="od-custom-rules" aria-label="自定义红线校验摘要">'
        '<div class="od-custom-rules-head">'
        '<h3 style="margin:0;">自定义红线命中摘要</h3>'
        f'<div class="od-custom-rules-meta">{_status_badge(status)} <span>{" ｜ ".join(meta_parts)}</span></div>'
        '</div>'
        f'<p style="margin:6px 0 0 0;font-size:13px;">{_esc(summary_text)}</p>'
        + (f'<ul style="margin:8px 0 0 18px;font-size:13px;">{"".join(items_html)}</ul>' if items_html else "")
        + '</div>'
    )


def _render_critic_summary(critic_res: Any) -> str:
    """渲染质检反思摘要区块。"""
    if not isinstance(critic_res, dict) or not critic_res:
        return ""
    status = str(critic_res.get("status") or "success")
    summary_text = (
        critic_res.get("summary")
        or critic_res.get("conclusion")
        or critic_res.get("verdict")
        or critic_res.get("message")
        or "已完成交叉质检与自我反思校验。"
    )
    quality_verdict = critic_res.get("quality_verdict")
    checked_count = critic_res.get("checked_count")
    score = critic_res.get("quality_score", critic_res.get("score"))
    raw_notes = (
        critic_res.get("flags")
        or critic_res.get("reflections")
        or critic_res.get("issues")
        or critic_res.get("adjustments")
        or critic_res.get("notes")
        or critic_res.get("items")
        or []
    )
    notes_html = []
    for note in raw_notes:
        if isinstance(note, dict):
            title = note.get("title") or note.get("kind") or note.get("aspect") or note.get("type") or "质检项"
            sev = note.get("severity") or ""
            sev_part = f"（{_esc(sev)}）" if sev else ""
            detail = note.get("detail") or note.get("message") or ""
            sug = note.get("suggestion") or ""
            tail = f"：{detail}" if detail else ""
            if sug:
                tail += f" ｜ 建议：{sug}"
            notes_html.append(f'<li><strong>{_esc(title)}{sev_part}</strong>{_esc(tail)}</li>')
        elif note not in (None, ""):
            notes_html.append(f'<li>{_esc(note)}</li>')

    meta_bits = [_status_badge(status)]
    if quality_verdict:
        meta_bits.append(f'<span>核验结论：<strong>{_esc(quality_verdict)}</strong></span>')
    if checked_count is not None:
        meta_bits.append(f'<span>核验信号：<strong>{_esc(checked_count)}</strong></span>')
    if score is not None:
        meta_bits.append(f'<span>质量评分：<strong>{_esc(score)}</strong></span>')

    return (
        '<div class="od-critic-summary" aria-label="质检反思摘要">'
        '<div class="od-custom-rules-head">'
        '<h3 style="margin:0;">质检反思摘要</h3>'
        f'<div class="od-custom-rules-meta">{" ".join(meta_bits)}</div>'
        '</div>'
        f'<p style="margin:6px 0 0 0;font-size:13px;">{_esc(summary_text)}</p>'
        + (f'<ul style="margin:8px 0 0 18px;font-size:13px;">{"".join(notes_html)}</ul>' if notes_html else "")
        + '</div>'
    )


def render_completeness_and_stance_panel(result: dict[str, Any] | None) -> str:
    """渲染合规报告页的必备条款完备性 Checklist、我方立场谈判清单、自定义红线与质检反思摘要。"""
    if not result:
        return ""
    completeness = result.get("completeness_result")
    stance_res = result.get("stance_result")
    if not isinstance(completeness, dict) or not isinstance(stance_res, dict):
        from src.agents.supervisor import run_specialist_collaboration
        collab = run_specialist_collaboration(
            result.get("rule_result") or {},
            stance=str(result.get("stance") or "neutral"),
        )
        completeness = collab["completeness_result"]
        stance_res = collab["stance_result"]

    parties = stance_res.get("parties") or {}
    party_a = parties.get("party_a_name") or "未提取到明确抬头"
    party_b = parties.get("party_b_name") or "未提取到明确抬头"
    header = (
        '<div style="padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;margin-bottom:12px;">'
        f'<div><strong>我方审查视角：</strong>{_esc(stance_res.get("stance_label") or "中立审查")}</div>'
        f'<div style="font-size:13px;color:#475569;margin-top:4px;">甲方：{_esc(party_a)} ｜ 乙方：{_esc(party_b)}</div>'
        f'<div style="font-size:13px;color:#0f172a;margin-top:6px;">{_esc(stance_res.get("summary"))}</div>'
        '</div>'
    )

    items = completeness.get("items") or []
    rows_html = []
    for item in items:
        st = str(item.get("status") or "")
        detail = item.get("evidence") if st == "present" else f"{item.get('risk_hint', '')} 建议：{item.get('suggestion', '')}"
        rows_html.append(
            f'<tr><td style="padding:6px 8px;border-bottom:1px solid #e2e8f0;">{_esc(item.get("label"))}</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #e2e8f0;">{_status_badge(st)}</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:13px;">{_esc(detail)}</td></tr>'
        )
    checklist_html = (
        f'<h3 style="margin:10px 0 6px 0;">必备条款完备性检查（{_esc(completeness.get("scenario") or "通用")}）</h3>'
        f'<p style="font-size:13px;color:#334155;margin:0 0 8px 0;">{_esc(completeness.get("summary"))}</p>'
        + (
            '<table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:12px;">'
            '<thead><tr style="background:#f1f5f9;text-align:left;">'
            '<th style="padding:6px 8px;">必备项</th><th style="padding:6px 8px;">状态</th><th style="padding:6px 8px;">原文依据 / 缺失补全建议</th>'
            '</tr></thead><tbody>' + "".join(rows_html) + '</tbody></table>'
            if rows_html else ""
        )
    )

    focused = stance_res.get("focused_findings") or []
    focused_html = ""
    if focused:
        li_rows = []
        for item in focused:
            c_num = (item.get("clause_index") or 0) + 1
            badge_text = "直指我方风险" if item.get("impact") == "direct_risk" else (
                "相对方侧重" if item.get("impact") == "counterparty_side" else "双方适用"
            )
            li_rows.append(
                f'<li style="margin-bottom:6px;"><strong>条款 {c_num}（{_esc(item.get("risk_level"))} · {_esc(badge_text)}）</strong>：'
                f'{_esc(item.get("negotiation_tip"))}</li>'
            )
        focused_html = '<h3 style="margin:10px 0 6px 0;">立场聚焦与谈判改稿提示</h3><ul style="margin:0 0 10px 18px;font-size:13px;">' + "".join(li_rows) + '</ul>'

    alerts = stance_res.get("asymmetry_alerts") or []
    alert_html = ""
    if alerts:
        alert_items = "".join(
            f'<li><strong>{_esc(a.get("title"))}</strong>（{_esc(a.get("detail"))}）：{_esc(a.get("suggestion"))}</li>'
            for a in alerts
        )
        alert_html = f'<div style="padding:8px 12px;border-left:4px solid #d97706;background:#fffbeb;font-size:13px;"><ul style="margin:0 0 0 16px;">{alert_items}</ul></div>'

    custom_rules_html = _render_custom_rules_summary(result.get("custom_rules_result"))
    critic_html = _render_critic_summary(result.get("critic_result"))

    return (
        '<section class="od-panel" id="multi-agent-panel" aria-label="多 Agent 立场与完备性分析">'
        '<h2 style="margin-top:0;">多 Agent 立场焦点与必备条款排查</h2>'
        + header + checklist_html + focused_html + alert_html + custom_rules_html + critic_html + '</section>'
    )


def _llm_ma_status_badge(status: str) -> str:
    """渲染大模型多 Agent 总状态徽章。"""
    mapping = {
        "success": ("已完成", "#0f766e", "#f0fdfa"),
        "partial": ("部分完成", "#b45309", "#fffbeb"),
        "failed": ("执行失败", "#b91c1c", "#fef2f2"),
        "disabled": ("未启用", "#475569", "#f8fafc"),
    }
    normalized = str(status or "").strip().lower()
    label, color, bg = mapping.get(normalized, (str(status or "未知状态"), "#334155", "#f8fafc"))
    return (
        f'<span class="od-collab-badge" style="display:inline-block;padding:2px 8px;border-radius:999px;'
        f'font-size:12px;font-weight:600;color:{color};background:{bg};border:1px solid {color}33;">'
        f'{_esc(label)}</span>'
    )


def _risk_level_badge(level: str) -> str:
    """渲染语义风险等级徽章（高/中/低）。"""
    text = str(level or "中").strip()
    if "高" in text:
        color, bg = "#b91c1c", "#fef2f2"
    elif "低" in text:
        color, bg = "#0f766e", "#f0fdfa"
    else:
        color, bg = "#b45309", "#fffbeb"
    return (
        f'<span class="od-llm-ma-risk-badge" style="display:inline-block;padding:2px 8px;border-radius:999px;'
        f'font-size:12px;font-weight:700;color:{color};background:{bg};border:1px solid {color}33;">'
        f'{_esc(text)}风险</span>'
    )


def _format_pass_rate(rate: Any) -> str:
    """将护栏校验通过率（0~1 小数或 0~100 数值）统一格式化为百分比字符串。"""
    if not isinstance(rate, (int, float)) or isinstance(rate, bool):
        return "—"
    pct = rate * 100.0 if 0.0 <= float(rate) <= 1.0 else float(rate)
    return f"{pct:.1f}%"


def _format_usage(usage: Any) -> str:
    """格式化模型耗时与 Token 用量摘要。"""
    if not isinstance(usage, dict):
        return "Token：—"
    total = usage.get("total_tokens")
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    parts: list[str] = []
    if total is not None:
        parts.append(f"总计 {total}")
    if prompt is not None or completion is not None:
        parts.append(f"输入 {prompt if prompt is not None else '—'} / 输出 {completion if completion is not None else '—'}")
    return "Token：" + ("（".join(parts) + "）" if len(parts) == 2 else (parts[0] if parts else "—"))


def render_llm_multi_agent_panel(result: dict[str, Any] | None, *, view: str = "full") -> str:
    """渲染“大模型驱动多 Agent + 规则/RAG 护栏”深度审查、立场改写与质检仲裁面板。"""
    llm_ma = result.get("llm_multi_agent") if isinstance(result, dict) else None
    raw_status = str(llm_ma.get("status") or "").strip().lower() if isinstance(llm_ma, dict) else ""
    is_disabled = (
        not isinstance(llm_ma, dict)
        or not llm_ma
        or raw_status == "disabled"
        or (llm_ma.get("enabled") is False and raw_status not in ("partial", "failed", "success"))
    )
    if is_disabled:
        return (
            '<section class="od-panel od-llm-ma-panel is-disabled" aria-label="大模型多 Agent 深度审查">'
            '<div class="od-llm-ma-header">'
            '<div class="od-llm-ma-title-row">'
            '<h2 style="margin:0;">大模型驱动多 Agent 深度审查</h2>'
            f'{_llm_ma_status_badge("disabled")}'
            '</div>'
            '<p class="source-note" style="margin:6px 0 0 0;">'
            '本次仅执行离线确定性底座（规则引擎 + 本地 RAG + 确定性多专家协作）。'
            '在上传页选择「智能模式」且云模型可用时，将自动开启“大模型驱动多 Agent + 规则/RAG 护栏”深度审查与可执行改写。'
            '</p>'
            '</div>'
            '</section>'
        )

    status = raw_status or ("success" if llm_ma.get("enabled") else "partial")
    mode_label = str(llm_ma.get("mode_label") or "大模型驱动多 Agent + 规则/RAG 护栏（待人工确认）")
    provider = str(llm_ma.get("provider") or "—")
    model = str(llm_ma.get("model") or "—")
    stance_label = str(llm_ma.get("stance_label") or "中立审查")
    elapsed_raw = llm_ma.get("elapsed_seconds")
    elapsed_text = f"{float(elapsed_raw):.2f} s" if isinstance(elapsed_raw, (int, float)) and not isinstance(elapsed_raw, bool) else "—"
    usage_text = _format_usage(llm_ma.get("usage"))

    audit = llm_ma.get("guardrail_audit") if isinstance(llm_ma.get("guardrail_audit"), dict) else {}
    total_raw = audit.get("total_raw_items", 0)
    verified = audit.get("verified_items", 0)
    rejected = audit.get("rejected_count", 0)
    stripped = audit.get("stripped_citations_count", 0)
    softened = audit.get("softened_overreaches_count", 0)
    pass_rate = _format_pass_rate(audit.get("grounding_pass_rate"))

    header_html = (
        '<div class="od-llm-ma-header">'
        '<div class="od-llm-ma-title-row">'
        f'<h2 style="margin:0;">{_esc(mode_label)}</h2>'
        f'{_llm_ma_status_badge(status)}'
        '</div>'
        '<div class="od-llm-ma-meta">'
        f'<span>模型：<strong>{_esc(provider)} / {_esc(model)}</strong></span>'
        f'<span>立场：<strong>{_esc(stance_label)}</strong></span>'
        f'<span>耗时：<strong>{_esc(elapsed_text)}</strong></span>'
        f'<span>{_esc(usage_text)}</span>'
        '</div>'
        '<div class="od-llm-ma-guardrail" aria-label="规则与 RAG 护栏校验审计">'
        f'<span>原文/RAG 校验通过率：<strong>{_esc(pass_rate)}</strong>（{_esc(verified)}/{_esc(total_raw)}）</span>'
        f'<span>拦截无依据幻觉：<strong>{_esc(rejected)}</strong> 条</span>'
        f'<span>剥离编造法条：<strong>{_esc(stripped)}</strong> 条</span>'
        f'<span>越权措辞柔化：<strong>{_esc(softened)}</strong> 处</span>'
        '</div>'
        '</div>'
    )

    # ① 语义风险深审
    semantic_findings = [
        item for item in (llm_ma.get("semantic_findings") or [])
        if isinstance(item, dict)
    ]
    semantic_cards: list[str] = []
    for item in semantic_findings:
        c_idx = item.get("clause_index")
        clause_tag = f"条款 {c_idx + 1}" if isinstance(c_idx, int) and not isinstance(c_idx, bool) else "全局/跨条款"
        risk_title = str(item.get("risk_title") or "未命名语义风险")
        risk_level = str(item.get("risk_level") or "中")
        category = str(item.get("category") or "")
        evidence = str(item.get("evidence") or "")
        analysis = str(item.get("analysis") or "")
        law_ids = [str(x) for x in (item.get("law_record_ids") or []) if x not in (None, "")]
        neg_note = str(item.get("negotiation_note") or "")
        cat_html = f'<span class="od-llm-ma-tag">{_esc(category)}</span>' if category else ""
        law_html = (
            f'<div class="od-llm-ma-field"><strong>护栏核验法条 ID：</strong><code>{_esc("、".join(law_ids))}</code></div>'
            if law_ids else ""
        )
        ev_html = f'<div class="od-llm-ma-field"><strong>原文证据：</strong>{_esc(evidence)}</div>' if evidence else ""
        an_html = f'<div class="od-llm-ma-field"><strong>深审分析：</strong>{_esc(analysis)}</div>' if analysis else ""
        neg_html = f'<div class="od-llm-ma-field"><strong>谈判建议：</strong>{_esc(neg_note)}</div>' if neg_note else ""
        semantic_cards.append(
            '<article class="od-llm-ma-card">'
            '<div class="od-llm-ma-card-head">'
            f'<div class="od-llm-ma-card-title"><span class="od-llm-ma-clause-chip">{_esc(clause_tag)}</span>'
            f'<strong>{_esc(risk_title)}</strong>{cat_html}</div>'
            f'{_risk_level_badge(risk_level)}'
            '</div>'
            f'{ev_html}{an_html}{law_html}{neg_html}'
            '</article>'
        )
    semantic_section = (
        '<div class="od-llm-ma-section">'
        '<h3>① 语义风险深审（规则之外隐蔽风险）</h3>'
        + (
            f'<div class="od-llm-ma-grid">{"".join(semantic_cards)}</div>'
            if semantic_cards else
            '<p class="source-note">本次未新增通过护栏校验的规则外语义风险项。</p>'
        )
        + '</div>'
    )

    # ② 立场改写建议
    rewrites = [
        item for item in (llm_ma.get("rewrites") or [])
        if isinstance(item, dict)
    ]
    rewrite_cards: list[str] = []
    for rw in rewrites:
        c_idx = rw.get("clause_index")
        clause_prefix = f"条款 {c_idx + 1} · " if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
        target_label = str(rw.get("target_label") or "待修订条款")
        excerpt = str(rw.get("original_excerpt") or "")
        proposed = str(rw.get("proposed_clause") or "")
        rationale = str(rw.get("rationale") or "")
        compromise = str(rw.get("fallback_compromise") or "")

        excerpt_html = f'<div class="od-llm-ma-field"><strong>原条款摘录：</strong>{_esc(excerpt)}</div>' if excerpt else ""
        proposed_html = (
            '<div class="od-llm-ma-rewrite-box">'
            '<div class="od-llm-ma-box-label">可直接替换条款正文</div>'
            f'<pre class="od-llm-ma-clause-pre">{_esc(proposed)}</pre>'
            '</div>'
        )
        rationale_html = f'<div class="od-llm-ma-field"><strong>改写依据：</strong>{_esc(rationale)}</div>' if rationale else ""
        compromise_html = (
            '<div class="od-llm-ma-compromise">'
            f'<strong>退让底线：</strong>{_esc(compromise)}'
            '</div>'
            if compromise else ""
        )
        rewrite_cards.append(
            '<article class="od-llm-ma-card">'
            '<div class="od-llm-ma-card-head">'
            f'<strong>{_esc(clause_prefix + target_label)}</strong>'
            '</div>'
            f'{excerpt_html}{proposed_html}{rationale_html}{compromise_html}'
            '</article>'
        )
    rewrites_section = (
        '<div class="od-llm-ma-section">'
        '<h3>② 立场改写建议（可直接替换条款）</h3>'
        + (
            f'<div class="od-llm-ma-grid">{"".join(rewrite_cards)}</div>'
            if rewrite_cards else
            '<p class="source-note">本次未生成通过原文护栏校验的可替换改写条款。</p>'
        )
        + '</div>'
    )

    # ③ 质检仲裁官策略与规则/模型分歧解决
    judge = llm_ma.get("judge_summary") if isinstance(llm_ma.get("judge_summary"), dict) else {}
    exec_summary = str(judge.get("executive_summary") or "")
    top_priorities = [str(p) for p in (judge.get("top_priorities") or []) if p not in (None, "")]
    disagreements = [d for d in (judge.get("disagreements") or []) if isinstance(d, dict)]
    neg_strategy = str(judge.get("negotiation_strategy") or "")

    priorities_html = (
        '<div class="od-llm-ma-field"><strong>优先处理事项：</strong>'
        '<ol class="od-llm-ma-list">'
        + "".join(f'<li>{_esc(p)}</li>' for p in top_priorities)
        + '</ol></div>'
        if top_priorities else ""
    )
    disagreement_items: list[str] = []
    for d in disagreements:
        topic = str(d.get("topic") or "分歧议题")
        rule_view = str(d.get("rule_view") or "—")
        llm_view = str(d.get("llm_view") or "—")
        resolution = str(d.get("resolution") or "—")
        disagreement_items.append(
            '<li class="od-llm-ma-disagreement-item">'
            f'<div><strong>{_esc(topic)}</strong></div>'
            f'<div class="od-llm-ma-diff-line"><span>规则视角：{_esc(rule_view)}</span>'
            f'<span> vs 模型视角：{_esc(llm_view)}</span></div>'
            f'<div class="od-llm-ma-resolution">仲裁结论：{_esc(resolution)}</div>'
            '</li>'
        )
    disagreements_html = (
        '<div class="od-llm-ma-field"><strong>规则 / 模型分歧仲裁：</strong>'
        '<ul class="od-llm-ma-disagreements">'
        + "".join(disagreement_items)
        + '</ul></div>'
        if disagreement_items else ""
    )
    judge_section = (
        '<div class="od-llm-ma-section">'
        '<h3>③ 质检仲裁官策略与规则/模型分歧解决</h3>'
        '<div class="od-llm-ma-judge">'
        + (f'<div class="od-llm-ma-field"><strong>综合仲裁摘要：</strong>{_esc(exec_summary)}</div>' if exec_summary else "")
        + priorities_html
        + disagreements_html
        + (f'<div class="od-llm-ma-field"><strong>谈判策略建议：</strong>{_esc(neg_strategy)}</div>' if neg_strategy else "")
        + (
            '<p class="source-note">暂无质检仲裁策略明细。</p>'
            if not (exec_summary or top_priorities or disagreement_items or neg_strategy) else ""
        )
        + '</div>'
        + '</div>'
    )

    disclaimer = str(llm_ma.get("disclaimer") or "以上结果由大模型多 Agent 生成并经过规则/RAG 护栏校验，仅供参考，需由人工复核确认。")
    disclaimer_html = f'<p class="source-note od-llm-ma-disclaimer">{_esc(disclaimer)}</p>'

    review_id = str(result.get("review_id") or "").strip() if isinstance(result, dict) else ""
    if view == "collaboration":
        report_query = urlencode({"review_id": review_id, "tab": "suggestions"}) if review_id else "tab=suggestions"
        cross_nav = (
            '<div class="od-llm-ma-crosslink">'
            f'<span>本次共产出 <strong>{len(semantic_findings)}</strong> 项语义深审与 '
            f'<strong>{len(rewrites)}</strong> 条可直接替换的立场改写条款。</span>'
            f'<a class="btn btn-primary" href="/ui/05-report/?{_esc(report_query)}">前往合规报告查看深审与改写明细 →</a>'
            '</div>'
        )
        sections_html = cross_nav + judge_section
    elif view == "report":
        collab_query = urlencode({"review_id": review_id}) if review_id else ""
        collab_href = f"/ui/04-collaboration/?{collab_query}" if collab_query else "/ui/04-collaboration/"
        compact_judge = (
            '<div class="od-llm-ma-section">'
            '<h3>③ 综合仲裁结论</h3>'
            '<div class="od-llm-ma-judge">'
            + (f'<div class="od-llm-ma-field"><strong>综合结论：</strong>{_esc(exec_summary)}</div>' if exec_summary else "")
            + priorities_html
            + (f'<div class="od-llm-ma-field"><strong>谈判策略：</strong>{_esc(neg_strategy)}</div>' if neg_strategy else "")
            + f'<div class="od-llm-ma-crosslink"><span>如需核对规则与模型的逐条分歧及多 Agent 协同过程：</span>'
              f'<a class="btn btn-secondary" href="{_esc(collab_href)}">查看完整协作拓扑与分歧仲裁 →</a></div>'
            '</div></div>'
        )
        sections_html = semantic_section + rewrites_section + compact_judge
    else:
        sections_html = semantic_section + rewrites_section + judge_section

    return (
        '<section class="od-panel od-llm-ma-panel" aria-label="大模型多 Agent 深度审查">'
        + header_html
        + sections_html
        + disclaimer_html
        + '</section>'
    )


_REJECT_REASON_ZH = {
    "ungrounded_evidence": "原文证据未能连续匹配合同正文",
    "invalid_clause_index": "条款索引越界或缺失",
    "empty_evidence": "未提供有效原文摘录",
}


def _collect_rag_observability(result: dict[str, Any]) -> dict[str, Any]:
    """从合规结果中提炼 RAG 策略与法条命中摘要（纯离线只读）。"""
    rag_policy = str(result.get("rag_policy") or "default").strip() or "default"
    rule_res = result.get("rule_result") or {}
    comp = rule_res.get("compliance_result") or {}
    findings = [f for f in (comp.get("findings") or []) if isinstance(f, dict)]

    seen_ids: set[str] = set()
    reg_hits = 0
    law_hits = 0
    sample_titles: list[str] = []

    def _collect_law_entry(entry: Any) -> None:
        nonlocal reg_hits, law_hits
        if not isinstance(entry, dict):
            return
        rid = str(entry.get("record_id") or entry.get("id") or entry.get("law_id") or "").strip()
        law_name = str(entry.get("law_title") or "").strip()
        article_num = str(entry.get("article_number") or "").strip()
        combined_title = f"{law_name} {article_num}".strip() if (law_name or article_num) else ""
        title = str(entry.get("title") or entry.get("law_name") or combined_title or entry.get("article") or "").strip()
        source_kind = str(entry.get("kind") or entry.get("source_type") or entry.get("collection") or "").lower()
        key = rid or title
        if not key or key in seen_ids:
            return
        seen_ids.add(key)
        if "reg" in source_kind or "条例" in title or "办法" in title or "解释" in title or "规定" in title:
            reg_hits += 1
        else:
            law_hits += 1
        label = f"{rid} · {title}" if (rid and title) else (title or rid)
        if label and len(sample_titles) < 5:
            sample_titles.append(label[:72])

    for f in findings:
        for field in ("candidates", "retrieved_laws", "law_references", "matched_laws", "law_matches", "evidence_laws"):
            for item in (f.get(field) or []):
                _collect_law_entry(item)
        for mr in (f.get("matched_rules") or []):
            if isinstance(mr, dict):
                for item in (mr.get("laws") or mr.get("law_references") or []):
                    _collect_law_entry(item)

    rag_citations = rule_res.get("rag_results") or rule_res.get("retrieved_laws") or []
    for item in rag_citations:
        _collect_law_entry(item)

    return {
        "rag_policy": rag_policy,
        "total_unique_laws": len(seen_ids),
        "law_hits": law_hits,
        "reg_hits": reg_hits,
        "sample_titles": sample_titles,
        "candidate_filter": result.get("candidate_filter") or {},
    }


def render_observability_panel(result: dict[str, Any] | None) -> str:
    """渲染多 Agent 执行耗时瀑布图、长合同并发分块遥测、RAG 策略与护栏拦截明细面板。"""
    if not isinstance(result, dict) or not result:
        return (
            '<section class="od-panel od-obs-panel is-empty" aria-label="执行可观测性与护栏审计">'
            '<h2 style="margin:0 0 6px 0;">执行可观测性与护栏审计</h2>'
            '<p class="source-note" style="margin:0;">完成任意合同审查后，此处将展示分阶段耗时瀑布图、长合同并发分块覆盖度、RAG 重排策略与护栏拦截明细。</p>'
            '</section>'
        )

    timing = result.get("timing_breakdown") if isinstance(result.get("timing_breakdown"), dict) else {}
    rule_sec = timing.get("rule_seconds")
    llm_sec = timing.get("llm_seconds")
    other_sec = timing.get("other_seconds")
    total_sec = timing.get("total_seconds") or result.get("elapsed_seconds")
    budget_sec = timing.get("llm_budget_seconds")

    collab = result.get("collaboration_summary") if isinstance(result.get("collaboration_summary"), dict) else {}
    specialists = [s for s in (collab.get("specialists") or []) if isinstance(s, dict)]
    llm_ma = result.get("llm_multi_agent") if isinstance(result.get("llm_multi_agent"), dict) else {}
    ma_agents = llm_ma.get("agents") if isinstance(llm_ma.get("agents"), dict) else {}
    rule_clauses = ((result.get("rule_result") or {}).get("extraction_result") or {}).get("clauses") or []
    total_clauses = len(rule_clauses)

    # 1. 瀑布图条目汇总（底座各 Stage + 大模型各 Agent）
    waterfall_rows: list[dict[str, Any]] = []
    for sp in specialists:
        stage = str(sp.get("stage") or "")
        if stage in _LLM_AGENT_STAGES:
            continue
        ms_val = sp.get("elapsed_ms")
        sec_val = (float(ms_val) / 1000.0) if isinstance(ms_val, (int, float)) and not isinstance(ms_val, bool) else 0.0
        waterfall_rows.append({
            "label": str(sp.get("role") or stage or "离线专家"),
            "kind": "离线底座",
            "status": str(sp.get("status") or "success"),
            "seconds": sec_val,
            "meta": f"{ms_val:.1f} ms" if isinstance(ms_val, (int, float)) and not isinstance(ms_val, bool) else "内联执行",
        })

    for agent_key, default_label in (
        ("semantic_risk", "语义风险深审 Agent"),
        ("stance_redline", "立场改写 Agent"),
        ("critic_judge", "质检辩论仲裁 Agent"),
    ):
        info = ma_agents.get(agent_key)
        if isinstance(info, dict):
            sec_val = float(info.get("elapsed_seconds") or 0.0)
            usage_d = info.get("usage") if isinstance(info.get("usage"), dict) else {}
            tok = usage_d.get("total_tokens")
            meta_parts = [f"{sec_val:.2f} s"]
            if isinstance(tok, int):
                meta_parts.append(f"{tok} tokens")
            if info.get("chunk_count"):
                meta_parts.append(f"{info['chunk_count']} 分块")
            if info.get("error_code"):
                meta_parts.append(f"错误码:{info['error_code']}")
            waterfall_rows.append({
                "label": str(info.get("role") or default_label),
                "kind": "大模型 Agent",
                "status": str(info.get("status") or "pending"),
                "seconds": sec_val,
                "meta": " · ".join(meta_parts),
            })

    if isinstance(total_sec, (int, float)) and total_sec > 0 and not any(r["seconds"] > 0 for r in waterfall_rows):
        waterfall_rows.append({
            "label": "规则引擎与报告落盘",
            "kind": "整体管线",
            "status": str(result.get("status") or "success"),
            "seconds": float(total_sec),
            "meta": f"{float(total_sec):.2f} s",
        })

    max_sec = max((r["seconds"] for r in waterfall_rows), default=1.0) or 1.0
    wf_html_rows: list[str] = []
    for r in waterfall_rows:
        pct = max(4.0, min(100.0, (r["seconds"] / max_sec) * 100.0)) if r["seconds"] > 0 else 4.0
        bar_cls = "is-llm" if r["kind"] == "大模型 Agent" else "is-rule"
        if r["status"] in {"failed", "error"}:
            bar_cls += " is-failed"
        wf_html_rows.append(
            '<div class="od-obs-row">'
            f'<div class="od-obs-label"><span>{_esc(r["label"])}</span>{_status_badge(r["status"])}</div>'
            f'<div class="od-obs-bar-track"><div class="od-obs-bar {bar_cls}" style="width:{pct:.1f}%"></div></div>'
            f'<div class="od-obs-val">{_esc(r["meta"])}</div>'
            '</div>'
        )

    timing_chips: list[str] = []
    for label, val in (("规则底座", rule_sec), ("模型调用", llm_sec), ("落盘/其余", other_sec), ("总耗时", total_sec), ("预算上限", budget_sec)):
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            timing_chips.append(f'<span>{label}：<strong>{float(val):.2f} s</strong></span>')

    fallback_reason = str(llm_ma.get("fallback_reason") or result.get("fallback_reason") or "").strip()
    fallback_banner = (
        f'<div class="od-obs-fallback"><strong>降级 / 状态说明：</strong>{_esc(fallback_reason)}</div>'
        if fallback_reason else ""
    )

    # 2. 长合同分块并发深审 & RAG 策略 KPI 卡
    sem_info = ma_agents.get("semantic_risk") if isinstance(ma_agents.get("semantic_risk"), dict) else {}
    chunk_count = sem_info.get("chunk_count") or llm_ma.get("chunk_count")
    covered_clauses = sem_info.get("covered_clauses") or llm_ma.get("covered_clauses")
    coverage_info = llm_ma.get("coverage") if isinstance(llm_ma.get("coverage"), dict) else {}
    if covered_clauses is None:
        covered_clauses = coverage_info.get("covered_clauses")

    chunk_display = f"{int(chunk_count)} 块并发" if isinstance(chunk_count, int) and chunk_count > 1 else ("1 块（常规合同）" if llm_ma and llm_ma.get("status") != "disabled" else "未启用 LLM")
    clause_cov_display = (
        f"{int(covered_clauses)}/{total_clauses}"
        if isinstance(covered_clauses, int) and total_clauses > 0
        else (f"0/{total_clauses}（仅离线规则）" if total_clauses > 0 else "—")
    )

    rag_obs = _collect_rag_observability(result)
    policy_code = rag_obs["rag_policy"]
    policy_label = "主题校准重排（regs + 场景定向）" if policy_code == "topic_calibrated" else "默认向量检索（default）"
    policy_cls = "is-calibrated" if policy_code == "topic_calibrated" else "is-default"

    usage = llm_ma.get("usage") if isinstance(llm_ma.get("usage"), dict) else {}
    calls_text = (
        f"{llm_ma.get('attempted_calls', 0)}/{llm_ma.get('successful_calls', 0)}/"
        f"{llm_ma.get('provider_response_calls', 0)}/{llm_ma.get('external_requests', 0)}"
        if isinstance(llm_ma, dict) and llm_ma and llm_ma.get("status") != "disabled"
        else "0/0/0/0"
    )
    audit = llm_ma.get("guardrail_audit") if isinstance(llm_ma.get("guardrail_audit"), dict) else {}

    rag_sample_html = (
        '<ul class="od-obs-law-list">'
        + "".join(f"<li>{_esc(t)}</li>" for t in rag_obs["sample_titles"])
        + '</ul>'
        if rag_obs["sample_titles"]
        else '<p class="source-note" style="margin:4px 0 0 0;">本次未触发带外部法条引用的条款或未返回独立检索列表。</p>'
    )

    # 3. 确定性护栏拦截明细表
    rejected_items = [x for x in (audit.get("rejected_items") or []) if isinstance(x, dict)]
    stripped_citations = [x for x in (audit.get("stripped_citations") or []) if isinstance(x, dict)]

    if rejected_items:
        rej_rows_list: list[str] = []
        for item in rejected_items:
            raw_cidx = item.get("clause_index")
            c_label = f"条款 {raw_cidx + 1}" if isinstance(raw_cidx, int) and not isinstance(raw_cidx, bool) else "—"
            raw_type = str(item.get("item_type") or "")
            type_label = "语义风险" if raw_type == "semantic_finding" else ("立场改写" if raw_type == "rewrite" else raw_type)
            reason_label = _REJECT_REASON_ZH.get(str(item.get("reason") or ""), str(item.get("reason") or "未通过护栏"))
            rej_rows_list.append(
                "<tr>"
                f"<td>{_esc(type_label)}</td>"
                f"<td>{_esc(c_label)}</td>"
                f"<td>{_esc(item.get('title') or '未命名')}</td>"
                f"<td>{_esc(str(item.get('evidence') or '')[:90])}</td>"
                f"<td>{_esc(reason_label)}</td>"
                "</tr>"
            )
        rej_table_html = (
            '<div class="od-obs-table-wrap"><table class="od-obs-guard-table">'
            '<thead><tr><th>条目类型</th><th>条款位次</th><th>标题</th><th>原摘录片段</th><th>拦截原因</th></tr></thead>'
            f'<tbody>{"".join(rej_rows_list)}</tbody></table></div>'
        )
    else:
        rej_table_html = '<p class="source-note">本次未拦截无原文依据条目（或未运行大模型阶段）。</p>'

    if stripped_citations:
        strip_rows_list: list[str] = []
        for item in stripped_citations:
            raw_cidx = item.get("clause_index")
            c_label = f"条款 {raw_cidx + 1}" if isinstance(raw_cidx, int) and not isinstance(raw_cidx, bool) else "—"
            strip_rows_list.append(
                "<tr>"
                f"<td>{_esc(c_label)}</td>"
                f"<td><code>{_esc(item.get('record_id') or '')}</code></td>"
                f"<td>{_esc(item.get('risk_title') or '未命名')}</td>"
                "</tr>"
            )
        strip_table_html = (
            '<div class="od-obs-table-wrap"><table class="od-obs-guard-table">'
            '<thead><tr><th>条款位次</th><th>被剥离无效法条 ID</th><th>关联语义风险</th></tr></thead>'
            f'<tbody>{"".join(strip_rows_list)}</tbody></table></div>'
        )
    else:
        strip_table_html = '<p class="source-note">本次未出现被剥离的无效法条引用。</p>'

    return (
        '<section class="od-panel od-obs-panel" aria-label="执行可观测性与护栏审计">'
        '<div class="od-obs-head">'
        '<div><h2 style="margin:0;">执行可观测性与护栏拦截明细</h2>'
        '<p class="source-note" style="margin:4px 0 0 0;">透明展示本次审查的分阶段耗时瀑布、长合同并发分块覆盖度、RAG 重排策略与护栏拦截详情。</p></div>'
        f'<span class="od-obs-policy-badge {policy_cls}">RAG 策略：{_esc(policy_label)}</span>'
        '</div>'
        f'{fallback_banner}'
        '<div class="od-obs-kpi-grid">'
        f'<div class="od-obs-kpi"><span class="od-obs-kpi-label">长合同并发分块</span><strong>{_esc(chunk_display)}</strong></div>'
        f'<div class="od-obs-kpi"><span class="od-obs-kpi-label">深审条款覆盖</span><strong>{_esc(clause_cov_display)}</strong></div>'
        f'<div class="od-obs-kpi"><span class="od-obs-kpi-label">调用统计（尝/成/200/外请）</span><strong>{_esc(calls_text)}</strong></div>'
        f'<div class="od-obs-kpi"><span class="od-obs-kpi-label">护栏拦截 / 剥离法条 / 柔化</span><strong>{_esc(audit.get("rejected_count", 0))} / {_esc(audit.get("stripped_citations_count", 0))} / {_esc(audit.get("softened_overreaches_count", 0))}</strong></div>'
        f'<div class="od-obs-kpi"><span class="od-obs-kpi-label">法条库命中（法规/基础法）</span><strong>{_esc(rag_obs["total_unique_laws"])} 条（{_esc(rag_obs["reg_hits"])} / {_esc(rag_obs["law_hits"])}）</strong></div>'
        f'<div class="od-obs-kpi"><span class="od-obs-kpi-label">Token 合计</span><strong>{_esc(usage.get("total_tokens") if usage.get("total_tokens") is not None else "—")}</strong></div>'
        '</div>'
        '<div class="od-obs-section">'
        '<h3>① 分阶段执行耗时瀑布图</h3>'
        + (f'<div class="od-obs-timing-bar">{"".join(timing_chips)}</div>' if timing_chips else '')
        + f'<div class="od-obs-waterfall">{"".join(wf_html_rows)}</div>'
        '</div>'
        '<div class="od-obs-section">'
        '<h3>② RAG 检索命中法条样本（最多前 5 条）</h3>'
        + rag_sample_html
        + '</div>'
        '<div class="od-obs-section">'
        '<h3>③ 确定性护栏拦截与法条剥离明细</h3>'
        '<h4>无原文依据拦截条目</h4>'
        + rej_table_html
        + '<h4 style="margin-top:10px;">无效或编造法条 ID 剥离记录</h4>'
        + strip_table_html
        + '</div>'
        '</section>'
    )
