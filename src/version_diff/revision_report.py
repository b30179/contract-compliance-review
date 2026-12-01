"""二稿谈判成效对比计算及纯离线 HTML / Word (.docx) 导出。"""

from __future__ import annotations

from html import escape
from io import BytesIO
import re
from typing import Any

from docx import Document

from src.agents.completeness_auditor import audit_completeness
from src.agents.compliance_checker import evaluate_rules
from src.agents.scenario import SCENARIO_UNRESOLVED, classify_scenario


DIFF_HTML_CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"

_INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_CHANGE_LABELS = {
    "added": "新增",
    "removed": "删减",
    "modified": "修改",
    "unchanged": "未变",
}
_RULE_DISPLAY_NAMES = {
    "R-OLD-CONTRACT-LAW": "旧《合同法》引用",
    "R-ABSOLUTE-EXEMPTION": "绝对免责条款",
    "R-UNILATERAL-DISCRETION": "单方解释或任意解除权",
    "R-DAILY-PENALTY": "日违约金偏高（>0.1%）",
    "R-TEMPLATE-BLANK": "合同关键字段留白未填",
}


def _format_rule_labels(rule_ids: list[str] | None, empty_text: str = "无") -> str:
    """将内部规则编码翻译为法务可读的中文规则名。"""
    cleaned = [str(item).strip() for item in (rule_ids or []) if str(item).strip()]
    if not cleaned:
        return empty_text
    return "、".join(_RULE_DISPLAY_NAMES.get(rid, rid) for rid in cleaned)


def _clean_xml_text(value: Any) -> str:
    """移除 Word XML 不允许的控制字符，避免生成损坏的 .docx。"""
    return _INVALID_XML_CHARS.sub("", str(value or ""))


