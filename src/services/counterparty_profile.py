"""统计洞察热点规则下钻与相对方（甲方/乙方）历史风险画像。

纯离线基于已落库的 reviews / obligations 聚合统计：
- `build_hot_rules_drilldown`: 按 rule_id 汇总触发次数、受影响合同数、最新审查跳转链接；
- `build_counterparty_profiles`: 通过 `extract_key_terms` 提取相对方名称并归一化，
  统计合同数、高风险合同数/高风险率、高频规则、未关闭履约义务数，支持名称检索。
"""

from __future__ import annotations

from collections import Counter, defaultdict
import html
import re
from typing import Any

from src.agents.key_terms import MISSING_TERM_LABEL, extract_key_terms
from src.services.action_center import _parse_date


_CORP_SUFFIX_RE = re.compile(r"[\s()（）\[\]【】·\-—_,，。.;；]+")


def normalize_party_name(name: Any) -> str:
    """规范化相对方主体名称以便同名聚合并跳过缺失占位值。"""
    text = str(name or "").strip()
    if not text or text == MISSING_TERM_LABEL or text in {"未知", "未见", "-", "--"}:
        return ""
    cleaned = _CORP_SUFFIX_RE.sub("", text).lower()
    return cleaned


def _filter_reviews_by_date(
    reviews: list[dict[str, Any]] | None,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict[str, Any]]:
    start = _parse_date(start_date)
    end = _parse_date(end_date)
    if start is None and end is None:
        return list(reviews or [])
    kept: list[dict[str, Any]] = []
    for item in reviews or []:
        rule = item.get("rule_result") if isinstance(item.get("rule_result"), dict) else {}
        dt = _parse_date(
            item.get("created_at_utc")
            or item.get("created_at")
            or item.get("updated_at")
            or rule.get("review_date")
        )
        if dt is None:
            continue
        if start and dt < start:
            continue
        if end and dt > end:
            continue
        kept.append(item)
    return kept


def _review_id(item: dict[str, Any]) -> str:
    return str(item.get("review_id") or item.get("id") or "").strip()


def _review_title(item: dict[str, Any]) -> str:
    return str(item.get("filename") or item.get("contract_title") or _review_id(item) or "未命名合同").strip()


def _rule_of(item: dict[str, Any]) -> dict[str, Any]:
    rule = item.get("rule_result")
    return rule if isinstance(rule, dict) else {}


def _findings_of(item: dict[str, Any]) -> list[dict[str, Any]]:
    rule = _rule_of(item)
    comp = rule.get("compliance_result")
    if isinstance(comp, dict) and isinstance(comp.get("findings"), list):
        return list(comp["findings"])
    if isinstance(rule.get("findings"), list):
        return list(rule["findings"])
    top = item.get("findings")
    return list(top) if isinstance(top, list) else []


def _risk_level(item: dict[str, Any]) -> str:
    findings = _findings_of(item)
    if findings:
        levels = {str(f.get("risk_level") or "").strip() for f in findings}
        for lvl in ("高", "中", "低"):
            if lvl in levels:
                return lvl
    rule = _rule_of(item)
    comp = rule.get("compliance_result") if isinstance(rule.get("compliance_result"), dict) else {}
    summary = next(
        (cand for cand in (item.get("summary"), comp.get("summary"), rule.get("summary")) if isinstance(cand, dict)),
        {},
    )
    return str(
        item.get("overall_risk_level")
        or comp.get("overall_risk_level")
        or rule.get("overall_risk_level")
        or summary.get("overall_risk_level")
        or "未判定"
    ).strip()


