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
    """根据激活的角色数量动态生成 6~8 角色 DAG 协作拓扑 SVG。"""
    width = 956 if has_critic else 800
    height = 154

    # 校验中段节点布局：存在自定义红线时上下并列，否则合规与RAG检索居中
    if has_custom_rules:
        compliance_y = 18
        compliance_mid_y = 36
        custom_node = (
            '<line x1="294" y1="27" x2="340" y2="82" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            '<line x1="294" y1="76" x2="340" y2="86" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            + _svg_node(
                "custom_rules",
                "自定义红线",
                'x="344" y="68" width="136" height="36" rx="8" fill="#fdf2f8" stroke="#be185d"',
                'x="412" y="90" text-anchor="middle" font-size="11.5" font-weight="600" fill="#831843"',
            )
            + '<line x1="480" y1="86" x2="522" y2="78" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )
    else:
        compliance_y = 34
        compliance_mid_y = 54
        custom_node = ""

    # 质检反思与聚合报告节点布局
    if has_critic:
        tail_nodes = (
            '<line x1="646" y1="76" x2="684" y2="76" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            '<line x1="480" y1="36" x2="684" y2="68" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#arrow)"/>'
            + _svg_node(
                "critic_auditor",
                "质检反思仲裁",
                'x="688" y="56" width="124" height="40" rx="8" fill="#ecfeff" stroke="#0891b2"',
                'x="750" y="80" text-anchor="middle" font-size="11.5" font-weight="600" fill="#164e63"',
            )
            + '<line x1="812" y1="76" x2="846" y2="76" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            + _svg_node(
                "report_generator",
                "聚合报告",
                'x="850" y="56" width="92" height="40" rx="8" fill="#f8fafc" stroke="#334155"',
                'x="896" y="80" text-anchor="middle" font-size="11.5" font-weight="600" fill="#0f172a"',
            )
        )
    else:
        tail_nodes = (
            '<line x1="646" y1="76" x2="686" y2="76" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
            + _svg_node(
                "report_generator",
                "聚合报告",
                'x="690" y="56" width="96" height="40" rx="8" fill="#f8fafc" stroke="#334155"',
                'x="738" y="80" text-anchor="middle" font-size="11.5" font-weight="600" fill="#0f172a"',
            )
        )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img" aria-label="多 Agent 协作流程图" '
        f'style="display:block;max-width:{width}px;margin:0 auto 12px auto;">'
        '<defs><marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">'
        '<polygon points="0 0, 8 3, 0 6" fill="#64748b"/></marker></defs>'
        '<rect x="10" y="56" width="104" height="40" rx="8" fill="#eff6ff" stroke="#2563eb"/>'
        '<text x="62" y="80" text-anchor="middle" font-size="12" font-weight="600" fill="#1e3a8a">Supervisor</text>'
        '<line x1="114" y1="76" x2="162" y2="27" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        '<line x1="114" y1="76" x2="162" y2="76" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        '<line x1="114" y1="76" x2="162" y2="125" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        + _svg_node(
            "clause_extractor",
            "条款抽取专家",
            'x="166" y="10" width="128" height="34" rx="7" fill="#f0fdfa" stroke="#0d9488"',
            'x="230" y="31" text-anchor="middle" font-size="11.5" fill="#134e4a"',
        )
        + _svg_node(
            "scenario_router",
            "场景路由专家",
            'x="166" y="59" width="128" height="34" rx="7" fill="#f0fdfa" stroke="#0d9488"',
            'x="230" y="80" text-anchor="middle" font-size="11.5" fill="#134e4a"',
        )
        + _svg_node(
            "completeness_auditor",
            "完备性缺失专家",
            'x="166" y="108" width="128" height="34" rx="7" fill="#fffbeb" stroke="#d97706"',
            'x="230" y="129" text-anchor="middle" font-size="11.5" fill="#78350f"',
        )
        + f'<line x1="294" y1="27" x2="340" y2="{compliance_mid_y - 4}" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        f'<line x1="294" y1="76" x2="340" y2="{compliance_mid_y + 4}" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        + _svg_node(
            "compliance_checker",
            "合规与RAG检索",
            f'x="344" y="{compliance_y}" width="136" height="38" rx="8" fill="#fef2f2" stroke="#dc2626"',
            f'x="412" y="{compliance_y + 23}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#7f1d1d"',
        )
        + f'{custom_node}'
        f'<line x1="480" y1="{compliance_mid_y}" x2="522" y2="70" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        '<line x1="294" y1="125" x2="522" y2="84" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow)"/>'
        + _svg_node(
            "stance_auditor",
            "立场对等专家",
            'x="526" y="56" width="120" height="40" rx="8" fill="#f5f3ff" stroke="#7c3aed"',
            'x="586" y="80" text-anchor="middle" font-size="11.5" font-weight="600" fill="#4c1d95"',
        )
        + f'{tail_nodes}'
        '</svg>'
    )


def render_collaboration_topology(result: dict[str, Any] | None) -> str:
    """渲染多 Agent 协作 DAG 拓扑图、分阶段耗时、状态卡片（最多 8 类角色）与交叉印证要点。"""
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
    specialists = raw_specialists[:8]
    cross = collab.get("cross_check") or {}
    advantages = collab.get("advantages") or []

    has_custom_rules = any(
        _is_custom_rules_stage(str(n.get("stage") or ""), str(n.get("role") or ""))
        for n in specialists
    )
    has_critic = any(
        _is_critic_stage(str(n.get("stage") or ""), str(n.get("role") or ""))
        for n in specialists
    )

    cards_html = []
    for idx, node in enumerate(specialists, 1):
        stage = str(node.get("stage") or "")
        card_id = f"collab-card-{stage}" if stage else f"collab-card-stage-{idx}"
        role = str(node.get("role") or stage or f"专家 {idx}")
        status = str(node.get("status") or "")
        elapsed = f"{node['elapsed_ms']} ms" if node.get("elapsed_ms") is not None else "同图内联"
        attempts = f" · 尝试 {node['attempts']} 次" if node.get("attempts") else ""
        cards_html.append(
            f'<article class="od-collab-card" id="{_esc(card_id)}" data-stage="{_esc(stage)}" data-status="{_esc(status)}">'
            '<div class="od-collab-card-head">'
            f'<strong>{idx}. {_esc(role)}</strong>'
            f'{_status_badge(status)}</div>'
            f'<div class="od-collab-card-meta">节点：<code>{_esc(stage)}</code> · {_esc(elapsed)}{_esc(attempts)}</div>'
            f'<div class="od-collab-card-summary">{_esc(node.get("summary"))}</div>'
            '</article>'
        )

    svg = _build_topology_svg(has_custom_rules=has_custom_rules, has_critic=has_critic)
    adv_items = "".join(f"<li>{_esc(item)}</li>" for item in advantages)

    custom_hits = cross.get("custom_rule_hits", cross.get("custom_rules_hits"))
    custom_metric_html = (
        f'<span>｜ 自定义红线：<strong>{_esc(custom_hits)}</strong></span>'
        if custom_hits is not None else ""
    )
    metrics_bar = (
        '<div class="od-collab-metrics">'
        f'<span>编排模式：<strong>{_esc(collab.get("orchestration"))}</strong></span>'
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
            f'<td>{_esc(dim)}</td>'
            f'<td>{_esc(cat)}</td>'
            f'<td>{_esc(target)}{actions_html}</td>'
            f'<td>{_esc(signals)}</td>'
            f'<td>{_esc(verdict)}</td>'
            f'<td>{_esc(action)}</td>'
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
