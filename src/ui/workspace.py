"""Nine native Gradio pages bound to the permission-aware workspace facade."""
from __future__ import annotations

from html import escape
from inspect import signature
import json
from typing import Any
from urllib.parse import quote

import gradio as gr

from src.ui.app import collaboration_view, report_layers, report_view
from src.ui.layout import NAVIGATION, design_shell

PAGE_PATHS = {key: path for key, path, _ in NAVIGATION}


def text(value: Any) -> str:
    return escape("—" if value is None else str(value), quote=True)


def empty(title="暂无数据", message="请先上传并审查一份真实合同。") -> str:
    return ('<div class="empty-state"><div class="empty-state-inner"><div class="empty-icon" aria-hidden="true">—</div>'
            '<h2>' + text(title) + '</h2><p>' + text(message) + '</p></div></div>')


def notice(message: Any) -> str:
    return '<p class="source-note">' + text(message) + '</p>'


def _readiness(facade, *, start_if_needed=True) -> dict:
    service = getattr(facade, "service", None)
    if service is None:
        return {"status": "unknown", "message": "尚未取得审查服务的法规索引状态。"}
    if not start_if_needed and "start_if_needed" in signature(service.readiness).parameters:
        return service.readiness(start_if_needed=False)
    return service.readiness()


def index_notice(facade, *, start_if_needed=True) -> str:
    """Show the actual index state separately from owner-scoped DB reads."""
    state = _readiness(facade, start_if_needed=start_if_needed)
    status = state.get("status")
    title = {"ready": "法规索引已就绪", "preparing": "法规索引准备中",
             "failed": "法规索引准备失败"}.get(status, "法规索引状态待确认")
    context = ("现有审查、资料库筛选和人工履约记录继续读取；新法规检索与审查须等待索引就绪。"
               if status != "ready" else "可以开始新的法规检索与合同审查；已有记录保持原审查日期与结果。")
    date = " · 当前审查日期：" + text(state["as_of"]) if state.get("as_of") else ""
    from src.data_loader.ocr_runtime import ocr_status
    ocr=ocr_status()
    return ('<section class="panel" role="status" aria-live="polite" data-index-status="'
            + text(status or "unknown") + '"><strong>' + title + '</strong>' + date
            + notice(state.get("message") or "尚未取得准备状态。") + notice(context)
            + notice('OCR：'+ocr['message']) + '</section>')


def _index_status(facade, page, key: str) -> None:
    banner = gr.HTML(index_notice(facade, start_if_needed=False), elem_id=key + "-index-readiness", elem_classes="od-html")

    def refresh_index_status():
        return index_notice(facade)

    # Keep this short status request independent of queued database/review work.
    page.load(refresh_index_status, None, banner, queue=False, show_progress="hidden", api_name=False)
    timer = gr.Timer(2)
    timer.tick(refresh_index_status, None, banner, queue=False, show_progress="hidden", api_name=False)


def _missing_review(facade) -> tuple[str, str]:
    state = _readiness(facade)
    if state.get("status") == "preparing":
        return "法规索引准备中", "法规索引准备中，请稍后刷新；当前状态不能作为没有审查记录的结论。"
    if state.get("status") != "ready":
        return "法规索引尚未就绪", "请查看上方法规索引状态并刷新；当前状态不能作为没有审查记录的结论。"
    return "暂无当前审查结果", "当前身份没有可读取的审查记录，请先在上传页完成真实审查。"


def pending() -> str:
    return empty("正在读取真实记录", "读取完成前不代表暂无数据，法规索引状态请见上方提示。")


def details(title: str, value: Any) -> str:
    return '<details><summary>' + text(title) + '</summary><div><pre class="json-box">' + text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str)) + '</pre></div></details>'


def table(headers: list[str], rows: list[list[Any]], *, message="暂无数据") -> str:
    body = ''.join('<tr>' + ''.join('<td>' + text(value) + '</td>' for value in row) + '</tr>' for row in rows)
    if not body:
        body = '<tr><td colspan="' + str(len(headers)) + '">' + text(message) + '</td></tr>'
    return '<div class="data-table-wrap"><table class="data-table"><thead><tr>' + ''.join(
        '<th>' + text(item) + '</th>' for item in headers) + '</tr></thead><tbody>' + body + '</tbody></table></div>'


def metric_cards(items: list[tuple[str, Any, str]]) -> str:
    return '<div class="grid-4">' + ''.join(
        '<article class="metric-card" data-kind="business"><p class="metric-label">' + text(label)
        + '</p><strong class="metric-value">' + text(value) + '</strong><p class="metric-desc">'
        + text(description) + '</p></article>' for label, value, description in items) + '</div>'


def database_notice(data: dict) -> str:
    state = data.get("db_status") or {}
    identity = data.get("identity") or {}
    label = "注册用户" if identity.get("kind") in {"user", "registered", "authenticated"} else "匿名会话"
    return notice(label + " · " + str(data.get("message") or state.get("message") or "仅展示当前身份可访问的真实记录。"))


def contract_rows(data: dict) -> list[list[Any]]:
    return [[item.get("title"), item.get("id"), item.get("contract_type"), item.get("created_at_utc"),
             item.get("review_count"), item.get("ownership_kind")] for item in data.get("items", data.get("contracts", []))]


