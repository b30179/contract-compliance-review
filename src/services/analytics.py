"""Business aggregates over already-authorized, real persisted review results.

The repository applies ownership filtering before calling this module. Source
corpus rows, upstream labels and LLM suggestions never become rule statistics.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from src.agents.risk_state import (
    RISK_SCORE_STATES, review_risk_score_state, risk_score_state_label, risk_score_state_note,
)


SHANGHAI = timezone(timedelta(hours=8))
LEVELS = ("高", "中", "低", "未判定")


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(SHANGHAI) if parsed.tzinfo else None


def _contract_id(row: dict) -> str:
    return str(row.get("db_contract_id") or row.get("rule_result", {}).get("contract_id")
               or ("input:" + row["input_sha256"] if row.get("input_sha256") else "review:" + row["review_id"]))


def _findings(row: dict) -> list[dict]:
    findings = row.get("rule_result", {}).get("compliance_result", {}).get("findings", [])
    return findings if isinstance(findings, list) else []


def _level(row: dict) -> str:
    values = {finding.get("risk_level") for finding in _findings(row)}
    return next((level for level in LEVELS[:-1] if level in values), "未判定")


def _contract_category(row: dict) -> str:
    """优先使用已识别场景 scenario，未确定或缺失时回退 type。"""
    rule_result = row.get("rule_result") or {}
    scenario = str(rule_result.get("scenario") or "").strip()
    kind = str(rule_result.get("type") or "").strip()
    if scenario and scenario != "未确定":
        return scenario
    if kind and kind != "其他":
        return kind
    return scenario or kind or "未分类"


def _risk_score_notes(rows: list[dict]) -> list[dict]:
    observed = {review_risk_score_state(row)[0] for row in rows}
    return [{"state": state_id, "label": risk_score_state_label(state_id),
             "note": risk_score_state_note(state_id)}
            for state_id in RISK_SCORE_STATES if state_id in observed]


def build_analytics(reviews: list[dict], *, start_date: date | None = None,
                    end_date: date | None = None, today: date | None = None) -> dict:
    """Return five charts with their actual units, denominators and sources.

