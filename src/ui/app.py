"""Upload, report and real collaboration views; construction starts no service."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from html import escape
import json
from pathlib import Path
import queue
import threading
from typing import Any, Iterator, TYPE_CHECKING

from src.runtime import configure_runtime
from src.agents.risk_state import (
    TEMPLATE_BLANK_NOTICE_TITLE, review_risk_score_state, risk_score_state, risk_score_state_label, risk_score_state_note,
)
from src.agents.rule_basis import advisory_basis, basis_text, context_evidence_lines, finding_basis
from src.agents.template_blank import TEMPLATE_BLANK_NOTICE
from src.ui.account_bar import IDENTITY_HTML, IDENTITY_JS

configure_runtime()

import gradio as gr

if TYPE_CHECKING:
    from src.services.review import ReviewService

ROOT = Path(__file__).resolve().parents[2]
CSS_PATH = Path(__file__).with_name("styles.css")
CSS = CSS_PATH.read_text(encoding="utf-8") if CSS_PATH.exists() else ""
THEME = gr.themes.Base(
    primary_hue="blue", secondary_hue="teal", neutral_hue="slate",
    font=["Inter", "Source Han Sans SC", "PingFang SC", "Microsoft YaHei", "sans-serif"],
    font_mono=["Consolas", "SFMono-Regular", "monospace"],
)


def _markdown_text(value: Any) -> str:
    """Escape untrusted data inserted into our own Markdown."""
    text = escape(str(value), quote=False)
    for char in ("\\", chr(96), "*", "_", "[", "]", "#", "|", "!"):
        text = text.replace(char, "\\" + char)
    return text.replace("\r", "").replace("\n", " ")


def _safe_report_markdown(value: Any) -> str:
    """Preserve generated headings/tables; disable document HTML, links/images."""
    return escape(str(value or ""), quote=False).replace("[", "\\[").replace("]", "\\]")


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def readiness_markdown(readiness: dict[str, Any]) -> str:
    label = {"ready": "已就绪", "preparing": "准备中", "failed": "准备失败"}.get(
        readiness.get("status"), "状态待确认")
    date = readiness.get("as_of")
    suffix = f" · 法规快照日期 {_markdown_text(date)}" if date else ""
    return f"**审查服务：{label}**{suffix}\n\n{_markdown_text(readiness.get('message', '尚未获取准备状态。'))}"


@dataclass(frozen=True)
class ReportView:
    mode: str
    summary: str
    risk_rows: list[list[Any]]
    clause_rows: list[list[Any]]
    llm_metadata: str
    llm_rows: list[list[Any]]
    markdown: str
    review_id: str
    preview: str


_PHASE_STATUS_LABELS = {
    "success": "已完成",
    "skipped": "已跳过",
    "error": "执行异常",
    "empty": "无条款",
    "partial": "部分完成",
    "disabled": "未启用",
    "failed": "执行失败",
}


def _phase_status_label(value: Any) -> str:
    """将内部阶段状态英文枚举转为中文说明。"""
    raw = str(value or "").strip()
    if not raw:
        return "未知（未返回）"
    return _PHASE_STATUS_LABELS.get(raw.lower(), raw)


def _format_coverage(cov: Any) -> str:
    """将模型覆盖范围字典格式化为可读中文。"""
    if not isinstance(cov, dict):
        return _markdown_text(cov)
    provided = cov.get("provided_clauses")
    total = cov.get("total_clauses")
    omitted = cov.get("omitted_clause_indices") or []
    budget = cov.get("budget_characters")
    if provided is not None and total is not None:
        base = f"已提交 {provided}/{total} 个条款"
        if isinstance(omitted, list) and omitted:
            base += f"（受字符预算限制省略 {len(omitted)} 条）"
        elif budget:
            base += f"（字符上限 {budget:,} 字，未截断）"
        return base
    return _markdown_text(cov.get("meaning") or "已完成当前条款范围扫描。")


def _format_cache_usage(cache: Any) -> str:
    """将供应商缓存统计字典格式化为可读中文。"""
    if not isinstance(cache, dict):
        return _markdown_text(cache)
    hit = cache.get("prompt_cache_hit_tokens", cache.get("cache_hit_tokens"))
    miss = cache.get("prompt_cache_miss_tokens", cache.get("cache_miss_tokens"))
    parts = []
    if hit is not None:
        parts.append(f"命中 {hit} token")
    if miss is not None:
        parts.append(f"未命中 {miss} token")
    if parts:
        return "、".join(parts) + "（已计入输入 Token，不重复相加）"
    return "已统计在输入 Token 内"


def _format_timing_breakdown(timing: Any) -> str:
    """将耗时明细字典格式化为可读中文。"""
    if not isinstance(timing, dict):
        return _markdown_text(timing)
    total = timing.get("total_seconds")
    llm_s = timing.get("llm_seconds")
    rule_s = timing.get("rule_seconds")
    other_s = timing.get("other_seconds")
    if isinstance(total, (int, float)):
        segments = []
        if isinstance(llm_s, (int, float)):
            segments.append(f"大模型 {float(llm_s):.2f} 秒")
        if isinstance(rule_s, (int, float)):
            segments.append(f"规则与 RAG {float(rule_s):.2f} 秒")
        if isinstance(other_s, (int, float)):
            segments.append(f"落盘整理 {float(other_s):.2f} 秒")
        tail = f"（{' · '.join(segments)}）" if segments else ""
        return f"总计 {float(total):.2f} 秒{tail}"
    return "已记录"


def _risk_index_display(result: dict[str, Any]) -> str:
    state_id, score = review_risk_score_state(result)
    label = risk_score_state_label(state_id)
    if score is None:
        score_line = f"**规则风险指数：** 未判定（{label}）"
    else:
        score_line = f"**规则风险指数：** {_markdown_text(score)} / 100  \n**本次状态：** {label}"
    return f"{score_line}  \n**状态说明：** {risk_score_state_note(state_id)}"


def report_view(result: dict[str, Any]) -> ReportView:
    """Translate actual results without inventing scores, model names or usage."""
    rule = result.get("display_rule_result") or result.get("rule_result") or {}
    compliance = rule.get("compliance_result") or {}
    findings = compliance.get("findings") or []
    clauses = (rule.get("extraction_result") or {}).get("clauses", rule.get("clauses", [])) or []
    mode = "**当前审查模式：" + _markdown_text(result.get("mode_label", "模式待确认")) + "**"
    blank = result.get('template_blank') or (rule.get('extraction_result') or {}).get('template_blank') or {}
    if isinstance(blank, dict) and blank.get('is_mostly_blank'):
        mode = '**' + TEMPLATE_BLANK_NOTICE_TITLE + '。**\n\n' + TEMPLATE_BLANK_NOTICE + '\n\n' + mode
    if result.get("fallback_reason"):
        mode += "\n\n**降级说明：** " + _markdown_text(result["fallback_reason"])
    for warning in rule.get("input_warnings") or []:
        mode += "\n\n**输入完整性提示：** " + _markdown_text(warning)
    if rule.get("errors") or result.get("status") in {"error", "failed", "partial"}:
        mode += "\n\n**请核对报告中的未完成阶段。**"
    mode += "\n\n规则信号与 LLM 建议均需人工复核；未命中不表示合同无风险。"
    elapsed = result.get("elapsed_seconds")
    elapsed_text = f"{elapsed:.3f} 秒" if isinstance(elapsed, (float, int)) and not isinstance(elapsed, bool) else "尚未记录"
    summary = (
        f"**文件：** {_markdown_text(result.get('filename', '未提供'))}  \n"
        f"**结果标识：** {_markdown_text(result.get('review_id', '未提供'))}  \n"
        f"**抽取条款：** {len(clauses)} · **校验条款：** {len(findings)} · **服务处理至报告生成：** {elapsed_text}  \n"
        f"{_risk_index_display(result)}  \n"
        "指数不是违法概率。法规检索结果仅为待核对的候选依据。"
    )
    counts = Counter(item.get("risk_level") if item.get("risk_level") in {"高", "中", "低"} else "未判定" for item in findings)
    risk_rows = [[label, counts[label]] for label in ("高", "中", "低", "未判定")] if findings or compliance.get("status") in {"success", "empty"} else []
    clause_rows = []
    for position, finding in enumerate(findings):
        index = _integer(finding.get("clause_index"))
        clause_rows.append([
            index + 1 if index is not None else position + 1,
            str(finding.get("clause_type", "其他")), str(finding.get("text", "")),
            str(finding.get("risk_level", "未判定")),
            "；".join(str(item.get("rule_id", "未提供")) for item in finding.get("matched_rules", [])) or "未命中固定规则",
            str(finding.get("opinion", "待人工复核。")),
            "\n".join((basis_text(finding_basis(finding)), *context_evidence_lines(finding))),
        ])
    llm = result.get("llm_result") or {}
    attempted, successful = _integer(llm.get("attempted_calls")), _integer(llm.get("successful_calls"))
    usage = llm.get("usage") or {}
    def count(value):
        return str(value) if value is not None else "未知"
    def tokens(name):
        return count(_integer(usage.get(name)))
    model = "未调用" if attempted == 0 else str(llm.get("model") or "未知（响应未提供）")
    llm_metadata = (
        "**LLM 辅助建议，待人工确认。**  \n"
        f"实际模型：{_markdown_text(model)} · 调用尝试：{count(attempted)} 次 · 成功：{count(successful)} 次  \n"
        f"Token：输入 {tokens('prompt_tokens')} / 输出 {tokens('completion_tokens')} / 总计 {tokens('total_tokens')}。"
    )
    if attempted and any(usage.get(key) is None for key in ("prompt_tokens", "completion_tokens", "total_tokens")):
        llm_metadata += "\n\n响应未提供的 token 保持未知，未作估算。"
    if llm.get("coverage"):
        llm_metadata += "\n\n覆盖范围：" + _format_coverage(llm["coverage"])
    if llm.get("cache_usage"):
        llm_metadata += "\n\n缓存命中：" + _format_cache_usage(llm["cache_usage"])
    if result.get("timing_breakdown"):
        llm_metadata += "\n\n实际分项用时：" + _format_timing_breakdown(result["timing_breakdown"])
    if llm.get("suggestions"):
        llm_metadata += "\n\n模型建议出处：模型辅助建议（经规则/RAG 护栏校验，待人工复核；源码口径已归档于技术详情）。"
    llm_rows = []
    for item in llm.get("suggestions") or []:
        index = _integer(item.get("clause_index"))
        llm_rows.append([index + 1 if index is not None else "未提供", str(item.get("suggested_type", "未建议")),
                         str(item.get("risk_level", "未判定")), str(item.get("evidence", "")),
                         str(item.get("opinion", "")), "；".join(map(str, item.get("law_record_ids") or []))])
    return ReportView(mode, summary, risk_rows, clause_rows, llm_metadata, llm_rows,
                      _safe_report_markdown(result.get("report_markdown")),
                      str(result.get("review_id", "")), str(rule.get("text", "")))


@dataclass(frozen=True)
class ReportLayers:
    raw_rows: list[list[Any]]
    filter_summary: str
    differences: list[list[Any]]
    raw_json: dict[str, Any]
    display_json: dict[str, Any]
    llm_json: dict[str, Any]


def report_layers(result: dict[str, Any]) -> ReportLayers:
    """Keep the original rules, display filtering and advice independently visible."""
    raw = result.get("rule_result") or {}
    displayed = result.get("display_rule_result") or raw
    llm = result.get("llm_result") or {}
    raw_view = report_view({**result, "display_rule_result": raw})
    filtering = result.get("candidate_filter") or {}
    def number(key):
        value = _integer(filtering.get(key))
        return str(value) if value is not None else "未提供"
    filter_summary = (
        "**来源：商务法律主题筛选后的展示结果。** 只筛选候选上下文，不确认法律适用性，不改变规则分数。  \n"
        f"候选保留 {number('kept_candidate_count')} 条 / 移除 {number('removed_candidate_count')} 条。"
    )
    if filtering.get("policy"):
        filter_summary += "\n\n筛选策略：" + _markdown_text(filtering["policy"])
    raw_findings = (raw.get("compliance_result") or {}).get("findings") or []
    shown = {item.get("clause_index"): item for item in
             (displayed.get("compliance_result") or {}).get("findings") or []}
    suggestions: dict[int, list[dict[str, Any]]] = {}
    for item in llm.get("suggestions") or []:
        index = _integer(item.get("clause_index"))
        if index is not None:
            suggestions.setdefault(index, []).append(item)
    differences = []
    for position, finding in enumerate(raw_findings):
        index = _integer(finding.get("clause_index"))
        display_finding = shown.get(index, {})
        rule_level = str(finding.get("risk_level", "未判定"))
        display_level = str(display_finding.get("risk_level", "暂无校验"))
        levels = list(dict.fromkeys(str(item.get("risk_level", "未判定"))
                                   for item in suggestions.get(index, [])))
        if not levels:
            note = "本条没有模型建议，不表示无风险。"
        elif rule_level == "未判定":
            note = "规则未判定，模型为独立建议；不是规则已判安全，待人工复核。"
        elif any(level != rule_level for level in levels):
            note = "规则与模型等级不同，并列保留，待人工复核；未合并分数。"
        else:
            note = "等级标签相同也不代表法律事实，仍需人工复核。"
        if display_finding and rule_level != display_level:
            note += " 原始与展示等级不一致，请核对完整结果。"
        differences.append([index + 1 if index is not None else position + 1,
                            rule_level, display_level, " / ".join(levels) or "未给出建议", note])
    return ReportLayers(raw_view.clause_rows, filter_summary, differences,
                        deepcopy(raw), deepcopy(displayed), deepcopy(llm))


@dataclass(frozen=True)
class CollaborationView:
    input_summary: str
    extractor: str
    compliance: str
    reporter: str
    extractor_json: dict[str, Any]
    compliance_json: dict[str, Any]
    reporter_json: dict[str, Any]
    events: str
    llm_summary: str
    llm_json: dict[str, Any]


def collaboration_view(result: dict[str, Any] | None = None) -> CollaborationView:
    """Present this run's returned state, not a fabricated live execution trace."""
    if result is None:
        waiting = "**状态：未返回**\n\n等待本次审查的实际结果。"
        return CollaborationView("本次审查尚未返回。请从上传页开始；此处不沿用旧结果。",
                                 waiting, waiting, waiting, {}, {}, {},
                                 "暂无本次运行事件。", "本次 LLM 状态和用量尚未返回。", {})
    rule = result.get("rule_result") or {}
    extraction = rule.get("extraction_result") or {}
    compliance = rule.get("compliance_result") or {}
    report = rule.get("report_result") or {}
    def status(item):
        return _phase_status_label(item.get("status"))
    def message(item):
        return _markdown_text(item.get("message") or "未提供阶段说明。")
    clauses = extraction.get("clauses")
    count = str(len(clauses)) if isinstance(clauses, list) else "未知"
    findings = compliance.get("findings")
    checked = str(len(findings)) if isinstance(findings, list) else "未知"
    generated = isinstance(report.get("markdown"), str) and bool(report["markdown"].strip())
    report_label = ("故障报告已生成，审查未完成" if report.get("status") == "error" else
                    "已有报告正文，仍需人工复核") if generated else "尚未生成"
    source = rule.get("source") or {}
    raw_type = str(rule.get("type") or "").strip()
    scenario = str(rule.get("scenario") or "").strip()
    if (not raw_type or raw_type == "其他") and scenario and scenario not in {"未记录", "未确定"}:
        display_type = f"{scenario}（自动识别）"
    else:
        display_type = raw_type or "未提供"
    dataset = str(source.get("dataset") or "").strip()
    display_dataset = "本次上传合同" if dataset in {"local-user-input", "user_upload", ""} else dataset
    input_summary = (
        f"**本次文件：** {_markdown_text(result.get('filename', '未提供'))}  \n"
        f"**审查标识：** {_markdown_text(result.get('review_id', '未提供'))}  \n"
        f"**合同标识：** {_markdown_text(rule.get('contract_id', '未提供'))} · "
        f"**类型：** {_markdown_text(display_type)}  \n"
        f"**资料来源：** {_markdown_text(display_dataset)}\n\n"
        "以下三卡来自本次原始规则图返回；图后的 LLM 服务独立显示，不将模型用量摊给规则节点。"
    )
    llm = result.get("llm_result") or {}
    llm_summary = "**图后 LLM 实际状态：" + status(llm) + "**\n\n" + report_view(result).llm_metadata
    reason = llm.get("fallback_reason") or result.get("fallback_reason")
    if reason:
        llm_summary += "\n\n**降级/未执行原因：** " + _markdown_text(reason)
    if llm.get("failure_code"):
        llm_summary += "\n\n实际失败代码：" + _markdown_text(llm["failure_code"])
    events = rule.get("events")
    event_text = "\n".join(str(item) for item in events) if isinstance(events, list) and events else "暂无本次运行事件。"
    return CollaborationView(
        input_summary,
        f"**状态：{status(extraction)}**  \n**实际抽取：** {count} 段\n\n{message(extraction)}",
        f"**状态：{status(compliance)}**  \n**实际校验：** {checked} 段  \n"
        f"{_risk_index_display(result)}\n\n{message(compliance)}",
        f"**状态：{status(report)}**  \n**报告：** {report_label}\n\n{message(report)}",
        deepcopy(extraction), deepcopy(compliance), deepcopy(report), event_text,
        llm_summary, deepcopy(llm))