def _iter_rule_hits(finding: dict[str, Any]) -> list[dict[str, Any]]:
    """同时兼容真实 finding['matched_rules'] 列表与测试扁平 rule_id 字段。"""
    matched = finding.get("matched_rules")
    if isinstance(matched, list) and matched:
        hits: list[dict[str, Any]] = []
        for m in matched:
            if not isinstance(m, dict):
                continue
            rid = str(m.get("rule_id") or "").strip()
            rname = str(m.get("rule_name") or m.get("description") or rid).strip()
            rlvl = str(m.get("risk_level") or finding.get("risk_level") or "").strip()
            if rid or rname:
                hits.append({"rule_id": rid or rname, "rule_name": rname, "risk_level": rlvl})
        if hits:
            return hits
    rid = str(finding.get("rule_id") or "").strip()
    rname = str(finding.get("rule_name") or finding.get("description") or rid).strip()
    rlvl = str(finding.get("risk_level") or "").strip()
    if rid or rname:
        return [{"rule_id": rid or rname, "rule_name": rname, "risk_level": rlvl}]
    return []


def build_hot_rules_drilldown(
    reviews: list[dict[str, Any]] | None,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """生成热点触发规则下钻清单，附带受影响合同与报告直达链接。"""
    filtered = sorted(
        _filter_reviews_by_date(reviews, start_date=start_date, end_date=end_date),
        key=lambda r: str(r.get("created_at_utc") or r.get("created_at") or ""),
        reverse=True,
    )
    bucket: dict[str, dict[str, Any]] = {}
    for rev in filtered:
        rid = _review_id(rev)
        cname = _review_title(rev)
        for finding in _findings_of(rev):
            for hit in _iter_rule_hits(finding):
                rule_id = hit["rule_id"]
                if not rule_id:
                    continue
                entry = bucket.setdefault(
                    rule_id,
                    {
                        "rule_id": rule_id,
                        "rule_name": hit["rule_name"] or rule_id,
                        "hit_count": 0,
                        "high_hits": 0,
                        "medium_hits": 0,
                        "contract_ids": set(),
                        "sample_reviews": [],
                        "_seen_rids": set(),
                    },
                )
                entry["hit_count"] += 1
                lvl = hit["risk_level"]
                if lvl == "高":
                    entry["high_hits"] += 1
                elif lvl == "中":
                    entry["medium_hits"] += 1
                contract_key = str(rev.get("contract_id") or rid or cname)
                if contract_key:
                    entry["contract_ids"].add(contract_key)
                if rid and rid not in entry["_seen_rids"] and len(entry["sample_reviews"]) < 3:
                    entry["_seen_rids"].add(rid)
                    entry["sample_reviews"].append(
                        {
                            "review_id": rid,
                            "filename": cname,
                            "url": f"/ui/05-report/?review_id={rid}&tab=finding-review",
                        }
                    )

    rows = []
    for entry in bucket.values():
        rows.append(
            {
                "rule_id": entry["rule_id"],
                "rule_name": entry["rule_name"],
                "hit_count": entry["hit_count"],
                "high_hits": entry["high_hits"],
                "medium_hits": entry["medium_hits"],
                "contract_count": len(entry["contract_ids"]),
                "sample_reviews": entry["sample_reviews"],
            }
        )
    rows.sort(key=lambda r: (-r["hit_count"], -r["high_hits"], r["rule_id"]))
    return rows[: max(1, int(limit))]


def render_hot_rules_html(rows: list[dict[str, Any]], *, start_date: str | None = None, end_date: str | None = None) -> str:
    """渲染热点规则下钻表。"""
    period = (
        f"{html.escape(start_date or '不限')} ~ {html.escape(end_date or '不限')}"
        if (start_date or end_date)
        else "全部历史时段"
    )
    if not rows:
        return (
            '<div class="od-hot-rules-box" data-testid="analytics-hot-rules">'
            f'<div class="od-panel-head"><h3>热点规则命中下钻</h3><span>统计范围：{period}</span></div>'
            '<div class="od-action-empty">当前筛选范围内暂无命中规则记录。</div></div>'
        )
    trs = []
    for row in rows:
        links = " ".join(
            f'<a class="od-inline-link" href="{html.escape(str(s.get("url") or "/ui/05-report/"))}">{html.escape(str(s.get("filename") or ""))}</a>'
            for s in (row.get("sample_reviews") or [])
        ) or "-"
        trs.append(
            "<tr>"
            f'<td><code>{html.escape(str(row.get("rule_id") or ""))}</code></td>'
            f'<td>{html.escape(str(row.get("rule_name") or ""))}</td>'
            f'<td><strong>{int(row.get("hit_count") or 0)}</strong></td>'
            f'<td>{int(row.get("high_hits") or 0)} / {int(row.get("medium_hits") or 0)}</td>'
            f'<td>{int(row.get("contract_count") or 0)}</td>'
            f'<td>{links}</td>'
            "</tr>"
        )
    return (
        '<div class="od-hot-rules-box" data-testid="analytics-hot-rules">'
        f'<div class="od-panel-head"><h3>热点规则命中下钻</h3><span>统计范围：{period} · 点击合同直达报告</span></div>'
        '<div class="od-table-wrap"><table class="od-table">'
        '<thead><tr><th>规则 ID</th><th>规则名称</th><th>命中次数</th><th>高 / 中</th><th>涉及合同</th><th>代表性报告</th></tr></thead>'
        f'<tbody>{"".join(trs)}</tbody>'
        "</table></div></div>"
    )


def build_counterparty_profiles(
    reviews: list[dict[str, Any]] | None,
    obligations: list[dict[str, Any]] | None = None,
    *,
    query: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """按相对方（甲方/乙方）聚合历史履约与合规风险画像。"""
    filtered = sorted(
        _filter_reviews_by_date(reviews, start_date=start_date, end_date=end_date),
        key=lambda r: str(r.get("created_at_utc") or r.get("created_at") or ""),
        reverse=True,
    )

    open_ob_by_contract: dict[str, int] = Counter()
    for ob in obligations or []:
        if str(ob.get("status") or "open").strip().lower() == "open":
            cid = str(ob.get("contract_id") or "").strip()
            if cid:
                open_ob_by_contract[cid] += 1

    buckets: dict[str, dict[str, Any]] = {}
    for rev in filtered:
        rid = _review_id(rev)
        cid = str(rev.get("contract_id") or rev.get("db_contract_id") or "").strip()
        normalized_payload = rev if "rule_result" in rev else {
            **rev,
            "rule_result": {
                "text": str(rev.get("contract_text") or rev.get("text") or ""),
                "clauses": rev.get("clauses") or [],
                "findings": _findings_of(rev),
                "summary": rev.get("summary") or {},
            },
        }
        terms = extract_key_terms(normalized_payload, contract_id=cid)
        parties: list[tuple[str, str]] = []
        seen_norm: set[str] = set()
        for role_key, role_label in (("party_a", "甲方"), ("party_b", "乙方")):
            raw_name = str(terms.get(role_key) or "").strip()
            norm = normalize_party_name(raw_name)
            if not norm or norm in seen_norm:
                continue
            seen_norm.add(norm)
            parties.append((norm, raw_name))

        if not parties:
            continue

        lvl = _risk_level(rev)
        finding_rules = [
            hit["rule_name"] or hit["rule_id"]
            for f in _findings_of(rev)
            for hit in _iter_rule_hits(f)
        ]

        for norm, display in parties:
            entry = buckets.setdefault(
                norm,
                {
                    "normalized_name": norm,
                    "display_name": display,
                    "review_ids": set(),
                    "contract_ids": set(),
                    "high_risk_reviews": 0,
                    "medium_risk_reviews": 0,
                    "rule_counter": Counter(),
                    "latest_review_id": rid,
                    "latest_filename": _review_title(rev),
                    "latest_created_at": str(rev.get("created_at_utc") or rev.get("created_at") or "")[:10],
                },
            )
            if len(display) > len(entry["display_name"]):
                entry["display_name"] = display
            if rid and rid not in entry["review_ids"]:
                entry["review_ids"].add(rid)
                if lvl == "高":
                    entry["high_risk_reviews"] += 1
                elif lvl == "中":
                    entry["medium_risk_reviews"] += 1
            if cid:
                entry["contract_ids"].add(cid)
            for rn in finding_rules:
                entry["rule_counter"][rn] += 1

    needle = normalize_party_name(query) or str(query or "").strip().lower()
    items: list[dict[str, Any]] = []
    for entry in buckets.values():
        if needle:
            if needle not in entry["normalized_name"] and needle not in entry["display_name"].lower():
                continue
        review_count = len(entry["review_ids"])
        high_count = entry["high_risk_reviews"]
        high_rate = round(high_count / review_count, 4) if review_count else 0.0
        open_obs = sum(open_ob_by_contract.get(cid, 0) for cid in entry["contract_ids"])
        top_rules = [
            {"rule": name, "count": cnt}
            for name, cnt in entry["rule_counter"].most_common(3)
        ]
        items.append(
            {
                "party_name": entry["display_name"],
                "contract_count": max(len(entry["contract_ids"]), review_count),
                "review_count": review_count,
                "high_risk_count": high_count,
                "medium_risk_count": entry["medium_risk_reviews"],
                "high_risk_rate": high_rate,
                "open_obligations": open_obs,
                "top_rules": top_rules,
                "latest_review_id": entry["latest_review_id"],
                "latest_filename": entry["latest_filename"],
                "latest_created_at": entry["latest_created_at"],
                "latest_report_url": (
                    f"/ui/05-report/?review_id={entry['latest_review_id']}"
                    if entry["latest_review_id"]
                    else "/ui/05-report/"
                ),
            }
        )

    items.sort(key=lambda x: (-x["high_risk_count"], -x["review_count"], x["party_name"]))
    return {
        "total": len(items),
        "query": str(query or "").strip(),
        "items": items[: max(1, int(limit))],
    }


def render_counterparty_profiles_html(payload: dict[str, Any]) -> str:
    """渲染相对方风险画像卡片列表。"""
    items = payload.get("items") or []
    query = str(payload.get("query") or "").strip()
    header_note = f'匹配“{html.escape(query)}” · ' if query else ""
    if not items:
        return (
            '<div class="od-cp-section" data-testid="analytics-counterparties">'
            f'<div class="od-panel-head"><h3>相对方风险画像</h3><span>{header_note}共 0 家主体</span></div>'
            '<div class="od-action-empty">暂无匹配的相对方历史合同数据（请先完成带甲乙方主体的合同审查）。</div></div>'
        )
    cards = []
    for item in items:
        rate_pct = int(round(float(item.get("high_risk_rate") or 0.0) * 100))
        badge_cls = "od-action-badge-danger" if rate_pct >= 50 else ("od-action-badge-warn" if rate_pct > 0 else "od-action-badge-info")
        top_rules_html = "、".join(
            f'{html.escape(str(r.get("rule") or ""))}({int(r.get("count") or 0)})'
            for r in (item.get("top_rules") or [])
        ) or "暂无命中"
        cards.append(
            '<article class="od-cp-card">'
            '<div class="od-cp-head">'
            f'<h4>{html.escape(str(item.get("party_name") or ""))}</h4>'
            f'<span class="od-action-badge {badge_cls}">高风险率 {rate_pct}%</span>'
            '</div>'
            '<div class="od-cp-metrics">'
            f'<span>合作/审查：{int(item.get("contract_count") or 0)} 份（{int(item.get("review_count") or 0)} 次审查）</span>'
            f'<span>高风险：{int(item.get("high_risk_count") or 0)} 次</span>'
            f'<span>未关闭义务：{int(item.get("open_obligations") or 0)} 项</span>'
            '</div>'
            f'<div class="od-cp-rules">高频触发规则：{top_rules_html}</div>'
            '<div class="od-cp-foot">'
            f'<span>最近审查：{html.escape(str(item.get("latest_created_at") or "-"))}</span>'
            f'<a class="od-action-link" href="{html.escape(str(item.get("latest_report_url") or "/ui/05-report/"))}">查看最近报告</a>'
            '</div>'
            '</article>'
        )
    return (
        '<div class="od-cp-section" data-testid="analytics-counterparties">'
        f'<div class="od-panel-head"><h3>相对方风险画像</h3><span>{header_note}共 {int(payload.get("total") or len(items))} 家主体</span></div>'
        f'<div class="od-cp-grid">{"".join(cards)}</div>'
        '</div>'
    )