Dates are inclusive Shanghai calendar days. Duplicated review UUIDs are
deduplicated. Contract-level charts use the latest review in this date scope;
review modes retain every actual successful review UUID, including re-reviews.
"""
    if start_date and end_date and start_date > end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    today = today or datetime.now(SHANGHAI).date()
    unique = {}
    missing_timestamp_ids = []
    for row in reviews:
        if not isinstance(row, dict) or row.get("status") != "success" or not row.get("review_id"):
            continue
        stamp = _timestamp(row.get("created_at_utc"))
        if stamp is None:
            missing_timestamp_ids.append(row["review_id"])
            if start_date or end_date:
                continue
        elif (start_date and stamp.date() < start_date) or (end_date and stamp.date() > end_date):
            continue
        unique.setdefault(str(row["review_id"]), row)
    rows = list(unique.values())
    earliest = datetime.min.replace(tzinfo=SHANGHAI)
    def sort_key(row: dict):
        return _timestamp(row.get("created_at_utc")) or earliest, str(row["review_id"])
    rows.sort(key=sort_key)
    latest = {}
    daily = defaultdict(dict)
    daily_review_ids = defaultdict(list)
    for row in rows:
        identifier = _contract_id(row)
        latest[identifier] = row
        stamp = _timestamp(row.get("created_at_utc"))
        if stamp:
            day = stamp.date().isoformat()
            daily[day][identifier] = row
            daily_review_ids[day].append(row["review_id"])
    latest_rows = list(latest.values())
    filters = {"start_date": start_date.isoformat() if start_date else None,
               "end_date": end_date.isoformat() if end_date else None,
               "timezone": "Asia/Shanghai", "ownership": "repository-scoped input only",
               "review_status": "success", "source": "database reviews.result_json",
               "rule_source": "rule_result.compliance_result.findings; 不混合LLM建议"}
    def chart(identifier: str, title: str, denominator: int, unit: str,
              source_rows: list[dict], series: list[dict], *, status: str | None = None,
              message: str = "", policy: str = "") -> dict:
        return {"id": identifier, "title": title, "denominator": denominator,
                "unit": unit, "source_review_ids": sorted({row["review_id"] for row in source_rows}),
                "filter": {**filters, "aggregation": policy},
                "status": status or ("ready" if denominator else "empty"),
                "message": message or ("暂无数据" if not denominator else "数据来自当前可访问的真实审查记录。"),
                "series": series}
    daily_series = [{"label": day, "value": len(daily[day]),
                     "review_count": len(daily_review_ids[day]),
                     "denominator": len(daily_review_ids[day]),
                     "source_review_ids": sorted(daily_review_ids[day])} for day in sorted(daily)]
    daily_chart = chart("daily_contracts", "每日返回审查结果的合同数", len(rows), "次成功返回结果",
        rows, daily_series, policy="包含仅返回输入说明的空白模板。每天按合同标识去重，合同跨日可重复。")
    daily_chart["measurement_unit"] = "份合同/日"
    flagged = Counter()
    flagged_sources = defaultdict(set)
    unknown_clauses = 0
    for row in latest_rows:
        for finding in _findings(row):
            if finding.get("risk_level") in LEVELS[:-1]:
                category = finding.get("clause_type") or "未分类"
                flagged[category] += 1
                flagged_sources[category].add(row["review_id"])
            else:
                unknown_clauses += 1
    risk_types = chart("risk_types", "规则风险条款类型", sum(flagged.values()), "条命中高/中/低信号的条款",
        latest_rows, [{"label": label, "value": value, "source_review_ids": sorted(flagged_sources[label])}
                      for label, value in sorted(flagged.items(), key=lambda pair: (-pair[1], pair[0]))],
        message=("当前没有可统计的审查记录。" if not latest_rows else
                 "当前没有命中高、中、低等级信号的条款。合同规则指数状态见下方说明。") if not flagged
                else "按每份合同最近的审查结果统计，同一条款只计一次。",
        policy="每合同在筛选范围内的最新一次规则审查；分母不含未判定条款，非检索候选数或违法概率。")
    risk_types["unassessed_clause_count"] = unknown_clauses
    risk_types["risk_score_states"] = _risk_score_notes(latest_rows)
    trend_series = []
    trend_sources = []
    for day in sorted(daily):
        day_rows = list(daily[day].values())
        counter = Counter(_level(row) for row in day_rows)
        trend_sources.extend(day_rows)
        trend_series.append({"label": day, "values": {level: counter.get(level, 0) for level in LEVELS},
                             "denominator": len(day_rows), "source_review_ids": sorted(row["review_id"] for row in day_rows)})
    enough_dates = len(trend_series) >= 2
    trend = chart("risk_trend", "每日合同规则等级趋势", sum(len(items) for items in daily.values()), "份合同/日（按日去重）",
        trend_sources, trend_series if enough_dates else [],
        status="ready" if enough_dates else "empty" if not trend_series else "insufficient",
        message="按实际日期展示；同日每合同取最新规则审查，未判定单独列示。" if enough_dates else
                ("暂无数据；趋势至少需要2个不同日期的真实审查。" if not trend_series else "样本不足，还需1份来自另一日期的真实审查。"),
        policy="同日同合同取最新结果，按条款的最高已命中等级统计。未判定的原因见状态说明。模型建议独立呈现。")
    trend["risk_score_states"] = _risk_score_notes(trend_sources)
    trend.update(observed_date_count=len(trend_series), required_date_count=2,
                 additional_distinct_dates_required=max(0, 2 - len(trend_series)))
    contract_types = Counter(_contract_category(row) for row in latest_rows)
    contract_chart = chart("contract_types", "有审查结果的合同类型", len(latest_rows), "份有审查结果的合同（合同ID去重）",
        latest_rows, [{"label": label, "value": count} for label, count in sorted(contract_types.items())],
        policy="每合同在筛选范围内最新审查的场景/类型（优先取已识别scenario，未确定或缺失时回退type）；当前以规则信号识别为主，不冒充LLM结论。")
    modes = Counter(row.get("mode") or "unknown" for row in rows)
    mode_names = {"rule_based": "真实规则", "llm_assisted": "规则+LLM辅助", "unknown": "模式未知"}
    mode_chart = chart("review_modes", "真实审查模式分布", len(rows), "次成功审查（review UUID去重）",
        rows, [{"label": mode_names.get(mode, mode), "mode": mode, "value": count}
               for mode, count in sorted(modes.items())],
        policy="每次成功审查单列；规则模式包括真实降级，以fallback_reason追溯；不是模型准确率。")
    mode_chart["fallback_review_ids"] = sorted(row["review_id"] for row in rows if row.get("fallback_reason"))
    today_key = today.isoformat()
    summary = {"reviewed_contracts": len(latest_rows), "review_count": len(rows),
               "today_review_count": len(daily_review_ids.get(today_key, [])),
               "today_reviewed_contracts": len(daily.get(today_key, {})),
               "high_risk_contracts": sum(_level(row) == "高" for row in latest_rows),
               "unknown_risk_contracts": sum(_level(row) == "未判定" for row in latest_rows),
               "source_review_ids": sorted(unique), "as_of": today_key,
               "scope": "当前用户/匿名会话可访问范围；不含其他用户或未认领旧资料"}
    return {"summary": summary, "charts": [daily_chart, risk_types, trend, contract_chart, mode_chart],
            "filter": filters, "warnings": (["部分记录缺少有时区的真实创建时间，未加入日期图表；未用文件mtime或来源日期替代。"] if missing_timestamp_ids else []),
            "missing_timestamp_review_ids": sorted(set(missing_timestamp_ids))}
