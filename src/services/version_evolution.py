"""单合同多版本风险演变轨迹计算与安全 HTML/SVG 渲染模块。"""
from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import urlencode

from src.agents.risk_state import review_risk_score_state, risk_score_state_label


def _extract_rule_ids(review: dict[str, Any]) -> list[str]:
    comp = ((review.get("rule_result") or {}).get("compliance_result")) or {}
    ordered: list[str] = []
    seen: set[str] = set()
    for finding in comp.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        for mr in finding.get("matched_rules") or []:
            if not isinstance(mr, dict):
                continue
            rid = str(mr.get("rule_id") or "").strip()
            if rid and rid not in seen:
                seen.add(rid)
                ordered.append(rid)
    return ordered


def _extract_hit_count(review: dict[str, Any]) -> int:
    comp = ((review.get("rule_result") or {}).get("compliance_result")) or {}
    return sum(
        len(f.get("matched_rules") or [])
        for f in (comp.get("findings") or [])
        if isinstance(f, dict)
    )


def build_contract_evolution(contract: dict[str, Any], reviews: list[dict[str, Any]]) -> dict[str, Any]:
    """按时间升序聚合同一合同历次审查，计算相邻版本的分值变化与已化解/新增红线规则。"""
    sorted_reviews = sorted(
        [r for r in (reviews or []) if isinstance(r, dict) and r.get("review_id")],
        key=lambda r: (str(r.get("created_at_utc") or ""), str(r.get("review_id") or "")),
    )

    versions: list[dict[str, Any]] = []
    prev_score: int | None = None
    prev_rules: list[str] | None = None
    prev_rid: str | None = None

    for idx, rev in enumerate(sorted_reviews, 1):
        rid = str(rev.get("review_id") or "")
        risk_state, risk_score = review_risk_score_state(rev)
        numeric_score = int(risk_score) if isinstance(risk_score, (int, float)) and not isinstance(risk_score, bool) else None
        rule_ids = _extract_rule_ids(rev)
        hit_count = _extract_hit_count(rev)
        rule_res = rev.get("rule_result") or {}
        scenario = str(rev.get("scenario") or rule_res.get("scenario") or "未确定")
        rag_policy = str(rev.get("rag_policy") or "default")

        if prev_rules is None:
            resolved_rules: list[str] = []
            introduced_rules: list[str] = list(rule_ids)
            score_delta: int | None = None
            diff_href = None
        else:
            prev_set = set(prev_rules)
            cur_set = set(rule_ids)
            resolved_rules = [r for r in prev_rules if r not in cur_set]
            introduced_rules = [r for r in rule_ids if r not in prev_set]
            score_delta = (numeric_score - prev_score) if (numeric_score is not None and prev_score is not None) else None
            diff_href = "/ui/06-version-diff/?" + urlencode({"left_id": prev_rid, "right_id": rid})

        versions.append({
            "version_index": idx,
            "version_label": f"v{idx}",
            "review_id": rid,
            "filename": str(rev.get("filename") or contract.get("title") or "未命名合同"),
            "created_at_utc": str(rev.get("created_at_utc") or "")[:19].replace("T", " "),
            "scenario": scenario,
            "rag_policy": rag_policy,
            "risk_state": risk_state,
            "risk_state_label": risk_score_state_label(risk_state),
            "risk_score": numeric_score,
            "hit_count": hit_count,
            "rule_ids": rule_ids,
            "score_delta": score_delta,
            "resolved_rules": resolved_rules,
            "introduced_rules": introduced_rules,
            "report_href": f"/ui/05-report/?{urlencode({'review_id': rid})}",
            "diff_href": diff_href,
        })
        prev_score = numeric_score
        prev_rules = rule_ids
        prev_rid = rid

    if len(versions) <= 1:
        overall_trend = "single_version"
    else:
        scored = [v["risk_score"] for v in versions if v["risk_score"] is not None]
        if len(scored) < 2:
            overall_trend = "unscored"
        elif scored[-1] < scored[0]:
            overall_trend = "improved"
        elif scored[-1] > scored[0]:
            overall_trend = "worsened"
        else:
            overall_trend = "unchanged"

    return {
        "contract_id": str(contract.get("id") or ""),
        "contract_title": str(contract.get("title") or "未命名合同"),
        "version_count": len(versions),
        "overall_trend": overall_trend,
        "versions": versions,
    }


_TREND_LABELS = {
    "improved": ("整体风险趋降（规则分改善）", "is-improved"),
    "worsened": ("整体风险上升（需重点复核新增项）", "is-worsened"),
    "unchanged": ("整体风险分值持平（请对比明细）", "is-neutral"),
    "single_version": ("当前仅 1 个版本（上传修订版即可追踪走势）", "is-neutral"),
    "unscored": ("部分版本未打分（暂不计算分值趋势）", "is-neutral"),
}