def _unique_ordered(items: list[str]) -> list[str]:
    """保持首次出现顺序的字符串去重。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _rebuild_side_text(
    clause_diff: list[dict[str, Any]],
    side_key: str,
    review: dict[str, Any] | None,
) -> str:
    """从 clause_diff 重建单侧合同正文，缺失时回退至审查记录原文。"""
    parts = [
        str(row.get(side_key) or "")
        for row in clause_diff
        if isinstance(row, dict) and str(row.get(side_key) or "").strip()
    ]
    if parts:
        return "\n".join(parts)
    if isinstance(review, dict):
        rule_result = review.get("rule_result") or {}
        if isinstance(rule_result, dict):
            return str(rule_result.get("text") or "")
    return ""


def _extract_rule_signals(
    text: str,
    review: dict[str, Any] | None,
) -> tuple[list[str], int | float | None, str]:
    """提取单侧规则命中 ID 与最高风险权值，返回 (rule_ids, risk_score, source)。"""
    if isinstance(review, dict):
        rule_result = review.get("rule_result")
        if isinstance(rule_result, dict):
            compliance = rule_result.get("compliance_result")
            if isinstance(compliance, dict) and (
                "findings" in compliance or "risk_score" in compliance or compliance.get("status")
            ):
                rule_ids: list[str] = []
                weights: list[int | float] = []
                for finding in compliance.get("findings") or []:
                    if not isinstance(finding, dict):
                        continue
                    for rule in finding.get("matched_rules") or []:
                        if not isinstance(rule, dict):
                            continue
                        rid = str(rule.get("rule_id") or rule.get("id") or "").strip()
                        if rid:
                            rule_ids.append(rid)
                        weight = rule.get("weight")
                        if isinstance(weight, (int, float)) and not isinstance(weight, bool):
                            weights.append(weight)
                raw_score = compliance.get("risk_score")
                if isinstance(raw_score, (int, float)) and not isinstance(raw_score, bool):
                    score: int | float | None = raw_score
                elif "risk_score" in compliance:
                    score = None
                else:
                    score = max(weights) if weights else None
                return _unique_ordered(rule_ids), score, "saved_review"

    matches = evaluate_rules(text) if text.strip() else []
    rule_ids = _unique_ordered([str(m.get("rule_id") or "") for m in matches if isinstance(m, dict)])
    weights = [
        m["weight"]
        for m in matches
        if isinstance(m, dict)
        and isinstance(m.get("weight"), (int, float))
        and not isinstance(m.get("weight"), bool)
    ]
    score = max(weights) if weights else None
    return rule_ids, score, "text_preview"


def _saved_scenario(review: dict[str, Any] | None) -> str:
    """从审查记录提取已保存的场景标签。"""
    if not isinstance(review, dict):
        return ""
    comp = review.get("completeness_result")
    if isinstance(comp, dict):
        val = str(comp.get("scenario") or "").strip()
        if val and val != SCENARIO_UNRESOLVED:
            return val
    rule_result = review.get("rule_result")
    if isinstance(rule_result, dict):
        val = str(rule_result.get("scenario") or "").strip()
        if val and val != SCENARIO_UNRESOLVED:
            return val
    return ""


def _resolve_completeness(
    text: str,
    review: dict[str, Any] | None,
    fallback_scenario: str,
) -> tuple[dict[str, Any], str]:
    """读取已保存的完备性检查结果，或在缺失时执行离线必备条款检查。"""
    if isinstance(review, dict):
        saved = review.get("completeness_result")
        if isinstance(saved, dict) and saved.get("status") not in (None, "skipped", "error"):
            if isinstance(saved.get("items"), list) or isinstance(saved.get("missing_labels"), list):
                scenario = str(saved.get("scenario") or fallback_scenario or "")
                return saved, scenario
    scenario = _saved_scenario(review) or fallback_scenario
    if not scenario and text.strip():
        classified = str((classify_scenario(text) or {}).get("label") or "").strip()
        if classified and classified != SCENARIO_UNRESOLVED:
            scenario = classified
    return audit_completeness(text, scenario), scenario


def _extract_completeness_sets(result: dict[str, Any]) -> tuple[list[str], set[str]]:
    """从完备性检查字典提取 (missing_labels, present_labels)。"""
    items = result.get("items") or []
    missing: list[str] = []
    present: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        if item.get("status") == "missing":
            missing.append(label)
        elif item.get("status") == "present":
            present.add(label)
    if not missing and isinstance(result.get("missing_labels"), list):
        missing = [str(x).strip() for x in result["missing_labels"] if str(x).strip()]
    return _unique_ordered(missing), present


def _extract_stance_high_priority(review: dict[str, Any] | None) -> int | None:
    """提取审查记录中立场分析的直指不利条款数量。"""
    if not isinstance(review, dict):
        return None
    stance_result = review.get("stance_result")
    if not isinstance(stance_result, dict):
        return None
    if stance_result.get("status") == "skipped":
        return None
    count = stance_result.get("high_priority_count")
    if isinstance(count, (int, float)) and not isinstance(count, bool):
        return int(count)
    return None


def _build_summary(
    counts: dict[str, int],
    resolved_rule_ids: list[str],
    new_rule_ids: list[str],
    filled_clauses: list[str],
    still_missing_clauses: list[str],
) -> str:
    """生成简明客观的中文二稿谈判成效总结句。"""
    changed = counts["added"] + counts["removed"] + counts["modified"]
    clauses_part = (
        f"二稿共变动 {changed} 处条款"
        f"（新增 {counts['added']}、删减 {counts['removed']}、修改 {counts['modified']}）"
    )
    effects: list[str] = []
    if resolved_rule_ids:
        effects.append(f"消除 {len(resolved_rule_ids)} 项红线（{_format_rule_labels(resolved_rule_ids)}）")
    else:
        effects.append("未消除既有红线")
    if new_rule_ids:
        effects.append(f"新增 {len(new_rule_ids)} 项红线（{_format_rule_labels(new_rule_ids)}）")
    if filled_clauses:
        effects.append(f"补齐 {len(filled_clauses)} 项必备条款（{'、'.join(filled_clauses)}）")
    else:
        effects.append("未新增补齐必备条款")
    if still_missing_clauses:
        effects.append(f"仍缺 {len(still_missing_clauses)} 项必备条款")
    return f"{clauses_part}；{'，'.join(effects)}。"


def build_revision_impact(
    comparison: dict,
    *,
    left_review: dict | None = None,
    right_review: dict | None = None,
) -> dict:
    """计算二稿相比一稿的红线消除、必备条款补齐与立场风险变化。"""
    comp = comparison if isinstance(comparison, dict) else {}
    raw_counts = comp.get("counts") or {}
    counts = {
        name: int(raw_counts.get(name, 0) or 0)
        for name in ("added", "removed", "modified", "unchanged")
    }
    clause_diff = [row for row in (comp.get("clause_diff") or []) if isinstance(row, dict)]

    left_text = _rebuild_side_text(clause_diff, "left_text", left_review)
    right_text = _rebuild_side_text(clause_diff, "right_text", right_review)

    left_rules, left_score, left_source = _extract_rule_signals(left_text, left_review)
    right_rules, right_score, right_source = _extract_rule_signals(right_text, right_review)
    rule_source = "saved_review" if (left_source == "saved_review" and right_source == "saved_review") else "text_preview"

    left_set = set(left_rules)
    right_set = set(right_rules)
    resolved_rule_ids = [rid for rid in left_rules if rid not in right_set]
    new_rule_ids = [rid for rid in right_rules if rid not in left_set]
    remaining_rule_ids = [rid for rid in right_rules if rid in left_set]

    risk_score_delta: int | float | None = (
        right_score - left_score
        if (left_score is not None and right_score is not None)
        else None
    )

    shared_scenario = _saved_scenario(right_review) or _saved_scenario(left_review)
    if not shared_scenario and right_text.strip():
        candidate = str((classify_scenario(right_text) or {}).get("label") or "").strip()
        if candidate and candidate != SCENARIO_UNRESOLVED:
            shared_scenario = candidate
    if not shared_scenario and left_text.strip():
        candidate = str((classify_scenario(left_text) or {}).get("label") or "").strip()
        if candidate and candidate != SCENARIO_UNRESOLVED:
            shared_scenario = candidate

    left_comp, left_scen = _resolve_completeness(left_text, left_review, shared_scenario)
    right_comp, right_scen = _resolve_completeness(right_text, right_review, shared_scenario)

    left_missing, _ = _extract_completeness_sets(left_comp)
    right_missing, right_present = _extract_completeness_sets(right_comp)
    right_missing_set = set(right_missing)
    if right_present:
        filled_essential_clauses = [label for label in left_missing if label in right_present]
    else:
        filled_essential_clauses = [label for label in left_missing if label not in right_missing_set]
    still_missing_clauses = right_missing

    left_hp = _extract_stance_high_priority(left_review)
    right_hp = _extract_stance_high_priority(right_review)
    stance_direct_risk_delta = (right_hp - left_hp) if (left_hp is not None and right_hp is not None) else None

    summary = _build_summary(
        counts,
        resolved_rule_ids,
        new_rule_ids,
        filled_essential_clauses,
        still_missing_clauses,
    )
    risk_needs_review = comp.get("risk_comparable") is False
    if risk_needs_review:
        summary = "文本差异已生成。两侧审查依据需要核对，风险变化待确认。"
        resolved_rule_ids, new_rule_ids, remaining_rule_ids = [], [], []
        risk_score_delta, stance_direct_risk_delta = None, None

    return {
        "counts": counts,
        "changed_clause_count": counts["added"] + counts["removed"] + counts["modified"],
        "rule_source": rule_source,
        "left_rule_source": left_source,
        "right_rule_source": right_source,
        "left_rule_ids": left_rules,
        "right_rule_ids": right_rules,
        "resolved_rule_ids": resolved_rule_ids,
        "new_rule_ids": new_rule_ids,
        "remaining_rule_ids": remaining_rule_ids,
        "left_risk_score": left_score,
        "right_risk_score": right_score,
        "risk_score_delta": risk_score_delta,
        "risk_needs_review": risk_needs_review,
        "scenario": right_scen or left_scen or shared_scenario or "通用",
        "filled_essential_clauses": filled_essential_clauses,
        "still_missing_clauses": still_missing_clauses,
        "left_missing_clauses": left_missing,
        "stance_direct_risk_delta": stance_direct_risk_delta,
        "summary": summary,
    }


def _esc(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _format_list(items: list[str] | None, empty_text: str = "无") -> str:
    cleaned = [str(item) for item in (items or []) if str(item).strip()]
    return "、".join(cleaned) if cleaned else empty_text


def _format_delta(value: int | float | None) -> str:
    if value is None:
        return "暂无双侧基准（未计算差值）"
    if value > 0:
        return f"+{value}"
    return str(value)


def render_revision_impact_html(impact: dict) -> str:
    """渲染二稿谈判成效对比卡片（纯离线 HTML 片段，所有文本转义）。"""
    data = impact if isinstance(impact, dict) else {}
    counts = data.get("counts") or {}
    added = int(counts.get("added", 0) or 0)
    removed = int(counts.get("removed", 0) or 0)
    modified = int(counts.get("modified", 0) or 0)
    unchanged = int(counts.get("unchanged", 0) or 0)

    rule_source = str(data.get("rule_source") or "text_preview")
    source_label = "已保存审查记录" if rule_source == "saved_review" else "即时文本规则预览"
    left_score = data.get("left_risk_score")
    right_score = data.get("right_risk_score")
    remaining_rules = data.get("remaining_rule_ids") or []
    delta_val = data.get("risk_score_delta")
    if data.get("risk_needs_review"):
        score_text = "待核对"
    elif left_score is not None and right_score is not None:
        score_text = f"{left_score} → {right_score}（变化：{_format_delta(delta_val)}）"
    elif left_score is not None and right_score is None and not remaining_rules:
        score_text = f"{left_score} → 无红线命中（原红线已消除）"
    elif left_score is None and right_score is None:
        score_text = "双侧均未命中固定红线"
    else:
        score_text = (
            f"{left_score if left_score is not None else '未命中固定红线'} → "
            f"{right_score if right_score is not None else '未命中固定红线'}"
        )
    raw_stance_delta = data.get("stance_direct_risk_delta")
    stance_delta = "暂无双侧立场基准" if raw_stance_delta is None else _format_delta(raw_stance_delta)
    scenario = str(data.get("scenario") or "通用")
    summary = str(data.get("summary") or "暂无二稿成效摘要。")
    resolved_rules_text = "待核对" if data.get("risk_needs_review") else _format_rule_labels(data.get("resolved_rule_ids"))
    new_rules_text = "待核对" if data.get("risk_needs_review") else _format_rule_labels(data.get("new_rule_ids"))
    remaining_rules_text = "待核对" if data.get("risk_needs_review") else _format_rule_labels(data.get("remaining_rule_ids"))

    return (
        '<section class="od-revision-impact">'
        '<h2>二稿谈判成效对比</h2>'
        f'<p class="od-impact-summary">{_esc(summary)}</p>'
        '<div class="od-impact-stats">'
        f'<span class="od-stat-chip">新增 {added}</span>'
        f'<span class="od-stat-chip">删减 {removed}</span>'
        f'<span class="od-stat-chip">修改 {modified}</span>'
        f'<span class="od-stat-chip">未变 {unchanged}</span>'
        f'<span class="od-stat-chip">依据：{_esc(source_label)}</span>'
        f'<span class="od-stat-chip">场景：{_esc(scenario)}</span>'
        '</div>'
        '<dl class="od-impact-grid">'
        '<div><dt>已消除红线规则</dt>'
        f'<dd class="od-good">{_esc(resolved_rules_text)}</dd></div>'
        '<div><dt>新版新增红线规则</dt>'
        f'<dd class="od-warn">{_esc(new_rules_text)}</dd></div>'
        '<div><dt>仍留存红线规则</dt>'
        f'<dd>{_esc(remaining_rules_text)}</dd></div>'
        '<div><dt>规则风险最高权值变化</dt>'
        f'<dd>{_esc(score_text)}</dd></div>'
        '<div><dt>已补齐必备条款</dt>'
        f'<dd class="od-good">{_esc(_format_list(data.get("filled_essential_clauses")))}</dd></div>'
        '<div><dt>新版仍缺失必备条款</dt>'
        f'<dd class="od-warn">{_esc(_format_list(data.get("still_missing_clauses")))}</dd></div>'
        '<div><dt>立场直指不利条款差值</dt>'
        f'<dd>{_esc(stance_delta)}</dd></div>'
        '</dl>'
        '</section>'
    )


def render_diff_html(comparison: dict, impact: dict | None = None) -> str:
    """生成可断网独立打开的 HTML5 版本对比与二稿谈判成效报告。"""
    comp = comparison if isinstance(comparison, dict) else {}
    resolved_impact = impact if isinstance(impact, dict) else build_revision_impact(comp)
    left_meta = comp.get("left") or {}
    right_meta = comp.get("right") or {}
    left_label = str(left_meta.get("label") or "一稿（左侧）")
    right_label = str(right_meta.get("label") or "二稿（右侧）")
    scope = str(comp.get("comparison_scope") or "extracted_text")
    warnings = [str(w) for w in (comp.get("warnings") or []) if str(w).strip()]

    rows_html: list[str] = []
    for idx, row in enumerate(comp.get("clause_diff") or [], 1):
        if not isinstance(row, dict):
            continue
        raw_change = str(row.get("change") or "unchanged")
        change_label = _CHANGE_LABELS.get(raw_change, raw_change)
        if row.get("formatting_only") and raw_change == "modified":
            change_label = "修改（仅空白/格式差异）"
        if row.get("alignment_needs_review"):
            change_label += " · 对齐待核对"
        left_cell = str(row.get("left_text") or "")
        right_cell = str(row.get("right_text") or "")
        risk_cell = str(row.get("risk_change") or "暂无双侧同来源审查依据")
        rows_html.append(
            f'<tr class="od-row-{_esc(raw_change)}">'
            f'<td>{idx}</td>'
            f'<td><span class="od-badge od-badge-{_esc(raw_change)}">{_esc(change_label)}</span></td>'
            f'<td class="od-text-cell">{_esc(left_cell)}</td>'
            f'<td class="od-text-cell">{_esc(right_cell)}</td>'
            f'<td>{_esc(risk_cell)}</td>'
            '</tr>'
        )
    table_body = "".join(rows_html) or '<tr><td colspan="5">暂无条款差异数据。</td></tr>'
    warnings_html = (
        '<ul class="od-warnings">' + "".join(f"<li>{_esc(w)}</li>" for w in warnings) + "</ul>"
        if warnings else ""
    )

    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{DIFF_HTML_CSP}">
<title>合同版本对比与二稿谈判成效报告 · {_esc(left_label)} vs {_esc(right_label)}</title>
<style>
  body {{ margin: 0; background: #f4f6fa; color: #162236; font: 15px/1.6 system-ui, "Microsoft YaHei", sans-serif; }}
  main {{ max-width: 1180px; margin: 0 auto; padding: 24px; }}
  h1 {{ margin: 0 0 8px; color: #1e3a8a; font-size: 24px; }}
  h2 {{ margin: 0 0 12px; color: #1e3a8a; font-size: 18px; }}
  .od-meta-box, .od-revision-impact, .od-diff-section {{
    background: #fff; border: 1px solid #d5deea; border-radius: 8px; padding: 16px 20px; margin-bottom: 16px;
  }}
  .od-meta-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin: 8px 0; }}
  .od-impact-summary {{ margin: 0 0 12px; font-weight: 600; color: #0f172a; }}
  .od-impact-stats {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
  .od-stat-chip {{ background: #eef2ff; color: #1e3a8a; padding: 3px 10px; border-radius: 999px; font-size: 13px; }}
  .od-impact-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px 16px; margin: 0; }}
  .od-impact-grid dt {{ font-size: 12px; color: #475569; margin-bottom: 2px; }}
  .od-impact-grid dd {{ margin: 0; font-weight: 500; overflow-wrap: anywhere; }}
  .od-good {{ color: #15803d; }}
  .od-warn {{ color: #b45309; }}
  .od-warnings {{ margin: 8px 0 0; padding-left: 20px; color: #475569; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 14px; }}
  th, td {{ border: 1px solid #d5deea; padding: 8px 10px; vertical-align: top; text-align: left; overflow-wrap: anywhere; }}
  th {{ background: #f1f5f9; color: #0f172a; }}
  .od-text-cell {{ white-space: pre-wrap; }}
  .od-badge {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 600; }}
  .od-badge-added {{ background: #dcfce7; color: #166534; }}
  .od-badge-removed {{ background: #fee2e2; color: #991b1b; }}
  .od-badge-modified {{ background: #fef3c7; color: #92400e; }}
  .od-badge-unchanged {{ background: #e2e8f0; color: #334155; }}
  @media print {{ body {{ background: #fff; }} .od-meta-box, .od-revision-impact, .od-diff-section {{ break-inside: avoid; }} }}
</style>
</head>
<body>
<main>
  <h1>合同版本对比与二稿谈判成效报告</h1>
  <section class="od-meta-box">
    <div class="od-meta-grid">
      <div><strong>左侧（基线/一稿）：</strong>{_esc(left_label)}（条款 {int(left_meta.get("clause_count") or 0)} 条 / 字符 {int(left_meta.get("character_count") or 0)}）</div>
      <div><strong>右侧（对照/二稿）：</strong>{_esc(right_label)}（条款 {int(right_meta.get("clause_count") or 0)} 条 / 字符 {int(right_meta.get("character_count") or 0)}）</div>
    </div>
    <div><small>比较口径：{_esc(scope)}</small></div>
    {warnings_html}
  </section>
  {render_revision_impact_html(resolved_impact)}
  <section class="od-diff-section">
    <h2>逐条对比对照表</h2>
    <table>
      <thead>
        <tr>
          <th style="width: 6%;">序号</th>
          <th style="width: 12%;">变更状态</th>
          <th style="width: 34%;">左侧原文</th>
          <th style="width: 34%;">右侧原文</th>
          <th style="width: 14%;">风险变化</th>
        </tr>
      </thead>
      <tbody>{table_body}</tbody>
    </table>
  </section>
</main>
</body>
</html>'''


def build_diff_docx(comparison: dict, impact: dict | None = None) -> bytes:
    """使用 python-docx 生成规范的合同版本对比与二稿谈判成效 .docx 字节流。"""
    comp = comparison if isinstance(comparison, dict) else {}
    resolved_impact = impact if isinstance(impact, dict) else build_revision_impact(comp)
    left_meta = comp.get("left") or {}
    right_meta = comp.get("right") or {}
    counts = resolved_impact.get("counts") or {}

    doc = Document()
    doc.add_heading("合同版本对比与二稿谈判成效报告", level=1)

    doc.add_paragraph(
        _clean_xml_text(
            f"左侧版本：{left_meta.get('label') or '一稿（左侧）'} "
            f"（条款 {int(left_meta.get('clause_count') or 0)} 条，"
            f"字符 {int(left_meta.get('character_count') or 0)}，"
            f"SHA-256：{str(left_meta.get('text_sha256') or '未提供')[:16]}）"
        )
    )
    doc.add_paragraph(
        _clean_xml_text(
            f"右侧版本：{right_meta.get('label') or '二稿（右侧）'} "
            f"（条款 {int(right_meta.get('clause_count') or 0)} 条，"
            f"字符 {int(right_meta.get('character_count') or 0)}，"
            f"SHA-256：{str(right_meta.get('text_sha256') or '未提供')[:16]}）"
        )
    )
    doc.add_paragraph(
        _clean_xml_text(f"比较口径：{comp.get('comparison_scope') or 'extracted_text'}")
    )
    warnings = [str(w).strip() for w in (comp.get("warnings") or []) if str(w).strip()]
    for w_text in warnings:
        doc.add_paragraph(_clean_xml_text(f"核对提示：{w_text}"))

    doc.add_heading("二稿谈判成效汇总", level=2)
    doc.add_paragraph(_clean_xml_text(resolved_impact.get("summary") or "暂无摘要。"))

    risk_needs_review = bool(resolved_impact.get("risk_needs_review"))
    score_cell = (
        "待核对"
        if risk_needs_review
        else (
            f"{resolved_impact.get('left_risk_score') if resolved_impact.get('left_risk_score') is not None else '未判定'} → "
            f"{resolved_impact.get('right_risk_score') if resolved_impact.get('right_risk_score') is not None else '未判定'} "
            f"（变化：{_format_delta(resolved_impact.get('risk_score_delta'))}）"
        )
    )
    summary_rows = [
        (
            "条款变动统计",
            f"新增 {int(counts.get('added', 0) or 0)} / 删减 {int(counts.get('removed', 0) or 0)} / "
            f"修改 {int(counts.get('modified', 0) or 0)} / 未变 {int(counts.get('unchanged', 0) or 0)}",
        ),
        ("规则信号来源", "已保存审查记录" if resolved_impact.get("rule_source") == "saved_review" else "即时文本规则预览"),
        ("已消除红线规则", "待核对" if risk_needs_review else _format_rule_labels(resolved_impact.get("resolved_rule_ids"))),
        ("新版新增红线规则", "待核对" if risk_needs_review else _format_rule_labels(resolved_impact.get("new_rule_ids"))),
        ("仍留存红线规则", "待核对" if risk_needs_review else _format_rule_labels(resolved_impact.get("remaining_rule_ids"))),
        ("规则风险权值变化", score_cell),
        ("业务场景", str(resolved_impact.get("scenario") or "通用")),
        ("已补齐必备条款", _format_list(resolved_impact.get("filled_essential_clauses"))),
        ("新版仍缺失必备条款", _format_list(resolved_impact.get("still_missing_clauses"))),
        ("立场直指不利条款差值", "待核对" if risk_needs_review else _format_delta(resolved_impact.get("stance_direct_risk_delta"))),
    ]
    summary_table = doc.add_table(rows=1, cols=2)
    summary_table.style = "Table Grid"
    summary_table.rows[0].cells[0].text = "评估维度"
    summary_table.rows[0].cells[1].text = "对比结果"
    for key, value in summary_rows:
        row_cells = summary_table.add_row().cells
        row_cells[0].text = _clean_xml_text(key)
        row_cells[1].text = _clean_xml_text(value)

    doc.add_heading("逐条差异对照", level=2)
    diff_table = doc.add_table(rows=1, cols=4)
    diff_table.style = "Table Grid"
    for col_idx, header in enumerate(("变更状态", "左侧原文", "右侧原文", "风险变化")):
        diff_table.rows[0].cells[col_idx].text = header

    clause_diff = [row for row in (comp.get("clause_diff") or []) if isinstance(row, dict)]
    if not clause_diff:
        row_cells = diff_table.add_row().cells
        row_cells[0].text = "无"
        row_cells[1].text = "暂无条款差异数据。"
        row_cells[2].text = ""
        row_cells[3].text = ""
    else:
        for row in clause_diff:
            raw_change = str(row.get("change") or "unchanged")
            change_label = _CHANGE_LABELS.get(raw_change, raw_change)
            if row.get("formatting_only") and raw_change == "modified":
                change_label = "修改（仅空白/格式差异）"
            if row.get("alignment_needs_review"):
                change_label += " · 对齐待核对"
            row_cells = diff_table.add_row().cells
            row_cells[0].text = _clean_xml_text(change_label)
            row_cells[1].text = _clean_xml_text(row.get("left_text") or "")
            row_cells[2].text = _clean_xml_text(row.get("right_text") or "")
            row_cells[3].text = _clean_xml_text(row.get("risk_change") or "暂无双侧同来源审查依据")

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