def library_choices(data: dict) -> list[tuple[str, str]]:
    return [(str(item.get("title", item.get("id"))) + " · " + str(item.get("id")), str(item["id"]))
            for item in data.get("items", data.get("contracts", [])) if item.get("id")]


def review_choices(data: dict) -> list[tuple[str, str]]:
    choices = []
    for item in data.get("items", data.get("contracts", [])):
        if item.get("latest_review_id") and not item.get("reviews"):
            choices.append((str(item.get("title", item.get("id"))) + " · 最新审查", str(item["latest_review_id"])))
        for review in item.get("reviews") or []:
            review_id = review.get("review_id") or review.get("id")
            if review_id:
                label = (str(item.get("title", "合同")) + " · 审查 "
                         + str(review.get("review_sequence", review_id)) + " · "
                         + str(review.get("filename") or review_id))
                if review_id == item.get("latest_review_id"):
                    label += " · 最新审查"
                choices.append((label, str(review_id)))
    return list(dict.fromkeys(choices))


def due_date_fields(candidate: dict) -> tuple[str, str, str]:
    """Only prefill a single evidenced date; unknown results clear stale fields."""
    due = candidate.get("due_date")
    if candidate.get("status") != "extracted" or not due:
        return "", "", ""
    evidence = [row for row in candidate.get("candidates", []) if row.get("due_date") == due]
    if not evidence:
        return "", "", ""
    row = evidence[0]
    note = ("正文抽取候选，保存前须由用户核验确认；审查ID=" + str(candidate.get("review_id"))
            + "；输入SHA256=" + str(candidate.get("input_sha256"))
            + "；原文偏移=" + str(row["start_offset"]) + ":" + str(row["end_offset"])
            + "；原文=" + row["evidence"])
    return "合同正文明确期限（抽取候选，待人工确认）", str(due), note


def report_link(review_id: str) -> str:
    return PAGE_PATHS["report"] + "?review_id=" + quote(str(review_id), safe="")


def save_obligation_from_form(facade, request, contract_id, description, due_date, source_note, candidate):
    """A late extraction response must not attach contract A's date to contract B."""
    if candidate and candidate.get("contract_id") != contract_id:
        raise gr.Error("日期候选来自另一份合同，请重新抽取或切换合同清空候选后人工录入。")
    return _invoke(facade, "add_obligation", request, contract_id, description, due_date, source_note)


def protected_link(url: str, label: str) -> str:
    if not isinstance(url, str) or not url.startswith("/api/") or any(c in url for c in ('"', "'", "<", ">", "\r", "\n")):
        raise ValueError("下载地址必须是同源受保护API。")
    return '<a class="btn btn-primary" href="' + escape(url, quote=True) + '">' + text(label) + '</a>'


def chart_html(chart: dict) -> str:
    denominator = chart.get("denominator")
    title = chart.get("title", "统计图")
    head = '<div class="panel-head"><div><h2>' + text(title) + '</h2><p class="panel-subtitle">分母：' + text(
        denominator) + ' · 单位：' + text(chart.get("unit")) + '</p></div></div>'
    if chart.get("status") != "ready" or not denominator:
        content = empty("样本不足" if chart.get("status") == "insufficient" else "暂无数据",
                        str(chart.get("message") or "当前作用域没有可统计的真实记录。"))
    else:
        series = chart.get("series") or []
        flattened = []
        for item in series:
            if isinstance(item.get("values"), dict):
                flattened.extend((str(item.get("label")) + " · " + str(key), value) for key, value in item["values"].items())
            else:
                flattened.append((item.get("label"), item.get("value")))
        valid = [(label, value) for label, value in flattened if isinstance(value, (int, float))
                 and not isinstance(value, bool) and value >= 0]
        maximum = max((value for _, value in valid), default=0)
        content = '<div class="chart">' + ''.join(
            '<div class="bar-row"><span class="bar-label">' + text(label) + '</span>'
            '<div class="bar-track"><div class="bar" style="width:' + str(0 if not maximum else round(value / maximum * 100, 4))
            + '%;min-width:0"></div></div><span class="bar-value">' + text(value) + '</span></div>'
            for label, value in valid) + '</div>'
    provenance = {key: chart.get(key) for key in ("id", "denominator", "unit", "filter", "source_review_ids", "status")}
    return '<article class="panel chart-card">' + head + content + details("查看统计口径与真实来源", provenance) + '</article>'


def auth_forms() -> str:
    def form(action, label, autocomplete):
        return ('<form class="od-native-form" action="/api/auth/' + action + '" method="post">'
                '<input type="hidden" name="next" value="/ui/08-auth-library/">'
                '<h3>' + label + '</h3><label>登录名<input name="login" required autocomplete="username" maxlength="254"></label>'
                '<label>密码<input type="password" name="password" required autocomplete="' + autocomplete
                + '" minlength="8" maxlength="128"></label><button class="btn btn-primary" type="submit">'
                + label + '</button></form>')
    return ('<section class="panel"><div class="grid-2">' + form("login", "登录", "current-password")
            + form("register", "注册", "new-password") + '</div><form action="/api/auth/logout" method="post">'
            '<input type="hidden" name="next" value="/ui/08-auth-library/">'
            '<button class="btn btn-secondary" type="submit">退出登录</button></form>'
            '<p class="helper">凭据仅提交给本机同源接口，密码以哈希保存；匿名审查始终可用。</p></section>')