def render_contract_evolution_html(evolution: dict[str, Any] | None) -> str:
    """将多版本风险演变结果渲染为安全内联 SVG 折线图与逐版本对照时间线。"""
    if not isinstance(evolution, dict) or not evolution.get("versions"):
        return '<p class="source-note">选择一份合同后，将展示该合同历次审查版本的风险分走势与红线消解明细。</p>'

    versions = evolution["versions"]
    trend_code = str(evolution.get("overall_trend") or "single_version")
    trend_text, trend_cls = _TREND_LABELS.get(trend_code, ("多版本对比", "is-neutral"))
    title = str(evolution.get("contract_title") or "合同")

    # 折线图（至少 2 个带真实数字分数的版本）
    scored_pts = [(v["version_label"], v["risk_score"]) for v in versions if isinstance(v.get("risk_score"), int)]
    chart_html = ""
    if len(scored_pts) >= 2:
        width, height = 560, 140
        pad_x, pad_y = 48, 24
        max_score = max(100, max(s for _, s in scored_pts))
        step_x = (width - 2 * pad_x) / max(1, len(scored_pts) - 1)
        coords: list[tuple[float, float, str, int]] = []
        for i, (lbl, sc) in enumerate(scored_pts):
            cx = pad_x + i * step_x
            cy = height - pad_y - (sc / max_score) * (height - 2 * pad_y)
            coords.append((cx, cy, lbl, sc))
        poly_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in coords)
        dots = "".join(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#1d4ed8" stroke="#ffffff" stroke-width="1.5"/>'
            f'<text x="{x:.1f}" y="{max(14.0, y - 9):.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">{sc}</text>'
            f'<text x="{x:.1f}" y="{height - 4}" text-anchor="middle" font-size="11" fill="#475569">{escape(lbl)}</text>'
            for x, y, lbl, sc in coords
        )
        chart_html = (
            '<div class="od-evo-chart-box">'
            f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img" aria-label="合同多版本风险分值走势">'
            f'<line x1="{pad_x}" y1="{height - pad_y}" x2="{width - pad_x}" y2="{height - pad_y}" stroke="#cbd5e1" stroke-width="1"/>'
            f'<polyline fill="none" stroke="#2563eb" stroke-width="2.5" points="{poly_pts}"/>'
            f'{dots}'
            '</svg></div>'
        )
    elif len(versions) == 1:
        chart_html = '<p class="source-note">提示：在「上传审查」页选择「保存为已有合同的新版本」提交修订稿后，即可在此对比多轮红线消减轨迹。</p>'

    cards: list[str] = []
    for v in versions:
        sc_text = f"{v['risk_score']} 分" if isinstance(v.get("risk_score"), int) else str(v.get("risk_state_label") or "未判定")
        delta = v.get("score_delta")
        if isinstance(delta, int):
            if delta < 0:
                delta_html = f'<span class="od-evo-delta is-down">较上版 {delta} 分</span>'
            elif delta > 0:
                delta_html = f'<span class="od-evo-delta is-up">较上版 +{delta} 分</span>'
            else:
                delta_html = '<span class="od-evo-delta is-flat">较上版持平</span>'
        else:
            delta_html = ""

        resolved = v.get("resolved_rules") or []
        introduced = v.get("introduced_rules") or []
        resolved_html = (
            '<div class="od-evo-badges"><span class="od-evo-badge-resolved">已化解红线：'
            + escape("、".join(resolved)) + '</span></div>'
            if resolved else ""
        )
        intro_label = "新增红线" if v["version_index"] > 1 else "初始检出红线"
        intro_html = (
            f'<div class="od-evo-badges"><span class="od-evo-badge-added">{intro_label}：'
            + escape("、".join(introduced)) + '</span></div>'
            if introduced else ""
        )
        actions = f'<a class="btn btn-secondary" href="{escape(v["report_href"])}">查看本版报告</a>'
        if v.get("diff_href"):
            actions += f' <a class="btn btn-primary" href="{escape(v["diff_href"])}">与上一版对比</a>'

        cards.append(
            '<article class="od-evo-card">'
            '<div class="od-evo-card-head">'
            f'<div><strong>{escape(v["version_label"])} · {escape(v["filename"])}</strong> '
            f'<span class="source-note">{escape(v["created_at_utc"] or "—")}</span></div>'
            f'<div class="od-evo-score-row"><strong>{escape(sc_text)}</strong>{delta_html}</div>'
            '</div>'
            f'<div class="od-evo-meta">场景：{escape(v["scenario"])} ｜ 命中规则数：{int(v["hit_count"])} 条 ｜ RAG：{escape(v["rag_policy"])}</div>'
            f'{resolved_html}{intro_html}'
            f'<div class="od-actions" style="margin-top:8px;">{actions}</div>'
            '</article>'
        )

    return (
        '<div class="od-evo-wrap">'
        '<div class="od-evo-head">'
        f'<div><strong>{escape(title)}</strong>（共 {len(versions)} 个审查版本）</div>'
        f'<span class="od-evo-trend {trend_cls}">{escape(trend_text)}</span>'
        '</div>'
        f'{chart_html}'
        f'<div class="od-evo-grid">{"".join(cards)}</div>'
        '</div>'
    )