def _extra_values(result=None):
    c = collaboration_view(result)
    layer = report_layers(result or {})
    return (layer.raw_rows, layer.filter_summary, layer.differences,
            layer.raw_json, layer.display_json, layer.llm_json,
            c.input_summary, c.extractor, c.compliance, c.reporter,
            c.extractor_json, c.compliance_json, c.reporter_json,
            c.events, c.llm_summary, c.llm_json)


def _progress_message(value: Any) -> tuple[str, str | None]:
    if isinstance(value, dict):
        stage = str(value.get("stage", ""))
        message = str(value.get("message", stage or "已收到阶段更新。"))
        if stage and stage not in message:
            message = stage + "：" + message
        return message, str(value["text"]) if "text" in value else None
    return str(value), None


def review_events(service: ReviewService, path: str | None, mode: str = "auto") -> Iterator[dict[str, Any]]:
    """Yield actual service callbacks only, without simulated timed progress."""
    if not path:
        yield {"kind": "error", "message": "请先选择 TXT、DOCX 或文字型 PDF 文件。"}
        return
    if mode not in {"auto", "rule_based"}:
        yield {"kind": "error", "message": "审查模式不支持。"}
        return
    readiness = service.readiness()
    if readiness.get("status") != "ready":
        yield {"kind": "error", "message": "审查服务尚未就绪：" + str(readiness.get("message", "请稍后重试。"))}
        return
    updates: queue.Queue[tuple[str, Any]] = queue.Queue()
    def worker():
        try:
            result = service.review_path(path, mode=mode, on_progress=lambda value: updates.put(("progress", value)))
            updates.put(("complete", result))
        except Exception as exc:
            updates.put(("error", str(exc)))
    threading.Thread(target=worker, name="gradio-review", daemon=True).start()
    while True:
        kind, payload = updates.get()
        if kind == "progress":
            message, preview = _progress_message(payload)
            yield {"kind": kind, "message": message, "preview": preview}
        elif kind == "complete":
            yield {"kind": kind, "result": payload}
            return
        else:
            yield {"kind": "error", "message": payload}
            return