def _invoke(facade, method: str, request, *args, **kwargs):
    try:
        return getattr(facade, method)(request, *args, **kwargs)
    except Exception as error:
        # Database connection exceptions may contain credentials. Only a known
        # service error's explicitly safe message may reach the user.
        from src.services.review import ReviewError
        from src.persistence.database import StoreError
        message = error.message if isinstance(error, (ReviewError, StoreError)) else "操作未完成，请核对输入、登录状态及数据库状态。"
        raise gr.Error(message) from None


def _current(facade, request):
    selected = dict(getattr(request, "query_params", {}) or {}).get("review_id")
    return _invoke(facade, "get_review", request, selected) if selected else _invoke(facade, "latest_review", request)


def _blocks(title):
    return gr.Blocks(analytics_enabled=False, title=title + "｜合同合规审查系统", fill_width=True)


def build_workspace(facade, *, include_human_review=False, human_review_store=None) -> dict[str, gr.Blocks]:
    """Construct layouts only. Identity-scoped data is fetched on load/actions."""
    pages = {}

    with _blocks("首页／仪表板") as page:
        with design_shell("dashboard", "合同合规审查工作台", "真实审查记录、个人资料和履约信息汇总；所有数字均可追溯。"):
            _index_status(facade, page, "dashboard")
            status = gr.HTML(elem_id="dashboard-status", elem_classes="od-html")
            gr.Markdown("## 审查业务状态")
            metrics = gr.HTML(pending(), elem_id="dashboard-metrics", elem_classes="od-html")
            with gr.Column(elem_classes="panel", min_width=0):
                gr.Markdown("## 最近合同记录\n当前身份可访问的真实入库合同。")
                contracts = gr.HTML(pending(), elem_id="dashboard-contracts", elem_classes="od-html")
            with gr.Column(elem_classes="panel", min_width=0):
                gr.Markdown("## 履约与通知")
                reminders = gr.HTML(elem_id="dashboard-reminders", elem_classes="od-html")
                gr.HTML('<a class="btn btn-secondary" href="/ui/09-obligation/">查看履约提醒</a>', elem_classes="od-html")
            with gr.Accordion("数字来源与统计口径", open=False):
                source = gr.JSON(value={})
            refresh = gr.Button("刷新仪表板", elem_id="dashboard-refresh")

            def load_dashboard(request: gr.Request):
                data = _invoke(facade, "overview", request)
                m = data.get("metrics") or {}
                values = metric_cards([("今日已审", m.get("today_review_count"), "今日真实审查次数"),
                                       ("已审合同", m.get("reviewed_contracts"), "按合同标识去重"),
                                       ("90天内到期", m.get("due_within_90"), "仅计有明确录入日期的合同"),
                                       ("规则高风险", m.get("high_risk_contracts"), "未判定不计为低风险")])
                rows = contract_rows(data)
                return (database_notice(data), values, table(["合同", "标识", "类别", "创建时间", "审查次数", "归属"], rows),
                        notice("站内通知：" + str(m.get("notification_count", "—")) + "。无到期日期时不推断临期状态。"), data)

            page.load(load_dashboard, None, [status, metrics, contracts, reminders, source], api_name=False)
            refresh.click(load_dashboard, None, [status, metrics, contracts, reminders, source], api_name=False)
    pages[PAGE_PATHS["dashboard"]] = page

    with _blocks("合同上传与审阅") as page:
        with design_shell("upload", "合同上传与审阅", "上传真实合同，保存审查版本；规则信号与模型建议保持独立。"):
            _index_status(facade, page, "upload")
            status = gr.HTML(elem_id="upload-identity", elem_classes="od-html")
            with gr.Row(elem_classes="od-upload-grid"):
                with gr.Column(elem_classes="panel", min_width=0):
                    gr.Markdown("## 文件入口\n支持 TXT、DOCX、文字型 PDF，单份不超过5 MiB。")
                    upload = gr.File(label="选择合同文件", file_types=[".txt", ".docx", ".pdf"], type="filepath", elem_id="workspace-contract-file")
                    contract_id = gr.Dropdown(label="归入已有合同（可选；形成新版本）", choices=[], value=None, elem_id="upload-contract-id")
                    mode = gr.Dropdown(label="审查模式", choices=[("仅离线规则", "rule_based"), ("自动：有授权时追加模型建议", "auto")], value="rule_based", elem_id="workspace-review-mode")
                    start = gr.Button("解析并开始审查", variant="primary", elem_id="workspace-review-submit")
                    output = gr.HTML(notice("尚未开始。"), elem_id="workspace-review-result", elem_classes="od-html")
                with gr.Column(min_width=0):
                    with gr.Column(elem_classes="panel"):
                        gr.Markdown("## 接入边界\n自动模式仅在专用key与预算可用时发送完整合同正文、全部条款及有限候选法规给云模型。仅离线规则不会发送模型请求。")
                    with gr.Column(elem_classes="panel"):
                        gr.Markdown("## OCR 状态\n上方状态栏显示后台预热及降级状态。文字层优先直抽；无完整文字层时按配置使用结构OCR或RapidOCR降级。模型重建的文字与表格均须人工核对，真实扫描件质量尚未验收。")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 本次合同原文\n仅显示本次服务实际解析的文字。")
                preview = gr.Textbox(label="实际解析原文", lines=16, interactive=False, elem_id="workspace-source-preview")

            def load_upload(request: gr.Request):
                data = _invoke(facade, "library", request)
                return database_notice(data), gr.Dropdown(choices=library_choices(data), value=None)

            def submit_upload(path, selected_mode, selected_contract, request: gr.Request):
                if not path:
                    raise gr.Error("请先选择合同文件。")
                result = _invoke(facade, "upload", request, path, mode=selected_mode, contract_id=selected_contract or None)
                rule = result.get("rule_result") or {}
                link = report_link(result["review_id"])
                return (notice("本次审查已返回，请人工复核。审查标识：" + str(result["review_id"]))
                        + ''.join(notice(warning) for warning in rule.get('input_warnings') or [])
                        + '<a class="btn btn-primary" href="' + text(link) + '">查看本次合规报告</a>'
                        + '<a class="btn btn-secondary" href="/ui/04-collaboration/">查看协作结果</a>', str(rule.get("text", "")))

            page.load(load_upload, None, [status, contract_id], api_name=False)
            start.click(submit_upload, [upload, mode, contract_id], [output, preview], api_name=False, concurrency_limit=1)
    pages[PAGE_PATHS["upload"]] = page

    with _blocks("实时审查") as page:
        with design_shell("review", "实时审查", "阅读当前身份最近一次审查的真实原文、条款与执行结果；未返回前不显示完成状态。"):
            _index_status(facade, page, "review")
            with gr.Row(elem_classes="od-review-grid"):
                with gr.Column(elem_classes="panel", min_width=0):
                    gr.Markdown("## 合同原文")
                    document = gr.HTML(pending(), elem_id="review-document", elem_classes="od-html")
                with gr.Column(min_width=0):
                    with gr.Column(elem_classes="panel"):
                        gr.Markdown("## 正式审查状态")
                        state = gr.HTML(pending(), elem_id="review-current-state", elem_classes="od-html")
                    with gr.Column(elem_classes="panel"):
                        gr.Markdown("## 规则风险信号\n未命中不等于无风险，候选法规不等于法律适用结论。")
                        findings = gr.HTML(pending(), elem_id="review-current-findings", elem_classes="od-html")
            with gr.Accordion("本次实际返回边界", open=False):
                raw = gr.JSON(value={})
            refresh = gr.Button("读取最新审查结果", elem_id="review-refresh")

            def load_review(request: gr.Request):
                try:
                    result = _current(facade, request)
                except gr.Error as error:
                    waiting = empty("审查记录读取失败", error.message)
                    return waiting, waiting, waiting, {"status": "unavailable", "message": error.message}
                if not result:
                    title, message = _missing_review(facade)
                    waiting = empty(title, message)
                    return waiting, waiting, waiting, {}
                view = report_view(result)
                rule = result.get("rule_result") or {}
                content = '<pre class="document-scroll">' + text(view.preview) + '</pre>'
                states = table(["阶段", "状态"], [[key, (rule.get(key) or {}).get("status")] for key in
                                                ("extraction_result", "compliance_result", "report_result")])
                return content, states + notice(result.get("mode_label")), table(["等级", "条款数"], view.risk_rows), rule

            page.load(load_review, None, [document, state, findings, raw], api_name=False)
            refresh.click(load_review, None, [document, state, findings, raw], api_name=False)
    pages[PAGE_PATHS["review"]] = page

    with _blocks("协作审查") as page:
        with design_shell("collaboration", "Multi-Agent 协作审查", "三个 Specialist 独立展示本次实际状态及返回边界；LLM服务在图后单独列出。"):
            _index_status(facade, page, "collaboration")
            summary = gr.Markdown(collaboration_view().input_summary, elem_id="collaboration-current-input", elem_classes="panel")
            cards, payloads = [], []
            with gr.Row(elem_classes="specialist-grid"):
                for key, heading in (("extractor", "条款抽取 Specialist"), ("compliance", "合规校验 Specialist"), ("reporter", "报告生成 Specialist")):
                    with gr.Column(elem_classes="specialist-card", min_width=0):
                        gr.Markdown("## " + heading)
                        cards.append(gr.Markdown(elem_id="workspace-specialist-" + key))
                        with gr.Accordion("实际返回 JSON", open=False):
                            payloads.append(gr.JSON(value={}))
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 实际运行事件\n按返回数组原顺序，不虚构并行、时间戳或完成率。")
                events = gr.Textbox(label="实际events", lines=6, interactive=False, elem_id="workspace-collaboration-events")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 图后 LLM 独立结果")
                llm = gr.Markdown(elem_id="workspace-collaboration-llm")
                with gr.Accordion("LLM完整返回", open=False):
                    llm_json = gr.JSON(value={})
            refresh = gr.Button("刷新协作结果", elem_id="collaboration-refresh")

            def load_collaboration(request: gr.Request):
                try:
                    view = collaboration_view(_current(facade, request))
                except gr.Error as error:
                    message = "审查记录读取失败：" + error.message
                    waiting = "**状态：读取失败**\n\n" + text(message)
                    unavailable = {"status": "unavailable", "message": error.message}
                    return (text(message), waiting, waiting, waiting, unavailable, unavailable, unavailable,
                            "当前未取得实际运行事件。", "当前未取得模型调用记录。", unavailable)
                return (view.input_summary, view.extractor, view.compliance, view.reporter,
                        view.extractor_json, view.compliance_json, view.reporter_json,
                        view.events, view.llm_summary, view.llm_json)

            outputs = [summary, *cards, *payloads, events, llm, llm_json]
            page.load(load_collaboration, None, outputs, api_name=False)
            refresh.click(load_collaboration, None, outputs, api_name=False)
    pages[PAGE_PATHS["collaboration"]] = page

    with _blocks("合规报告") as page:
        with design_shell("report", "合规报告", "原始规则、商务主题筛选展示、模型辅助建议分开保留，均待人工复核。"):
            _index_status(facade, page, "report")
            summary = gr.Markdown("正在读取当前身份可访问的审查结果；法规索引状态请见上方提示。", elem_classes="panel", elem_id="workspace-report-summary")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 1 规则原始输出")
                raw_table = gr.HTML(pending(), elem_id="workspace-report-raw", elem_classes="od-html")
                with gr.Accordion("原始规则 JSON", open=False):
                    raw = gr.JSON(value={})
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 2 商务主题筛选后的展示")
                filtering = gr.Markdown()
                shown_table = gr.HTML(pending(), elem_id="workspace-report-display", elem_classes="od-html")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 3 LLM 辅助建议")
                llm_summary = gr.Markdown()
                suggestions = gr.HTML(pending(), elem_id="workspace-report-llm", elem_classes="od-html")
                differences = gr.HTML(elem_classes="od-html")
            with gr.Accordion("完整审查报告", open=False):
                markdown = gr.Markdown(sanitize_html=True, latex_delimiters=[])
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 导出本次报告")
                review_id = gr.State("")
                confirm = gr.Checkbox(label="我确认导出当前审查的真实报告", value=False, elem_id="report-export-confirm")
                export = gr.Button("准备报告下载", elem_id="report-export")
                download = gr.HTML(elem_id="workspace-report-download", elem_classes="od-html")
            refresh = gr.Button("读取当前结果", elem_id="report-refresh")

            def load_report(request: gr.Request):
                try:
                    result = _current(facade, request)
                except gr.Error as error:
                    message = "审查记录读取失败：" + error.message
                    waiting = empty("审查记录读取失败", error.message)
                    return (text(message), waiting, {"status": "unavailable", "message": error.message},
                            "审查结果尚未取得。", waiting, "当前未取得模型调用记录。", waiting, "",
                            text(message), "", False, "")
                if not result:
                    title, message = _missing_review(facade)
                    waiting = empty(title, message)
                    return (message, waiting, {}, "审查结果尚未取得。", waiting,
                            "当前未取得模型调用记录。", waiting, "", message, "", False, "")
                view, layer = report_view(result), report_layers(result)
                headers = ["条款", "类别", "原文", "规则信号", "命中规则", "复核意见"]
                return (view.mode + "\n\n" + view.summary, table(headers, layer.raw_rows), layer.raw_json,
                        layer.filter_summary, table(headers, view.clause_rows), view.llm_metadata,
                        table(["条款", "建议类别", "建议等级", "原文证据", "复核建议", "候选法条"], view.llm_rows),
                        table(["条款", "原规则", "展示", "模型", "复核说明"], layer.differences), view.markdown,
                        view.review_id, False, "")

            def export_report(selected_review, confirmed, request: gr.Request):
                if not confirmed:
                    raise gr.Error("请先确认导出当前报告。")
                if not selected_review:
                    raise gr.Error("尚未选择可导出的报告。")
                _invoke(facade, "get_review", request, selected_review)
                return protected_link("/api/review/" + quote(selected_review, safe="") + "/report", "下载真实 Markdown 报告")

            outputs = [summary, raw_table, raw, filtering, shown_table, llm_summary, suggestions, differences, markdown, review_id, confirm, download]
            page.load(load_report, None, outputs, api_name=False)
            refresh.click(load_report, None, outputs, api_name=False)
            export.click(export_report, [review_id, confirm], download, api_name=False)
    pages[PAGE_PATHS["report"]] = page

    with _blocks("合同版本对比") as page:
        with design_shell("version-diff", "合同版本对比", "比较两份真实文件，或同一合同的两次历史审查；载体差异不自动等于法律修订。"):
            _index_status(facade, page, "version-diff")
            status = gr.HTML(elem_classes="od-html")
            with gr.Row(elem_classes="od-grid-2"):
                with gr.Column(elem_classes="panel", min_width=0):
                    gr.Markdown("## 左侧版本")
                    left_id = gr.Dropdown(label="历史左版本", choices=[], value=None, elem_id="diff-left-review")
                    left_file = gr.File(label="或选择左侧真实文件", type="filepath", file_types=[".txt", ".docx", ".pdf"], elem_id="diff-left-file")
                with gr.Column(elem_classes="panel", min_width=0):
                    gr.Markdown("## 右侧版本")
                    right_id = gr.Dropdown(label="历史右版本", choices=[], value=None, elem_id="diff-right-review")
                    right_file = gr.File(label="或选择右侧真实文件", type="filepath", file_types=[".txt", ".docx", ".pdf"], elem_id="diff-right-file")
            compare = gr.Button("比较版本", variant="primary", elem_id="diff-compare")
            with gr.Column(elem_classes="panel"):
                gr.HTML('<div class="legend"><span class="legend-item"><span class="legend-mark legend-remove"></span>删除</span>'
                        '<span class="legend-item"><span class="legend-mark legend-add"></span>新增</span>'
                        '<span class="legend-item"><span class="legend-mark legend-change"></span>修改</span></div>', elem_classes="od-html")
                result_view = gr.HTML(empty("等待双文本", "选择两份真实文件，或同一合同的两个历史版本。"), elem_id="diff-result", elem_classes="od-html")
                with gr.Accordion("完整条款对齐、原文与风险变化", open=False):
                    result_json = gr.JSON(value={})

            def load_diff(request: gr.Request):
                data = _invoke(facade, "library", request)
                choices = review_choices(data)
                return database_notice(data), gr.Dropdown(choices=choices, value=None), gr.Dropdown(choices=choices, value=None)

            def compare_versions(lid, rid, lpath, rpath, request: gr.Request):
                result = _invoke(facade, "compare", request, left_id=lid or "", right_id=rid or "",
                                 left_path=lpath, right_path=rpath)
                return render_diff(result), result

            page.load(load_diff, None, [status, left_id, right_id], api_name=False)
            compare.click(compare_versions, [left_id, right_id, left_file, right_file], [result_view, result_json], api_name=False)
    pages[PAGE_PATHS["version-diff"]] = page

    with _blocks("数据可视化") as page:
        with design_shell("analytics", "数据可视化", "五张图均从当前身份可访问的真实审查记录聚合；每图显示分母和来源。"):
            _index_status(facade, page, "analytics")
            status = gr.HTML(elem_id="analytics-status", elem_classes="od-html")
            charts = []
            for offset in (0, 2):
                with gr.Row(elem_classes="od-grid-2"):
                    charts.extend(gr.HTML(pending(), elem_id="analytics-chart-" + str(i + 1), elem_classes="od-html") for i in range(offset, offset + 2))
            charts.append(gr.HTML(pending(), elem_id="analytics-chart-5", elem_classes="od-html"))
            refresh = gr.Button("刷新真实统计", elem_id="analytics-refresh")

            def load_analytics(request: gr.Request):
                data = _invoke(facade, "analytics", request)
                actual = data.get("charts") or []
                return (database_notice(data), *[chart_html(actual[i]) if i < len(actual)
                                                else empty("暂无数据", "该统计当前未返回，不填充示例。") for i in range(5)])

            page.load(load_analytics, None, [status, *charts], api_name=False)
            refresh.click(load_analytics, None, [status, *charts], api_name=False)
    pages[PAGE_PATHS["analytics"]] = page

    with _blocks("注册登录与合同资料库") as page:
        with design_shell("auth-library", "注册登录与合同资料库", "免登录与注册双模式；当前匿名会话可注册后认领，其他人的资料始终隔离。"):
            _index_status(facade, page, "auth-library")
            status = gr.HTML(elem_id="library-status", elem_classes="od-html")
            with gr.Accordion("注册／登录／退出", open=True):
                gr.HTML(auth_forms(), elem_id="workspace-auth-forms", elem_classes="od-html")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 我的合同资料\n仅展示真实入库且当前身份有权限的记录。")
                with gr.Row():
                    query = gr.Textbox(label="标题或合同标识", elem_id="library-query")
                    kind = gr.Textbox(label="类型（留空为全部）", elem_id="library-type-filter")
                with gr.Row():
                    after = gr.Textbox(label="开始日期 YYYY-MM-DD（可选）", elem_id="library-date-from")
                    before = gr.Textbox(label="结束日期 YYYY-MM-DD（可选）", elem_id="library-date-to")
                search = gr.Button("筛选／刷新资料库", elem_id="library-search")
                listing = gr.HTML(pending(), elem_id="library-rows", elem_classes="od-html")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 合同详情与操作")
                selected = gr.Dropdown(label="选择真实合同", choices=[], value=None, elem_id="library-selected-contract")
                view_button = gr.Button("查看最新审查详情", elem_id="library-open")
                detail = gr.HTML(empty("尚未选择合同", "选择当前列表中的合同后查看详情。"), elem_id="library-detail", elem_classes="od-html")
                with gr.Row():
                    confirm_delete = gr.Checkbox(label="确认删除所选合同的业务归档（不删除原文件）", value=False, elem_id="library-delete-confirm")
                    delete = gr.Button("删除所选归档", variant="stop", elem_id="library-delete")
                with gr.Row():
                    confirm_export = gr.Checkbox(label="确认导出所选合同资料", value=False, elem_id="library-export-confirm")
                    export = gr.Button("准备合同导出", elem_id="library-export")
                operation = gr.HTML(elem_id="library-operation", elem_classes="od-html")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 注册后认领匿名记录\n必须同时持有当前匿名会话和登录身份，不能凭审查UUID认领。")
                claim_confirm = gr.Checkbox(label="确认将当前匿名会话记录认领到已登录账户", value=False, elem_id="library-claim-confirm")
                claim = gr.Button("认领当前匿名记录", elem_id="library-claim")
                claim_result = gr.HTML(elem_id="library-claim-result", elem_classes="od-html")

            def load_library(request: gr.Request):
                return filter_library("", "", "", "", request)

            def filter_library(q, selected_kind, date_from, date_to, request: gr.Request):
                data = _invoke(facade, "library", request, query=q, contract_type=selected_kind,
                               date_from=date_from, date_to=date_to)
                rows = contract_rows(data)
                return database_notice(data), table(["合同", "标识", "类别", "创建时间", "审查次数", "归属"], rows), gr.Dropdown(choices=library_choices(data), value=None), False, False

            def show_contract(contract, request: gr.Request):
                data = _invoke(facade, "library", request)
                item = next((item for item in data.get("items", []) if str(item.get("id")) == str(contract)), None)
                if not item:
                    raise gr.Error("请选择当前身份可访问的合同。")
                review = item.get("latest_review_id")
                html = details("真实合同元数据", item)
                if review:
                    html += '<a class="btn btn-primary" href="' + text(report_link(review)) + '">打开真实审查报告</a>'
                return html

            def delete_contract(contract, confirmed, request: gr.Request):
                if not confirmed:
                    raise gr.Error("请先勾选删除确认。")
                data = _invoke(facade, "delete_contract", request, contract, confirmed=True)
                return notice(data.get("message", "删除操作已完成，请刷新列表。")), False

            def export_contract(contract, confirmed, request: gr.Request):
                if not confirmed:
                    raise gr.Error("请先勾选导出确认。")
                url = _invoke(facade, "export_link", request, contract, confirmed=True)
                return protected_link(url, "下载当前合同资料")

            def claim_records(confirmed, request: gr.Request):
                if not confirmed:
                    raise gr.Error("请先确认认领当前匿名记录。")
                data = _invoke(facade, "claim", request)
                return notice(data.get("message", "认领操作已返回，请刷新资料库。")), False

            outputs = [status, listing, selected, confirm_delete, confirm_export]
            page.load(load_library, None, outputs, api_name=False)
            search.click(filter_library, [query, kind, after, before], outputs, api_name=False)
            view_button.click(show_contract, selected, detail, api_name=False)
            delete.click(delete_contract, [selected, confirm_delete], [operation, confirm_delete], api_name=False)
            export.click(export_contract, [selected, confirm_export], operation, api_name=False)
            claim.click(claim_records, claim_confirm, [claim_result, claim_confirm], api_name=False)
    pages[PAGE_PATHS["auth-library"]] = page

    with _blocks("合同履约提醒") as page:
        with design_shell("obligation", "合同履约提醒", "正文可提取明确日期候选，核验后由用户保存；按30／60／90天窗口检查并生成站内通知。"):
            _index_status(facade, page, "obligation")
            status = gr.HTML(elem_id="obligation-status", elem_classes="od-html")
            metrics = gr.HTML(elem_id="obligation-metrics", elem_classes="od-html")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 提醒列表\n没有日期时保持空列表，不用来源日期或法条日期代替。")
                listing = gr.HTML(pending(), elem_id="obligation-rows", elem_classes="od-html")
                notifications = gr.HTML(elem_id="obligation-notifications", elem_classes="od-html")
            with gr.Accordion("有依据的人工录入", open=True):
                contract = gr.Dropdown(label="所属真实合同", choices=[], value=None, elem_id="obligation-contract")
                extract_date = gr.Button("从所选合同最新正文抽取日期候选", elem_id="obligation-extract-date")
                date_candidate = gr.JSON(value={}, label="日期原文、偏移与抽取结果", elem_id="obligation-date-candidate")
                description = gr.Textbox(label="履约事项", lines=2, elem_id="obligation-description")
                due = gr.Textbox(label="到期日期 YYYY-MM-DD", value="", elem_id="obligation-due-date")
                note = gr.Textbox(label="日期来源与依据（必填）", lines=2, elem_id="obligation-source-note")
                gr.Markdown("无日期或有歧义时保持空白。请核对原文后再保存，保存按用户确认录入留审计，不自动创建提醒。")
                save = gr.Button("保存真实履约事项", variant="primary", elem_id="obligation-save")
                operation = gr.HTML(elem_id="obligation-operation", elem_classes="od-html")
            with gr.Row():
                refresh = gr.Button("刷新履约列表", elem_id="obligation-refresh")
                trigger = gr.Button("手动检查30／60／90天窗口", elem_id="obligation-trigger")
            gr.HTML(notice("调度器仅在本机服务运行期间执行；未配置或未获授权时不发送外部邮件，站内通知可独立使用。"), elem_classes="od-html")

            def load_obligations(request: gr.Request):
                data = _invoke(facade, "obligations", request)
                m = data.get("metrics") or {}
                cards = metric_cards([("30天内", m.get("within_30"), "有明确日期的真实义务"),
                                      ("60天内", m.get("within_60"), "包含30天窗口"),
                                      ("90天内", m.get("within_90"), "包含30／60天窗口"),
                                      ("已过期", m.get("expired"), "不推断未录入日期")])
                rows = [[item.get("contract_title", item.get("contract_id")), item.get("description", item.get("content")),
                         item.get("due_date"), item.get("source_kind"), item.get("source_note"), item.get("status")]
                        for item in data.get("items", [])]
                notes = [[item.get("created_at_utc"), item.get("threshold_days", item.get("threshold")), item.get("status"),
                          item.get("channel"), item.get("message")] for item in data.get("notifications", [])]
                return (database_notice(data), cards, table(["合同", "履约事项", "到期日", "日期来源", "依据", "状态"], rows,
                                                            message="暂无履约日期，公开空白模板不能形成真实提醒。"),
                        table(["生成时间", "窗口天数", "状态", "渠道", "消息"], notes, message="暂无站内通知。"),
                        gr.Dropdown(choices=library_choices({"items": data.get("contracts", [])}), value=None))

            def save_obligation(selected_contract, desc, date, source_note, candidate, request: gr.Request):
                if not selected_contract or not str(desc).strip() or not str(date).strip() or not str(source_note).strip():
                    raise gr.Error("请选择合同并填写履约事项、真实到期日期与日期依据。")
                data = save_obligation_from_form(facade, request, selected_contract, desc, date, source_note, candidate)
                return notice(data.get("message", "履约事项已保存，请刷新列表核对。"))

            def trigger_reminders(request: gr.Request):
                data = _invoke(facade, "run_reminders", request)
                return notice(data.get("message", "到期窗口检查已返回，请刷新查看实际通知。")) + details("实际调度返回", data)

            outputs = [status, metrics, listing, notifications, contract]
            page.load(load_obligations, None, outputs, api_name=False)
            refresh.click(load_obligations, None, outputs, api_name=False)
            def extract_date_fields(selected_contract, request: gr.Request):
                if not selected_contract:
                    raise gr.Error("请先选择所属真实合同。")
                candidate = _invoke(facade, "due_date_candidate", request, selected_contract)
                return candidate, *due_date_fields(candidate), notice(candidate["message"])

            contract.change(lambda: ({}, "", "", "", ""), None,
                            [date_candidate, description, due, note, operation], api_name=False)
            extract_date.click(extract_date_fields, contract,
                               [date_candidate, description, due, note, operation], api_name=False)
            save.click(save_obligation, [contract, description, due, note, date_candidate], operation, api_name=False)
            trigger.click(trigger_reminders, None, operation, api_name=False)
    pages[PAGE_PATHS["obligation"]] = page
    if include_human_review:
        from src.ui.human_review import build_human_review_page
        pages[PAGE_PATHS['human-review']] = build_human_review_page(facade, human_review_store)
    return pages


