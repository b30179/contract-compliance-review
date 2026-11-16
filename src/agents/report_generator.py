"""Render completed rule results as evidence-labelled Markdown, without an LLM."""
from __future__ import annotations

from collections import Counter
from html import escape
from typing import Any

from .risk_state import (
    TEMPLATE_BLANK_NOTICE_TITLE, risk_score_state, risk_score_state_label, risk_score_state_note,
)
from .rule_basis import basis_text, context_evidence_lines, finding_basis
from .rule_statute_basis import attach_statute_basis
from .state import AgentState, ReportUpdate
from .template_blank import TEMPLATE_BLANK_NOTICE


LAW_CURRENCY_NOTICE = "所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。"
CANDIDATE_LAW_NOTICE = "依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。"


def _plain(value: Any) -> str:
    return escape(str(value), quote=False).replace("|", "\\|").replace("\r", "")


def _excerpt_text(value: str, limit: int) -> str:
    result = value[:limit]
    if len(value) > limit:
        result += "\n（仅显示片段；完整原文可按偏移回溯。）"
    return result


def _excerpt(value: str, limit: int = 400) -> str:
    return "\n".join("> " + _plain(line) for line in _excerpt_text(value, limit).splitlines())


def _risk_summary(state: AgentState) -> list[str]:
    compliance = state.get("compliance_result") or {}
    state_id = risk_score_state(compliance, state.get("extraction_result"), state.get("errors"))
    score = compliance.get("risk_score")
    score_text = "未判定（null）" if score is None else f"{score}/100"
    return [
        "规则风险指数：" + score_text + "。",
        "本次状态：" + risk_score_state_label(state_id) + "。",
        risk_score_state_note(state_id),
    ]


def failure_markdown(state: AgentState) -> str:
    """A minimal independent fallback if the report node itself raises."""
    lines = ["# 合同规则审查故障报告", "", "当前为规则实现，未接 LLM。", "",
             *_risk_summary(state), "",
             "合同标识：" + _plain(state.get("contract_id", "未提供")), "", "故障："]
    for item in state.get("errors", []):
        lines.append("- " + _plain(item.get("stage", "unknown")) + " / "
                     + _plain(item.get("error_type", "Error")) + "："
                     + _plain(item.get("message", "未提供")))
    return "\n".join(lines) + "\n"


def _rule_statute_basis_lines(findings: list[dict]) -> list[str]:
    """Append read-only rule clues separately from the existing retrieval section."""
    groups = []
    for ordinal, finding in enumerate(findings, 1):
        value = attach_statute_basis(finding)
        if not isinstance(value, dict) or not isinstance(value.get("entries"), list):
            continue
        for entry in value["entries"]:
            if (not isinstance(entry, dict) or not isinstance(entry.get("rule_id"), str)
                    or not isinstance(entry.get("statutes"), list)):
                continue
            rows = []
            for statute in entry["statutes"]:
                if not isinstance(statute, dict) or any(
                    not isinstance(statute.get(key), str) or not statute[key].strip()
                    for key in ("law_title", "article_number", "article_head")
                ):
                    continue
                rows.extend(["- " + _plain(statute["law_title"]) + " / " + _plain(statute["article_number"]),
                             "", "条文原文摘录：", "", _excerpt(statute["article_head"], len(statute["article_head"])), ""])
                if isinstance(statute.get("note"), str) and statute["note"]:
                    rows.extend(["核对提示：" + _plain(statute["note"]), ""])
                if statute.get("in_corpus") is False:
                    rows.extend(["窄库未收录，需人工核对原文。", ""])
            if rows:
                groups.extend(["### 条款 " + str(ordinal) + " / " + _plain(entry["rule_id"]), "", *rows])
    if not groups:
        return []
    return ["", "## 规则对应依据法条（复核线索，非违法认定）", "",
            "以下来自规则映射快照，与检索候选分别列出，不表示本次检索已命中这些条文。适用性须结合合同类型、时间及具体事实人工核对。",
            LAW_CURRENCY_NOTICE, "", *groups]


