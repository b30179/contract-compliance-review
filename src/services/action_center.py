"""工作台首页（01-dashboard）待办行动中心聚合与渲染。

面向真实合同审阅与履约台账，生成可直接跳转处置的三类优先级待办队列：
1. 履约即将到期/已逾期（open 状态且在 30 天内到期或已逾期）-> /ui/09-obligation/
2. 待复核高/中风险审查（按时间倒序取最近高/中风险结果）-> /ui/05-report/?review_id=<rid>&tab=finding-review
3. 模板空白或缺失关键条款（含 template_blank 或缺失关键要素）-> /ui/05-report/?review_id=<rid>&tab=drafting
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import html
from typing import Any
from urllib.parse import urlencode

from src.agents.key_terms import MISSING_TERM_LABEL, extract_key_terms


SHANGHAI = timezone(timedelta(hours=8))


def _today(today: date | None = None) -> date:
    """返回北京时间当前日期（支持测试注入 today）。"""
    return today or datetime.now(SHANGHAI).date()


def _parse_date(value: Any) -> date | None:
    """尽力把 YYYY-MM-DD / ISO 字符串解析为 date。"""
    text = str(value or "").strip()
    if not text:
        return None
    for candidate in (text[:10],):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(SHANGHAI).date()
    except ValueError:
        return None


def _review_id_of(item: dict[str, Any]) -> str:
    return str(item.get("review_id") or item.get("id") or "").strip()


def _contract_label(item: dict[str, Any]) -> str:
    return str(
        item.get("filename")
        or item.get("contract_title")
        or _review_id_of(item)
        or "未命名合同"
    ).strip()


def _rule_of(item: dict[str, Any]) -> dict[str, Any]:
    rule = item.get("rule_result")
    return rule if isinstance(rule, dict) else {}


def _findings_of(item: dict[str, Any]) -> list[dict[str, Any]]:
    rule = _rule_of(item)
    comp = rule.get("compliance_result")
    if isinstance(comp, dict) and isinstance(comp.get("findings"), list):
        return comp["findings"]
    if isinstance(rule.get("findings"), list):
        return rule["findings"]
    top = item.get("findings")
    return top if isinstance(top, list) else []


def _dict_summary(item: dict[str, Any], comp: dict[str, Any], rule: dict[str, Any]) -> dict[str, Any]:
    for cand in (item.get("summary"), comp.get("summary"), rule.get("summary")):
        if isinstance(cand, dict):
            return cand
    return {}


def _risk_level(item: dict[str, Any]) -> str:
    findings = _findings_of(item)
    if findings:
        levels = {str(f.get("risk_level") or "").strip() for f in findings}
        for lvl in ("高", "中", "低"):
            if lvl in levels:
                return lvl
    rule = _rule_of(item)
    comp = rule.get("compliance_result") if isinstance(rule.get("compliance_result"), dict) else {}
    summary = _dict_summary(item, comp, rule)
    return str(
        item.get("overall_risk_level")
        or comp.get("overall_risk_level")
        or rule.get("overall_risk_level")
        or summary.get("overall_risk_level")
        or "未判定"
    ).strip()


def _risk_counts(item: dict[str, Any]) -> tuple[int, int]:
    findings = _findings_of(item)
    if findings:
        high = sum(1 for f in findings if str(f.get("risk_level") or "").strip() == "高")
        medium = sum(1 for f in findings if str(f.get("risk_level") or "").strip() == "中")
        return high, medium
    rule = _rule_of(item)
    comp = rule.get("compliance_result") if isinstance(rule.get("compliance_result"), dict) else {}
    summary = _dict_summary(item, comp, rule)
    counts = summary.get("risk_counts") if isinstance(summary.get("risk_counts"), dict) else {}
    high = int(item.get("high_risk_count") if item.get("high_risk_count") is not None else counts.get("高", 0) or 0)
    medium = int(item.get("medium_risk_count") if item.get("medium_risk_count") is not None else counts.get("中", 0) or 0)
    return high, medium


def _has_template_blank(item: dict[str, Any]) -> tuple[bool, int, list[str]]:
    """检查审查结果是否含 template_blank 发现或缺失关键商业要素。"""
    rule = _rule_of(item)
    findings = _findings_of(item)
    blank_count = 0
    for row in findings:
        if str(row.get("rule_id") or "").strip() in {"template_blank", "R-TEMPLATE-BLANK"}:
            blank_count += 1
        elif isinstance(row.get("matched_rules"), list):
            for mr in row["matched_rules"]:
                if isinstance(mr, dict) and str(mr.get("rule_id") or "").strip() in {"template_blank", "R-TEMPLATE-BLANK"}:
                    blank_count += 1
                    break
    tb_raw = item.get("template_blank")
    if isinstance(tb_raw, dict):
        is_tb = bool(tb_raw.get("is_mostly_blank"))
    else:
        is_tb = bool(tb_raw)
    ext_tb = (rule.get("extraction_result") or {}).get("template_blank") if isinstance(rule.get("extraction_result"), dict) else None
    if isinstance(ext_tb, dict) and ext_tb.get("is_mostly_blank") is True:
        is_tb = True
    if is_tb or str(item.get("assessment_status") or "") == "skipped_template_blank":
        blank_count = max(blank_count, 1)
    missing_fields: list[str] = []
    source_text = str(item.get("contract_text") or rule.get("text") or "").strip()
    clauses = item.get("clauses") or rule.get("clauses") or []
    if findings or source_text or clauses or blank_count > 0:
        normalized_payload = item if "rule_result" in item else {
            **item,
            "rule_result": {
                "text": source_text,
                "clauses": clauses,
                "findings": findings,
                "summary": item.get("summary") or {},
            },
        }
        terms = extract_key_terms(normalized_payload, contract_id=str(item.get("contract_id") or item.get("db_contract_id") or ""))
        for key, label in (
            ("party_a", "甲方"),
            ("party_b", "乙方"),
            ("contract_amount", "金额"),
            ("term_or_duration", "期限"),
        ):
            val = str(terms.get(key) or "").strip()
            if not val or val == MISSING_TERM_LABEL or "[待填" in val:
                missing_fields.append(label)
    return bool(blank_count > 0 or missing_fields), blank_count, missing_fields


def build_action_center(
    reviews: list[dict[str, Any]] | None,
    obligations: list[dict[str, Any]] | None,
    *,
    today: date | None = None,
    due_window_days: int = 30,
    limit_per_group: int = 6,
    signoffs: dict[str, dict[str, Any]] | None = None,
    pending_findings: dict[str, list[dict]] | None = None,
) -> dict[str, Any]:
    """聚合工作台三类可执行待办队列。"""
    anchor = _today(today)
    deadline = anchor + timedelta(days=max(1, int(due_window_days)))

    due_items: list[dict[str, Any]] = []
    for row in obligations or []:
        status = str(row.get("status") or "open").strip().lower()
        if status != "open":
            continue
        due_dt = _parse_date(row.get("due_date"))
        if due_dt is None or due_dt > deadline:
            continue
        delta = (due_dt - anchor).days
        is_overdue = delta < 0
        urgency = "已逾期" if is_overdue else (f"今日到期" if delta == 0 else f"剩余 {delta} 天")
        due_items.append(
            {
                "id": str(row.get("id") or ""),
                "contract_id": str(row.get("contract_id") or ""),
                "title": str(row.get("title") or row.get("description") or row.get("content") or "未命名履约义务").strip(),
                "due_date": due_dt.isoformat(),
                "days_delta": delta,
                "overdue": is_overdue,
                "urgency_label": urgency,
                "owner": str(row.get("owner") or "未指定责任人").strip(),
                "action_url": "/ui/09-obligation/?" + urlencode({"obligation_id": row["id"]}) if row.get("id") else "/ui/09-obligation/",
                "action_label": "前往台账处理",
            }
        )
    due_items.sort(key=lambda x: (0 if x["overdue"] else 1, x["days_delta"], x["title"]))

    ordered_reviews = sorted(
        list(reviews or []),
        key=lambda x: str(x.get("created_at_utc") or x.get("created_at") or x.get("updated_at") or ""),
        reverse=True,
    )

    current_reviews = {}
    for rev in ordered_reviews:
        contract_id = rev.get("db_contract_id") or _review_id_of(rev)
        previous = current_reviews.get(contract_id, {})
        if not previous or (rev.get("review_sequence") or 0) > (previous.get("review_sequence") or 0):
            current_reviews[contract_id] = rev
    current_ids = {_review_id_of(rev) for rev in current_reviews.values()}

    risk_items: list[dict[str, Any]] = []
    pending_items: list[dict[str, Any]] = []
    drafting_items: list[dict[str, Any]] = []

    for rev in ordered_reviews:
        rid = _review_id_of(rev)
        if not rid:
            continue
        label = _contract_label(rev)
        level = _risk_level(rev)
        high_c, med_c = _risk_counts(rev)
        created_at = str(rev.get("created_at_utc") or rev.get("created_at") or "")[:19].replace("T", " ")

        pending = (pending_findings or {}).get(rid, []) if rid in current_ids else []
        if level in {"高", "中"} or high_c > 0 or med_c > 0 or pending:
            so = (signoffs or {}).get(rid) or {}
            so_dec = str(so.get("decision") or "pending")
            so_label = str(so.get("decision_label") or "待审批")
            item = {
                    "review_id": rid,
                    "filename": label,
                    "risk_level": level,
                    "high_count": high_c,
                    "medium_count": med_c,
                    "signoff_decision": so_dec,
                    "signoff_label": so_label,
                    "created_at": created_at,
                    "action_url": "/ui/05-report/?" + urlencode({"review_id": rid, "tab": "finding-review"}),
                    "action_label": "查看风险记录",
                }
            risk_items.append(item)
            if pending:
                high = sum(row["risk_level"] == "高" for row in pending)
                pending_items.append({**item, "risk_level": "高" if high else "中",
                                      "high_count": high, "medium_count": len(pending) - high,
                                      "action_url": item["action_url"] + "&" + urlencode({"finding_id": pending[0]["finding_id"]}),
                                      "action_label": "打开待复核条款"})

        if rid not in current_ids:
            continue
        needs_drafting, blank_count, missing_fields = _has_template_blank(rev)
        if needs_drafting:
            reasons: list[str] = []
            if blank_count > 0:
                reasons.append(f"模板待填空白 {blank_count} 处")
            if missing_fields:
                reasons.append("缺失：" + "、".join(missing_fields))
            drafting_items.append(
                {
                    "review_id": rid,
                    "filename": label,
                    "blank_count": blank_count,
                    "missing_fields": missing_fields,
                    "reason_text": "；".join(reasons),
                    "created_at": created_at,
                    "action_url": "/ui/05-report/?" + urlencode({"review_id": rid, "tab": "drafting"}),
                    "action_label": "补全草案/导出",
                }
            )

    due_total = len(due_items)
    risk_total = len(risk_items)
    pending_total = len(pending_items)
    drafting_total = len(drafting_items)

    return {
        "as_of": anchor.isoformat(),
        "due_window_days": int(due_window_days),
        "totals": {
            "due_obligations": due_total,
            "high_medium_reviews": risk_total,
            "pending_reviews": pending_total,
            "template_or_missing": drafting_total,
            "all_actions": due_total + pending_total + drafting_total,
        },
        "groups": {
            "due_obligations": due_items[:limit_per_group],
            "high_medium_reviews": risk_items[:limit_per_group],
            "pending_reviews": pending_items[:limit_per_group],
            "template_or_missing": drafting_items[:limit_per_group],
        },
    }


def render_action_center_html(payload: dict[str, Any]) -> str:
    """将待办行动中心 payload 渲染为工作台三栏卡片 HTML。"""
    totals = payload.get("totals") or {}
    groups = payload.get("groups") or {}
    due_rows = groups.get("due_obligations") or []
    risk_rows = groups.get("high_medium_reviews") or []
    pending_rows = groups.get("pending_reviews") or []
    draft_rows = groups.get("template_or_missing") or []

    def _due_list_html() -> str:
        if not due_rows:
            return '<div class="od-action-empty">30 天内暂无逾期或临期 open 履约义务。</div>'
        items = []
        for row in due_rows:
            badge_cls = "od-action-badge-danger" if row.get("overdue") else "od-action-badge-warn"
            items.append(
                '<li class="od-action-item">'
                f'<div class="od-action-item-main"><span class="od-action-badge {badge_cls}">{html.escape(str(row.get("urgency_label") or ""))}</span>'
                f'<strong>{html.escape(str(row.get("title") or ""))}</strong>'
                f'<span class="od-action-meta">截止 {html.escape(str(row.get("due_date") or ""))} · 责任人：{html.escape(str(row.get("owner") or ""))}</span></div>'
                f'<a class="od-action-link" href="{html.escape(str(row.get("action_url") or "/ui/09-obligation/"))}">{html.escape(str(row.get("action_label") or "处理"))}</a>'
                "</li>"
            )
        return '<ul class="od-action-list">' + "".join(items) + "</ul>"

    def _risk_list_html(rows, empty_message) -> str:
        if not rows:
            return '<div class="od-action-empty">' + html.escape(empty_message) + '</div>'
        items = []
        for row in rows:
            lvl = str(row.get("risk_level") or "未判定")
            badge_cls = "od-action-badge-danger" if lvl == "高" else "od-action-badge-warn"
            so_label = str(row.get("signoff_label") or "")
            so_badge = (
                f' <span class="od-action-badge od-action-badge-info">{html.escape(so_label)}</span>'
                if so_label
                else ""
            )
            items.append(
                '<li class="od-action-item">'
                f'<div class="od-action-item-main"><div><span class="od-action-badge {badge_cls}">{html.escape(lvl)}风险</span>{so_badge}</div>'
                f'<strong>{html.escape(str(row.get("filename") or ""))}</strong>'
                f'<span class="od-action-meta">高 {int(row.get("high_count") or 0)} / 中 {int(row.get("medium_count") or 0)}'
                + (f' · {html.escape(str(row.get("created_at") or ""))}' if row.get("created_at") else "")
                + "</span></div>"
                f'<a class="od-action-link" href="{html.escape(str(row.get("action_url") or "/ui/05-report/"))}">{html.escape(str(row.get("action_label") or "复核"))}</a>'
                "</li>"
            )
        return '<ul class="od-action-list">' + "".join(items) + "</ul>"

    def _draft_list_html() -> str:
        if not draft_rows:
            return '<div class="od-action-empty">近期审查合同暂未检出模板空白或核心商业要素缺失。</div>'
        items = []
        for row in draft_rows:
            items.append(
                '<li class="od-action-item">'
                f'<div class="od-action-item-main"><span class="od-action-badge od-action-badge-info">待补全</span>'
                f'<strong>{html.escape(str(row.get("filename") or ""))}</strong>'
                f'<span class="od-action-meta">{html.escape(str(row.get("reason_text") or ""))}</span></div>'
                f'<a class="od-action-link" href="{html.escape(str(row.get("action_url") or "/ui/05-report/"))}">{html.escape(str(row.get("action_label") or "去补全"))}</a>'
                "</li>"
            )
        return '<ul class="od-action-list">' + "".join(items) + "</ul>"

    return (
        '<div class="od-action-center" data-testid="dashboard-action-center">'
        '<div class="od-action-header">'
        f'<div><h3>今日待办行动中心</h3><p>基于当前台账实时聚合 · 共 <strong>{int(totals.get("all_actions") or 0)}</strong> 项待跟进事项（统计日期 {html.escape(str(payload.get("as_of") or ""))}）</p></div>'
        '<div class="od-action-pills">'
        f'<span class="od-action-pill">临期/逾期义务：{int(totals.get("due_obligations") or 0)}</span>'
        f'<span class="od-action-pill">当前待复核：{int(totals.get("pending_reviews") or 0)}</span>'
        f'<span class="od-action-pill">空白/缺项：{int(totals.get("template_or_missing") or 0)}</span>'
        "</div></div>"
        '<div class="od-action-grid">'
        '<section class="od-action-col"><h4>1. 临期 / 逾期履约义务</h4>' + _due_list_html() + "</section>"
        '<section class="od-action-col"><h4>2. 当前版本待复核</h4>'
        + _risk_list_html(pending_rows, payload.get("pending_message") or "当前版本暂无待复核高、中风险条款。") + "</section>"
        '<section class="od-action-col"><h4>3. 模板空白 / 缺失条款</h4>' + _draft_list_html() + "</section>"
        '</div><details class="od-panel"><summary>风险记录（含历史版本） · '
        + str(int(totals.get("high_medium_reviews") or 0)) + '</summary>'
        + _risk_list_html(risk_rows, "暂无高、中风险记录。") + "</details></div>"
    )