def render_diff(result: dict) -> str:
    """Display explicit added/deleted/modified labels and exact returned text."""
    content = notice(result.get("message") or "文本提取差异不自动代表合同条款法律修订。")
    content += details("比较来源与统计", {key: result.get(key) for key in ("left", "right", "summary", "source", "risk_changes")})
    entries = result.get("clause_changes", result.get("changes", result.get("clause_diff", []))) or []
    if isinstance(entries, dict):
        entries = entries.get("changes", entries.get("items", []))
    labels = {"insert": ("新增", "add"), "add": ("新增", "add"), "added": ("新增", "add"),
              "delete": ("删除", "remove"), "deleted": ("删除", "remove"), "remove": ("删除", "remove"), "removed": ("删除", "remove"),
              "replace": ("修改", "change"), "modified": ("修改", "change"), "modify": ("修改", "change"),
              "unchanged": ("未变", "unchanged")}
    for entry in entries if isinstance(entries, list) else []:
        has_change = "change" in entry
        kind = str((entry.get("change") if has_change else
                    entry.get("kind", entry.get("tag", entry.get("operation", "")))) or "")
        if not has_change and kind in {"equal", "unchanged"}:
            continue
        label, css = labels.get(kind, ("差异", "change"))
        content += '<section class="panel"><h3 class="diff-' + css + '">' + text(label) + '</h3><div class="grid-2">'
        for side in ("left", "right"):
            value = entry.get(side + "_text", entry.get(side, ""))
            content += '<pre class="json-box diff-' + css + '">' + text(value) + '</pre>'
        content += '</div>' + details("条款对齐与真实风险变化", entry) + '</section>'
    unified = result.get("unified_diff", result.get("text_diff", ""))
    if unified:
        content += '<h3>逐行文本差异</h3><pre class="document-scroll">' + text(unified) + '</pre>'
    if not entries and not unified:
        content += empty("未返回差异条目", "可能为相同文本，详细比较结果请展开原始返回。")
    return content