def check_connectivity() -> dict[str, Any]:
    """Retain the explicit W1 skeleton smoke helper outside the business pages."""
    from src.agents.supervisor import build_graph
    with (ROOT / "data/processed/contracts.jsonl").open(encoding="utf-8") as stream:
        contract = json.loads(next(stream))
    result = build_graph().invoke(contract)
    return {"contract_id": result["contract_id"], "mode": result["mode"],
            "clause_extractor": result["extraction_result"]["status"],
            "compliance_checker": result["compliance_result"]["status"],
            "report_generator": result["report_result"]["status"],
            "risk_score": result["compliance_result"]["risk_score"],
            "risk_status": risk_score_state(result.get("compliance_result"),
                                              result.get("extraction_result"),
                                              result.get("errors"))}


def mount_identity_bar():
    """Mount session controls backed by the existing same-origin identity API."""
    return gr.HTML(IDENTITY_HTML, js_on_load=IDENTITY_JS, elem_id="workspace-identity", elem_classes="od-html")


def build_ui(service: ReviewService) -> gr.Blocks:
    with gr.Blocks(analytics_enabled=False, title="合同合规审查系统", fill_width=True) as app:
        with gr.Column(elem_classes="workspace"):
            mount_identity_bar()
            gr.Markdown("合同合规审查 / CONTRACT REVIEW", elem_classes="eyebrow")
            gr.Markdown("# 合同合规审查\n上传合同，查看可追溯的条款信号与复核建议。", elem_classes="page-heading")
            ready = gr.Markdown(readiness_markdown(service.readiness()), elem_id="review-readiness", elem_classes="readiness-card")
            timer = gr.Timer(3)
            with gr.Tabs(selected="upload", elem_id="review-tabs") as tabs:
                with gr.Tab("上传审查", id="upload"):
                    with gr.Row(equal_height=False):
                        with gr.Column(scale=4, min_width=340, elem_classes="panel"):
                            gr.Markdown("## 01 上传并开始\n支持 TXT、DOCX、文字型 PDF。扫描件需要先转换成可读取文字。")
                            upload = gr.File(label="选择合同文件", file_types=[".txt", ".docx", ".pdf"], type="filepath", file_count="single", elem_id="contract-file", elem_classes="contract-upload")
                            mode = gr.Dropdown(label="审查模式", choices=[("自动（LLM 不可用时降级规则）", "auto"), ("仅离线规则", "rule_based")], value="auto", interactive=True, elem_id="review-mode")
                            gr.Markdown("自动模式在专用key与预算授权可用时，会把完整合同正文、全部条款及有限候选法规片段发送给配置的云模型（默认DeepSeek）。选择仅离线规则可关闭模型外呼。", elem_id="cloud-disclosure", elem_classes="status-note")
                            start = gr.Button("开始审查", variant="primary", elem_id="review-submit", elem_classes="primary-action")
                            upload_status = gr.Markdown("尚未开始。结果需要人工复核，不构成法律意见。", elem_classes="status-note")
                            progress = gr.Textbox(label="实际执行进度", value="", lines=8, interactive=False, elem_id="review-progress", elem_classes="progress-log")
                        with gr.Column(scale=6, min_width=460, elem_classes="panel"):
                            gr.Markdown("## 合同原文\n显示服务实际解析的文字；原件不在此处改写。")
                            preview = gr.Textbox(label="解析文字", placeholder="开始审查后，解析结果会显示在这里。", lines=22, interactive=False, elem_id="review-source", elem_classes="source-text")
                with gr.Tab("合规报告", id="report"):
                    mode_status = gr.Markdown("**尚未生成报告。** 请在上传审查页选择文件并开始。", elem_classes="mode-card")
                    with gr.Row():
                        summary = gr.Markdown("审查结果将基于实际上传文件生成。", elem_classes="panel summary-card")
                        with gr.Column(scale=1, min_width=250, elem_classes="panel"):
                            gr.Markdown("### 规则信号分布\n未判定不等于低风险。")
                            risk = gr.Dataframe(headers=["规则等级", "条款数"], value=[], datatype=["str", "number"], column_count=2, row_count=0, type="array", interactive=False, show_row_numbers=False)
                    gr.Markdown("## 1 规则原始输出\nW2原始结果完整保留，候选未经适用性确认。")
                    raw_rows = gr.Dataframe(headers=["条款序号", "规则类别", "原文", "规则信号", "命中规则", "审查意见", "判定依据"], value=[], column_count=7, row_count=0, interactive=False, wrap=True, max_height=280, elem_id="report-rule-raw")
                    with gr.Accordion("原始规则 JSON", open=False):
                        raw_json = gr.JSON(value={}, elem_id="report-rule-json")
                    gr.Markdown("## 2 商务主题筛选后的展示\n原文、类别、命中规则和复核意见。规则未命中不代表没有风险。")
                    filter_summary = gr.Markdown("尚无本次筛选结果。", elem_id="report-display-filter")
                    with gr.Accordion("筛选展示 JSON", open=False):
                        display_json = gr.JSON(value={}, elem_id="report-display-json")
                    clauses = gr.Dataframe(headers=["条款序号", "规则类别", "原文", "规则信号", "命中规则", "审查意见", "判定依据"], value=[], datatype=["number", "str", "str", "str", "str", "str", "str"], column_count=7, row_count=0, type="array", interactive=False, wrap=True, max_height=460, show_row_numbers=False, elem_id="review-findings")
                    gr.Markdown("## 3 LLM 辅助建议\n以下建议独立于规则结果，均待人工确认；不合并成一个分数。")
                    llm_metadata = gr.Markdown("尚未执行审查；模型和用量暂无数据。", elem_id="llm-usage", elem_classes="metadata-card")
                    llm_rows = gr.Dataframe(headers=["条款序号", "建议类别", "建议等级", "原文证据", "复核建议", "候选法条 ID"], value=[], datatype="str", column_count=6, row_count=0, type="array", interactive=False, wrap=True, max_height=360, show_row_numbers=False, elem_id="llm-suggestions")
                    with gr.Accordion("模型建议 JSON", open=False):
                        llm_json = gr.JSON(value={}, elem_id="report-llm-json")
                    gr.Markdown("### 规则与模型并列复核\n未判定不表示安全；等级不同也不自动认定谁正确。")
                    differences = gr.Dataframe(headers=["条款", "规则", "展示", "模型建议", "复核说明"], value=[], column_count=5, row_count=0, interactive=False, wrap=True, elem_id="report-differences")
                    with gr.Row():
                        gr.Markdown("## 完整审查报告", scale=3)
                        download = gr.File(label="下载实际 Markdown 报告", interactive=False, file_count="single", scale=1, elem_id="review-download")
                    report = gr.Markdown("报告尚未生成。", sanitize_html=True, latex_delimiters=[], elem_id="review-report", elem_classes="report-body")
                with gr.Tab("协作审查", id="collaboration", elem_id="collaboration-tab"):
                    gr.Markdown("## 多Agent协作审查\nSupervisor按真实依赖调度：抽取→校验→汇聚→报告。下方为本次返回的状态快照。")
                    collab_input = gr.Markdown(collaboration_view().input_summary, elem_id="collaboration-input", elem_classes="panel")
                    with gr.Row(equal_height=True):
                        with gr.Column(scale=1, min_width=300, elem_classes="specialist-card"):
                            gr.Markdown("### 条款抽取 / ClauseExtractor")
                            card_extract = gr.Markdown(collaboration_view().extractor, elem_id="specialist-extractor")
                            with gr.Accordion("实际返回值", open=False):
                                json_extract = gr.JSON(value={}, elem_id="specialist-extractor-json")
                        with gr.Column(scale=1, min_width=300, elem_classes="specialist-card"):
                            gr.Markdown("### 合规校验 / ComplianceChecker")
                            card_compliance = gr.Markdown(collaboration_view().compliance, elem_id="specialist-compliance")
                            with gr.Accordion("实际返回值", open=False):
                                json_compliance = gr.JSON(value={}, elem_id="specialist-compliance-json")
                        with gr.Column(scale=1, min_width=300, elem_classes="specialist-card"):
                            gr.Markdown("### 报告生成 / ReportGenerator")
                            card_report = gr.Markdown(collaboration_view().reporter, elem_id="specialist-reporter")
                            with gr.Accordion("实际返回值", open=False):
                                json_report = gr.JSON(value={}, elem_id="specialist-reporter-json")
                    event_box = gr.Textbox(label="实际运行事件（按原数组顺序）", value="暂无本次运行事件。", lines=6, interactive=False, elem_id="collaboration-events", elem_classes="progress-log")
                    collab_llm = gr.Markdown("本次LLM状态尚未返回。", elem_id="collaboration-llm", elem_classes="metadata-card")
                    with gr.Accordion("图后LLM服务实际返回", open=False):
                        collab_llm_json = gr.JSON(value={})
            outputs = [upload_status, progress, preview, mode_status, summary, risk, clauses, llm_metadata, llm_rows, report, download, tabs]
            outputs += [raw_rows, filter_summary, differences, raw_json, display_json, llm_json,
                        collab_input, card_extract, card_compliance, card_report,
                        json_extract, json_compliance, json_report, event_box, collab_llm, collab_llm_json]

            def submit(path, selected_mode):
                messages = []
                current = ["正在提交审查请求。", "", "", "**正在审查本次文件。**", "本次报告尚未生成。", [], [], "本次模型用量待实际执行后记录。", [], "本次报告尚未生成。", None, gr.Tabs(selected="upload")]
                current += list(_extra_values())
                yield tuple(current)
                for event in review_events(service, path, selected_mode):
                    if event["kind"] == "progress":
                        messages.append(event["message"])
                        current[0], current[1] = "审查执行中，以下为实际阶段更新。", "\n".join(messages)
                        if event.get("preview") is not None:
                            current[2] = event["preview"]
                        yield tuple(current)
                    elif event["kind"] == "complete":
                        view = report_view(event["result"])
                        messages.append("审查服务已返回结果。")
                        yield ("审查已返回结果，请在合规报告页人工复核。", "\n".join(messages), view.preview,
                               view.mode, view.summary, view.risk_rows, view.clause_rows, view.llm_metadata,
                               view.llm_rows, view.markdown, str(service.report_path(view.review_id)), gr.Tabs(selected="report"),
                               *_extra_values(event["result"]))
                    else:
                        current[0] = "**本次未生成新报告：** " + _markdown_text(event["message"])
                        messages.append(event["message"])
                        current[1] = "\n".join(messages)
                        current[3] = "**本次审查未完成。** 请核对上传页的具体错误。"
                        yield tuple(current)

            start.click(submit, inputs=[upload, mode], outputs=outputs, api_name=False,
                        concurrency_limit=1, trigger_mode="once", show_progress="minimal")
            timer.tick(lambda: readiness_markdown(service.readiness()), inputs=None, outputs=ready,
                       api_name=False, show_progress="hidden", queue=False)
    return app