def report_generator(state: AgentState) -> ReportUpdate:
    if state.get("mode", "offline_stub") == "offline_stub":
        return {"report_result": {"status": "stub", "markdown": None,
                "message": "离线骨架模式：本次未生成合规报告。"}, "events": ["report_generator"]}
    compliance = state.get("compliance_result", {})
    extraction = state.get("extraction_result", {})
    template_blank = (extraction.get("template_blank") or {}).get("is_mostly_blank") is True
    findings = compliance.get("findings", [])
    incomplete = bool(state.get("errors")) or (not template_blank and compliance.get("status") not in {"success", "empty"})
    distribution = Counter(item.get("risk_level", "未判定") for item in findings)
    signal_count = sum(item.get("risk_level") in {"高", "中", "低"} for item in findings)
    source = state.get("source", {})
    policy = state.get("scenario_policy") or {}
    focus = compliance.get("scenario_focus") or {}
    focus_rule_ids = [str(item) for item in
                     (focus.get("focus_rule_ids") or policy.get("focus_rule_ids") or [])]
    matched_focus_ids = [str(item) for item in (focus.get("matched_focus_rule_ids") or [])]
    focus_rule_text = "、".join(focus_rule_ids) if focus_rule_ids else "未提供"
    matched_focus_text = "、".join(matched_focus_ids) if matched_focus_ids else "无"
    scenario_label = str(state.get("scenario") or "未确定")
    scenario_method = str(state.get("scenario_method") or "")
    scenario_confidence = state.get("scenario_confidence", 0.0)
    if scenario_label == "未确定":
        scenario_note = "（本次未判定出唯一场景，按通用政策审查）"
    else:
        scenario_note = ("（判定方法：" + _plain(scenario_method) + "，置信度："
                         + (f"{float(scenario_confidence):.2f}"
                            if isinstance(scenario_confidence, (int, float)) else "未提供") + "）")
    lines = ["# 合同规则审查报告", "", "当前为规则实现，未接 LLM。", "",
             "- 合同：" + _plain(state.get("title", state.get("contract_id", "未提供"))),
             "- 标识：" + _plain(state.get("contract_id", "未提供")),
             "- 类型：" + _plain(state.get("type", "其他")),
             "- 场景：" + _plain(scenario_label) + scenario_note,
             "- 审查日期：" + _plain(state.get("review_date", "未提供")),
             "- 文档性质：" + ("公开示范模板，非已签署交易合同" if state.get("document_status") == "public_template" else "未提供签署状态"),
             "- 来源：" + _plain(source.get("upstream_url", source.get("path", "未提供"))),
             "", "## 汇总", "",
             f"抽取条款：{len(extraction.get('clauses', []))}；完成校验条款：{len(findings)}。", "",
             "| 风险信号等级 | 条款数 |", "| --- | ---: |"]
    if template_blank:
        lines[4:4] = ["> **" + TEMPLATE_BLANK_NOTICE_TITLE + "。** " + TEMPLATE_BLANK_NOTICE, ""]
    lines.extend(f"| {label} | {distribution[label]} |" for label in ("高", "中", "低", "未判定"))
    lines.extend(["", *_risk_summary(state),
                  "指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。", ""])
    if not template_blank and not incomplete and signal_count:
        lines.append(f"本次在 {signal_count} 条条款中检出待复核信号。应结合交易背景、完整原件和法律适用范围人工核对。")
    rag = compliance.get("rag", {})
    lines.extend(["", "## 检索边界", "",
                  "候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。",
                  "法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。",
                  LAW_CURRENCY_NOTICE,
                  "检索配置：" + _plain(rag), "",
                  "抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。"])
    for warning in state.get("input_warnings", []):
        lines.append("输入边界：" + _plain(warning))
    for warning in compliance.get("warnings", []):
        lines.append("检索提示：" + _plain(warning))
    if state.get("errors"):
        lines.extend(["", "## 阶段故障", ""])
        for item in state["errors"]:
            lines.append("- " + _plain(item.get("stage")) + " / " + _plain(item.get("error_type"))
                         + "：" + _plain(item.get("message")))
    lines.extend(["", "## 条款级结果", ""])
    for ordinal, finding in enumerate(findings, 1):
        candidates = finding.get("candidates", [])
        lines.extend([f"### {ordinal}. {_plain(finding.get('clause_type', '其他'))}", "",
                      "原文偏移：[" + _plain(finding.get("start_offset", "未知")) + ", "
                      + _plain(finding.get("end_offset", "未知")) + ")，按 Python Unicode 字符计数。", "",
                      _excerpt(finding.get("text", "")), "",
                      "风险等级：" + _plain(finding.get("risk_level", "未判定")) + "（规则信号）。", "",
                      "审查意见：" + _plain(finding.get("opinion", "未提供规则意见，需人工复核。")), ""])
        for rule in finding.get("matched_rules", []):
            lines.append("- 命中规则：" + _plain(rule.get("rule_id", rule.get("id", "未知")))
                         + "；原文证据：" + _plain(rule.get("matched_text", rule.get("evidence", "未提供"))))
        lines.append("判定口径依据：" + _plain(basis_text(finding_basis(finding))))
        lines.extend("- " + _plain(line) for line in context_evidence_lines(finding))
        if not candidates:
            lines.append("依据法条：无匹配法条。候选法条缺失不代表合同没有风险。")
        else:
            lines.extend([CANDIDATE_LAW_NOTICE, ""])
            for candidate in candidates:
                title = candidate.get("law_title", candidate.get("law_name", "未提供名称"))
                article = candidate.get("article_number", candidate.get("article_no", "未提供条号"))
                lines.append("- " + _plain(title) + " / " + _plain(article)
                             + "；相似度：" + _plain(candidate.get("similarity", "未提供")) + "；candidate_only。"
                             + ("；场景补充候选" if candidate.get("scenario_extra") else ""))
                lines.append(_excerpt(candidate.get("text", candidate.get("article_text", "")), 250))
                lines.append("  来源：" + _plain(candidate.get("source", {})))
        lines.append("")
    evidence_items = []
    for item in state.get("scenario_evidence", []) or []:
        if not isinstance(item, dict):
            continue
        evidence_items.append("%s「%s」（权重 %s）" % (str(item.get("source", "证据")),
                                                       str(item.get("signal", "")),
                                                       str(item.get("weight", ""))))
    extra_terms = focus.get("extra_retrieval_terms") or []
    lines.extend(["", "## 场景判定与审查政策", "",
                  "- 判定场景：" + _plain(scenario_label) + scenario_note,
                  "- 判定依据：" + _plain(state.get("scenario_reason", "未记录判定依据")),
                  "- 证据：" + _plain("；".join(evidence_items) if evidence_items else "未记录场景证据"),
                  "- 审查侧重：" + _plain(policy.get("review_focus", "未提供场景审查侧重")),
                  "- 提示词侧重：" + _plain(policy.get("prompt_focus", "未提供场景提示词侧重")),
                  "- 政策依据：" + _plain(policy.get("basis", "未提供政策依据")),
                  "- 本场景重点检查项：" + _plain(focus_rule_text)
                  + "；本次命中其中：" + _plain(matched_focus_text),
                  "- 重点检查项说明：场景只标注复核侧重，不改变检查项本身；五条检查项对所有合同都会执行，"
                  "命中与否与风险分不随场景改变。",
                  "- 场景补充检索：" + _plain(("、".join(str(term) for term in extra_terms)
                                             if extra_terms else "未触发")
                                            + "；补充候选 "
                                            + str(focus.get("extra_candidate_count", 0))
                                            + " 条（不计入上方检索计数，不进入法条清单）"),
                  "场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。"])
    lines.extend(["## 运行记录", "", "阶段：" + " → ".join(_plain(x) for x in state.get("events", [])), "",
                  "耗时明细（秒，perf_counter）：" + _plain(state.get("timings", [])), ""])
    lines.extend(_rule_statute_basis_lines(findings))
    return {"report_result": {"status": "error" if incomplete else "success",
            "markdown": "\n".join(lines), "message": ("报告含明确故障信息。" if incomplete else
             "模板未补全，已生成输入不足说明；未进行实体审查。" if template_blank else "规则审查报告已生成。")},
            "events": ["report_generator"]}
