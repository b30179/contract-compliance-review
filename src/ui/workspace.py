"""Nine native Gradio pages bound to the permission-aware workspace facade."""
from __future__ import annotations

from datetime import datetime, timezone
from contextlib import contextmanager
from html import escape
from inspect import signature
import base64
import json
from typing import Any
from urllib.parse import quote, urlencode

import gradio as gr

from src.ui.app import collaboration_view, report_layers, report_view
from src.ui.account_bar import account_link
from src.ui.collaboration_viz import (
    COLLAB_INTERACTION_JS,
    render_arbitration_matrix,
    render_collaboration_topology,
    render_completeness_and_stance_panel,
    render_llm_multi_agent_panel,
    render_observability_panel,
)
from src.ui.layout import design_shell
from src.ui.navigation import LIBRARY_PATH, NAVIGATION
from src.ui.ocr_tables import ocr_tables_html
from src.ui.advisory import ADVISORY_ACTIONS_JS, ORIGINAL_POSITION_JS, render_advisory
from src.ui.pdf_evidence import page_ranges, pages_for_span, render_pdf_evidence
from src.ui.finding_review import finding_evidence_query, finding_review_download, mount_finding_review
from src.services.finding_review_report import render_review_items, review_progress
from src.agents.risk_state import (
    TEMPLATE_BLANK_NOTICE_TITLE, review_risk_score_state, risk_score_state_label, risk_score_state_note,
)
from src.agents.rule_basis import finding_basis
from src.agents.template_blank import TEMPLATE_BLANK_NOTICE
from src.agents.scenario import SCENARIO_UNRESOLVED, allowed_scenario_labels
from src.agents.revision_llm import render_revision_llm_html
from src.services.review_history import same_content_message
from src.version_diff.service import ComparisonInputError

PAGE_PATHS = {key: path for key, path, _ in NAVIGATION}
OBLIGATION_STATUS = {"open": "待履约", "completed": "已完成", "cancelled": "已取消"}
_PHASE_STATUS_LABELS = {
    "success": "已完成",
    "skipped": "已跳过",
    "error": "执行异常",
    "empty": "无条款",
    "partial": "部分完成",
    "disabled": "未启用",
    "failed": "执行失败",
}
_CHANNEL_LABELS = {
    "in_app": "站内通知",
    "smtp": "邮件通知",
    "email": "邮件通知",
}
_SOURCE_KIND_LABELS = {
    "manual": "人工核验录入",
    "candidate": "正文抽取核验",
}


def _default_review_mode(facade) -> tuple[str, bool]:
    """云模型已启用且已配置密钥时默认选中智能模式，否则回落离线规则。"""
    service = getattr(facade, "service", None)
    cfg = getattr(service, "llm_runtime_config", None) if service is not None else None
    if cfg is None:
        try:
            from src.services.llm_engine import LLMRuntimeConfig
            cfg = LLMRuntimeConfig.from_environment()
        except Exception:
            cfg = None
    if cfg is not None and getattr(cfg, "enabled", False) and bool(getattr(cfg, "api_key", None)):
        return "auto", True
    try:
        from src.services.llm import LLMConfig
        legacy_cfg = LLMConfig.from_environment(read_key=False)
        if legacy_cfg.enabled and legacy_cfg.approved and legacy_cfg.approval_problem() is None:
            return "auto", True
    except Exception:
        pass
    return "rule_based", False


def _confirmed_review_mode(mode, confirmed):
    if mode == "auto" and confirmed is not True:
        raise gr.Error("启用云模型前，请在审查模式下确认本次发送范围，或切回仅离线规则。")
    return mode or "rule_based"


def _require_cloud_confirmation(confirmed_cloud: bool, action_label: str) -> None:
    """所有次级云端大模型按钮执行前必须完成当次显式勾选确认。"""
    if confirmed_cloud is not True:
        raise gr.Error(f"请先勾选确认本次发送范围，再{action_label}。")


def _bind_cloud_action(button, confirm_box, callback, inputs, outputs, *, reset_triggers=()):
    """为次级云端触发按钮绑定一次性确认复选框：点击后自动复位并传递本次确认状态。"""
    if reset_triggers:
        gr.on(
            list(reset_triggers),
            lambda: False,
            None,
            confirm_box,
            queue=False,
            api_name=False,
            show_progress="hidden",
        )
    submitted_consent = gr.Checkbox(value=False, visible=False)
    clicked = button.click(
        lambda confirmed: (False, confirmed is True),
        confirm_box,
        [confirm_box, submitted_consent],
        queue=False,
        api_name=False,
        show_progress="hidden",
    )
    return clicked.success(callback, [*inputs, submitted_consent], outputs, api_name=False)


def _env_status_badges(facade) -> str:
    """生成上传页右侧直观的云模型与 OCR 状态徽章。"""
    _, cloud_ready = _default_review_mode(facade)
    ocr_enabled = False
    try:
        from src.data_loader.ocr_runtime import ocr_status
        st = ocr_status()
        ocr_enabled = bool(st.get("enabled") or st.get("available"))
        ocr_label = "本机 OCR 已开启" if ocr_enabled else "本机 OCR 未开启"
    except Exception:
        ocr_label = "本机 OCR 待核"
    cloud_cls = "status-ready" if cloud_ready else "status-stub"
    cloud_text = "云端大模型多 Agent 已就绪" if cloud_ready else "当前仅离线规则可用"
    ocr_cls = "status-ready" if ocr_enabled else "status-stub"
    return (
        '<div class="od-env-badges" aria-label="能力状态">'
        f'<span class="status-pill {cloud_cls}">{cloud_text}</span>'
        f'<span class="status-pill {ocr_cls}">{ocr_label}</span>'
        '</div>'
    )


UPLOAD_PROGRESS_JS = """
(() => {
  if (typeof element === "undefined" || !element || typeof document === "undefined") return;
  let timer = null;
  const clearTimer = () => {
    if (timer) {
      clearInterval(timer);
      timer = null;
    }
  };
  const renderProgress = (seconds, modeText) => {
    const steps = [
      "1. 解析合同正文与结构切分",
      "2. 规则红线与本地法规 RAG 检索",
      "3. 多 Agent 并发审查与语义深审",
      "4. 护栏核验与生成审查报告"
    ];
    const activeIdx = seconds < 2 ? 0 : seconds < 5 ? 1 : seconds < 14 ? 2 : 3;
    const isAuto = /智能|auto|大模型/i.test(modeText || "");
    const hint = isAuto
      ? "正在调用多 Agent 与云端大模型深度审查（通常约 15–20 秒），请稍候…"
      : "正在执行本地规则与专家协同审查，请稍候…";
    element.innerHTML = `
      <div class="od-upload-progress" role="status" aria-live="polite">
        <div class="od-upload-progress-head">
          <strong>${hint}</strong>
          <span class="numeric">已耗时 ${seconds} 秒</span>
        </div>
        <div class="od-progress-steps">
          ${steps.map((label, idx) => {
            const cls = idx < activeIdx ? "is-done" : idx === activeIdx ? "is-active" : "";
            return `<div class="od-progress-step ${cls}">${label}</div>`;
          }).join("")}
        </div>
      </div>
    `;
  };
  document.addEventListener("click", (event) => {
    const btn = event.target.closest("#workspace-review-submit");
    if (!btn) return;
    const fileBox = document.querySelector("#workspace-contract-file");
    const fileText = fileBox ? (fileBox.innerText || "") : "";
    const hasFile = Boolean(
      fileBox && (
        fileBox.querySelector(".file-preview, table, a[download]")
        || /\\.(txt|docx|pdf)\\b/i.test(fileText)
      )
    );
    if (!hasFile) return;
    clearTimer();
    const startedAt = Date.now();
    const modeEl = document.querySelector("#workspace-review-mode");
    const modeText = modeEl ? (modeEl.innerText || "") : "";
    renderProgress(0, modeText);
    timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - startedAt) / 1000);
      renderProgress(elapsed, modeText);
    }, 500);
  });
  if (typeof watch === "function") {
    watch("value", () => clearTimer());
  }
})();
""".strip()


def text(value: Any) -> str:
    return escape("—" if value is None else str(value), quote=True)


def empty(title="暂无数据", message="请先上传并审查一份真实合同。", *, upload=False) -> str:
    action = ('<div class="od-actions"><a class="btn btn-primary" href="' + PAGE_PATHS["upload"]
              + '">上传合同</a></div>') if upload else ""
    return '<div class="od-empty"><h2>' + text(title) + '</h2><p>' + text(message) + '</p>' + action + '</div>'


def notice(message: Any) -> str:
    return '<p class="source-note">' + text(message) + '</p>'


def risk_state_notice(result: dict) -> str:
    state_id, _ = review_risk_score_state(result)
    return ('<aside class="od-scope-note"><strong>' + text(risk_score_state_label(state_id))
            + '</strong><p>' + text(risk_score_state_note(state_id)) + '</p></aside>')


def history_notice_html(result: dict) -> str:
    history = result.get("same_content_history")
    message = same_content_message(history)
    if not message or not isinstance(history.get("review_id"), str) or not isinstance(result.get("review_id"), str):
        return ""
    query = urlencode({"left_id": history["review_id"], "right_id": result["review_id"]})
    href = PAGE_PATHS["version-diff"] + "?" + query
    return ('<aside class="od-scope-note"><p>' + text(message)
            + '</p><a class="btn btn-secondary" href="' + text(href) + '">查看两次审查差异</a></aside>')


def comparison_prefill(choices: list[tuple[str, str]], query: dict) -> tuple[str | None, str | None]:
    allowed = {identifier for _, identifier in choices}
    left, right = query.get("left_id"), query.get("right_id")
    if left in allowed and right in allowed and left != right:
        return left, right
    return None, None


def revision_upload_link(contract_id: str, review_id: str) -> str:
    return PAGE_PATHS["upload"] + "?" + urlencode({"contract_id": contract_id, "base_review_id": review_id})


def version_workflow_actions(result: dict, contract_id: str = "") -> str:
    rid = result.get("review_id")
    cid = contract_id or result.get("db_contract_id")
    actions = []
    if rid and cid:
        actions.append(workspace_action(revision_upload_link(cid, rid), "上传修订版"))
        evolution = LIBRARY_PATH + "?" + urlencode({"evolution_contract_id": cid}) + "#library-evolution-section"
        actions.append(workspace_action(evolution, "查看版本演变"))
    origin = result.get("version_origin") or {}
    previous = origin.get("source_review_id")
    if previous:
        actions.append(workspace_action(report_link(previous) + "&section=signoff#report-signoff-accordion",
                                        "查看来源报告与签核"))
    if previous and rid and cid and origin.get("association") == "linked":
        query = urlencode({"left_id": previous, "right_id": rid})
        actions.append(workspace_action(PAGE_PATHS["version-diff"] + "?" + query, "对比本版与基准"))
    return '<div class="od-actions">' + "".join(actions) + "</div>" if actions else ""


def template_blank_notice(result: dict) -> str:
    rule = result.get('rule_result') or {}
    blank = result.get('template_blank') or (rule.get('extraction_result') or {}).get('template_blank') or {}
    if not isinstance(blank, dict) or blank.get('is_mostly_blank') is not True:
        return ''
    return ('<aside class="od-scope-note od-template-blank" role="status" aria-label="输入充分性提示">'
            '<strong>' + text(TEMPLATE_BLANK_NOTICE_TITLE) + '</strong><p>'
            + text(TEMPLATE_BLANK_NOTICE) + '</p></aside>')


def advisory_panel(facade, request, result):
    history = None
    if callable(getattr(facade, 'adoption_history', None)):
        try:
            history = facade.adoption_history(request, result['review_id'])
        except Exception:
            history = {'records': [], 'revision': 'unavailable', 'skipped_rows': [],
                       'message': '建议采纳台账暂不可读；审查结果仍可查看，未改任何记录。'}
    llm_ma = result.get("llm_multi_agent") if isinstance(result, dict) else None
    has_active_ma = (
        isinstance(llm_ma, dict)
        and llm_ma.get("status") in {"success", "partial"}
        and bool(llm_ma.get("semantic_findings") or llm_ma.get("rewrites"))
    )
    return render_advisory(result, history=history, collapsed=has_active_ma)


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
    date = '<span>法规审查日期 <span class="numeric">' + text(state["as_of"]) + '</span></span>' if state.get("as_of") else ""
    from src.data_loader.ocr_runtime import ocr_status
    message = state.get("message") or "尚未取得准备状态。"
    pill = "status-ready" if status == "ready" else "status-stub"
    return ('<section class="od-service-bar" aria-label="审查服务状态" data-index-status="'
            + text(status or "unknown") + '"><span role="status" class="status-pill od-index-pill '
            + pill + '">' + title + '</span>' + date
            + '<details class="od-service-detail"><summary>服务详情</summary><div>'
            + (notice(message) if status == "ready" else "") + notice(context)
            + notice("OCR：" + ocr_status()["message"]) + '</div></details>'
            + ('<div class="od-service-message">' + notice(message) + '</div>' if status != "ready" else "")
            + '</section>')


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
    return '<details><summary>' + text(title) + '</summary><div><pre class="json-box" tabindex="0">' + text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str)) + '</pre></div></details>'


def risk_badge(value: Any, label: Any = None) -> str:
    risk_class = {"高": "risk-high", "中": "risk-medium", "低": "risk-low"}.get(str(value), "")
    return '<span class="badge ' + risk_class + '">' + text(value if label is None else label) + '</span>'


def _table_markup(headers: list[str], cells: list[list[str]], *, message: str, kind: str) -> str:
    """Render cells already escaped by the callers; kind is a local style name."""
    body = ''.join('<tr>' + ''.join('<td>' + cell + '</td>' for cell in row) + '</tr>' for row in cells)
    if not body:
        body = '<tr><td colspan="' + str(len(headers)) + '">' + text(message) + '</td></tr>'
    scroll = ' od-clause-scroll" tabindex="0" role="region" aria-label="条款结果表"' if kind == "clause" else '"'
    return ('<div class="data-table-wrap' + scroll + '><table class="data-table od-' + kind + '-table"><thead><tr>'
            + ''.join('<th scope="col">' + text(item) + '</th>' for item in headers)
            + '</tr></thead><tbody>' + body + '</tbody></table></div>')


def table(headers: list[str], rows: list[list[Any]], *, message="暂无数据", kind="standard", risk_column=None) -> str:
    return _table_markup(headers, [[risk_badge(value) if i == risk_column else text(value)
                                   for i, value in enumerate(row)] for row in rows], message=message, kind=kind)


def _threshold_label(value: Any) -> str:
    """将通知窗口值映射为可读中文，隐藏内部持久值-1。"""
    if value == -1 or str(value) == "-1":
        return "已逾期"
    text_val = str(value or "").strip()
    if "已逾期" in text_val:
        return "已逾期"
    if text_val.isdigit():
        return f"{text_val} 天"
    return text_val or "—"


def local_time_text(value: Any, *, include_seconds: bool = False) -> str:
    """将 ISO UTC 时间戳转换为本地时间文本（不含微秒与时区后缀）。"""
    if not value:
        return "—"
    try:
        stamp = datetime.fromisoformat(str(value))
    except ValueError:
        return str(value)
    if stamp.tzinfo is None:
        return str(value)
    fmt = "%Y-%m-%d %H:%M:%S" if include_seconds else "%Y-%m-%d %H:%M"
    return stamp.astimezone().strftime(fmt)


def local_time(value: Any, *, include_seconds: bool = False) -> str:
    """渲染本地时区时间标签，同时在 title 中保留原始 UTC 供追溯。"""
    try:
        stamp = datetime.fromisoformat(str(value))
    except ValueError:
        return text(value)
    if stamp.tzinfo is None:
        return text(value)
    original = text(value)
    fmt = "%Y-%m-%d %H:%M:%S" if include_seconds else "%Y-%m-%d %H:%M"
    return ('<time class="numeric" datetime="' + original + '" title="UTC：' + original + '">'
            + stamp.astimezone().strftime(fmt) + '</time>')


def notification_table(items: list[dict], *, ready=True, open_revisions: dict | None = None) -> str:
    labels = {'created_in_app': '站内提醒', 'accepted_by_smtp': '已发送（不代表已投递到收件箱）',
              'failed_not_retried': '发送失败', 'pending': '发送结果待确认（不自动重试）'}
    rows = []
    for item in items:
        status = item.get('status')
        label = labels.get(status, '状态未确认')
        if open_revisions is not None and open_revisions.get(item["obligation_id"]) != item["revision"]:
            label = '历史记录 · ' + label
        if item.get("contract_archived"):
            label += " · 合同已归档"
        pill = 'status-stub' if status in {'failed_not_retried', 'pending'} else ''
        channel_raw = str(item.get('channel') or '')
        channel_label = _CHANNEL_LABELS.get(channel_raw, channel_raw or '—')
        rows.append([local_time(item.get('created_at_utc'), include_seconds=True),
                     text(_threshold_label(item.get('threshold_days', item.get('threshold')))),
                     text(item.get('due_date') or '日期待核'),
                     '<span class="status-pill ' + pill + '">' + text(label) + '</span>',
                     text(channel_label), text(item.get('message'))])
    return _table_markup(['生成时间', '提醒窗口', '通知记录到期日', '状态', '通知渠道', '消息'], rows,
                         message='暂无站内通知。' if ready else '站内通知暂不可读。', kind='standard')


def reminder_run_status(data: dict) -> str:
    scheduler = data.get("scheduler") or {}
    automatic = scheduler.get("last_run")
    auto_label = "自动调度运行中" if scheduler.get("running") else "自动调度当前未运行"
    if automatic:
        actor = "启动补检" if automatic.get("actor") == "startup_catchup" else "定时检查"
        outcome = {"success": "已完成", "partial": "部分完成", "unavailable": "暂不可用"}
        completed = local_time_text(automatic.get("completed_at_utc"), include_seconds=True)
        auto_label += f"。最近{actor} {outcome.get(automatic.get('status'), '状态待核')}，" \
                      f"完成时间 {completed if completed != '—' else '待核'}"
    manual = data.get("last_manual_run")
    if not manual:
        return notice(auto_label + "。") + notice("本进程暂无当前身份的手动检查记录。")
    return (notice(auto_label + "。") + notice("最近手动检查（当前身份，本进程）：" + manual["message"])
            + details("查看手动检查结果和时间", manual))


def metric_cards(items: list[tuple[str, Any, str]]) -> str:
    return '<div class="grid-4">' + ''.join(
        '<article class="metric-card" data-kind="business"><p class="metric-label">' + text(label)
        + '</p><strong class="metric-value">' + text(value) + '</strong><p class="metric-desc">'
        + text(description) + '</p></article>' for label, value, description in items) + '</div>'


def database_notice(data: dict) -> str:
    state = data.get("db_status") or {}
    identity = data.get("identity") or {}
    kind = identity.get("kind")
    label = ("注册用户" if kind in {"user", "registered", "authenticated"}
             else "匿名会话" if kind == "anonymous" else "当前资料范围")
    return ('<div class="od-scope-note"><span class="tag">' + label + '</span>'
            + notice(data.get("message") or state.get("message") or "仅展示当前身份可访问的记录。") + '</div>')


def utc_time(value: Any) -> str:
    try:
        stamp = datetime.fromisoformat(str(value))
    except ValueError:
        return text(value)
    if stamp.tzinfo is None:
        return text(value)
    original = text(value)
    return ('<time class="numeric" datetime="' + original + '" title="' + original + '">'
            + stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M") + '</time>')


def contract_table(data: dict, *, filtered=False, archived=False) -> str:
    rows = data.get("items", data.get("contracts", []))
    if not rows:
        if (data.get("db_status") or {}).get("status") != "ready":
            return empty("合同资料暂不可读", data.get("message") or "请核对数据库状态后刷新。")
        if archived:
            return empty("暂无已归档合同", "归档后可在这里查阅历史审查。")
        return (empty("未返回合同记录", "请核对筛选条件和上方状态。") if filtered
                else empty("暂无入库合同", "上传并审查后，可以从此处继续查看报告。", upload=True))
    cells = []
    for item in rows:
        latest = item.get("latest_review_id")
        link = (LIBRARY_PATH + "?" + urlencode({"tab": "archive", "review_id": latest})
                if archived else report_link(latest)) if latest else None
        raw_kind = str(item.get("contract_type") or "").strip()
        scenario = str(item.get("latest_review_scenario") or "").strip()
        if raw_kind in {"", "其他"} and scenario and scenario not in {"未记录", "未确定"}:
            kind_cell = '<span class="tag od-tag-auto">' + text(scenario) + ' · 自动识别</span>'
        else:
            kind_cell = text(raw_kind or "其他")
        actions = ('<a class="od-inline-link" href="' + text(link) + '">查看报告</a>') if link else "—"
        if latest and item.get("id") and not archived:
            href = revision_upload_link(str(item["id"]), latest)
            actions += ' <a class="od-inline-link" href="' + text(href) + '">上传修订版</a>'
        cells.append([
            '<strong title="合同标识：' + text(item.get("id")) + '">' + text(item.get("title")) + '</strong>',
            kind_cell,
            text(scenario or "未记录"),
            local_time(item.get("archived_at_utc" if archived else "created_at_utc")),
            '<span class="numeric">' + text(item.get("review_count")) + '</span>',
            actions,
        ])
    date_label = "归档时间" if archived else "创建时间"
    return _table_markup(["合同名称", "归档类型", "最新审查场景", date_label, "审查次数", "操作"], cells,
                         message="暂无入库合同。", kind="contract")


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


def comparable_contracts(data: dict) -> dict[str, tuple[str, list[tuple[str, str]]]]:
    groups = {}
    for item in data.get("items", []):
        identifier = item.get("id")
        choices = review_choices({"items": [item]})
        if identifier and len(choices) >= 2:
            groups[str(identifier)] = (str(item.get("title") or identifier) + " · " + str(identifier), choices)
    return groups


def due_date_fields(candidate: dict) -> tuple[str, str]:
    """只预填日期和依据，由用户填写具体履约事项。"""
    due = candidate.get("due_date")
    if candidate.get("status") != "extracted" or not due:
        return "", ""
    evidence = [row for row in candidate.get("candidates", []) if row.get("due_date") == due]
    if not evidence:
        return "", ""
    row = evidence[0]
    note = ("正文抽取候选，保存前须由用户核验确认；审查ID=" + str(candidate.get("review_id"))
            + "；输入SHA256=" + str(candidate.get("input_sha256"))
            + "；原文偏移=" + str(row["start_offset"]) + ":" + str(row["end_offset"])
            + "；原文=" + row["evidence"])
    return str(due), note


def review_page_link(page: str, review_id: str) -> str:
    return PAGE_PATHS[page] + "?review_id=" + quote(str(review_id), safe="")


def report_link(review_id: str) -> str:
    return review_page_link("report", review_id)


def priority_review_panel(result: dict, review_rows=None) -> str:
    """优先展示已保存的高、中级规则信号，并核验原文定位。"""
    original = result.get("rule_result") or {}
    displayed = result.get("display_rule_result") or original
    findings = (displayed.get("compliance_result") or {}).get("findings") or []
    clauses = (original.get("extraction_result") or {}).get("clauses") or original.get("clauses") or []
    source = original.get("text") or ""
    pages = page_ranges(original)
    selected = [finding for level in ("高", "中") for finding in findings if finding.get("risk_level") == level]
    html = ('<h2>优先复核条款</h2><p class="source-note">审查场景：'
            + text(original.get("scenario") or "未记录") + " · "
            + text(result.get("filename") or "文件名未记录") + "</p>")
    if review_rows is not None:
        html += review_progress(review_rows)
    score_state, _ = review_risk_score_state(result)
    if score_state in {"template_blank", "incomplete", "no_clause"}:
        html += notice(risk_score_state_note(score_state))
    if not selected:
        return html + '<p class="source-note">当前没有高、中级规则信号可展示。未判定条款仍需核对。</p>'
    cards = []
    for finding in selected[:3]:
        index = finding.get("clause_index")
        has_index = type(index) is int and index >= 0
        title = (f"条款 {index + 1} · " if has_index else "") + str(finding.get("clause_type") or "类目未记录")
        excerpt = str(finding.get("text") or "")
        basis = finding_basis(finding)
        categories = "、".join(dict.fromkeys(row["category"] for row in basis["rules"])) or basis["category"]
        links = ""
        review_badge = ""
        if result.get("review_id"):
            href = review_page_link("review", result["review_id"])
            label = "打开合同原文"
            if has_index and index < len(clauses):
                clause = clauses[index]
                start, end = clause.get("start_offset"), clause.get("end_offset")
                if (type(start) is int and type(end) is int and 0 <= start < end <= len(source)
                        and source[start:end] == clause.get("text") == excerpt):
                    href += "&" + urlencode({"clause_index": index, "evidence_start": start, "evidence_end": end})
                    label = "定位该条款原文"
                    linked_pages = pages_for_span(pages, start, end)
                    if linked_pages:
                        location = f"第 {linked_pages[0]} 页" if len(linked_pages) == 1 else f"第 {linked_pages[0]}–{linked_pages[-1]} 页"
                        label = "核对原页 · " + location
            links = workspace_action(href, label)
            matches = [row for row in review_rows or [] if row["origin"] == "rule"
                       and row["clause_index"] == index and row["text"] == excerpt] if has_index else []
            if len(matches) == 1:
                item = matches[0]
                done = item["status"] == "reviewed"
                review_badge = '<span class="tag">' + ("已复核" if done else "待复核") + '</span> '
                review_href = report_link(result["review_id"]) + "&" + urlencode({
                    "tab": "finding-review", "finding_id": item["finding_id"],
                })
                links = workspace_action(review_href, "查看人工意见" if done else "核对并复核", primary=True) + links
        cards.append('<li><h3>' + risk_badge(finding["risk_level"], finding["risk_level"] + "级规则信号")
                     + ' ' + review_badge + text(title) + '</h3><p>' + text(excerpt[:140] + ("…" if len(excerpt) > 140 else ""))
                     + '</p><p class="source-note">判定依据：' + text(categories) + '</p>'
                     + '<div class="od-actions">' + links + '</div></li>')
    return (html + f'<p class="source-note">显示 {len(cards)} / {len(selected)} 条高、中级规则信号。完整条款见下方规则信号。</p>'
            + '<ul class="od-priority-list">' + "".join(cards) + '</ul>')


def claim_link(review_id=None) -> str:
    params = {"tab": "claim"}
    if review_id:
        params["review_id"] = review_id
    return LIBRARY_PATH + "?" + urlencode(params)


def workspace_action(href: str, label: str, *, primary=False) -> str:
    return '<a class="btn btn-' + ('primary' if primary else 'secondary') + '" href="' + text(href) + '">' + text(label) + '</a>'


def review_library_action(facade, request, review_id):
    identity = facade.identity(request) if hasattr(facade, "identity") else {}
    if identity.get("kind") == "anonymous":
        return workspace_action(account_link(target=claim_link(review_id)), "保存到我的资料库")
    if identity.get("kind") == "user":
        return workspace_action(LIBRARY_PATH, "打开我的合同资料库")
    return ""


def library_access(identity, review_id=None, *, claim=False):
    kind = identity.get("kind")
    if kind == "anonymous":
        explanation = ("登录后可手动把本浏览器的游客记录转入自己的账户。" if claim
                       else "此处显示本浏览器的游客记录。可直接继续审查，也可登录后确认认领。")
        action = workspace_action(account_link(target=claim_link(review_id) if claim else LIBRARY_PATH),
                                  "登录 / 注册", primary=claim)
    elif kind == "user":
        count = identity.get("claimable_contracts")
        if claim:
            explanation = (f"此浏览器有 {count} 份已入库的游客合同待认领。" if count
                           else "当前未显示已入库的待认领合同。若有暂存的本次会话记录，确认后会先补写再认领。")
            if count is None:
                explanation = "待认领的合同数量暂不可读。"
            explanation += " 请确认当前登录的是要保存这批记录的账户。"
            action = ""
        elif count:
            explanation = f"当前账户的合同与报告在下方。另有 {count} 份本浏览器的游客合同可认领。"
            action = workspace_action(claim_link(review_id), "查看待认领记录")
        else:
            return ""
    else:
        return notice("暂时无法确认当前身份，请刷新页面或重新登录。") if claim else ""
    return '<div class="od-next-step">' + notice(explanation) + action + '</div>'


def review_actions(review_id: str, links: tuple[tuple[str, str], ...], *, primary=True) -> str:
    if not review_id:
        return ""
    return '<div class="od-actions">' + ''.join(
        '<a class="btn btn-' + ('primary' if primary and i == 0 else 'secondary') + '" href="'
        + text(review_page_link(page, review_id)) + '">' + text(label) + '</a>'
        for i, (page, label) in enumerate(links)) + '</div>'


def save_obligation_from_form(facade, request, contract_id, description, due_date, source_note, candidate):
    """A late extraction response must not attach contract A's date to contract B."""
    if candidate and candidate.get("contract_id") != contract_id:
        raise gr.Error("日期候选来自另一份合同，请重新抽取或切换合同清空候选后人工录入。")
    if not contract_id or not all(isinstance(value, str) and value.strip()
                                  for value in (description, due_date, source_note)):
        raise gr.Error("请选择合同并填写履约事项、真实到期日期与日期依据。")
    origin = candidate or {}
    try:
        query = getattr(request, "query_params", {})
    except KeyError:
        query = {}
    if not origin and query.get("source_contract_id") == contract_id:
        origin = {"review_id": query.get("source_review_id")}
        raw_clause = query.get("source_clause_index", "")
        if raw_clause.isdecimal():
            origin["source_clause_index"] = int(raw_clause)
    kwargs = {}
    if origin.get("review_id"):
        kwargs = {"source_review_id": origin["review_id"], "source_clause_index": origin.get("source_clause_index")}
    return _invoke(facade, "add_obligation", request, contract_id, description, due_date, source_note, **kwargs)


def protected_link(url: str, label: str) -> str:
    if not isinstance(url, str) or not url.startswith("/api/") or any(c in url for c in ('"', "'", "<", ">", "\r", "\n")):
        raise ValueError("下载地址必须是同源受保护API。")
    return '<a class="btn btn-primary" href="' + escape(url, quote=True) + '">' + text(label) + '</a>'


def chart_html(chart: dict, *, show_risk_states: bool = True) -> str:
    denominator = chart.get("denominator")
    title = chart.get("title", "统计图")
    measurement_unit = chart.get("measurement_unit")
    unit_extra = f" · 图表数值：{text(measurement_unit)}" if measurement_unit else ""
    head = '<div class="panel-head"><div><h2>' + text(title) + '</h2><p class="panel-subtitle">分母：' + text(
        denominator) + ' · 单位：' + text(chart.get("unit")) + unit_extra + '</p></div></div>'
    risk_states = chart.get("risk_score_states") or []
    if chart.get("status") != "ready" or not denominator:
        empty_title = "样本不足" if chart.get("status") == "insufficient" else "暂无数据"
        if chart.get("id") == "risk_types" and risk_states:
            empty_title = "暂无命中条款"
        content = '<div class="od-chart-empty">' + empty(
            empty_title,
            str(chart.get("message") or "当前作用域没有可统计的真实记录。")) + '</div>'
    else:
        series = chart.get("series") or []
        flattened = []
        for item in series:
            if isinstance(item.get("values"), dict):
                flattened.extend((str(item.get("label")) + " · " + str(key), value, None)
                                 for key, value in item["values"].items())
            else:
                review_count = item.get("review_count")
                display_value = (f"{item.get('value')} 份合同 / {review_count} 次审查"
                                 if isinstance(review_count, int) and not isinstance(review_count, bool)
                                 else None)
                flattened.append((item.get("label"), item.get("value"), display_value))
        valid = [(label, value, display_value) for label, value, display_value in flattened
                 if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0]
        maximum = max((value for _, value, _ in valid), default=0)
        content = '<div class="chart">' + ''.join(
            '<div class="bar-row"><span class="bar-label">' + text(label) + '</span>'
            '<div class="bar-track"><div class="bar" style="width:' + str(0 if not maximum else round(value / maximum * 100, 4))
            + '%;min-width:0"></div></div><span class="bar-value">'
            + text(display_value if display_value is not None else value) + '</span></div>'
            for label, value, display_value in valid) + '</div>'
    provenance = {key: chart.get(key) for key in ("id", "denominator", "unit", "filter", "source_review_ids", "status")}
    explanation = ""
    if show_risk_states and risk_states:
        explanation = ('<div class="od-scope-note"><strong>合同规则指数状态</strong><ul>'
                       + ''.join('<li><strong>' + text(item["label"]) + '</strong>：' + text(item["note"])
                                 + '</li>' for item in risk_states) + '</ul></div>')
    return ('<article class="panel chart-card">' + head + content + explanation
            + details("查看统计口径与真实来源", provenance) + '</article>')


def _invoke(facade, method: str, request, *args, **kwargs):
    try:
        return getattr(facade, method)(request, *args, **kwargs)
    except ComparisonInputError as error:
        raise gr.Error(str(error)) from None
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


@contextmanager
def _blocks(title):
    with gr.Blocks(analytics_enabled=False, title=title + "｜合同合规审查系统", fill_width=True) as page:
        yield page


def build_workspace(facade, *, include_human_review=False, human_review_store=None) -> dict[str, gr.Blocks]:
    """Construct layouts only. Identity-scoped data is fetched on load/actions."""
    pages = {}

    with _blocks("工作台总览") as page:
        with design_shell("dashboard", "合同合规审查工作台", "从上传开始审查，或继续处理已归档的合同与履约事项。",
                          actions=(("upload", "上传合同"), ("auth-library", "打开资料库"))):
            _index_status(facade, page, "dashboard")
            with gr.Row(elem_classes="od-toolbar"):
                status = gr.HTML(elem_id="dashboard-status", elem_classes="od-html")
                refresh = gr.Button("刷新仪表板", size="sm", scale=0, elem_id="dashboard-refresh")
            metrics = gr.HTML(pending(), elem_id="dashboard-metrics", elem_classes="od-html")
            action_center_html = gr.HTML("", elem_id="dashboard-action-center", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0):
                gr.Markdown("## 最近合同记录")
                contracts = gr.HTML(pending(), elem_id="dashboard-contracts", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0):
                gr.Markdown("## 履约与通知")
                reminders = gr.HTML(elem_id="dashboard-reminders", elem_classes="od-html")
                gr.HTML('<a class="btn btn-secondary" href="/ui/09-obligation/">查看履约提醒</a>', elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0):
                gr.Markdown("## 核心商业要素摘要（最近合同）")
                key_terms_panel = gr.HTML(pending(), elem_id="dashboard-key-terms", elem_classes="od-html")
            with gr.Accordion("数字来源与统计口径", open=False):
                source = gr.JSON(value={})

            def load_dashboard(request: gr.Request):
                data = _invoke(facade, "overview", request)
                m = data.get("metrics") or {}
                values = metric_cards([("今日返回结果", m.get("today_review_count"), "今日成功返回的审查记录"),
                                       ("有审查结果的合同", m.get("reviewed_contracts"), "按合同标识去重"),
                                       ("90天内到期合同", m.get("due_within_90"), "按待履约事项所属合同去重"),
                                       ("规则高风险", m.get("high_risk_contracts"), "未判定不计为低风险")])
                return (database_notice(data) + library_access(data.get("identity") or {}), values, contract_table(data),
                        '<p class="source-note">90天内到期事项：<span class="numeric">' + text(m.get("due_obligations_within_90"))
                        + '</span> · 站内通知：<span class="numeric">' + text(m.get("notification_count"))
                        + '</span>。无到期日期时不推断临期状态。</p>', data)

            def load_dashboard_key_terms(request: gr.Request):
                try:
                    ledger = _invoke(facade, "library_ledger", request)
                except gr.Error:
                    return notice("暂未读取到核心商业要素摘要。")
                return ledger.get("compact_html") or notice("暂无已审查合同核心要素。")

            def load_dashboard_action_center(request: gr.Request):
                try:
                    ac = _invoke(facade, "action_center", request)
                except gr.Error:
                    return notice("暂未读取到待办行动中心。")
                return ac.get("html") or ""

            page.load(load_dashboard, None, [status, metrics, contracts, reminders, source], queue=False, api_name=False)
            refresh.click(load_dashboard, None, [status, metrics, contracts, reminders, source], api_name=False)
            page.load(load_dashboard_key_terms, None, key_terms_panel, queue=False, api_name=False)
            refresh.click(load_dashboard_key_terms, None, key_terms_panel, api_name=False)
            page.load(load_dashboard_action_center, None, action_center_html, queue=False, api_name=False)
            refresh.click(load_dashboard_action_center, None, action_center_html, api_name=False)
    pages[PAGE_PATHS["dashboard"]] = page

    with _blocks("上传审查") as page:
        default_mode, cloud_ready = _default_review_mode(facade)
        with design_shell("upload", "上传合同并审查", "选择一份合同、确认审查模式，完成后打开本次报告。"):
            _index_status(facade, page, "upload")
            status = gr.HTML(elem_id="upload-identity", elem_classes="od-html")
            with gr.Row(elem_classes="od-upload-grid"):
                with gr.Column(elem_classes="od-panel", min_width=0):
                    gr.Markdown("## 审查设置\n支持 TXT、DOCX、PDF；单份不超过 5 MiB。")
                    with gr.Column(elem_classes="od-playbook-bar"):
                        with gr.Row(elem_classes="od-form-toolbar"):
                            playbook_select = gr.Dropdown(
                                label="一键套用审查策略包（Playbook）",
                                choices=[],
                                value=None,
                                elem_id="upload-playbook-select",
                            )
                            playbook_apply_btn = gr.Button(
                                "一键应用策略包",
                                size="sm",
                                scale=0,
                                elem_id="upload-playbook-apply",
                            )
                        playbook_status = gr.HTML("", elem_id="upload-playbook-status", elem_classes="od-html")
                        with gr.Accordion("将当前设置保存／管理为自定义策略包", open=False, elem_id="upload-playbook-save-accordion"):
                            with gr.Row(elem_classes="od-form-toolbar"):
                                playbook_name_in = gr.Textbox(
                                    label="自定义策略包名称",
                                    placeholder="例如：硬件采购标准买方策略",
                                    elem_id="upload-playbook-name",
                                )
                                playbook_save_btn = gr.Button("保存当前配置", size="sm", scale=0, elem_id="upload-playbook-save")
                                playbook_del_btn = gr.Button("删除所选策略", size="sm", scale=0, elem_id="upload-playbook-delete")
                    upload = gr.File(label="选择合同文件", file_types=[".txt", ".docx", ".pdf"], type="filepath",
                                     height=130, elem_id="workspace-contract-file")
                    with gr.Accordion("或直接粘贴合同文本立即审查", open=False, elem_id="upload-paste-accordion"):
                        paste_title = gr.Textbox(
                            label="临时合同名称（可选）",
                            placeholder="例如：SaaS采购补充协议草稿",
                            elem_id="upload-paste-title",
                        )
                        paste_text = gr.Textbox(
                            label="粘贴合同或条款全文",
                            lines=7,
                            placeholder="在此直接粘贴合同/条款文本，点击下方按钮立即审查（复用上方模式、立场、编排与自定义红线）...",
                            elem_id="upload-paste-text",
                        )
                        paste_submit = gr.Button(
                            "立即审查粘贴文本",
                            variant="secondary",
                            elem_id="upload-paste-submit",
                        )
                    with gr.Accordion("从标准范本快速生成合同并送审（W89）", open=False, elem_id="upload-template-accordion"):
                        from src.services.contract_templates import list_contract_templates as _list_builtin_tpls

                        tpl_items = _list_builtin_tpls()
                        tpl_choices = [(f"{t['name']}（{t['scenario']}）", t["id"]) for t in tpl_items]
                        tpl_select = gr.Dropdown(
                            label="选择标准合同范本（5 套商事低风险范本）",
                            choices=tpl_choices,
                            value=tpl_choices[0][1] if tpl_choices else None,
                            elem_id="upload-tpl-select",
                        )
                        with gr.Row(elem_classes="od-grid-2"):
                            tpl_party_a = gr.Textbox(label="甲方名称", placeholder="例如：星河智能科技有限公司", elem_id="upload-tpl-party-a")
                            tpl_party_b = gr.Textbox(label="乙方名称", placeholder="例如：云桥技术服务有限公司", elem_id="upload-tpl-party-b")
                        with gr.Row(elem_classes="od-grid-2"):
                            tpl_amount = gr.Textbox(label="合同金额（留空用范本默认）", placeholder="例如：人民币240,000元（含税）", elem_id="upload-tpl-amount")
                            tpl_duration = gr.Textbox(label="履行/合作期限", placeholder="例如：12 个月", elem_id="upload-tpl-duration")
                        tpl_forum = gr.Textbox(label="争议解决/管辖机构", placeholder="例如：合同签订地有管辖权的人民法院", elem_id="upload-tpl-forum")
                        with gr.Row(elem_classes="od-compact-actions"):
                            tpl_preview_btn = gr.Button("预览范本正文", size="sm", scale=0, elem_id="upload-tpl-preview-btn")
                            tpl_docx_btn = gr.Button("导出标准 Word（.docx）", size="sm", scale=0, elem_id="upload-tpl-docx-btn")
                            tpl_review_btn = gr.Button("一键生成并直接送审", variant="primary", size="sm", scale=0, elem_id="upload-tpl-review-btn")
                        tpl_preview_html = gr.HTML("", elem_id="upload-tpl-preview", elem_classes="od-html")
                        tpl_download_html = gr.HTML(
                            "",
                            elem_id="upload-tpl-download",
                            elem_classes="od-html",
                            js_on_load="watch('value', () => element.querySelector('a[download]')?.click());",
                        )
                    mode = gr.Dropdown(
                        label="审查模式",
                        choices=[("智能模式（规则/RAG + 大模型多 Agent）", "auto"), ("仅离线规则", "rule_based")],
                        value=default_mode,
                        info="仅离线规则在本机运行。选择云审查后，请确认本次发送范围。",
                        elem_id="workspace-review-mode",
                    )
                    cloud_confirm = gr.Checkbox(
                        label="确认本次可将合同正文、提取的条款及有限候选法规发送给已配置的云模型",
                        value=False, visible=default_mode == "auto", elem_id="workspace-cloud-confirm",
                    )
                    with gr.Accordion("关联已有合同版本（可选）", open=False, elem_id="upload-version-options") as revision_options:
                        contract_id = gr.Dropdown(label="保存为已有合同的新版本（可选）", choices=[], value=None,
                                                  elem_id="upload-contract-id")
                        revision_base = gr.Dropdown(label="对比基准审查", choices=[], value=None, interactive=False,
                                                    elem_id="upload-base-review")
                    scenario = gr.Dropdown(
                        label="审查场景与立场", value="auto",
                        choices=[("自动识别", "auto"), *((label, label) for label in allowed_scenario_labels())],
                        info="销售按供方视角，采购按采购方视角。未确定时可选择实际场景后重新审查。",
                        elem_id="workspace-review-scenario")
                    stance = gr.Dropdown(
                        label="我方审查立场", value="neutral",
                        choices=[("中立审查（默认）", "neutral"), ("我方为甲方", "party_a"), ("我方为乙方", "party_b")],
                        info="决定风险聚焦优先级、双方违约对等性核查与带批注 Word 的谈判改稿方向。",
                        elem_id="workspace-review-stance")
                    orchestration = gr.Dropdown(
                        label="多 Agent 编排模式", value="multi_specialist",
                        choices=[("多专家并发协同（推荐）", "multi_specialist"), ("顺序基线", "sequential")],
                        info="多专家并发协同将并行调度条款抽取、场景路由、完备性与立场分析并交叉仲裁。",
                        elem_id="workspace-review-orchestration")
                    rag_calibrate = gr.Checkbox(
                        label="启用 RAG 主题门控重排与司法解释补强（T-11）",
                        value=False,
                        info="按条款法律主题过滤跨主题错配条文并补充司法解释候选；不改变规则引擎默认判定。",
                        elem_id="workspace-rag-calibrate",
                    )
                    with gr.Row(elem_classes="od-compact-actions"):
                        start = gr.Button("解析并开始审查", variant="primary", size="md", scale=0, elem_id="workspace-review-submit")
                    output = gr.HTML(notice("尚未开始。"), elem_id="workspace-review-result", elem_classes="od-html",
                                     js_on_load=UPLOAD_PROGRESS_JS)
                with gr.Column(min_width=0, elem_classes="od-side-stack"):
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 审查模式与隐私")
                        gr.HTML(_env_status_badges(facade), elem_classes="od-html")
                        mode_note = (
                            "默认在本地运行规则/RAG 与多专家编排。已检测到云模型，可对本次上传、粘贴或范本送审主动开启。"
                            if cloud_ready else
                            "当前以本地规则/RAG 与多专家编排审查。云模型尚未就绪。"
                        )
                        gr.Markdown(mode_note)
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 文件与识别\nPDF 优先提取文字层；扫描件按本机配置使用 OCR。识别质量受清晰度和版式影响，请对照原件核验文字与表格。\n\n建议扫描件以 150 DPI 灰度/JPEG 导出控制在 5 MiB 以内；旧版 `.doc` 文件请先在 Word/WPS 中另存为 `.docx` 后上传。")
            with gr.Accordion("查看本次解析原文", open=False):
                preview = gr.Textbox(label="实际解析原文", lines=12, interactive=False, elem_id="workspace-source-preview")
            with gr.Accordion("我的自定义红线清单（按当前身份隔离保存）", open=False, elem_id="workspace-custom-rules"):
                gr.Markdown("无需修改系统默认规则；可添加业务关注关键词（逗号或顿号分隔）或导入商事预设，上传审查时将并行扫描并入交叉仲裁。")
                with gr.Row(elem_classes="od-grid-2"):
                    rule_name = gr.Textbox(label="红线名称", placeholder="例如：账期超过60天预警", elem_id="custom-rule-name")
                    rule_keywords = gr.Textbox(label="触发关键词（逗号/顿号分隔）", placeholder="90天、120天、半年后付款", elem_id="custom-rule-keywords")
                with gr.Row(elem_classes="od-grid-2"):
                    rule_risk = gr.Dropdown(label="提醒等级", choices=[("高", "高"), ("中", "中"), ("低", "低")], value="中", elem_id="custom-rule-risk")
                    rule_advice = gr.Textbox(label="改稿建议（可选）", placeholder="例如：争取将验收后付款压缩至30日内", elem_id="custom-rule-advice")
                with gr.Row(elem_classes="od-compact-actions"):
                    rule_add = gr.Button("添加自定义红线", variant="primary", size="sm", scale=0, elem_id="custom-rule-add")
                    rule_presets = gr.Button("一键导入4条商事预设", size="sm", scale=0, elem_id="custom-rule-presets")
                with gr.Row(elem_classes="od-form-toolbar"):
                    rule_pack_select = gr.Dropdown(
                        label="选择行业红线包",
                        choices=[
                            ("采购与供应链行业红线包（4条）", "procurement"),
                            ("SaaS／软件技术与知产红线包（4条）", "saas_tech"),
                            ("劳动用工与竞业限制红线包（3条）", "employment"),
                        ],
                        value="procurement",
                        elem_id="custom-rule-pack-select",
                    )
                    rule_pack_apply = gr.Button("一键导入行业红线包", size="sm", scale=0, elem_id="custom-rule-pack-apply")
                with gr.Accordion("导入／导出我的红线规则 JSON", open=False):
                    with gr.Row(elem_classes="od-compact-actions"):
                        rule_export_btn = gr.Button("导出当前红线为 JSON", size="sm", scale=0, elem_id="custom-rule-export-btn")
                        rule_import_btn = gr.Button("从下方 JSON 合并导入", size="sm", scale=0, elem_id="custom-rule-import-btn")
                    rule_json_box = gr.Textbox(
                        label="红线规则 JSON（可复制备份或粘贴团队规则包）",
                        lines=5,
                        elem_id="custom-rule-json-box",
                    )
                rule_io_status = gr.HTML("", elem_id="custom-rule-io-status", elem_classes="od-html")
                rule_list_html = gr.HTML(empty("暂无自定义红线", "可上方手动添加，或一键导入 4 条商事预设。"), elem_id="custom-rule-table", elem_classes="od-custom-rules")
                with gr.Row(elem_classes="od-form-toolbar"):
                    rule_delete_select = gr.Dropdown(label="选择要移除的自定义红线", choices=[], value=None, elem_id="custom-rule-delete-select")
                    rule_delete_btn = gr.Button("删除所选红线", size="sm", scale=0, elem_id="custom-rule-delete-btn")

            def _render_custom_rules_state(items: list[dict]):
                choices = [(f"{item['name']}（{item['risk_level']}）", item["id"]) for item in items]
                if not items:
                    return empty("暂无自定义红线", "可上方手动添加，或一键导入 4 条商事预设。"), gr.Dropdown(choices=[], value=None)
                rows = [
                    [item["name"], item["risk_level"], "、".join(item.get("keywords") or []), item.get("advice") or "—"]
                    for item in items
                ]
                return table(["红线名称", "等级", "关键词", "改稿建议"], rows, kind="risk", risk_column=1), gr.Dropdown(choices=choices, value=None)

            def load_custom_rules(request: gr.Request):
                data = _invoke(facade, "list_custom_rules", request)
                return _render_custom_rules_state(data.get("items") or [])

            def create_custom_rule_ui(name, keywords, level, advice, request: gr.Request):
                data = _invoke(facade, "add_custom_rule", request, name or "", keywords or "", risk_level=level or "中", advice=advice or "")
                html_out, dd_out = _render_custom_rules_state(data.get("items") or [])
                return html_out, dd_out, "", "", ""

            def import_preset_rules_ui(request: gr.Request):
                data = _invoke(facade, "add_custom_rule_presets", request)
                return _render_custom_rules_state(data.get("items") or [])

            def apply_industry_pack_ui(pack_key, request: gr.Request):
                if not pack_key:
                    raise gr.Error("请先选择行业红线包。")
                data = _invoke(facade, "add_custom_rule_pack", request, pack_key)
                html_out, dd_out = _render_custom_rules_state(data.get("items") or [])
                return html_out, dd_out, notice(f"已导入行业红线包（{escape(str(pack_key))}），当前共 {len(data.get('items') or [])} 条规则。")

            def export_custom_rules_ui(request: gr.Request):
                payload = _invoke(facade, "export_custom_rules", request)
                raw_json = json.dumps(payload, ensure_ascii=False, indent=2)
                return raw_json, notice(f"已导出 {int(payload.get('rule_count') or 0)} 条自定义红线 JSON，可复制备份或分享给团队。")

            def import_custom_rules_ui(raw_json, request: gr.Request):
                text_val = str(raw_json or "").strip()
                if not text_val:
                    raise gr.Error("请先在下方文本框粘贴红线规则 JSON。")
                try:
                    parsed = json.loads(text_val)
                except ValueError as err:
                    raise gr.Error("JSON 格式无效：" + str(err))
                data = _invoke(facade, "import_custom_rules", request, parsed)
                html_out, dd_out = _render_custom_rules_state(data.get("items") or [])
                return (
                    html_out,
                    dd_out,
                    notice(f"JSON 导入完成：新增 {int(data.get('imported') or 0)} 条，跳过重复/无效 {int(data.get('skipped') or 0)} 条。"),
                )

            def remove_custom_rule_ui(rule_id, request: gr.Request):
                if not rule_id:
                    raise gr.Error("请先选择要移除的自定义红线。")
                data = _invoke(facade, "delete_custom_rule", request, rule_id)
                return _render_custom_rules_state(data.get("items") or [])

            def load_upload(request: gr.Request):
                data = _invoke(facade, "library", request)
                query = request.query_params
                requested = query.get("contract_id")
                item = next((row for row in data.get("items", []) if row["id"] == requested), None)
                choices = review_choices({"items": [item]}) if item else []
                base = query.get("base_review_id")
                valid = base in {rid for _, rid in choices}
                warning = notice("修订版入口已失效，请重新选择所属合同和基准审查。") if requested and not valid else ""
                return (database_notice(data) + warning,
                        gr.Dropdown(choices=library_choices(data), value=requested if item else None),
                        gr.Dropdown(choices=choices, value=base if valid else None, interactive=bool(choices)),
                        gr.Accordion(open=bool(requested)))

            def load_revision_bases(selected_contract, request: gr.Request):
                data = _invoke(facade, "library", request)
                item = next((row for row in data.get("items", []) if row["id"] == selected_contract), None)
                choices = review_choices({"items": [item]}) if item else []
                return gr.Dropdown(choices=choices, value=None, interactive=bool(choices))

            def revision_inputs(selected_contract, base_review_id, request):
                if bool(selected_contract) != bool(base_review_id):
                    raise gr.Error("请先选择修订版所属合同和对比基准审查。")
                return {"base_review_id": base_review_id} if base_review_id else {}

            def _render_upload_result_pair(request: gr.Request, result: dict):
                rule = result.get("rule_result") or {}
                rid = result["review_id"]
                scenario_text = "本次审查场景：" + str(rule.get("scenario") or "未确定")
                if rule.get("scenario_method") == "manual_selection":
                    scenario_text += "（人工选择）"
                if rule.get("scenario_reason"):
                    scenario_text += "。 " + str(rule["scenario_reason"])
                stance_info = result.get("stance_result") or {}
                comp_info = result.get("completeness_result") or {}
                collab_summary = stance_info.get("summary") or ""
                if comp_info.get("summary"):
                    collab_summary = (collab_summary + "；" if collab_summary else "") + comp_info["summary"]
                return ('<section class="od-upload-result" aria-label="本次审查结果">'
                        + template_blank_notice(result) + history_notice_html(result)
                        + '<p role="status"><strong>本次审查已返回</strong> · 请人工复核</p>'
                        + notice(scenario_text)
                        + (notice(collab_summary) if collab_summary else "")
                        + ''.join(notice(warning) for warning in rule.get('input_warnings') or [])
                        + review_actions(rid, (("report", "查看本次合规报告"), ("review", "阅读本次原文"),
                                               ("collaboration", "查看协作结果")))
                        + version_workflow_actions(result, (getattr(facade, "persistence_metrics", {}).get(rid, {}).get("contract") or {}).get("id"))
                        + review_library_action(facade, request, rid)
                        + notice("审查标识：" + str(rid)) + '</section>', str(rule.get("text", "")))

            def submit_upload(path, selected_mode, selected_contract, request: gr.Request,
                              selected_scenario="auto", selected_stance="neutral", selected_orchestration="multi_specialist",
                              selected_rag_calibrate=False, base_review_id=None, confirmed_cloud=False):
                if not path:
                    raise gr.Error("请先选择合同文件。")
                overrides = {"scenario_override": selected_scenario} if selected_scenario not in (None, "auto") else {}
                selected_mode = _confirmed_review_mode(selected_mode, confirmed_cloud)
                result = _invoke(facade, "upload", request, path, mode=selected_mode, contract_id=selected_contract or None,
                                 stance=selected_stance or "neutral", orchestration=selected_orchestration or "",
                                 rag_calibrate=bool(selected_rag_calibrate), **overrides,
                                 **revision_inputs(selected_contract, base_review_id, request))
                return _render_upload_result_pair(request, result)

            def submit_pasted_text(text_val, title_val, selected_mode, selected_contract, request: gr.Request,
                                   selected_scenario="auto", selected_stance="neutral", selected_orchestration="multi_specialist",
                                   selected_rag_calibrate=False, base_review_id=None, confirmed_cloud=False):
                if not str(text_val or "").strip():
                    raise gr.Error("请先在文本框中粘贴合同内容。")
                overrides = {"scenario_override": selected_scenario} if selected_scenario not in (None, "auto") else {}
                result = _invoke(
                    facade,
                    "review_pasted_text",
                    request,
                    text_val,
                    title=str(title_val or ""),
                    mode=_confirmed_review_mode(selected_mode, confirmed_cloud),
                    contract_id=selected_contract or None,
                    stance=selected_stance or "neutral",
                    orchestration=selected_orchestration or "",
                    rag_calibrate=bool(selected_rag_calibrate),
                    **overrides,
                    **revision_inputs(selected_contract, base_review_id, request),
                )
                return _render_upload_result_pair(request, result)

            def _playbook_choices(items: list[dict]) -> list[tuple[str, str]]:
                out: list[tuple[str, str]] = []
                for pb in items or []:
                    if not isinstance(pb, dict) or not pb.get("id"):
                        continue
                    tag = "内置" if pb.get("is_builtin") else "自定义"
                    out.append((f"[{tag}] {pb.get('name', '未命名策略')}", str(pb["id"])))
                return out

            def load_playbooks_ui(request: gr.Request):
                data = _invoke(facade, "list_playbooks", request)
                choices = _playbook_choices(data.get("items") or [])
                first = choices[0][1] if choices else None
                return gr.Dropdown(choices=choices, value=first)

            def apply_playbook_ui(selected_pb_id, request: gr.Request):
                if not selected_pb_id:
                    raise gr.Error("请先在下拉框选择要应用的审查策略包。")
                res = _invoke(facade, "apply_playbook", request, selected_pb_id)
                pb = res.get("playbook") or {}
                rules_html, del_dd = _render_custom_rules_state(res.get("custom_rules") or [])
                return (
                    pb.get("scenario") or "auto",
                    pb.get("stance") or "neutral",
                    pb.get("orchestration") or "multi_specialist",
                    bool(pb.get("rag_calibrate")),
                    rules_html,
                    del_dd,
                    notice(res.get("message") or "策略包已应用。"),
                )

            def save_custom_playbook_ui(pb_name, sc_val, st_val, orch_val, rag_val, request: gr.Request):
                data = _invoke(
                    facade,
                    "add_playbook",
                    request,
                    pb_name or "",
                    scenario=sc_val or "auto",
                    stance=st_val or "neutral",
                    orchestration=orch_val or "multi_specialist",
                    rag_calibrate=bool(rag_val),
                )
                choices = _playbook_choices(data.get("items") or [])
                created_id = (data.get("item") or {}).get("id")
                return gr.Dropdown(choices=choices, value=created_id), "", notice(f"已保存自定义策略包「{escape(str(pb_name or ''))}」。")

            def delete_custom_playbook_ui(selected_pb_id, request: gr.Request):
                if not selected_pb_id:
                    raise gr.Error("请先选择要删除的自定义策略包。")
                data = _invoke(facade, "delete_playbook", request, selected_pb_id)
                choices = _playbook_choices(data.get("items") or [])
                first = choices[0][1] if choices else None
                return gr.Dropdown(choices=choices, value=first), notice("已删除所选自定义策略包。")

            page.load(load_upload, None, [status, contract_id, revision_base, revision_options], queue=False, api_name=False)
            contract_id.input(load_revision_bases, contract_id, revision_base, api_name=False)
            page.load(load_custom_rules, None, [rule_list_html, rule_delete_select], queue=False, api_name=False)
            page.load(load_playbooks_ui, None, playbook_select, queue=False, api_name=False)
            playbook_apply_btn.click(
                apply_playbook_ui,
                playbook_select,
                [scenario, stance, orchestration, rag_calibrate, rule_list_html, rule_delete_select, playbook_status],
                api_name=False,
            )
            playbook_save_btn.click(
                save_custom_playbook_ui,
                [playbook_name_in, scenario, stance, orchestration, rag_calibrate],
                [playbook_select, playbook_name_in, playbook_status],
                api_name=False,
            )
            playbook_del_btn.click(
                delete_custom_playbook_ui,
                playbook_select,
                [playbook_select, playbook_status],
                api_name=False,
            )
            rule_add.click(create_custom_rule_ui, [rule_name, rule_keywords, rule_risk, rule_advice],
                           [rule_list_html, rule_delete_select, rule_name, rule_keywords, rule_advice], api_name=False)
            rule_presets.click(import_preset_rules_ui, None, [rule_list_html, rule_delete_select], api_name=False)
            rule_pack_apply.click(apply_industry_pack_ui, rule_pack_select, [rule_list_html, rule_delete_select, rule_io_status], api_name=False)
            rule_export_btn.click(export_custom_rules_ui, None, [rule_json_box, rule_io_status], api_name=False)
            rule_import_btn.click(import_custom_rules_ui, rule_json_box, [rule_list_html, rule_delete_select, rule_io_status], api_name=False)
            rule_delete_btn.click(remove_custom_rule_ui, rule_delete_select, [rule_list_html, rule_delete_select], api_name=False)
            mode.change(lambda selected: gr.Checkbox(value=False, visible=selected == "auto"), mode, cloud_confirm,
                        queue=False, api_name=False, show_progress="hidden")
            gr.on([upload.change, paste_text.change, contract_id.input, revision_base.input,
                   tpl_select.change, tpl_party_a.change, tpl_party_b.change,
                   tpl_amount.change, tpl_duration.change, tpl_forum.change], lambda: False, None, cloud_confirm,
                  queue=False, api_name=False, show_progress="hidden")

            def queue_review(button, callback, inputs, outputs):
                submitted_consent = gr.Checkbox(value=False, visible=False)
                clicked = button.click(
                    lambda confirmed: (False, confirmed is True), cloud_confirm,
                    [cloud_confirm, submitted_consent], queue=False, api_name=False, show_progress="hidden",
                )
                clicked.success(callback, [*inputs, submitted_consent], outputs,
                                api_name=False, concurrency_id="single-contract-review")

            queue_review(
                start, submit_upload, [upload, mode, contract_id, scenario, stance, orchestration, rag_calibrate, revision_base],
                [output, preview],
            )
            queue_review(
                paste_submit,
                submit_pasted_text,
                [paste_text, paste_title, mode, contract_id, scenario, stance, orchestration, rag_calibrate, revision_base],
                [output, preview],
            )

            def preview_template_ui(tid, pa, pb, amt, dur, forum, request: gr.Request):
                if not tid:
                    raise gr.Error("请先选择一个标准合同范本。")
                res = _invoke(
                    facade,
                    "render_contract_template",
                    request,
                    tid,
                    fields={
                        "party_a": pa or "",
                        "party_b": pb or "",
                        "amount": amt or "",
                        "duration": dur or "",
                        "dispute_forum": forum or "",
                    },
                    output_format="json",
                )
                return res.get("html") or ""

            def export_template_docx_ui(tid, pa, pb, amt, dur, forum, request: gr.Request):
                if not tid:
                    raise gr.Error("请先选择一个标准合同范本。")
                docx_bytes, fname, media_type = _invoke(
                    facade,
                    "render_contract_template",
                    request,
                    tid,
                    fields={
                        "party_a": pa or "",
                        "party_b": pb or "",
                        "amount": amt or "",
                        "duration": dur or "",
                        "dispute_forum": forum or "",
                    },
                    output_format="docx",
                )
                b64 = base64.b64encode(docx_bytes).decode("ascii")
                return (
                    f'<a class="btn" download="{escape(fname)}" '
                    f'href="data:{escape(media_type)};base64,{b64}">'
                    f'点击保存标准范本（{escape(fname)}）</a>'
                )

            def review_template_ui(tid, pa, pb, amt, dur, forum, selected_mode, selected_stance,
                                   selected_orchestration, selected_rag_calibrate, request: gr.Request, confirmed_cloud=False):
                if not tid:
                    raise gr.Error("请先选择一个标准合同范本。")
                res = _invoke(
                    facade,
                    "render_contract_template",
                    request,
                    tid,
                    fields={
                        "party_a": pa or "",
                        "party_b": pb or "",
                        "amount": amt or "",
                        "duration": dur or "",
                        "dispute_forum": forum or "",
                    },
                    output_format="review",
                    mode=_confirmed_review_mode(selected_mode, confirmed_cloud),
                    stance=selected_stance or "neutral",
                    orchestration=selected_orchestration or "",
                    rag_calibrate=bool(selected_rag_calibrate),
                )
                rendered_pair = _render_upload_result_pair(request, res["review_result_payload"])
                return rendered_pair[0], rendered_pair[1], res.get("html") or ""

            tpl_preview_btn.click(
                preview_template_ui,
                [tpl_select, tpl_party_a, tpl_party_b, tpl_amount, tpl_duration, tpl_forum],
                tpl_preview_html,
                api_name=False,
            )
            tpl_docx_btn.click(
                export_template_docx_ui,
                [tpl_select, tpl_party_a, tpl_party_b, tpl_amount, tpl_duration, tpl_forum],
                tpl_download_html,
                api_name=False,
            )
            queue_review(
                tpl_review_btn,
                review_template_ui,
                [tpl_select, tpl_party_a, tpl_party_b, tpl_amount, tpl_duration, tpl_forum,
                 mode, stance, orchestration, rag_calibrate],
                [output, preview, tpl_preview_html],
            )
            from src.ui.batch_review import mount_batch_review
            mount_batch_review()
    pages[PAGE_PATHS["upload"]] = page

    with _blocks("审查原文") as page:
        with design_shell("review", "审查原文与状态", "核对原页、抽取文字和规则信号。直接进入本页时显示当前身份的最近一次审查。"):
            _index_status(facade, page, "review")
            with gr.Row(elem_classes="od-compact-actions"):
                refresh = gr.Button("刷新当前审查", size="sm", scale=0, elem_id="review-refresh")
            with gr.Column(elem_classes="od-panel", min_width=0):
                gr.Markdown("## 合同原文")
                document = gr.HTML(pending(), elem_id="review-document", elem_classes="od-html",
                                   js_on_load=ORIGINAL_POSITION_JS)
            with gr.Row(elem_classes="od-grid-2"):
                with gr.Column(elem_classes="od-panel", min_width=0):
                    gr.Markdown("## 执行状态")
                    state = gr.HTML(pending(), elem_id="review-current-state", elem_classes="od-html")
                with gr.Column(elem_classes="od-panel", min_width=0):
                    gr.Markdown("## 规则风险信号\n未命中不等于无风险，候选法规不等于法律适用结论。")
                    findings = gr.HTML(pending(), elem_id="review-current-findings", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0):
                from src.ui.advisory import render_source_risk_overlay_html

                gr.Markdown("## 规则与大模型语义风险双层协同定位\n按条款并列展示规则命中与语义深审发现，点击按钮可直接标黄定位原文或跳转报告页追问／复核。")
                dual_layer_panel = gr.HTML(pending(), elem_id="review-dual-layer-signals", elem_classes="od-html")
            with gr.Accordion("本次实际返回边界", open=False):
                raw = gr.JSON(value={})

            def load_review(request: gr.Request):
                try:
                    result = _current(facade, request)
                except gr.Error as error:
                    waiting = empty("审查记录读取失败", error.message)
                    return waiting, waiting, waiting, {"status": "unavailable", "message": error.message}
                if not result:
                    title, message = _missing_review(facade)
                    waiting = empty(title, message, upload=title == "暂无当前审查结果")
                    return waiting, notice(message), notice("当前没有已读取的规则信号。"), {}
                view = report_view(result)
                rule = result.get("rule_result") or {}
                link = ""
                if result.get("db_contract_id"):
                    query = {"source_contract_id": result["db_contract_id"], "source_review_id": view.review_id}
                    if (request.query_params or {}).get("clause_index", "").isdecimal():
                        query["source_clause_index"] = request.query_params["clause_index"]
                    link = workspace_action(PAGE_PATHS["obligation"] + "?" + urlencode(query), "从此原文录入履约事项")
                content = (template_blank_notice(result)
                           + render_pdf_evidence(result, request.query_params or {}, PAGE_PATHS["review"])
                           + review_actions(view.review_id, (("report", "打开本次报告"), ("collaboration", "查看协作结果")))
                           + link + ocr_tables_html(rule))
                phases = (("条款抽取", "extraction_result"), ("合规校验", "compliance_result"), ("报告生成", "report_result"))
                states = table(
                    ["阶段", "状态"],
                    [[label, _PHASE_STATUS_LABELS.get(str((rule.get(key) or {}).get("status") or "").lower(), (rule.get(key) or {}).get("status"))]
                     for label, key in phases],
                    kind="risk",
                )
                return (content, states + risk_state_notice(result) + notice(result.get("mode_label")),
                        table(["等级", "条款数"], view.risk_rows, kind="risk", risk_column=0,
                              message="暂无可显示的条款级规则信号分布。"), rule)

            def load_dual_layer(request: gr.Request):
                try:
                    current = _current(facade, request)
                except gr.Error:
                    return render_source_risk_overlay_html(None)
                return render_source_risk_overlay_html(current)

            page.load(load_review, None, [document, state, findings, raw], queue=False, api_name=False)
            refresh.click(load_review, None, [document, state, findings, raw], api_name=False)
            page.load(load_dual_layer, None, dual_layer_panel, queue=False, api_name=False)
            refresh.click(load_dual_layer, None, dual_layer_panel, api_name=False)
            from src.ui.obligation_candidates import mount_candidates
            mount_candidates(page, facade, _current, _invoke, refresh)
    pages[PAGE_PATHS["review"]] = page

    with _blocks("协作审查") as page:
        with design_shell("collaboration", "多 Agent 协作审查", "按条款抽取、合规校验、报告生成的顺序查看本次执行结果。模型建议单独展示。"):
            _index_status(facade, page, "collaboration")
            with gr.Row(elem_classes="od-compact-actions"):
                refresh = gr.Button("刷新协作结果", size="sm", scale=0, elem_id="collaboration-refresh")
            summary = gr.Markdown(collaboration_view().input_summary, elem_id="collaboration-current-input", elem_classes="od-panel")
            topology = gr.HTML(render_collaboration_topology(None), elem_id="workspace-collaboration-topology",
                               elem_classes="od-html", js_on_load=COLLAB_INTERACTION_JS)
            arbitration = gr.HTML(render_arbitration_matrix(None), elem_id="workspace-collaboration-arbitration",
                                  elem_classes="od-html", js_on_load=COLLAB_INTERACTION_JS)
            llm_ma_collab_panel = gr.HTML(render_llm_multi_agent_panel(None, view="collaboration"),
                                          elem_id="workspace-collaboration-llm-multi-agent", elem_classes="od-html")
            observability_panel = gr.HTML(render_observability_panel(None),
                                          elem_id="workspace-collaboration-observability", elem_classes="od-html")
            cards, payloads = [], []
            with gr.Row(elem_classes="specialist-grid"):
                for key, heading in (("extractor", "1 · 条款抽取"), ("compliance", "2 · 合规校验"), ("reporter", "3 · 报告生成")):
                    with gr.Column(elem_classes="specialist-card", min_width=0):
                        gr.Markdown("## " + heading)
                        cards.append(gr.Markdown(elem_id="workspace-specialist-" + key))
                        with gr.Accordion("实际返回 JSON", open=False):
                            payloads.append(gr.JSON(value={}))
            with gr.Column(elem_classes="od-panel"):
                gr.Markdown("## 模型调用")
                llm = gr.Markdown(elem_id="workspace-collaboration-llm")
                with gr.Accordion("模型调用详情", open=False):
                    llm_json = gr.JSON(value={})
            with gr.Accordion("实际运行事件（按返回顺序）", open=False):
                events = gr.Textbox(label="执行事件", lines=6, interactive=False, elem_id="workspace-collaboration-events")

            def load_collaboration(request: gr.Request):
                try:
                    current_result = _current(facade, request)
                    view = collaboration_view(current_result)
                except gr.Error as error:
                    message = "审查记录读取失败：" + error.message
                    waiting = "**状态：读取失败**\n\n" + text(message)
                    unavailable = {"status": "unavailable", "message": error.message}
                    return (text(message), render_collaboration_topology(None),
                            waiting, waiting, waiting, unavailable, unavailable, unavailable,
                            "当前未取得实际运行事件。", "当前未取得模型调用记录。", unavailable)
                return (view.input_summary, render_collaboration_topology(current_result),
                        view.extractor, view.compliance, view.reporter,
                        view.extractor_json, view.compliance_json, view.reporter_json,
                        view.events, view.llm_summary, view.llm_json)

            def load_arbitration(request: gr.Request):
                try:
                    current_result = _current(facade, request)
                except gr.Error:
                    return render_arbitration_matrix(None), render_llm_multi_agent_panel(None, view="collaboration")
                return render_arbitration_matrix(current_result), render_llm_multi_agent_panel(current_result, view="collaboration")

            outputs = [summary, topology, *cards, *payloads, events, llm, llm_json]
            page.load(load_collaboration, None, outputs, queue=False, api_name=False)
            refresh.click(load_collaboration, None, outputs, api_name=False)
            page.load(load_arbitration, None, [arbitration, llm_ma_collab_panel], queue=False, api_name=False)
            refresh.click(load_arbitration, None, [arbitration, llm_ma_collab_panel], api_name=False)

            def load_observability(request: gr.Request):
                try:
                    current_result = _current(facade, request)
                except gr.Error:
                    return render_observability_panel(None)
                return render_observability_panel(current_result)

            page.load(load_observability, None, observability_panel, queue=False, api_name=False)
            refresh.click(load_observability, None, observability_panel, api_name=False)
    pages[PAGE_PATHS["collaboration"]] = page

    with _blocks("合规报告") as page:
        with design_shell("report", "合规报告", "先核对规则信号，再阅读模型建议、完整报告或原始证据。"):
            _index_status(facade, page, "report")
            gr.HTML(
                '<nav class="od-quick-nav" id="report-quick-nav" aria-label="报告页内直达">'
                '<span>页内直达：</span>'
                '<a href="#report-redline-accordion">红绿修订</a>'
                '<a href="#report-redaction-accordion">脱敏导出</a>'
                '<a href="#report-signoff-accordion">审批签核</a>'
                '<a href="#report-amendment-accordion">补充/续签协议</a>'
                '<a href="#report-statute-accordion">法规条文快查</a>'
                "</nav>",
                elem_classes="od-html",
            )
            with gr.Row(elem_classes="od-review-grid"):
                with gr.Column(elem_classes="od-panel", min_width=0):
                    priority = gr.HTML(pending(), elem_id="workspace-report-priority", elem_classes="od-html")
                    risk = gr.HTML(elem_classes="od-html")
                    with gr.Accordion("运行详情与规则风险指数", open=False, elem_id="workspace-report-execution"):
                        summary = gr.Markdown("正在读取当前身份可访问的审查结果。", elem_id="workspace-report-summary")
                    with gr.Row(elem_classes="od-toolbar"):
                        context_links = gr.HTML(elem_classes="od-html")
                        refresh = gr.Button("读取当前结果", size="sm", scale=0, elem_id="report-refresh")
                with gr.Column(elem_classes="od-panel", min_width=0):
                    gr.Markdown("## 导出本次报告\n可下载 Markdown、离线 HTML，或按下方勾选的大模型改写条款定制导出批注版／一键修订二稿 Word（`.docx`）。")
                    review_id = gr.State("")
                    rewrite_selector = gr.CheckboxGroup(
                        label="勾选纳入 Word 的大模型改写条款",
                        choices=[],
                        value=[],
                        visible=False,
                        elem_id="report-rewrite-selector",
                        elem_classes="od-rewrite-selector",
                    )
                    confirm = gr.Checkbox(label="我确认导出当前审查的真实报告", value=False, interactive=False,
                                          elem_id="report-export-confirm")
                    export = gr.Button("准备报告下载", size="sm", interactive=False, elem_id="report-export")
                    download = gr.HTML(elem_id="workspace-report-download", elem_classes="od-html")
                    with gr.Accordion("在线红绿修订预览与行内微调（导出前可编辑）", open=False, elem_id="report-redline-accordion"):
                        from src.services.clause_library import render_rewrites_redline_preview_html

                        redline_overrides_state = gr.State({})
                        redline_preview_html = gr.HTML(render_rewrites_redline_preview_html(None), elem_id="report-redline-preview", elem_classes="od-html")
                        with gr.Row(elem_classes="od-grid-2"):
                            redline_edit_pick = gr.Dropdown(label="选择要微调或收藏的改写条款", choices=[], value=None, elem_id="report-redline-pick")
                            redline_save_lib_cat = gr.Dropdown(
                                label="收藏入库分类",
                                choices=["保密与数据", "违约与赔偿", "验收与交付", "付款与结算", "知识产权", "争议解决", "解除与终止", "通用条款"],
                                value="通用条款",
                                elem_id="report-redline-lib-category",
                            )
                        redline_edit_box = gr.Textbox(
                            label="行内微调拟替换正文（保存后同步刷新红绿预览并进入修订 Word 导出）",
                            lines=4,
                            elem_id="report-redline-editor",
                        )
                        with gr.Row(elem_classes="od-compact-actions"):
                            redline_apply_btn = gr.Button("保存行内微调并刷新对比", variant="primary", size="sm", scale=0, elem_id="report-redline-apply")
                            redline_reset_btn = gr.Button("还原 AI 原建议", size="sm", scale=0, elem_id="report-redline-reset")
                            redline_export_btn = gr.Button("导出含微调修订二稿（.docx）", size="sm", scale=0, elem_id="report-redline-export")
                            redline_save_lib_btn = gr.Button("收藏此条至标准条款库", size="sm", scale=0, elem_id="report-redline-save-lib")
                        redline_status = gr.HTML("", elem_id="report-redline-status", elem_classes="od-html")
                        redline_download = gr.HTML("", elem_id="report-redline-download", elem_classes="od-html",
                                                   js_on_load="watch('value', () => element.querySelector('a[download]')?.click());")
            with gr.Accordion("合同脱敏预览与导出（W88 · 甲乙方/银行账号/证件号）", open=False, elem_id="report-redaction-accordion"):
                with gr.Column(elem_classes="od-panel", min_width=0):
                    redact_categories = gr.CheckboxGroup(
                        label="选择脱敏敏感信息类别",
                        choices=[
                            ("主体名称（甲方/乙方）", "parties"),
                            ("电话 / 手机号", "phone"),
                            ("身份证号", "id_card"),
                            ("银行账号", "bank_account"),
                            ("税号 / 统一社会信用代码", "tax_id"),
                            ("电子邮箱", "email"),
                            ("合同金额（可选）", "amount"),
                        ],
                        value=["parties", "phone", "id_card", "bank_account", "tax_id", "email"],
                        elem_id="report-redaction-categories",
                    )
                    with gr.Row(elem_classes="od-compact-actions"):
                        redact_preview_btn = gr.Button("生成脱敏对照预览", variant="primary", size="sm", scale=0, elem_id="report-redaction-preview-btn")
                        redact_export_docx_btn = gr.Button("导出脱敏 Word（.docx）", size="sm", scale=0, elem_id="report-redaction-export-docx")
                        redact_export_txt_btn = gr.Button("导出脱敏文本（.txt）", size="sm", scale=0, elem_id="report-redaction-export-txt")
                    redact_status = gr.HTML("", elem_id="report-redaction-status", elem_classes="od-html")
                    redact_preview_html = gr.HTML("", elem_id="report-redaction-preview", elem_classes="od-html")
                    redact_download = gr.HTML(
                        "",
                        elem_id="report-redaction-download",
                        elem_classes="od-html",
                        js_on_load="watch('value', () => element.querySelector('a[download]')?.click());",
                    )
            with gr.Accordion("合同审批签核决策单（W89 · 签署结论与前置条件）", open=False,
                              elem_id="report-signoff-accordion") as signoff_section:
                with gr.Column(elem_classes="od-panel", min_width=0):
                    with gr.Row(elem_classes="od-grid-2"):
                        signoff_decision = gr.Dropdown(
                            label="最终审批签核结论",
                            choices=[
                                ("待审批", "pending"),
                                ("建议签署", "approve"),
                                ("有条件签署", "conditional_approve"),
                                ("退回修改", "revise"),
                                ("拒绝签署", "reject"),
                            ],
                            value="pending",
                            elem_id="report-signoff-decision",
                        )
                        signoff_approver = gr.Textbox(
                            label="审批人 / 法务负责人",
                            placeholder="例如：张法务 / 风控委员会",
                            elem_id="report-signoff-approver",
                        )
                    signoff_conditions = gr.Textbox(
                        label="签署前置条件（每行一条）",
                        lines=3,
                        placeholder="例如：1. 需乙方补充 10% 违约金赔偿上限\n2. 需确认争议由甲方所在地法院管辖",
                        elem_id="report-signoff-conditions",
                    )
                    signoff_comment = gr.Textbox(
                        label="审批意见备注",
                        lines=2,
                        placeholder="填写本次合同合规签核总结意见...",
                        elem_id="report-signoff-comment",
                    )
                    with gr.Row(elem_classes="od-compact-actions"):
                        signoff_save_btn = gr.Button("保存审批签核结论", variant="primary", size="sm", scale=0, elem_id="report-signoff-save-btn")
                        signoff_export_docx_btn = gr.Button("导出审批签核单（.docx）", size="sm", scale=0, elem_id="report-signoff-export-docx")
                    signoff_status = gr.HTML("", elem_id="report-signoff-status", elem_classes="od-html")
                    signoff_panel_html = gr.HTML("", elem_id="report-signoff-panel", elem_classes="od-html")
                    signoff_download = gr.HTML(
                        "",
                        elem_id="report-signoff-download",
                        elem_classes="od-html",
                        js_on_load="watch('value', () => element.querySelector('a[download]')?.click());",
                    )
            with gr.Accordion("补充协议 / 续签确认函草案", open=False, elem_id="report-amendment-accordion"):
                with gr.Column(elem_classes="od-panel", min_width=0):
                    gr.Markdown("先预览提取结果和来源，再填写缺项。下载和离线送审使用当前表单生成的草案。")
                    with gr.Row(elem_classes="od-grid-2"):
                        amend_type = gr.Dropdown(
                            label="衍生文书类型",
                            choices=[("合同补充协议（自动带入签核前置条件）", "supplement"), ("合同续签确认函", "renewal")],
                            value="supplement",
                            elem_id="report-amend-type",
                        )
                        amend_date = gr.Textbox(label="拟生效日期", placeholder="YYYY-MM-DD",
                                                elem_id="report-amend-date")
                        amend_months = gr.Number(
                            label="续签顺延月数（仅续签函适用）",
                            value=None, visible=False,
                            elem_id="report-amend-months",
                        )
                    amend_custom = gr.Textbox(
                        label="额外补充条款 / 特别修改说明（每行一条，可选）",
                        lines=2,
                        placeholder="填写已拟定的条款。符合条件的内审前置条件会另行带入。",
                        elem_id="report-amend-custom",
                    )
                    from src.services.amendment_builder import AMENDMENT_SOURCE_FIELDS

                    with gr.Accordion("填写缺项或更正原合同要素", open=False):
                        gr.Markdown("留空时使用可提取的原文要素。无明确约定时，可填写已核实的情况。")
                        amend_facts = [gr.Textbox(label=label, elem_id=f"report-amend-fact-{key.replace('_', '-')}")
                                       for key, label in AMENDMENT_SOURCE_FIELDS.items()]
                    amend_confirmed = gr.Checkbox(label="已核对本次草案要素和条款", value=False,
                                                  elem_id="report-amend-confirmed")
                    amend_association = gr.Radio(label="送审归属", choices=[("单独立项", "standalone"), ("关联原合同", "linked")],
                                                 value="standalone", elem_id="report-amend-association")
                    with gr.Row(elem_classes="od-compact-actions"):
                        amend_preview_btn = gr.Button("生成草案预览", variant="primary", size="sm", scale=0, elem_id="report-amend-preview-btn")
                        amend_docx_btn = gr.Button("下载 Word 草案", size="sm", scale=0, elem_id="report-amend-docx-btn")
                        amend_review_btn = gr.Button("离线送审草案", size="sm", scale=0, elem_id="report-amend-review-btn")
                    amend_status = gr.HTML("", elem_id="report-amend-status", elem_classes="od-html")
                    amend_preview_html = gr.HTML("", elem_id="report-amend-preview", elem_classes="od-html")
                    amend_download = gr.HTML(
                        "",
                        elem_id="report-amend-download",
                        elem_classes="od-html",
                        js_on_load="watch('value', () => element.querySelector('a[download]')?.click());",
                    )
            with gr.Accordion("本地法规条文快查", open=False, elem_id="report-statute-accordion"):
                with gr.Column(elem_classes="od-panel", min_width=0):
                    with gr.Row(elem_classes="od-form-toolbar"):
                        statute_query_in = gr.Textbox(
                            label="检索法规条文关键词（空格分隔多词）",
                            placeholder="例如：违约金 过高、格式条款、专利",
                            scale=2,
                            elem_id="report-statute-query",
                        )
                        statute_law_in = gr.Textbox(
                            label="限定法规名称（可选）",
                            placeholder="例如：民法典、专利法",
                            scale=1,
                            elem_id="report-statute-law",
                        )
                        statute_search_btn = gr.Button("检索本地法规", variant="primary", size="sm", scale=0, elem_id="report-statute-search-btn")
                    statute_results_html = gr.HTML("", elem_id="report-statute-results", elem_classes="od-html")
                    gr.HTML(
                        f'<p class="source-note">当前系统已开启按今日日期自动筛选现行有效法条；如需匹配最新颁布或修订法规，'
                        f'<a href="{PAGE_PATHS["auth-library"]}#library-law-sync-section">前往「在线法规更新/同步工具」检查并同步最新法规 →</a></p>',
                        elem_id="report-statute-sync-link",
                        elem_classes="od-html",
                    )
            with gr.Tabs(elem_classes="od-tabs") as report_tabs:
                with gr.Tab("规则信号", id="signals"):
                    with gr.Column(elem_classes="od-panel", min_width=0):
                        gr.Markdown("## 商务主题条款")
                        filtering = gr.Markdown()
                        shown_table = gr.HTML(pending(), elem_id="workspace-report-display", elem_classes="od-html")
                        multi_agent_panel = gr.HTML("", elem_id="workspace-report-multi-agent", elem_classes="od-html")
                with gr.Tab("模型建议", id="suggestions"):
                    with gr.Column(elem_classes="od-panel", min_width=0):
                        llm_summary = gr.Markdown()
                        llm_ma_report_panel = gr.HTML(render_llm_multi_agent_panel(None, view="report"),
                                                      elem_id="workspace-report-llm-multi-agent", elem_classes="od-html")
                        suggestions = gr.HTML(render_advisory({}), elem_id="workspace-report-llm", elem_classes="od-html",
                                              js_on_load=ADVISORY_ACTIONS_JS)
                        adoption_export = gr.Button('导出采纳台账 JSON／CSV', size='sm',
                                                    elem_id='adoption-export-button')
                        adoption_download = gr.HTML(elem_id='adoption-export-download', elem_classes='od-html',
                            js_on_load="watch('value', () => element.querySelector('a[download]')?.click());")
                        differences = gr.HTML(elem_classes="od-html")
                with gr.Tab("法务追问", id="qa"):
                    with gr.Column(elem_classes="od-panel", min_width=0):
                        from src.agents.contract_qa_llm import QUICK_QA_PRESETS, render_contract_qa_html

                        gr.Markdown("## 条款与合同交互追问助手\n围绕当前合同具体条款或商务谈判底线实时提问；回答严格锚定合同原文并过护栏核验。")
                        qa_history = gr.State([])
                        with gr.Row(elem_classes="od-compact-actions"):
                            qa_p1 = gr.Button(QUICK_QA_PRESETS[0]["label"], size="sm", scale=0, elem_id="qa-preset-1")
                            qa_p2 = gr.Button(QUICK_QA_PRESETS[1]["label"], size="sm", scale=0, elem_id="qa-preset-2")
                            qa_p3 = gr.Button(QUICK_QA_PRESETS[2]["label"], size="sm", scale=0, elem_id="qa-preset-3")
                        with gr.Row(elem_classes="od-grid-2"):
                            qa_clause = gr.Dropdown(
                                label="聚焦条款（可选）",
                                choices=[("整份合同（不限具体条款）", "__all__")],
                                value="__all__",
                                elem_id="qa-clause-select",
                            )
                            qa_stance = gr.Dropdown(
                                label="我方谈判立场",
                                choices=[("中立审校", "neutral"), ("我方为甲方", "party_a"), ("我方为乙方", "party_b")],
                                value="neutral",
                                elem_id="qa-stance",
                            )
                        qa_question = gr.Textbox(
                            label="向合同审查顾问提问",
                            lines=3,
                            placeholder="例如：如果对方不同意删掉第 4 条，我方如何加一条最小限度的保护前提？",
                            elem_id="qa-question",
                        )
                        gr.Markdown("发送追问会把问题、合同正文片段和近期对话发送至已配置的云模型。")
                        qa_cloud_confirm = gr.Checkbox(
                            label="确认本次将提问、合同正文片段及近期对话发送至已配置的云模型",
                            value=False,
                            elem_id="qa-cloud-confirm",
                        )
                        with gr.Row(elem_classes="od-compact-actions"):
                            qa_submit = gr.Button("发送追问到云端", variant="primary", size="md", scale=0, elem_id="qa-submit")
                            qa_clear = gr.Button("清空追问对话", size="sm", scale=0, elem_id="qa-clear")
                        qa_result = gr.HTML(render_contract_qa_html([]), elem_id="qa-result", elem_classes="od-html")
                with gr.Tab("补全与起草", id="drafting"):
                    with gr.Column(elem_classes="od-panel", min_width=0):
                        from src.agents.clause_draft_llm import extract_blank_slots, render_clause_draft_html

                        gr.Markdown("## 空白填空、缺失条款起草与最终定稿导出\n自动识别原合同中的空白占位符并支持填入真实内容；针对完备性检查识别的缺失条款一键起草，最终合并（改写 + 填空 + 补齐条款）导出定稿 Word（`.docx`）。")
                        draft_blanks_info = gr.HTML(notice("等待读取当前合同空白项。"), elem_id="draft-blanks-info", elem_classes="od-html")
                        draft_blank_fills = gr.Textbox(
                            label="空白项填入值（每行一条，格式：字段名=实际值 或 编号=实际值）",
                            lines=4,
                            placeholder="例如：\n金额（空白1）=50000元\n日期（空白2）=2026年12月31日",
                            elem_id="draft-blank-fills",
                        )
                        with gr.Row(elem_classes="od-grid-2"):
                            draft_missing_select = gr.CheckboxGroup(
                                label="选择要起草的缺失条款",
                                choices=[],
                                value=[],
                                elem_id="draft-missing-select",
                            )
                            draft_stance = gr.Dropdown(
                                label="起草立场",
                                choices=[("中立审校", "neutral"), ("我方为甲方", "party_a"), ("我方为乙方", "party_b")],
                                value="neutral",
                                elem_id="draft-stance",
                            )
                        gr.Markdown("云端起草会发送所选缺失条款类型和合同正文片段。")
                        draft_cloud_confirm = gr.Checkbox(
                            label="确认本次将所选缺失条款类型及合同正文片段发送至已配置的云模型",
                            value=False,
                            elem_id="draft-cloud-confirm",
                        )
                        with gr.Row(elem_classes="od-compact-actions"):
                            draft_generate_btn = gr.Button("发送至云端起草缺失条款", variant="primary", size="md", scale=0, elem_id="draft-generate-btn")
                            draft_export_btn = gr.Button("合并填空／改写／补全条款并导出定稿（.docx）", size="md", scale=0, elem_id="draft-export-btn")
                        draft_state = gr.State([])
                        draft_result = gr.HTML(render_clause_draft_html({}), elem_id="draft-result", elem_classes="od-html")
                        draft_download = gr.HTML("", elem_id="draft-download", elem_classes="od-html",
                            js_on_load="watch('value', () => element.querySelector('a[download]')?.click());")
                        with gr.Column(elem_classes="od-panel", elem_id="clause-library-section"):
                            from src.services.clause_library import VALID_CLAUSE_CATEGORIES, render_clause_library_html

                            gr.Markdown("## 企业／个人标准条款库\n将高质量示范条款或审定改写条款沉淀入库，在后续合同补全时一键引用插入定稿。")
                            with gr.Row(elem_classes="od-grid-3"):
                                clause_lib_search = gr.Textbox(label="关键词检索条款库", placeholder="例如：责任上限 / 保密 / 验收", elem_id="clause-lib-search")
                                clause_lib_category_filter = gr.Dropdown(
                                    label="按分类筛选",
                                    choices=["全部", *VALID_CLAUSE_CATEGORIES],
                                    value="全部",
                                    elem_id="clause-lib-category-filter",
                                )
                                clause_lib_pick = gr.Dropdown(label="选择要插入或删除的库内条款", choices=[], value=None, elem_id="clause-lib-pick")
                            with gr.Row(elem_classes="od-compact-actions"):
                                clause_lib_refresh_btn = gr.Button("刷新／筛选条款库", size="sm", scale=0, elem_id="clause-lib-refresh-btn")
                                clause_lib_preset_btn = gr.Button("加载企业标准示范条款（4条）", size="sm", scale=0, elem_id="clause-lib-preset-btn")
                                clause_lib_insert_btn = gr.Button("插入所选条款至本次补全定稿", variant="primary", size="sm", scale=0, elem_id="clause-lib-insert-btn")
                                clause_lib_del_btn = gr.Button("删除所选条目", size="sm", scale=0, elem_id="clause-lib-del-btn")
                            clause_lib_status = gr.HTML("", elem_id="clause-lib-status", elem_classes="od-html")
                            clause_lib_list = gr.HTML(render_clause_library_html([]), elem_id="clause-lib-list", elem_classes="od-html")
                            with gr.Accordion("新增标准条款 ／ JSON 导入导出", open=False, elem_id="clause-lib-manage-accordion"):
                                with gr.Row(elem_classes="od-grid-2"):
                                    clause_lib_title = gr.Textbox(label="条款标题", placeholder="例如：数据合规与模型禁训条款", elem_id="clause-lib-title")
                                    clause_lib_category = gr.Dropdown(label="条款分类", choices=list(VALID_CLAUSE_CATEGORIES), value="通用条款", elem_id="clause-lib-category")
                                clause_lib_content = gr.Textbox(label="标准条款正文", lines=4, elem_id="clause-lib-content")
                                with gr.Row(elem_classes="od-compact-actions"):
                                    clause_lib_add_btn = gr.Button("新增入库", variant="primary", size="sm", scale=0, elem_id="clause-lib-add-btn")
                                    clause_lib_export_btn = gr.Button("导出条款库 JSON", size="sm", scale=0, elem_id="clause-lib-export-btn")
                                clause_lib_export_box = gr.Textbox(label="条款库 JSON（可用于导入或备份）", lines=4, elem_id="clause-lib-import-json")
                                clause_lib_import_btn = gr.Button("从上方 JSON 批量导入条款", size="sm", scale=0, elem_id="clause-lib-import-btn")
                with gr.Tab("谈判沟通函", id="negotiation"):
                    with gr.Column(elem_classes="od-panel", min_width=0):
                        from src.agents.negotiation_letter_llm import TONE_LABELS, render_negotiation_letter_html

                        gr.Markdown("## 对外谈判沟通函与分级修改说明\n基于当前合同审查改写与退让底线（`fallback_compromise`），按 P0 红线必改 / P1 可协商平衡 / P2 建议补充三级整理可直接发送给对方的沟通函件，支持导出 Markdown 与 Word。")
                        with gr.Row(elem_classes="od-grid-3"):
                            neg_stance = gr.Dropdown(
                                label="我方谈判立场",
                                choices=[("中立审校", "neutral"), ("我方为甲方", "party_a"), ("我方为乙方", "party_b")],
                                value="neutral",
                                elem_id="neg-stance",
                            )
                            neg_tone = gr.Dropdown(
                                label="沟通函语气",
                                choices=[(label, key) for key, label in TONE_LABELS.items()],
                                value="balanced",
                                elem_id="neg-tone",
                            )
                            neg_counterparty = gr.Textbox(
                                label="对方称呼（可选）",
                                placeholder="例如：贵司商务与法务团队",
                                elem_id="neg-counterparty",
                            )
                        neg_cloud_confirm = gr.Checkbox(
                            label="确认本次将所选改写、条款片段及谈判设置发送至已配置的云模型",
                            value=False,
                            elem_id="neg-cloud-confirm",
                        )
                        with gr.Row(elem_classes="od-compact-actions"):
                            neg_generate_btn = gr.Button("用云模型生成谈判函草稿", variant="primary", size="md", scale=0, elem_id="neg-generate-btn")
                        gr.Markdown("生成时会把所选改写、条款片段和谈判设置发送至已配置的云模型。")
                        neg_result = gr.HTML(render_negotiation_letter_html({}), elem_id="neg-result", elem_classes="od-html")
                        neg_email_copy = gr.Textbox(
                            label="完整沟通函邮件草稿（可直接全选复制发送）",
                            lines=8,
                            interactive=False,
                            elem_id="neg-email-copy",
                        )
                        neg_download = gr.HTML("", elem_id="neg-download", elem_classes="od-html")
                with gr.Tab('方向标注', id='direction'):
                    with gr.Column(elem_classes='od-panel'):
                        gr.Markdown('## 候选条文方向标注\n从当前审查的已有候选读取三字段；暂无可靠依据时显示“不确定”，请人工核对。')
                        with gr.Row(elem_classes='od-toolbar'):
                            direction_read = gr.Button('读取本次方向标注', size='sm', elem_id='direction-read')
                            direction_download = gr.HTML(elem_id='workspace-direction-download', elem_classes='od-html')
                        direction_view = gr.HTML('<p>尚未读取。</p>', elem_id='workspace-direction', elem_classes='od-html')
                with gr.Tab("报告正文", id="document"):
                    markdown = gr.Markdown(sanitize_html=True, latex_delimiters=[], elem_classes=["od-panel", "od-report-body"],
                                           elem_id="workspace-report-body")
                with gr.Tab("技术详情", id="details"):
                    with gr.Column(elem_classes="od-panel", min_width=0):
                        gr.Markdown("## 原始规则输出")
                        raw_table = gr.HTML(pending(), elem_id="workspace-report-raw", elem_classes="od-html")
                        with gr.Accordion("原始规则 JSON", open=False):
                            raw = gr.JSON(value={})
                prime_finding_review, finding_outputs = mount_finding_review(
                    facade, _invoke, review_id, priority, priority_review_panel, PAGE_PATHS["review"],
                )

            def load_report(request: gr.Request):
                requested_tab = request.query_params.get("tab")
                selected_tab = requested_tab if requested_tab in {"finding-review", "suggestions", "qa", "drafting", "negotiation"} else "signals"
                tabs_update = gr.Tabs(selected=selected_tab)
                try:
                    result = _current(facade, request)
                except gr.Error as error:
                    message = "审查记录读取失败：" + error.message
                    waiting = empty("审查记录读取失败", error.message)
                    return (text(message), waiting, {"status": "unavailable", "message": error.message},
                            "审查结果尚未取得。", waiting, "当前未取得模型调用记录。", render_advisory({}), "",
                            text(message), "", gr.Checkbox(value=False, interactive=False), "", "",
                            gr.Button(interactive=False), "", waiting, tabs_update, *prime_finding_review(None, request)[1])
                if not result:
                    title, message = _missing_review(facade)
                    waiting = empty(title, message, upload=title == "暂无当前审查结果")
                    return (message, waiting, {}, "审查结果尚未取得。", waiting,
                            "当前未取得模型调用记录。", render_advisory({}), "", message, "",
                            gr.Checkbox(value=False, interactive=False), "", "", gr.Button(interactive=False), "", waiting,
                            tabs_update, *prime_finding_review(None, request)[1])
                view, layer = report_view(result), report_layers(result)
                review_rows, finding_values = prime_finding_review(result, request)
                headers = ["条款", "类别", "原文", "规则信号", "命中规则", "复核意见", "判定依据"]
                badges = ('<div class="od-risk-strip"><span>展示范围内</span>'
                          + ''.join(risk_badge(level, str(level) + " · " + str(count)) for level, count in view.risk_rows)
                          + '</div>') if view.risk_rows else ""
                badges = template_blank_notice(result) + badges + ocr_tables_html(result.get("rule_result") or {})
                return (view.summary + "\n\n" + view.mode,
                        table(headers, layer.raw_rows, kind="clause", risk_column=3, message="未返回原始规则条款。"), layer.raw_json,
                        layer.filter_summary, table(headers, view.clause_rows, kind="clause", risk_column=3,
                                                    message="展示范围内没有已校验条款。"), view.llm_metadata,
                        advisory_panel(facade, request, result),
                        ('<h3 class="od-result-detail">与规则结果的差异</h3>'
                         + table(["条款", "原规则", "展示", "模型", "复核说明"], layer.differences))
                        if layer.differences else "", view.markdown,
                        view.review_id, gr.Checkbox(value=False, interactive=bool(view.review_id)), "", badges,
                        gr.Button(interactive=False), history_notice_html(result) + review_actions(view.review_id, (
                            ("review", "核对本次原文"), ("collaboration", "查看本次协作")), primary=False)
                        + review_library_action(facade, request, view.review_id)
                        + version_workflow_actions(result), priority_review_panel(result, review_rows),
                        tabs_update, *finding_values)

            def _rewrite_export_choices(result: dict | None) -> tuple[list[tuple[str, str]], list[str]]:
                llm_ma = result.get("llm_multi_agent") if isinstance(result, dict) else None
                if not isinstance(llm_ma, dict) or llm_ma.get("status") == "disabled" or llm_ma.get("enabled") is False:
                    return [], []
                choices: list[tuple[str, str]] = []
                for rw in llm_ma.get("rewrites") or []:
                    if not isinstance(rw, dict):
                        continue
                    if rw.get("guardrail_rejected") is True or str(rw.get("guardrail_status") or "").lower() == "rejected":
                        continue
                    idx = len(choices)
                    c_idx = rw.get("clause_index")
                    prefix = f"条款 {c_idx + 1} · " if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
                    label = f"{idx + 1}. {prefix}{str(rw.get('target_label') or '立场改写')}"
                    choices.append((label, str(idx)))
                return choices, [val for _, val in choices]

            def export_report(selected_review, confirmed, selected_rewrites, request: gr.Request):
                if not confirmed:
                    raise gr.Error("请先确认导出当前报告。")
                if not selected_review:
                    raise gr.Error("尚未选择可导出的报告。")
                payload = _invoke(facade, "get_review", request, selected_review)
                prefix = "/api/review/" + quote(selected_review, safe="")
                available_choices, _ = _rewrite_export_choices(payload)
                extra_params: dict[str, str] = {}
                if available_choices:
                    picked = [str(x).strip() for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                    extra_params["selected_rewrites"] = ",".join(picked) if picked else "none"
                ann_qs = urlencode({**extra_params, "variant": "annotated"})
                rev_qs = urlencode({**extra_params, "variant": "revised"})
                return ('<div class="od-actions">'
                        + protected_link(prefix + "/report", "下载真实 Markdown 报告")
                        + protected_link(prefix + "/report.html", "下载离线 HTML 报告")
                        + protected_link(prefix + "/report.docx?" + ann_qs, "下载定制批注 Word（.docx）")
                        + protected_link(prefix + "/report.docx?" + rev_qs, "下载一键修订二稿 Word（.docx）")
                        + protected_link(prefix + "/archive.zip", "一键下载整套归档交付包（.zip）")
                        + '</div>')

            def read_direction(selected_review, request: gr.Request):
                if not selected_review:
                    raise gr.Error('尚未选择本次审查。')
                from src.ui.direction import panel
                value = _invoke(facade, 'direction_annotations', request, selected_review)
                return panel(value), protected_link('/api/review/' + quote(selected_review, safe='') + '/direction.html',
                                                    '下载方向标注 HTML')

            def export_adoption_log(selected_review, request: gr.Request):
                from src.services.human_review import annotation_zip
                if not selected_review:
                    raise gr.Error('请先读取当前审查记录。')
                json_data, csv_data = _invoke(facade, 'export_adoptions', request, selected_review)
                payload = base64.b64encode(annotation_zip(json_data, csv_data)).decode('ascii')
                return ('<a class="btn" download="llm-adoption-log.zip" href="data:application/zip;base64,'
                        + payload + '">下载建议采纳台账（不计人工复核完成数）</a>')

            def load_multi_agent(request: gr.Request):
                try:
                    current = _current(facade, request)
                except gr.Error:
                    return "", render_llm_multi_agent_panel(None, view="report"), gr.CheckboxGroup(choices=[], value=[], visible=False)
                choices, defaults = _rewrite_export_choices(current)
                return (
                    render_completeness_and_stance_panel(current) if current else "",
                    render_llm_multi_agent_panel(current, view="report"),
                    gr.CheckboxGroup(choices=choices, value=defaults, visible=bool(choices)),
                )

            outputs = [summary, raw_table, raw, filtering, shown_table, llm_summary, suggestions, differences,
                       markdown, review_id, confirm, download, risk, export, context_links, priority, report_tabs, *finding_outputs]
            page.load(load_report, None, outputs, queue=False, api_name=False)
            refresh.click(load_report, None, outputs, api_name=False, concurrency_id='finding-review')
            page.load(load_multi_agent, None, [multi_agent_panel, llm_ma_report_panel, rewrite_selector], queue=False, api_name=False)
            refresh.click(load_multi_agent, None, [multi_agent_panel, llm_ma_report_panel, rewrite_selector], api_name=False)
            confirm.change(lambda rid, checked: (gr.Button(interactive=bool(rid and checked)), ""),
                           [review_id, confirm], [export, download], queue=False, api_name=False)
            rewrite_selector.change(lambda: "", None, download, queue=False, api_name=False)
            export.click(export_report, [review_id, confirm, rewrite_selector], download, api_name=False)
            direction_read.click(read_direction, review_id, [direction_view, direction_download], api_name=False)
            review_id.change(lambda: ('<p>本次审查已更新，请重新读取方向标注。</p>', ''), None,
                             [direction_view, direction_download], queue=False, api_name=False)
            adoption_export.click(export_adoption_log, review_id, adoption_download, api_name=False)

            def load_qa_clauses(request: gr.Request):
                try:
                    current_res = _current(facade, request)
                except gr.Error:
                    current_res = None
                clauses = ((current_res or {}).get("rule_result") or {}).get("clauses") or []
                choices = [("整份合同（不限具体条款）", "__all__")]
                valid_values = {"__all__"}
                for idx, c in enumerate(clauses):
                    if not isinstance(c, dict):
                        continue
                    snippet = str(c.get("text") or "").strip().replace("\n", " ")[:24]
                    val = str(idx)
                    choices.append((f"第 {idx + 1} 条 · {c.get('category') or '条款'}：{snippet}", val))
                    valid_values.add(val)
                req_clause = str((getattr(request, "query_params", {}) or {}).get("clause") or "").strip()
                selected_val = req_clause if req_clause in valid_values else "__all__"
                return gr.Dropdown(choices=choices, value=selected_val), [], render_contract_qa_html([])

            def run_qa_turn(selected_review, clause_val, stance_val, question_txt, history, request: gr.Request, confirmed_cloud: bool = False):
                _require_cloud_confirmation(confirmed_cloud, "发送合同追问到云端")
                clean_q = str(question_txt or "").strip()
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法发起追问。")
                if not clean_q:
                    raise gr.Error("请输入要追问的合同问题。")
                c_idx = int(clause_val) if str(clause_val or "").isdigit() else None
                res = _invoke(
                    facade,
                    "ask_review_question",
                    request,
                    selected_review,
                    clean_q,
                    clause_index=c_idx,
                    stance=stance_val or "neutral",
                    history=history or [],
                )
                updated_history = [*(history or []), res]
                return updated_history, render_contract_qa_html(updated_history), ""

            page.load(load_qa_clauses, None, [qa_clause, qa_history, qa_result], queue=False, api_name=False)
            refresh.click(load_qa_clauses, None, [qa_clause, qa_history, qa_result], api_name=False)
            qa_p1.click(lambda: QUICK_QA_PRESETS[0]["question"], None, qa_question, queue=False, api_name=False)
            qa_p2.click(lambda: QUICK_QA_PRESETS[1]["question"], None, qa_question, queue=False, api_name=False)
            qa_p3.click(lambda: QUICK_QA_PRESETS[2]["question"], None, qa_question, queue=False, api_name=False)
            _bind_cloud_action(
                qa_submit,
                qa_cloud_confirm,
                run_qa_turn,
                [review_id, qa_clause, qa_stance, qa_question, qa_history],
                [qa_history, qa_result, qa_question],
                reset_triggers=(review_id.change, qa_clause.change, qa_stance.change, qa_question.change),
            )
            qa_clear.click(lambda: ([], render_contract_qa_html([])), None, [qa_history, qa_result], queue=False, api_name=False)

            def load_drafting_context(request: gr.Request):
                try:
                    current_res = _current(facade, request)
                except gr.Error:
                    current_res = None
                if not current_res:
                    return (
                        notice("当前未加载审查记录，请先在列表选择合同或上传审查。"),
                        "",
                        gr.CheckboxGroup(choices=[], value=[]),
                        [],
                        render_clause_draft_html({}),
                        "",
                    )
                text_body = str(((current_res.get("rule_result") or {}).get("text")) or "")
                blanks = extract_blank_slots(text_body)
                if blanks:
                    items_li = "".join(
                        f"<li><strong>{escape(b['label'])}</strong>（<code>{escape(b['placeholder'])}</code>）· 原文：{escape(b['line_excerpt'][:48])}</li>"
                        for b in blanks[:15]
                    )
                    blanks_html = f'<div class="od-draft-panel"><strong>检测到 {len(blanks)} 处空白占位符</strong><ul>{items_li}</ul></div>'
                    suggested_lines = "\n".join(f"{b['label']}=" for b in blanks[:8])
                else:
                    blanks_html = notice("当前合同正文未检测到明显空白占位符（______ / 【】 / 年 月 日），仍可起草缺失条款或直接合并已勾选改写导出定稿。")
                    suggested_lines = ""
                comp = current_res.get("completeness_result") or {}
                missing_choices: list[tuple[str, str]] = []
                for item in comp.get("items") or []:
                    if isinstance(item, dict) and item.get("status") == "missing" and item.get("label"):
                        lbl = str(item["label"]).strip()
                        missing_choices.append((f"{lbl}（{item.get('importance') or '建议补齐'}）", lbl))
                default_missing = [val for _, val in missing_choices[:4]]
                return (
                    blanks_html,
                    suggested_lines,
                    gr.CheckboxGroup(choices=missing_choices, value=default_missing),
                    [],
                    render_clause_draft_html({}),
                    "",
                )

            def run_draft_missing(selected_review, selected_labels, stance_val, request: gr.Request, confirmed_cloud: bool = False):
                _require_cloud_confirmation(confirmed_cloud, "发送至云端起草缺失条款")
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法起草缺失条款。")
                labels = [str(x).strip() for x in (selected_labels or []) if str(x).strip()]
                res = _invoke(
                    facade,
                    "draft_missing_clauses",
                    request,
                    selected_review,
                    target_labels=labels or None,
                    stance=stance_val or "neutral",
                )
                return res.get("drafted_clauses") or [], res.get("html") or render_clause_draft_html(res)

            def _parse_blank_fills_text(raw_text: str) -> dict[str, str]:
                fills: dict[str, str] = {}
                for line in str(raw_text or "").splitlines():
                    stripped = line.strip()
                    if not stripped or "=" not in stripped:
                        continue
                    key, val = stripped.split("=", 1)
                    k_clean, v_clean = key.strip(), val.strip()
                    if k_clean and v_clean:
                        fills[k_clean] = v_clean
                return fills

            def export_completed_docx_ui(selected_review, selected_rewrites, blanks_text, drafts_list, overrides_dict, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法导出定稿 Word。")
                fills = _parse_blank_fills_text(blanks_text)
                picked = [int(x) for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                docx_bytes = _invoke(
                    facade,
                    "export_completed_docx",
                    request,
                    selected_review,
                    selected_rewrite_indices=picked,
                    blank_fills=fills,
                    drafted_clauses=drafts_list if isinstance(drafts_list, list) else None,
                    rewrite_overrides=overrides_dict if isinstance(overrides_dict, dict) else None,
                )
                b64 = base64.b64encode(docx_bytes).decode("ascii")
                safe_id = "".join(ch for ch in str(selected_review) if ch.isalnum() or ch in "-_")[:12] or "review"
                return (
                    f'<a class="btn" download="completed-{escape(safe_id)}.docx" '
                    f'href="data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;base64,{b64}">'
                    f'点击保存定稿 Word（completed-{escape(safe_id)}.docx）</a>'
                )

            page.load(load_drafting_context, None, [draft_blanks_info, draft_blank_fills, draft_missing_select, draft_state, draft_result, draft_download], queue=False, api_name=False)
            refresh.click(load_drafting_context, None, [draft_blanks_info, draft_blank_fills, draft_missing_select, draft_state, draft_result, draft_download], api_name=False)
            _bind_cloud_action(
                draft_generate_btn,
                draft_cloud_confirm,
                run_draft_missing,
                [review_id, draft_missing_select, draft_stance],
                [draft_state, draft_result],
                reset_triggers=(review_id.change, draft_missing_select.change, draft_stance.change),
            )
            draft_export_btn.click(
                export_completed_docx_ui,
                [review_id, rewrite_selector, draft_blank_fills, draft_state, redline_overrides_state],
                draft_download,
                api_name=False,
            )

            def _passed_rewrites(payload: dict | None) -> list[dict]:
                llm_ma = payload.get("llm_multi_agent") if isinstance(payload, dict) else None
                if not isinstance(llm_ma, dict) or llm_ma.get("status") == "disabled" or llm_ma.get("enabled") is False:
                    return []
                return [
                    rw for rw in (llm_ma.get("rewrites") or [])
                    if isinstance(rw, dict)
                    and rw.get("guardrail_rejected") is not True
                    and str(rw.get("guardrail_status") or "").strip().lower() != "rejected"
                ]

            def render_redline(payload, picked=None, overrides=None):
                from src.services.clause_library import render_rewrites_redline_preview_html

                applications = None
                if _passed_rewrites(payload) and hasattr(facade, "preview_docx_rewrites"):
                    applications = facade.preview_docx_rewrites(payload, picked, overrides)
                return render_rewrites_redline_preview_html(
                    payload, selected_indices=picked, overrides=overrides, applications=applications,
                )

            def load_redline_preview(request: gr.Request):
                try:
                    current_res = _current(facade, request)
                except gr.Error:
                    current_res = None
                choices, _ = _rewrite_export_choices(current_res)
                rewrites = _passed_rewrites(current_res)
                first_val = choices[0][1] if choices else None
                first_text = str(rewrites[0].get("proposed_clause") or "") if rewrites else ""
                return (
                    {},
                    render_redline(current_res),
                    gr.Dropdown(choices=choices, value=first_val),
                    first_text,
                    "",
                    "",
                )

            def refresh_redline_preview_on_select(selected_review, selected_rewrites, overrides_dict, request: gr.Request):
                if not selected_review:
                    return render_redline(None)
                try:
                    payload = _invoke(facade, "get_review", request, selected_review)
                except gr.Error:
                    return render_redline(None)
                picked = [int(x) for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                return render_redline(payload, picked, overrides_dict or {})

            def pick_redline_clause_for_edit(selected_review, pick_idx, overrides_dict, request: gr.Request):
                if not selected_review or pick_idx is None or not str(pick_idx).strip().isdigit():
                    return ""
                idx = int(str(pick_idx).strip())
                ov = overrides_dict if isinstance(overrides_dict, dict) else {}
                if str(idx) in ov:
                    return str(ov[str(idx)])
                if idx in ov:
                    return str(ov[idx])
                try:
                    payload = _invoke(facade, "get_review", request, selected_review)
                except gr.Error:
                    return ""
                rewrites = _passed_rewrites(payload)
                if 0 <= idx < len(rewrites):
                    return str(rewrites[idx].get("proposed_clause") or "")
                return ""

            def apply_redline_override(selected_review, pick_idx, edited_text, selected_rewrites, overrides_dict, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录。")
                if pick_idx is None or not str(pick_idx).strip().isdigit():
                    raise gr.Error("请先在下拉框中选择要微调的改写条款。")
                clean = str(edited_text or "").strip()
                if not clean:
                    raise gr.Error("微调正文不能为空；若需取消微调请点击「还原 AI 原建议」。")
                updated = {str(k): str(v) for k, v in (overrides_dict or {}).items()}
                updated[str(pick_idx).strip()] = clean
                payload = _invoke(facade, "get_review", request, selected_review)
                picked = [int(x) for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                preview = render_redline(payload, picked, updated)
                return updated, preview, notice(f"已保存第 {int(str(pick_idx).strip()) + 1} 条行内微调，正文应用情况见下方预览。"), ""

            def reset_redline_override(selected_review, pick_idx, selected_rewrites, overrides_dict, request: gr.Request):
                if not selected_review:
                    return overrides_dict or {}, render_redline(None), "", "", ""
                updated = {str(k): str(v) for k, v in (overrides_dict or {}).items()}
                idx_str = str(pick_idx or "").strip()
                updated.pop(idx_str, None)
                payload = _invoke(facade, "get_review", request, selected_review)
                picked = [int(x) for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                rewrites = _passed_rewrites(payload)
                orig_text = str(rewrites[int(idx_str)].get("proposed_clause") or "") if idx_str.isdigit() and 0 <= int(idx_str) < len(rewrites) else ""
                preview = render_redline(payload, picked, updated)
                return updated, preview, orig_text, notice("已还原为 AI 原改写建议。"), ""

            def export_redline_revised_docx_ui(selected_review, selected_rewrites, overrides_dict, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法导出含微调修订二稿。")
                picked = [int(x) for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                docx_bytes = _invoke(
                    facade,
                    "export_revised_docx_with_overrides",
                    request,
                    selected_review,
                    selected_rewrite_indices=picked,
                    rewrite_overrides=overrides_dict if isinstance(overrides_dict, dict) else None,
                    variant="revised",
                )
                b64 = base64.b64encode(docx_bytes).decode("ascii")
                safe_id = "".join(ch for ch in str(selected_review) if ch.isalnum() or ch in "-_")[:12] or "review"
                return (
                    f'<a class="btn" download="revised-edited-{escape(safe_id)}.docx" '
                    f'href="data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;base64,{b64}">'
                    f'点击保存含微调修订二稿（revised-edited-{escape(safe_id)}.docx）</a>'
                )

            def _format_clause_lib_outputs(request: gr.Request, query: str = "", cat: str = "全部", status_html: str = ""):
                from src.services.clause_library import render_clause_library_html
                res = _invoke(facade, "list_clause_library", request, query=query or "", category=cat or "")
                items = res.get("items") or []
                choices = [(f"[{c.get('category', '通用条款')}] {c.get('title', '未命名')}", str(c.get("id") or "")) for c in items if c.get("id")]
                first = choices[0][1] if choices else None
                return render_clause_library_html(items), gr.Dropdown(choices=choices, value=first), status_html

            def load_clause_library_ui(query: str = "", cat: str = "全部", request: gr.Request = None):
                return _format_clause_lib_outputs(request, query=query, cat=cat, status_html="")

            def save_redline_to_library(selected_review, pick_idx, edited_text, cat, search_q, filter_cat, request: gr.Request):
                if pick_idx is None or not str(pick_idx).strip().isdigit():
                    raise gr.Error("请先选择要收藏的改写条款。")
                content = str(edited_text or "").strip()
                title = f"审定改写条款 #{int(str(pick_idx).strip()) + 1}"
                if selected_review:
                    try:
                        payload = _invoke(facade, "get_review", request, selected_review)
                        rewrites = _passed_rewrites(payload)
                        idx = int(str(pick_idx).strip())
                        if 0 <= idx < len(rewrites):
                            title = str(rewrites[idx].get("target_label") or title)[:60]
                            if not content:
                                content = str(rewrites[idx].get("proposed_clause") or "").strip()
                    except gr.Error:
                        pass
                if not content:
                    raise gr.Error("条款正文为空，无法收藏入库。")
                _invoke(
                    facade,
                    "add_clause_library_item",
                    request,
                    title,
                    content,
                    category=cat or "通用条款",
                    source_note="来自审查页改写收藏",
                )
                lib_html, pick_dd, _ = _format_clause_lib_outputs(request, query=search_q, cat=filter_cat)
                return notice(f"已收藏「{title}」至标准条款库（补全与起草页可直接引用）。"), lib_html, pick_dd

            def add_clause_lib_presets_ui(search_q, filter_cat, request: gr.Request):
                _invoke(facade, "add_clause_library_presets", request)
                return _format_clause_lib_outputs(request, query=search_q, cat=filter_cat, status_html=notice("已加载企业标准示范条款包（按标题与正文自动去重）。"))

            def add_clause_lib_item_ui(title, cat, content, search_q, filter_cat, request: gr.Request):
                _invoke(facade, "add_clause_library_item", request, title, content, category=cat or "通用条款")
                lib_html, pick_dd, _ = _format_clause_lib_outputs(request, query=search_q, cat=filter_cat)
                return lib_html, pick_dd, notice("已新增标准条款至条款库。"), "", ""

            def delete_clause_lib_item_ui(cid, search_q, filter_cat, request: gr.Request):
                if not cid:
                    raise gr.Error("请先选择要删除的标准条款。")
                _invoke(facade, "delete_clause_library_item", request, cid)
                return _format_clause_lib_outputs(request, query=search_q, cat=filter_cat, status_html=notice("已从条款库删除所选条目。"))

            def insert_clause_lib_to_draft(cid, drafts_list, request: gr.Request):
                if not cid:
                    raise gr.Error("请先选择要插入的标准条款。")
                items = _invoke(facade, "list_clause_library", request).get("items") or []
                picked = next((c for c in items if str(c.get("id") or "") == str(cid)), None)
                if not picked:
                    raise gr.Error("未找到所选标准条款，请刷新条款库后重试。")
                existing = list(drafts_list) if isinstance(drafts_list, list) else []
                existing.append({
                    "dimension": str(picked.get("category") or "标准条款库"),
                    "title": str(picked.get("title") or "标准补全条款"),
                    "clause_text": str(picked.get("content") or ""),
                    "rationale": f"引用企业标准条款库（{picked.get('id')}）",
                    "negotiation_note": str(picked.get("source_note") or "企业标准化范本条款"),
                })
                rendered = render_clause_draft_html({
                    "status": "success",
                    "provider": "标准条款库",
                    "model": "人工选用（零模型调用）",
                    "elapsed_seconds": 0.0,
                    "summary": f"已纳入 {len(existing)} 条待写入定稿的补全/标准条款（点击「合并填空／改写／补全条款并导出定稿」即可写入 Word）。",
                    "drafted_clauses": existing,
                })
                return existing, rendered, notice(f"已插入「{picked.get('title')}」到本次补全草案清单。")

            def export_clause_lib_json_ui(request: gr.Request):
                payload = _invoke(facade, "export_clause_library", request)
                return json.dumps(payload, ensure_ascii=False, indent=2), notice(f"已导出 {payload.get('clause_count', 0)} 条标准条款 JSON。")

            def import_clause_lib_json_ui(raw_json, search_q, filter_cat, request: gr.Request):
                res = _invoke(facade, "import_clause_library", request, raw_json or "")
                lib_html, pick_dd, _ = _format_clause_lib_outputs(request, query=search_q, cat=filter_cat)
                msg = f"导入完成：新增 {res.get('imported', 0)} 条，跳过重复 {res.get('skipped', 0)} 条。"
                return lib_html, pick_dd, notice(msg)

            page.load(
                load_redline_preview,
                None,
                [redline_overrides_state, redline_preview_html, redline_edit_pick, redline_edit_box, redline_status, redline_download],
                queue=False,
                api_name=False,
            )
            refresh.click(
                load_redline_preview,
                None,
                [redline_overrides_state, redline_preview_html, redline_edit_pick, redline_edit_box, redline_status, redline_download],
                api_name=False,
            )
            rewrite_selector.change(
                refresh_redline_preview_on_select,
                [review_id, rewrite_selector, redline_overrides_state],
                redline_preview_html,
                queue=False,
                api_name=False,
            )
            redline_edit_pick.change(
                pick_redline_clause_for_edit,
                [review_id, redline_edit_pick, redline_overrides_state],
                redline_edit_box,
                queue=False,
                api_name=False,
            )
            redline_apply_btn.click(
                apply_redline_override,
                [review_id, redline_edit_pick, redline_edit_box, rewrite_selector, redline_overrides_state],
                [redline_overrides_state, redline_preview_html, redline_status, redline_download],
                api_name=False,
            )
            redline_reset_btn.click(
                reset_redline_override,
                [review_id, redline_edit_pick, rewrite_selector, redline_overrides_state],
                [redline_overrides_state, redline_preview_html, redline_edit_box, redline_status, redline_download],
                api_name=False,
            )
            redline_export_btn.click(
                export_redline_revised_docx_ui,
                [review_id, rewrite_selector, redline_overrides_state],
                redline_download,
                api_name=False,
            )
            redline_save_lib_btn.click(
                save_redline_to_library,
                [review_id, redline_edit_pick, redline_edit_box, redline_save_lib_cat, clause_lib_search, clause_lib_category_filter],
                [redline_status, clause_lib_list, clause_lib_pick],
                api_name=False,
            )

            def preview_redaction_ui(selected_review, selected_cats, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法生成脱敏预览。")
                preview = _invoke(
                    facade,
                    "preview_redaction",
                    request,
                    selected_review,
                    categories=list(selected_cats or []),
                )
                return (
                    notice(f"脱敏预览已生成：累计替换 {int(preview.get('total_hits') or 0)} 处敏感信息。"),
                    preview.get("html") or "",
                    "",
                )

            def _export_redaction_ui(selected_review, selected_cats, fmt: str, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法导出脱敏文档。")
                data_bytes, filename, media_type, preview = _invoke(
                    facade,
                    "export_redacted_contract",
                    request,
                    selected_review,
                    export_format=fmt,
                    categories=list(selected_cats or []),
                )
                b64 = base64.b64encode(data_bytes).decode("ascii")
                dl_html = (
                    f'<a class="btn" download="{escape(filename)}" '
                    f'href="data:{escape(media_type)};base64,{b64}">'
                    f'点击保存脱敏版（{escape(filename)}）</a>'
                )
                return (
                    notice(f"已生成脱敏版 {escape(filename)}（累计替换 {int(preview.get('total_hits') or 0)} 处）。"),
                    dl_html,
                )

            def export_redacted_docx_ui(selected_review, selected_cats, request: gr.Request):
                return _export_redaction_ui(selected_review, selected_cats, "docx", request)

            def export_redacted_txt_ui(selected_review, selected_cats, request: gr.Request):
                return _export_redaction_ui(selected_review, selected_cats, "txt", request)

            redact_preview_btn.click(
                preview_redaction_ui,
                [review_id, redact_categories],
                [redact_status, redact_preview_html, redact_download],
                api_name=False,
            )
            redact_export_docx_btn.click(
                export_redacted_docx_ui,
                [review_id, redact_categories],
                [redact_status, redact_download],
                api_name=False,
            )
            redact_export_txt_btn.click(
                export_redacted_txt_ui,
                [review_id, redact_categories],
                [redact_status, redact_download],
                api_name=False,
            )

            def open_signoff_section(request: gr.Request):
                return gr.Accordion(open=True) if request.query_params.get("section") == "signoff" else gr.skip()

            page.load(open_signoff_section, None, signoff_section, queue=False, api_name=False)

            def load_signoff_ui(request: gr.Request):
                try:
                    current_res = _current(facade, request)
                except gr.Error:
                    current_res = None
                rid = str((current_res or {}).get("review_id") or "")
                if not rid:
                    return "pending", "", "", "", notice("尚未读取当前审查记录，加载合同后可填写审批签核决策单。")
                try:
                    rec = _invoke(facade, "get_signoff", request, rid)
                except gr.Error:
                    return "pending", "", "", "", ""
                return (
                    rec.get("decision") or "pending",
                    rec.get("approver") or "",
                    "\n".join(rec.get("conditions") or []),
                    rec.get("comment") or "",
                    rec.get("html") or "",
                )

            def save_signoff_ui(selected_review, dec, approver, conds, comment, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法保存审批签核结论。")
                rec = _invoke(
                    facade,
                    "save_signoff",
                    request,
                    selected_review,
                    decision=dec or "pending",
                    conditions=conds or "",
                    comment=comment or "",
                    approver=approver or "",
                )
                return (
                    notice(f"已保存审批签核结论：{escape(str(rec.get('decision_label') or ''))}（审批人：{escape(str(rec.get('approver') or ''))}）。"),
                    rec.get("html") or "",
                )

            def export_signoff_docx_ui(selected_review, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法导出审批签核单。")
                data_bytes, filename, media_type = _invoke(
                    facade,
                    "export_signoff_document",
                    request,
                    selected_review,
                    export_format="docx",
                )
                b64 = base64.b64encode(data_bytes).decode("ascii")
                dl = (
                    f'<a class="btn" download="{escape(filename)}" '
                    f'href="data:{escape(media_type)};base64,{b64}">'
                    f'点击保存审批签核决策单（{escape(filename)}）</a>'
                )
                return notice(f"已生成审批签核单 {escape(filename)}。"), dl

            page.load(
                load_signoff_ui,
                None,
                [signoff_decision, signoff_approver, signoff_conditions, signoff_comment, signoff_panel_html],
                queue=False,
                api_name=False,
            )
            signoff_save_btn.click(
                save_signoff_ui,
                [review_id, signoff_decision, signoff_approver, signoff_conditions, signoff_comment],
                [signoff_status, signoff_panel_html],
                api_name=False,
            )
            signoff_export_docx_btn.click(
                export_signoff_docx_ui,
                review_id,
                [signoff_status, signoff_download],
                api_name=False,
            )

            def run_amendment_ui(fmt, selected_review, dtype, months_val, date_val, custom_txt, confirmed, association,
                                 party_a, party_b, amount, duration, forum, request: gr.Request):
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法生成衍生协议。")
                fields = dict(zip(AMENDMENT_SOURCE_FIELDS,
                                  (value or "" for value in (party_a, party_b, amount, duration, forum)), strict=True))
                res = _invoke(
                    facade,
                    "generate_amendment",
                    request,
                    selected_review,
                    doc_type=dtype or "supplement",
                    extend_months=months_val,
                    effective_date=date_val or "",
                    custom_clauses=custom_txt or "",
                    facts=fields,
                    facts_confirmed=confirmed is True,
                    output_format=fmt,
                    mode="rule_based",
                    association=association or "standalone",
                )
                if fmt == "json":
                    return notice("草案预览已更新。"), res["html"], ""
                if fmt == "review":
                    link = workspace_action(report_link(res["review_id"]), "打开草案的离线审查报告")
                    outcome = (getattr(facade, "persistence_metrics", {}).get(res["review_id"], {}).get("contract") or {})
                    return (notice("已完成草案送审。") + link
                            + version_workflow_actions(res["review_result_payload"], outcome.get("id")),
                            res["html"], "")
                data_bytes, filename, media_type = res
                b64 = base64.b64encode(data_bytes).decode("ascii")
                dl = (
                    f'<a class="btn" download="{escape(filename)}" '
                    f'href="data:{escape(media_type)};base64,{b64}">'
                    '点击保存 Word 草案</a>'
                )
                return notice("Word 草案已生成。"), gr.skip(), dl

            def search_statutes_ui(q_val, law_val, request: gr.Request):
                res = _invoke(facade, "search_statutes", request, query=q_val or "", law_filter=law_val or "")
                return res.get("html") or ""

            amend_type.change(lambda dtype: gr.Number(value=None, visible=dtype == "renewal"), amend_type,
                              amend_months, queue=False, api_name=False)
            gr.on([amend_type.change, amend_months.change, amend_date.change, amend_custom.change,
                   *(component.change for component in amend_facts)], lambda: False, None, amend_confirmed,
                  queue=False, api_name=False, show_progress="hidden")
            amend_inputs = [review_id, amend_type, amend_months, amend_date, amend_custom, amend_confirmed,
                            amend_association, *amend_facts]
            for action, button in (("json", amend_preview_btn), ("docx", amend_docx_btn), ("review", amend_review_btn)):
                button.click(run_amendment_ui, [gr.State(action), *amend_inputs],
                             [amend_status, amend_preview_html, amend_download], api_name=False)
            statute_search_btn.click(
                search_statutes_ui,
                [statute_query_in, statute_law_in],
                statute_results_html,
                api_name=False,
            )
            def _load_clause_lib_on_page(request: gr.Request):
                return load_clause_library_ui("", "全部", request)

            page.load(
                _load_clause_lib_on_page,
                None,
                [clause_lib_list, clause_lib_pick, clause_lib_status],
                queue=False,
                api_name=False,
            )
            clause_lib_refresh_btn.click(
                load_clause_library_ui,
                [clause_lib_search, clause_lib_category_filter],
                [clause_lib_list, clause_lib_pick, clause_lib_status],
                api_name=False,
            )
            clause_lib_preset_btn.click(
                add_clause_lib_presets_ui,
                [clause_lib_search, clause_lib_category_filter],
                [clause_lib_list, clause_lib_pick, clause_lib_status],
                api_name=False,
            )
            clause_lib_add_btn.click(
                add_clause_lib_item_ui,
                [clause_lib_title, clause_lib_category, clause_lib_content, clause_lib_search, clause_lib_category_filter],
                [clause_lib_list, clause_lib_pick, clause_lib_status, clause_lib_title, clause_lib_content],
                api_name=False,
            )
            clause_lib_del_btn.click(
                delete_clause_lib_item_ui,
                [clause_lib_pick, clause_lib_search, clause_lib_category_filter],
                [clause_lib_list, clause_lib_pick, clause_lib_status],
                api_name=False,
            )
            clause_lib_insert_btn.click(
                insert_clause_lib_to_draft,
                [clause_lib_pick, draft_state],
                [draft_state, draft_result, clause_lib_status],
                api_name=False,
            )
            clause_lib_export_btn.click(
                export_clause_lib_json_ui,
                None,
                [clause_lib_export_box, clause_lib_status],
                api_name=False,
            )
            clause_lib_import_btn.click(
                import_clause_lib_json_ui,
                [clause_lib_export_box, clause_lib_search, clause_lib_category_filter],
                [clause_lib_list, clause_lib_pick, clause_lib_status],
                api_name=False,
            )

            def _negotiation_download_links(selected_review: str) -> str:
                prefix = "/api/review/" + quote(str(selected_review), safe="")
                return ('<div class="od-actions">'
                        + protected_link(prefix + "/negotiation-letter.md", "下载谈判函 Markdown")
                        + protected_link(prefix + "/negotiation-letter.docx", "下载谈判函 Word（.docx）")
                        + '</div>')

            def load_negotiation_letter_ui(request: gr.Request):
                try:
                    current_res = _current(facade, request)
                except gr.Error:
                    current_res = None
                rid = str((current_res or {}).get("review_id") or "")
                if not rid:
                    return render_negotiation_letter_html({}), "", ""
                try:
                    cached = _invoke(facade, "get_cached_negotiation_letter", request, rid)
                except gr.Error:
                    return render_negotiation_letter_html({}), "", ""
                return (
                    cached.get("html") or render_negotiation_letter_html(cached),
                    str(cached.get("full_email_text") or ""),
                    _negotiation_download_links(rid),
                )

            def run_generate_negotiation_letter(
                selected_review,
                stance_val,
                tone_val,
                counterparty_val,
                selected_rewrites,
                drafts_list,
                request: gr.Request,
                confirmed_cloud: bool = False,
            ):
                _require_cloud_confirmation(confirmed_cloud, "用云模型生成谈判函草稿")
                if not selected_review:
                    raise gr.Error("尚未读取当前审查记录，无法生成对外谈判沟通函。")
                picked = [int(x) for x in (selected_rewrites or []) if str(x).strip().isdigit()]
                res = _invoke(
                    facade,
                    "generate_negotiation_letter",
                    request,
                    selected_review,
                    stance=stance_val or "neutral",
                    tone=tone_val or "balanced",
                    counterparty_name=counterparty_val or "",
                    selected_rewrite_indices=picked if selected_rewrites is not None else None,
                    drafted_clauses=drafts_list if isinstance(drafts_list, list) else None,
                )
                links = _negotiation_download_links(selected_review) if res.get("status") == "success" else ""
                return (
                    res.get("html") or render_negotiation_letter_html(res),
                    str(res.get("full_email_text") or ""),
                    links,
                )

            page.load(load_negotiation_letter_ui, None, [neg_result, neg_email_copy, neg_download], queue=False, api_name=False)
            refresh.click(load_negotiation_letter_ui, None, [neg_result, neg_email_copy, neg_download], api_name=False)
            _bind_cloud_action(
                neg_generate_btn,
                neg_cloud_confirm,
                run_generate_negotiation_letter,
                [review_id, neg_stance, neg_tone, neg_counterparty, rewrite_selector, draft_state],
                [neg_result, neg_email_copy, neg_download],
                reset_triggers=(review_id.change, neg_stance.change, neg_tone.change, neg_counterparty.change, rewrite_selector.change),
            )
    pages[PAGE_PATHS["report"]] = page

    with _blocks("合同版本对比") as page:
        with design_shell("version-diff", "合同版本对比", "将旧版放在左侧、新版放在右侧，逐处核对原文的新增、删除和修改。"):
            _index_status(facade, page, "version-diff")
            status = gr.HTML(elem_classes="od-html")
            with gr.Tabs(elem_classes="od-tabs"):
                with gr.Tab("已保存版本", id="history"):
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("先选择合同，再选择它的两次历史审查。")
                        diff_contract = gr.Dropdown(label="所属合同", choices=[], value=None, elem_id="diff-contract")
                        with gr.Row(elem_classes="od-grid-2"):
                            left_id = gr.Dropdown(label="左侧 · 旧版审查", choices=[], value=None, elem_id="diff-left-review")
                            right_id = gr.Dropdown(label="右侧 · 新版审查", choices=[], value=None, elem_id="diff-right-review")
                        with gr.Row(elem_classes="od-compact-actions"):
                            compare = gr.Button("比较版本", variant="primary", size="md", scale=0, elem_id="diff-compare")
                with gr.Tab("上传两份文件", id="files"):
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("支持 TXT、DOCX、PDF，每份不超过 5 MiB。")
                        with gr.Row(elem_classes="od-grid-2"):
                            left_file = gr.File(label="左侧 · 旧版文件", type="filepath", file_types=[".txt", ".docx", ".pdf"],
                                                height=110, elem_id="diff-left-file")
                            right_file = gr.File(label="右侧 · 新版文件", type="filepath", file_types=[".txt", ".docx", ".pdf"],
                                                 height=110, elem_id="diff-right-file")
                        with gr.Row(elem_classes="od-compact-actions"):
                            compare_files = gr.Button("比较文件", variant="primary", size="md", scale=0, elem_id="diff-compare-files")
            with gr.Column(elem_classes="od-panel"):
                gr.Markdown("## 条款差异\n已保存版本可以回看，直接上传的两份文件可即时比较；需要进一步识别价款、交期让步与新陷阱时可按需启动大模型解读。")
                with gr.Row(elem_classes="od-diff-llm-bar"):
                    diff_stance = gr.Dropdown(
                        label="我方谈判立场",
                        value="neutral",
                        choices=[("中立审查（默认）", "neutral"), ("我方为甲方", "party_a"), ("我方为乙方", "party_b")],
                        elem_id="diff-llm-stance",
                    )
                    diff_llm_btn = gr.Button("发送至云端解读版本差异", variant="secondary", size="sm", scale=0,
                                             elem_id="diff-llm-analyze")
                diff_llm_cloud_confirm = gr.Checkbox(
                    label="确认本次将两份版本的条款差异、正文片段及谈判立场发送至已配置的云模型",
                    value=False,
                    elem_id="diff-llm-cloud-confirm",
                )
                gr.Markdown("云端解读会使用两个版本的条款差异、正文片段和谈判立场。")
                diff_llm_view = gr.HTML("", elem_id="diff-llm-result", elem_classes="od-html")
                waiting = empty("等待双文本", "选择两份真实文件，或同一合同的两个历史版本。")
                result_view = gr.HTML(waiting, elem_id="diff-result", elem_classes="od-html")
                with gr.Column(elem_classes="od-panel", elem_id="diff-clause-action-panel"):
                    from src.services.clause_library import VALID_CLAUSE_CATEGORIES

                    gr.Markdown("### 对比变更联动处置\n将版本对比识别出的新增或修改条款直接收藏入标准条款库，或带入右侧新版报告继续法务追问。")
                    with gr.Row(elem_classes="od-grid-2"):
                        diff_clause_pick = gr.Dropdown(label="选择本次对比中的变更条款（新增／修改）", choices=[], value=None, elem_id="diff-clause-pick")
                        diff_clause_cat = gr.Dropdown(label="收藏入库分类", choices=list(VALID_CLAUSE_CATEGORIES), value="通用条款", elem_id="diff-clause-cat")
                    with gr.Row(elem_classes="od-compact-actions"):
                        diff_clause_save_btn = gr.Button("收藏右侧新版条款至标准条款库", size="sm", scale=0, elem_id="diff-clause-save-lib")
                        diff_clause_qa_link = gr.HTML("", elem_id="diff-clause-qa-link", elem_classes="od-html")
                    diff_clause_status = gr.HTML("", elem_id="diff-clause-status", elem_classes="od-html")
                with gr.Accordion("完整条款对齐、原文与风险变化", open=False):
                    result_json = gr.JSON(value={})
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="diff-matrix-section"):
                gr.Markdown("## 多合同横向比选矩阵（W90 · 2~5 份合同并排对比）\n从下方选择 2 至 5 份已审查合同，并排比对金额、期限、付款节点、质保、争议管辖、风险命中规则与签核状态，并标亮差异项。")
                with gr.Row(elem_classes="od-form-toolbar"):
                    diff_matrix_select = gr.Dropdown(
                        label="勾选要比选的合同审查记录（2~5 份）",
                        choices=[],
                        value=[],
                        multiselect=True,
                        elem_id="diff-matrix-select",
                    )
                    diff_matrix_run_btn = gr.Button("生成横向比选矩阵", variant="primary", size="md", scale=0, elem_id="diff-matrix-run-btn")
                    diff_matrix_csv_btn = gr.Button("导出比选 CSV", size="md", scale=0, elem_id="diff-matrix-csv-btn")
                diff_matrix_status = gr.HTML("", elem_id="diff-matrix-status", elem_classes="od-html")
                diff_matrix_html = gr.HTML("", elem_id="diff-matrix-html", elem_classes="od-html")
                diff_matrix_download = gr.HTML(
                    "",
                    elem_id="diff-matrix-download",
                    elem_classes="od-html",
                    js_on_load="watch('value', () => element.querySelector('a[download]')?.click());",
                )

            def load_diff(request: gr.Request):
                data = _invoke(facade, "library", request)
                groups = comparable_contracts(data)
                query = request.query_params or {}
                stored = None
                if groups and not ("left_id" in query or "right_id" in query):
                    stored = _invoke(facade, "saved_comparison", request)
                    if stored:
                        query = {side + "_id": stored[side]["review_id"] for side in ("left", "right")}
                selected, choices, left, right = None, [], None, None
                for identifier, (_, group_choices) in groups.items():
                    left, right = comparison_prefill(group_choices, query)
                    if left and right:
                        selected, choices = identifier, group_choices
                        if stored is None:
                            stored = _invoke(facade, "saved_comparison", request, left, right)
                        break
                labels = [(label, identifier) for identifier, (label, _) in groups.items()]
                result = stored if selected and stored else None
                selected_notice = waiting
                if selected:
                    selected_notice = notice("已定位基准与修订版，点击生成比较查看差异。")
                elif "left_id" in query or "right_id" in query:
                    selected_notice = notice("无法定位此版本对。请选择同一合同的两次有效审查。")
                return (database_notice(data), gr.Dropdown(choices=labels, value=selected),
                        gr.Dropdown(choices=choices, value=left),
                        gr.Dropdown(choices=choices, value=right),
                        render_diff(result) if result else selected_notice, result or {}, "")

            def select_diff_contract(identifier, request: gr.Request):
                groups = comparable_contracts(_invoke(facade, "library", request))
                choices = groups.get(identifier, ("", []))[1]
                return (gr.Dropdown(choices=choices, value=None), gr.Dropdown(choices=choices, value=None),
                        empty("等待选择版本", "请从所选合同中选择两次不同的审查。"), {}, "")

            def compare_versions(lid, rid, request: gr.Request):
                result = _invoke(facade, "compare", request, left_id=lid or "", right_id=rid or "",
                                 left_path=None, right_path=None)
                return render_diff(result), result, ""

            def load_saved_pair(lid, rid, request: gr.Request):
                result = _invoke(facade, "saved_comparison", request, lid, rid) if lid and rid and lid != rid else None
                return (render_diff(result), result, "") if result else (waiting, {}, "")

            def compare_uploaded(lpath, rpath, request: gr.Request):
                result = _invoke(facade, "compare", request, left_path=lpath, right_path=rpath)
                return render_diff(result), result, ""

            def run_diff_llm(lid, rid, lpath, rpath, chosen_stance, request: gr.Request, confirmed_cloud: bool = False):
                _require_cloud_confirmation(confirmed_cloud, "发送至云端解读版本差异")
                if lid and rid:
                    analysis = _invoke(facade, "analyze_comparison_llm", request,
                                       left_id=lid, right_id=rid, stance=chosen_stance or "neutral")
                elif lpath and rpath:
                    analysis = _invoke(facade, "analyze_comparison_llm", request,
                                       left_path=lpath, right_path=rpath, stance=chosen_stance or "neutral")
                else:
                    raise gr.Error("请先选择两份历史审查或上传两份对比文件，再启动大模型解读。")
                return render_revision_llm_html(analysis)

            page.load(load_diff, None, [status, diff_contract, left_id, right_id, result_view, result_json, diff_llm_view], queue=False, api_name=False)
            diff_contract.input(select_diff_contract, diff_contract, [left_id, right_id, result_view, result_json, diff_llm_view],
                                api_name=False)
            for selector in (left_id, right_id):
                selector.input(load_saved_pair, [left_id, right_id], [result_view, result_json, diff_llm_view], api_name=False)
            compare.click(compare_versions, [left_id, right_id], [result_view, result_json, diff_llm_view], api_name=False)
            compare_files.click(compare_uploaded, [left_file, right_file], [result_view, result_json, diff_llm_view], api_name=False)
            _bind_cloud_action(
                diff_llm_btn,
                diff_llm_cloud_confirm,
                run_diff_llm,
                [left_id, right_id, left_file, right_file, diff_stance],
                diff_llm_view,
                reset_triggers=(diff_contract.input, left_id.input, right_id.input, left_file.change, right_file.change, diff_stance.change),
            )

            def _extract_diff_changed_entries(diff_payload: dict | None) -> list[dict]:
                if not isinstance(diff_payload, dict):
                    return []
                raw_entries = diff_payload.get("clause_changes", diff_payload.get("changes", diff_payload.get("clause_diff", []))) or []
                if isinstance(raw_entries, dict):
                    raw_entries = raw_entries.get("changes", raw_entries.get("items", []))
                out: list[dict] = []
                for idx, entry in enumerate(raw_entries if isinstance(raw_entries, list) else []):
                    if not isinstance(entry, dict):
                        continue
                    kind = str(entry.get("change") or entry.get("kind") or entry.get("tag") or entry.get("operation") or "").strip().lower()
                    if kind in {"equal", "unchanged"}:
                        continue
                    r_text = str(entry.get("right_text") if "right_text" in entry else entry.get("right", "") or "").strip()
                    if not r_text:
                        continue
                    out.append({"idx": idx, "kind": kind or "modified", "right_text": r_text})
                return out

            def sync_diff_clause_actions(diff_payload):
                changed = _extract_diff_changed_entries(diff_payload)
                choices = [
                    (f"变更 #{c['idx'] + 1}（{c['kind']}）：{c['right_text'].replace(chr(10), ' ')[:32]}", str(c["idx"]))
                    for c in changed
                ]
                first = choices[0][1] if choices else None
                right_rid = str(((diff_payload or {}).get("right") or {}).get("review_id") or "").strip()
                qa_html = (
                    f'<a class="btn btn-secondary" href="/ui/05-report/?{urlencode({"review_id": right_rid, "tab": "qa"})}">前往新版报告追问此修订 →</a>'
                    if right_rid else ""
                )
                return gr.Dropdown(choices=choices, value=first), qa_html, ""

            def save_diff_clause_to_library(pick_idx, cat, diff_payload, request: gr.Request):
                if pick_idx is None or not str(pick_idx).strip().isdigit():
                    raise gr.Error("当前对比中暂无可收藏的新增或修改条款。")
                target_idx = int(str(pick_idx).strip())
                changed = _extract_diff_changed_entries(diff_payload)
                found = next((c for c in changed if c["idx"] == target_idx), None)
                if not found:
                    raise gr.Error("未找到对应的变更条款，请重新比较后重试。")
                title = f"版本对比修订条款 #{target_idx + 1}"
                _invoke(
                    facade,
                    "add_clause_library_item",
                    request,
                    title,
                    found["right_text"][:3800],
                    category=cat or "通用条款",
                    source_note="来自合同版本对比收藏",
                )
                return notice(f"已将右侧新版条款（{title}）收藏至标准条款库，可在报告页「补全与起草」直接引用。")

            result_json.change(
                sync_diff_clause_actions,
                result_json,
                [diff_clause_pick, diff_clause_qa_link, diff_clause_status],
                queue=False,
                api_name=False,
            )
            diff_clause_save_btn.click(
                save_diff_clause_to_library,
                [diff_clause_pick, diff_clause_cat, result_json],
                diff_clause_status,
                api_name=False,
            )

            def load_matrix_options_ui(request: gr.Request):
                try:
                    lib = _invoke(facade, "library", request)
                    opts = []
                    for item in lib.get("items") or []:
                        rid = str(item.get("latest_review_id") or "").strip()
                        title = str(item.get("title") or item.get("filename") or rid).strip()
                        if rid:
                            opts.append((f"{title} ({rid[:8]})", rid))
                    return gr.Dropdown(choices=opts, value=[v[1] for v in opts[:2]] if len(opts) >= 2 else [])
                except gr.Error:
                    return gr.Dropdown(choices=[], value=[])

            def run_diff_matrix_ui(selected_rids, request: gr.Request):
                res = _invoke(facade, "compare_contracts_matrix", request, list(selected_rids or []), export_format="json")
                return (
                    notice(f"已完成 {res.get('contract_count', 0)} 份合同横向比选，检出 {res.get('diff_count', 0)} 项差异。"),
                    res.get("html") or "",
                )

            def export_diff_matrix_csv_ui(selected_rids, request: gr.Request):
                csv_bytes, fname, media_type = _invoke(
                    facade,
                    "compare_contracts_matrix",
                    request,
                    list(selected_rids or []),
                    export_format="csv",
                )
                b64 = base64.b64encode(csv_bytes).decode("ascii")
                dl = (
                    f'<a class="btn" download="{escape(fname)}" '
                    f'href="data:{escape(media_type)};base64,{b64}">'
                    f'点击保存比选矩阵（{escape(fname)}）</a>'
                )
                return notice(f"已生成比选矩阵 CSV：{escape(fname)}。"), dl

            page.load(load_matrix_options_ui, None, diff_matrix_select, queue=False, api_name=False)
            diff_matrix_run_btn.click(
                run_diff_matrix_ui,
                diff_matrix_select,
                [diff_matrix_status, diff_matrix_html],
                api_name=False,
            )
            diff_matrix_csv_btn.click(
                export_diff_matrix_csv_ui,
                diff_matrix_select,
                [diff_matrix_status, diff_matrix_download],
                api_name=False,
            )
    pages[PAGE_PATHS["version-diff"]] = page

    with _blocks("审查统计") as page:
        with design_shell("analytics", "审查统计", "查看当前身份可访问的审查记录。每张图都注明分母、单位和来源。"):
            _index_status(facade, page, "analytics")
            with gr.Row(elem_classes="od-toolbar"):
                status = gr.HTML(elem_id="analytics-status", elem_classes="od-html")
                refresh = gr.Button("刷新真实统计", size="sm", scale=0, elem_id="analytics-refresh")
            with gr.Column(elem_classes="od-panel", min_width=0):
                with gr.Row(elem_classes="od-compact-actions"):
                    range_preset = gr.Dropdown(
                        label="快捷时间窗口",
                        choices=[("全部历史", "all"), ("近 7 天", "7d"), ("近 30 天", "30d"), ("近 90 天", "90d")],
                        value="all",
                        scale=1,
                        elem_id="analytics-range-preset",
                    )
                    start_date_in = gr.Textbox(
                        label="开始日期（YYYY-MM-DD）",
                        placeholder="留空表示不限",
                        scale=1,
                        elem_id="analytics-start-date",
                    )
                    end_date_in = gr.Textbox(
                        label="结束日期（YYYY-MM-DD）",
                        placeholder="留空表示不限",
                        scale=1,
                        elem_id="analytics-end-date",
                    )
                    filter_apply_btn = gr.Button("按时段筛选统计", size="sm", scale=0, variant="primary", elem_id="analytics-filter-apply")
            charts = []
            for offset in (0, 2):
                with gr.Row(elem_classes="od-grid-2"):
                    charts.extend(gr.HTML(pending(), elem_id="analytics-chart-" + str(i + 1), elem_classes="od-html") for i in range(offset, offset + 2))
            charts.append(gr.HTML(pending(), elem_id="analytics-chart-5", elem_classes="od-html"))
            with gr.Column(elem_classes="od-panel", min_width=0):
                hot_rules_html = gr.HTML("", elem_id="analytics-hot-rules", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0):
                with gr.Row(elem_classes="od-compact-actions"):
                    cp_search_in = gr.Textbox(
                        label="相对方主体检索（甲方 / 乙方）",
                        placeholder="输入公司/机构名称关键字，留空显示全部",
                        scale=2,
                        elem_id="analytics-cp-search",
                    )
                    cp_refresh_btn = gr.Button("查询相对方画像", size="sm", scale=0, elem_id="analytics-cp-refresh")
                cp_profiles_html = gr.HTML("", elem_id="analytics-counterparties", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel"):
                gr.Markdown("## 管理层多合同合规简报\n使用云模型生成时，会发送当前账户的审查汇总与简报所需事实。支持导出 HTML 或 Word。")
                brief_cloud_confirm = gr.Checkbox(
                    label="确认本次将当前账户的审查汇总与简报所需事实发送至已配置的云模型",
                    value=False,
                    elem_id="analytics-brief-cloud-confirm",
                )
                with gr.Row(elem_classes="od-compact-actions"):
                    brief_generate_btn = gr.Button("用云模型生成管理简报", variant="primary", size="md", scale=0, elem_id="analytics-brief-generate")
                brief_result = gr.HTML(notice("点击上方按钮，结合上方统计全量事实自动生成管理层简报。"), elem_id="analytics-brief-result", elem_classes="od-html")
                brief_download = gr.HTML("", elem_id="analytics-brief-download", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="analytics-audit-section"):
                gr.Markdown("## 合规操作审计日志台账（W89）\n按当前身份隔离记录审查提交、策略应用、审批签核、脱敏及归档导出事件，支持筛选与防注入 CSV 导出。")
                with gr.Row(elem_classes="od-compact-actions"):
                    from src.services.audit_log import ACTION_LABELS

                    audit_action_filter = gr.Dropdown(
                        label="筛选操作事件类型",
                        choices=[("全部事件", ""), *((v, k) for k, v in ACTION_LABELS.items())],
                        value="",
                        elem_id="analytics-audit-action",
                    )
                    audit_refresh_btn = gr.Button("刷新审计日志", size="sm", scale=0, elem_id="analytics-audit-refresh")
                    audit_export_link = gr.HTML(
                        protected_link("/api/audit-logs/export.csv", "导出审计日志 CSV"),
                        elem_id="analytics-audit-export-link",
                        elem_classes="od-html",
                    )
                audit_log_html = gr.HTML("", elem_id="analytics-audit-html", elem_classes="od-html")

            def _render_analytics_charts(data: dict) -> tuple:
                actual = data.get("charts") or []
                rendered_charts = []
                shown_risk_states = False
                for i in range(5):
                    if i < len(actual):
                        chart_obj = actual[i]
                        has_states = bool(chart_obj.get("risk_score_states"))
                        rendered_charts.append(chart_html(chart_obj, show_risk_states=not shown_risk_states))
                        if has_states:
                            shown_risk_states = True
                    else:
                        rendered_charts.append(empty("统计暂不可读", data.get("message") or "请刷新后重试。"))
                return (database_notice(data), *rendered_charts)

            def load_analytics(request: gr.Request):
                data = _invoke(facade, "analytics", request)
                return _render_analytics_charts(data)

            def _preset_to_dates(preset: str, start_s: str, end_s: str) -> tuple[str | None, str | None]:
                from datetime import datetime as _dt, timedelta as _td, timezone as _tz
                s_val = str(start_s or "").strip() or None
                e_val = str(end_s or "").strip() or None
                if preset in ("7d", "30d", "90d") and not s_val and not e_val:
                    days = int(preset[:-1])
                    today = _dt.now(_tz(_td(hours=8))).date()
                    s_val = (today - _td(days=days - 1)).isoformat()
                    e_val = today.isoformat()
                elif preset == "all" and not s_val and not e_val:
                    return None, None
                return s_val, e_val

            def on_preset_change(preset: str):
                if preset in ("7d", "30d", "90d"):
                    s_val, e_val = _preset_to_dates(preset, "", "")
                    return s_val or "", e_val or ""
                return "", ""

            def apply_analytics_filter_ui(preset, start_s, end_s, cp_query, request: gr.Request):
                s_val, e_val = _preset_to_dates(str(preset or "all"), start_s or "", end_s or "")
                data = _invoke(facade, "analytics", request, start_date=s_val, end_date=e_val)
                cp_data = _invoke(facade, "counterparty_profiles", request, query=str(cp_query or ""), start_date=s_val, end_date=e_val)
                hot_html = data.get("hot_rules_html") or cp_data.get("hot_rules_html") or ""
                return (
                    *_render_analytics_charts(data),
                    hot_html,
                    cp_data.get("html") or "",
                )

            def load_analytics_insights_ui(request: gr.Request):
                cp_data = _invoke(facade, "counterparty_profiles", request)
                return cp_data.get("hot_rules_html") or "", cp_data.get("html") or ""

            def load_counterparties_ui(cp_query, start_s, end_s, request: gr.Request):
                s_val = str(start_s or "").strip() or None
                e_val = str(end_s or "").strip() or None
                cp_data = _invoke(facade, "counterparty_profiles", request, query=str(cp_query or ""), start_date=s_val, end_date=e_val)
                return cp_data.get("html") or ""

            def _brief_download_links() -> str:
                return ('<div class="od-actions">'
                        + protected_link("/api/analytics/executive-brief.html", "下载简报 HTML")
                        + protected_link("/api/analytics/executive-brief.docx", "下载简报 Word（.docx）")
                        + '</div>')

            def load_cached_brief_ui(request: gr.Request):
                try:
                    cached = _invoke(facade, "get_cached_executive_brief", request)
                except gr.Error:
                    return notice("点击上方按钮，结合统计全量事实自动生成管理层简报。"), ""
                return cached.get("html") or "", _brief_download_links()

            def generate_brief_ui(request: gr.Request, confirmed_cloud: bool = False):
                _require_cloud_confirmation(confirmed_cloud, "用云模型生成管理简报")
                brief = _invoke(facade, "generate_executive_brief", request)
                return brief.get("html") or "", _brief_download_links()

            page.load(load_analytics, None, [status, *charts], queue=False, api_name=False)
            refresh.click(load_analytics, None, [status, *charts], api_name=False)
            page.load(load_analytics_insights_ui, None, [hot_rules_html, cp_profiles_html], queue=False, api_name=False)
            range_preset.change(on_preset_change, range_preset, [start_date_in, end_date_in], queue=False, api_name=False)
            filter_apply_btn.click(
                apply_analytics_filter_ui,
                [range_preset, start_date_in, end_date_in, cp_search_in],
                [status, *charts, hot_rules_html, cp_profiles_html],
                api_name=False,
            )
            cp_refresh_btn.click(
                load_counterparties_ui,
                [cp_search_in, start_date_in, end_date_in],
                cp_profiles_html,
                api_name=False,
            )
            page.load(load_cached_brief_ui, None, [brief_result, brief_download], queue=False, api_name=False)
            _bind_cloud_action(
                brief_generate_btn,
                brief_cloud_confirm,
                generate_brief_ui,
                [],
                [brief_result, brief_download],
            )

            def load_analytics_audit_ui(act_filter, request: gr.Request):
                try:
                    res = _invoke(facade, "list_audit_logs", request, action=str(act_filter or ""))
                    return res.get("html") or ""
                except gr.Error as error:
                    return notice("审计台账读取受限：" + error.message)

            def _load_audit_default(request: gr.Request):
                return load_analytics_audit_ui("", request)

            page.load(_load_audit_default, None, audit_log_html, queue=False, api_name=False)
            audit_refresh_btn.click(load_analytics_audit_ui, audit_action_filter, audit_log_html, api_name=False)
            audit_action_filter.change(load_analytics_audit_ui, audit_action_filter, audit_log_html, queue=False, api_name=False)
    pages[PAGE_PATHS["analytics"]] = page

    with _blocks("合同资料库") as page:
        with design_shell("auth-library", "合同资料库", "按标题、归档类型或最近审查场景查找合同。"):
            _index_status(facade, page, "auth-library")
            gr.HTML(
                '<nav class="od-quick-nav" id="library-quick-nav" aria-label="资料库页内直达">'
                '<span>页内直达：</span>'
                '<a href="#library-ledger-section">核心要素台账</a>'
                '<a href="#library-evolution-section">版本风险演变</a>'
                '<a href="#library-clause-search-section">条款全文检索</a>'
                '<a href="#library-tags-section">合同标签备注</a>'
                '<a href="#library-backup-section">工作区配置备份/恢复</a>'
                "</nav>",
                elem_classes="od-html",
            )
            status = gr.HTML(elem_id="library-status", elem_classes="od-html")
            with gr.Tabs(elem_classes="od-tabs", elem_id="workspace-library-tabs") as tabs:
                with gr.Tab("合同列表", id="contracts"):
                    library_hint = gr.HTML(elem_id="library-account-hint", elem_classes="od-html")
                    with gr.Column(elem_classes="od-panel"):
                        with gr.Row(elem_classes="od-form-toolbar"):
                            query = gr.Textbox(label="标题或合同标识", elem_id="library-query")
                            kind = gr.Textbox(label="归档类型（可选）", elem_id="library-type-filter")
                            scenario = gr.Dropdown(label="最新审查场景",
                                                   choices=[("全部场景", ""), *allowed_scenario_labels(), SCENARIO_UNRESOLVED],
                                                   value="", elem_id="library-scenario-filter")
                            search = gr.Button("筛选／刷新资料库", variant="primary", size="md", scale=0, elem_id="library-search")
                        with gr.Accordion("按创建日期筛选", open=False):
                            with gr.Row(elem_classes="od-grid-2"):
                                after = gr.Textbox(label="开始日期 YYYY-MM-DD", elem_id="library-date-from")
                                before = gr.Textbox(label="结束日期 YYYY-MM-DD", elem_id="library-date-to")
                        listing = gr.HTML(pending(), elem_id="library-rows", elem_classes="od-html")
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 合同详情与操作")
                        with gr.Row(elem_classes="od-form-toolbar"):
                            selected = gr.Dropdown(label="选择合同", choices=[], value=None, elem_id="library-selected-contract")
                            view_button = gr.Button("查看最新审查详情", size="md", scale=0, elem_id="library-open")
                        detail = gr.HTML(elem_id="library-detail", elem_classes="od-html")
                        with gr.Accordion("导出与归档管理", open=False):
                            with gr.Row(elem_classes="od-toolbar"):
                                confirm_export = gr.Checkbox(label="确认导出所选合同资料", value=False, elem_id="library-export-confirm")
                                export = gr.Button("准备合同导出", size="sm", scale=0, elem_id="library-export")
                            with gr.Row(elem_classes="od-toolbar"):
                                confirm_delete = gr.Checkbox(label="确认归档。原文件、历史审查与已有通知记录保留，未完成事项停止生成新提醒。", value=False, elem_id="library-delete-confirm")
                                delete = gr.Button("归档所选合同", size="sm", scale=0, elem_id="library-delete")
                            operation = gr.HTML(elem_id="library-operation", elem_classes="od-html")
                with gr.Tab("已归档", id="archive") as archive_tab:
                    with gr.Column(elem_classes="od-panel"):
                        archive_refresh = gr.Button("刷新已归档列表", size="sm", scale=0)
                        archive_rows = gr.HTML(pending(), elem_id="library-archive-rows")
                        with gr.Row(elem_classes="od-form-toolbar"):
                            archive_review = gr.Dropdown(label="历史审查记录", choices=[], value=None,
                                                         elem_id="library-archive-review")
                            archive_open = gr.Button("打开历史审查", size="sm", scale=0)
                        archive_links = gr.HTML(elem_id="library-archive-downloads")
                        with gr.Accordion("下载完整合同资料", open=False):
                            archive_confirm = gr.Checkbox(label="确认导出所选历史审查所属的合同资料", value=False)
                            archive_export = gr.Button("准备合同资料导出", size="sm", scale=0)
                            archive_download = gr.HTML()
                        with gr.Tabs() as archive_sections:
                            with gr.Tab("审查报告", id="archive-report"):
                                archive_report = gr.Markdown(sanitize_html=True, latex_delimiters=[],
                                                             elem_id="library-archive-report")
                            with gr.Tab("原文证据", id="archive-source"):
                                archive_original = gr.HTML(elem_id="library-archive-original", js_on_load=ORIGINAL_POSITION_JS)
                            with gr.Tab("人工复核记录", id="archive-findings"):
                                archive_findings = gr.HTML(elem_id="library-archive-findings")
                with gr.Tab("认领匿名记录", id="claim"):
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 认领本浏览器的匿名记录")
                        claim_hint = gr.HTML(pending(), elem_id="library-claim-hint", elem_classes="od-html")
                        with gr.Group(visible=False) as claim_form:
                            claim_confirm = gr.Checkbox(label="确认将当前匿名会话记录认领到已登录账户", value=False, elem_id="library-claim-confirm")
                            with gr.Row(elem_classes="od-compact-actions"):
                                claim = gr.Button("认领当前匿名记录", variant="primary", interactive=False, size="md", scale=0, elem_id="library-claim")
                        claim_result = gr.HTML(elem_id="library-claim-result", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="library-ledger-section"):
                gr.Markdown("## 合同核心商业要素结构化台账\n自动汇总当前身份在库未归档合同的签约双方、合同金额、履行期限、付款节点、质保与争议管辖机构，并支持导出带公式注入防护的 UTF-8 CSV。")
                with gr.Row(elem_classes="od-form-toolbar"):
                    ledger_risk = gr.Dropdown(
                        label="按风险等级筛选",
                        choices=[("全部等级", ""), ("高风险", "高"), ("中风险", "中"), ("低风险", "低"), ("未判定/模板空白", "未")],
                        value="",
                        elem_id="ledger-risk-filter",
                    )
                    ledger_refresh = gr.Button("刷新要素台账", size="md", scale=0, elem_id="ledger-refresh-btn")
                ledger_table = gr.HTML(pending(), elem_id="ledger-table", elem_classes="od-html")
                ledger_export_links = gr.HTML("", elem_id="ledger-export-links", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="library-evolution-section"):
                gr.Markdown("## 单合同多版本风险演变追踪\n选择任意已入库合同，查看从初稿（v1）到历次修订稿的风险分值走势、逐轮已化解红线与新增隐患，并支持一键进入相邻版本原文对比。")
                with gr.Row(elem_classes="od-form-toolbar"):
                    evo_contract = gr.Dropdown(label="选择要查看演变的合同", choices=[], value=None, elem_id="evolution-contract-select")
                    evo_refresh = gr.Button("查看风险演变轨迹", size="md", scale=0, elem_id="evolution-refresh-btn")
                evo_html = gr.HTML(notice("选择上方合同后展示多版本风险演变轨迹。"), elem_id="evolution-timeline-html", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="library-clause-search-section"):
                gr.Markdown("## 全库条款级全文检索（W89）\n跨当前身份可访问的全部合同条款检索关键词（如“违约金”“管辖”“保密”“不可抗力”），支持风险等级过滤与直达定位。")
                with gr.Row(elem_classes="od-form-toolbar"):
                    clause_query_in = gr.Textbox(
                        label="检索条款关键词",
                        placeholder="输入条款关键词，如：违约金、管辖、不可抗力",
                        scale=2,
                        elem_id="library-clause-query",
                    )
                    clause_risk_in = gr.Dropdown(
                        label="条款风险等级过滤",
                        choices=[("全部等级", ""), ("高风险", "高"), ("中风险", "中"), ("低风险", "低"), ("未判定", "未判定")],
                        value="",
                        elem_id="library-clause-risk",
                    )
                    clause_search_btn = gr.Button("跨合同检索条款", variant="primary", size="md", scale=0, elem_id="library-clause-search-btn")
                clause_results_html = gr.HTML(
                    notice("输入关键词或选择风险等级后点击「跨合同检索条款」。"),
                    elem_id="library-clause-results",
                    elem_classes="od-html",
                )
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="library-tags-section"):
                gr.Markdown("## 合同自定义业务标签与备注（W89）\n为已入库合同打上业务标签（逗号或空格分隔）及说明备注，支持按标签快速汇总查找。")
                with gr.Row(elem_classes="od-form-toolbar"):
                    tag_contract_dd = gr.Dropdown(label="选择合同", choices=[], value=None, elem_id="library-tag-contract")
                    tag_input = gr.Textbox(label="业务标签（逗号分隔）", placeholder="例如：重点客户, 待复签, 年度框架", elem_id="library-tag-input")
                    tag_note_in = gr.Textbox(label="合同备注说明", placeholder="可选备注，例如：已法务初审待商务回传", elem_id="library-tag-note")
                    tag_save_btn = gr.Button("保存标签备注", variant="primary", size="sm", scale=0, elem_id="library-tag-save-btn")
                with gr.Row(elem_classes="od-compact-actions"):
                    tag_filter_in = gr.Textbox(label="按标签名称筛选", placeholder="留空展示全部已打标合同", elem_id="library-tag-filter")
                    tag_refresh_btn = gr.Button("按标签刷新", size="sm", scale=0, elem_id="library-tag-refresh-btn")
                tag_status_html = gr.HTML("", elem_id="library-tag-status", elem_classes="od-html")
                tags_panel_html = gr.HTML("", elem_id="library-tags-html", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="library-backup-section"):
                gr.Markdown("## 个人配置备份与恢复\n导出当前身份的自定义红线、标准条款、自建策略、合同标签与备注。恢复时先查看预检清单，再决定是否导入新增项。")
                with gr.Accordion("完整业务备份与恢复", open=False):
                    gr.Markdown("管理员在停写后成套备份业务数据库、合同原件与审查记录，以及签核、审计和个人配置文件。先在独立环境核对账户归属、版本、原页、复核与履约，再安排恢复。凭据单独管理，缓存和索引按源数据重建。")
                with gr.Row(elem_classes="od-compact-actions"):
                    backup_export_link = gr.HTML(
                        protected_link("/api/workspace/config-backup.zip", "导出个人配置 ZIP"),
                        elem_id="library-backup-download-link",
                        elem_classes="od-html",
                    )
                with gr.Row(elem_classes="od-form-toolbar"):
                    backup_upload_file = gr.File(
                        label="选择配置备份包（.zip）",
                        file_types=[".zip"],
                        type="filepath",
                        height=90,
                        elem_id="library-backup-upload",
                    )
                    backup_preview_btn = gr.Button("预检备份", variant="primary", size="md", scale=0,
                                                   elem_id="library-backup-preview-btn")
                    backup_restore_btn = gr.Button("仅导入新增项", interactive=False, size="md", scale=0,
                                                   elem_id="library-backup-restore-btn")
                backup_token = gr.Textbox(value="", visible=False)
                backup_status_html = gr.HTML("", elem_id="library-backup-status", elem_classes="od-html")
            with gr.Column(elem_classes="od-panel", min_width=0, elem_id="library-law-sync-section"):
                gr.Markdown(
                    "## 在线法规更新／同步工具\n"
                    "系统默认在审查与检索时按当日日期自动过滤「现行有效」法条（已废止、未生效及历史版本均自动剔除）。"
                    "此处可检查上游法规整理库（`thu-lawyer/china-law-mcp`）。只有具备维护权限的账号可发布快照。"
                    "发布前自动备份，发布后需等待法规索引就绪才能继续审查。"
                )
                law_sync_confirm = gr.Checkbox(
                    label="确认本次允许连接法规整理库检查更新或发布快照",
                    value=False,
                    elem_id="library-law-sync-confirm",
                )
                with gr.Row(elem_classes="od-compact-actions"):
                    law_sync_refresh_btn = gr.Button("刷新本地法规状态", size="sm", scale=0, elem_id="library-law-sync-refresh-btn")
                    law_sync_check_btn = gr.Button("检测最新法规更新", size="sm", scale=0, elem_id="library-law-sync-check-btn")
                    law_sync_run_btn = gr.Button("发布法规更新", variant="primary", size="md", scale=0,
                                                 interactive=False, elem_id="library-law-sync-run-btn")
                law_sync_status_html = gr.HTML(pending(), elem_id="library-law-sync-status", elem_classes="od-html")

            def load_library(request: gr.Request):
                tab = request.query_params.get("tab")
                return (*filter_library("", "", "", "", request),
                        gr.Tabs(selected=tab if tab in {"claim", "archive"} else "contracts"))

            def filter_library(q, selected_kind, date_from, date_to, request: gr.Request, selected_scenario="",
                               *, operation_message=""):
                data = _invoke(facade, "library", request, query=q, contract_type=selected_kind,
                               date_from=date_from, date_to=date_to, scenario=selected_scenario)
                identity = data.get("identity") or {}
                review_id = request.query_params.get("review_id")
                return (database_notice(data),
                        contract_table(data, filtered=any((q, selected_kind, date_from, date_to, selected_scenario))),
                        gr.Dropdown(choices=library_choices(data), value=None), False, False, "",
                        notice(operation_message) if operation_message else "",
                        library_access(identity, review_id),
                        library_access(identity, review_id, claim=True), gr.Group(visible=identity.get("kind") == "user"))

            def show_contract(contract, request: gr.Request):
                data = _invoke(facade, "library", request)
                item = next((item for item in data.get("items", []) if str(item.get("id")) == str(contract)), None)
                if not item:
                    raise gr.Error("请选择当前身份可访问的合同。")
                review = item.get("latest_review_id")
                html = details("真实合同元数据", item)
                if review:
                    actions = workspace_action(report_link(review), "打开真实审查报告", primary=True)
                    if (data.get("identity") or {}).get("kind") == "user":
                        actions += workspace_action(report_link(review) + "&tab=finding-review", "打开人工复核")
                        actions += workspace_action(revision_upload_link(item["id"], review), "上传修订版")
                    html += '<div class="od-actions">' + actions + '</div>'
                return html

            def archive_contract(contract, confirmed, q, selected_kind, date_from, date_to, request: gr.Request,
                                 selected_scenario=""):
                if not contract or not confirmed:
                    raise gr.Error("请选择合同并确认归档。")
                data = _invoke(facade, "delete_contract", request, contract, confirmed=True)
                return filter_library(q, selected_kind, date_from, date_to, request, selected_scenario,
                                      operation_message=data["message"])

            def export_contract(contract, confirmed, request: gr.Request):
                if not confirmed:
                    raise gr.Error("请先勾选导出确认。")
                url = _invoke(facade, "export_link", request, contract, confirmed=True)
                return protected_link(url, "下载当前合同资料")

            def open_archived_review(identifier, request: gr.Request):
                if not identifier:
                    return "", "", "", "", False, "", gr.Tabs(selected="archive-report")
                result = _invoke(facade, "archived_review", request, identifier)
                path = "/api/review/" + quote(str(identifier), safe="")
                downloads = (notice("已归档 · 历史审查，只读")
                             + protected_link(path + "/report?archived=true", "下载 Markdown 报告")
                             + protected_link(path + "/report.html?archived=true", "下载 HTML 报告")
                             + protected_link(path + "/report.docx?archived=true", "下载带批注 Word 审查稿（.docx）"))
                rule = result.get("rule_result") or {}
                query = request.query_params if request.query_params.get("review_id") == identifier else {}
                original = render_pdf_evidence(result, query, LIBRARY_PATH, archived=True) + ocr_tables_html(rule)

                def evidence_link(item):
                    offsets = finding_evidence_query(result, item)
                    if offsets:
                        return LIBRARY_PATH + "?" + urlencode({"tab": "archive", "review_id": identifier,
                                                               "view": "source", **offsets})
                    return None

                try:
                    items = _invoke(facade, "finding_reviews", request, identifier, archived=True)["items"]
                except gr.Error as error:
                    findings = notice(error.message)
                else:
                    findings = ('<h3>历史人工复核</h3>' + notice("已归档 · 只读。以下为本次审查保存的意见。")
                                + finding_review_download(identifier, archived=True)
                                + render_review_items(items, evidence_link=evidence_link))
                section = "archive-report"
                if query.get("pdf_page") or query.get("view") == "source":
                    section = "archive-source"
                elif query.get("view") == "findings":
                    section = "archive-findings"
                return (downloads, report_view(result).markdown or "暂无已保存的报告正文。", original, findings, False, "",
                        gr.Tabs(selected=section))

            def load_archive(request: gr.Request):
                data = _invoke(facade, "library", request, archived=True)
                choices = review_choices(data)
                requested = request.query_params.get("review_id") if request.query_params.get("tab") == "archive" else None
                selected_review = requested if any(value == requested for _, value in choices) else None
                return (contract_table(data, archived=True), gr.Dropdown(choices=choices, value=selected_review),
                        *open_archived_review(selected_review, request))

            def export_archived_contract(identifier, confirmed, request: gr.Request):
                if not identifier or not confirmed:
                    raise gr.Error("请选择一项历史审查并确认导出。")
                review = _invoke(facade, "archived_review", request, identifier)
                return export_contract(review["db_contract_id"], confirmed, request)

            def claim_records(confirmed, q, selected_kind, date_from, date_to, request: gr.Request, selected_scenario=""):
                if not confirmed:
                    raise gr.Error("请先确认认领当前匿名记录。")
                data = _invoke(facade, "claim", request)
                if data.get("status") in {"pending", "not_claimed"}:
                    return notice(data["message"]), False, *(gr.skip() for _ in outputs)
                contracts, reviews = data["claimed_contracts"], data["claimed_reviews"]
                message = (f"认领完成，转入 {contracts} 份合同、{reviews} 条审查。" if contracts or reviews
                           else "当前没有可转入的匿名记录。")
                actions = workspace_action(LIBRARY_PATH, "查看我的合同列表", primary=True)
                review_id = request.query_params.get("review_id")
                if reviews and review_id:
                    actions += workspace_action(report_link(review_id), "返回刚才的报告")
                result = '<div role="status">' + notice(message) + '<div class="od-actions">' + actions + '</div></div>'
                return result, False, *filter_library(q, selected_kind, date_from, date_to, request, selected_scenario)

            outputs = [status, listing, selected, confirm_delete, confirm_export, detail, operation,
                       library_hint, claim_hint, claim_form]
            filters = [query, kind, after, before, scenario]
            page.load(load_library, None, [*outputs, tabs], queue=False, api_name=False)
            gr.on([search.click, query.submit], filter_library, filters, outputs, api_name=False)
            claim_confirm.change(lambda confirmed: gr.Button(interactive=confirmed), claim_confirm, claim, queue=False, api_name=False)
            selected.input(lambda: (False, False, "", ""), None, [confirm_delete, confirm_export, detail, operation],
                           queue=False, api_name=False)
            view_button.click(show_contract, selected, detail, api_name=False)
            delete.click(archive_contract, [selected, confirm_delete, *filters], outputs, api_name=False)
            archive_view = [archive_links, archive_report, archive_original, archive_findings, archive_confirm,
                            archive_download, archive_sections]
            archive_outputs = [archive_rows, archive_review, *archive_view]
            page.load(load_archive, None, archive_outputs, queue=False, api_name=False)
            gr.on([archive_tab.select, archive_refresh.click], load_archive, None,
                  archive_outputs, api_name=False)
            archive_open.click(open_archived_review, archive_review, archive_view, api_name=False)
            archive_review.input(lambda: ("", "", "", "", False, "", gr.Tabs(selected="archive-report")), None,
                                 archive_view, queue=False, api_name=False)
            archive_export.click(export_archived_contract, [archive_review, archive_confirm], archive_download,
                                 api_name=False)
            export.click(export_contract, [selected, confirm_export], operation, api_name=False)
            claim.click(claim_records, [claim_confirm, *filters], [claim_result, claim_confirm, *outputs], api_name=False)

            def load_ledger_ui(q="", selected_scenario="", risk_val="", request: gr.Request = None):
                try:
                    data = _invoke(
                        facade,
                        "library_ledger",
                        request,
                        query=q or "",
                        scenario=selected_scenario or "",
                        risk_level=risk_val or "",
                    )
                except gr.Error as error:
                    return notice("台账暂不可读：" + error.message), ""
                qs = urlencode({k: v for k, v in (("query", q or ""), ("scenario", selected_scenario or ""), ("risk_level", risk_val or "")) if v})
                csv_url = "/api/library/ledger.csv" + (("?" + qs) if qs else "")
                bundle_url = "/api/library/risk-bundle.zip" + (("?" + qs) if qs else "")
                links = (
                    '<div class="od-actions">'
                    + protected_link(csv_url, "导出核心要素台账 CSV（UTF-8）")
                    + protected_link(bundle_url, "下载全库三表风控汇总包（.zip）")
                    + '</div>'
                )
                return data.get("html") or notice("暂无已审查合同核心要素记录。"), links

            page.load(load_ledger_ui, [query, scenario, ledger_risk], [ledger_table, ledger_export_links], queue=False, api_name=False)
            gr.on(
                [ledger_refresh.click, ledger_risk.change],
                load_ledger_ui,
                [query, scenario, ledger_risk],
                [ledger_table, ledger_export_links],
                api_name=False,
            )

            def _load_evolution_contracts(request: gr.Request):
                try:
                    data = _invoke(facade, "library", request)
                except gr.Error as error:
                    return gr.Dropdown(choices=[], value=None), notice("暂无法读取合同列表：" + error.message)
                choices = library_choices(data)
                requested = request.query_params.get("evolution_contract_id")
                preferred = next((c["id"] for c in (data.get("items") or []) if int(c.get("review_count") or 0) >= 2), None)
                if requested and requested not in {identifier for _, identifier in choices}:
                    return gr.Dropdown(choices=choices, value=None), notice("当前账号无法定位该合同的版本演变。")
                first = requested or preferred or (choices[0][1] if choices else None)
                if not first:
                    return gr.Dropdown(choices=[], value=None), notice("当前身份暂无已入库合同。")
                try:
                    evo = _invoke(facade, "contract_evolution", request, first)
                    return gr.Dropdown(choices=choices, value=first), evo.get("html") or ""
                except gr.Error as error:
                    return gr.Dropdown(choices=choices, value=first), notice("多版本轨迹读取失败：" + error.message)

            def _show_contract_evolution(cid, request: gr.Request):
                if not cid:
                    return notice("请先在上方选择一份已入库合同。")
                evo = _invoke(facade, "contract_evolution", request, cid)
                return evo.get("html") or notice("暂无演变记录。")

            page.load(_load_evolution_contracts, None, [evo_contract, evo_html], queue=False, api_name=False)
            evo_contract.change(_show_contract_evolution, evo_contract, evo_html, queue=False, api_name=False)
            evo_refresh.click(_show_contract_evolution, evo_contract, evo_html, api_name=False)

            def run_clause_search_ui(q_val, r_val, request: gr.Request):
                res = _invoke(facade, "search_library_clauses", request, query=q_val or "", risk_level=r_val or "")
                return res.get("html") or ""

            def load_library_tags_ui(filter_tag, request: gr.Request):
                try:
                    lib = _invoke(facade, "library", request)
                    choices = library_choices(lib)
                except gr.Error:
                    choices = []
                res = _invoke(facade, "list_contract_tags", request, tag=filter_tag or "")
                return gr.Dropdown(choices=choices, value=choices[0][1] if choices else None), res.get("html") or ""

            def _load_library_tags_default(request: gr.Request):
                return load_library_tags_ui("", request)

            def save_library_tags_ui(cid, tags_str, note_str, filter_tag, request: gr.Request):
                if not cid:
                    raise gr.Error("请先选择要标注的合同。")
                res = _invoke(facade, "save_contract_tags", request, cid, tags=tags_str or "", note=note_str or "")
                refreshed = _invoke(facade, "list_contract_tags", request, tag=filter_tag or "")
                saved_tags = "、".join(res.get("tags") or []) or "（已清空）"
                return notice(f"已更新合同标签：{escape(saved_tags)}。"), refreshed.get("html") or ""

            def refresh_tags_only_ui(filter_tag, request: gr.Request):
                res = _invoke(facade, "list_contract_tags", request, tag=filter_tag or "")
                return res.get("html") or ""

            clause_search_btn.click(
                run_clause_search_ui,
                [clause_query_in, clause_risk_in],
                clause_results_html,
                api_name=False,
            )
            page.load(_load_library_tags_default, None, [tag_contract_dd, tags_panel_html], queue=False, api_name=False)
            tag_save_btn.click(
                save_library_tags_ui,
                [tag_contract_dd, tag_input, tag_note_in, tag_filter_in],
                [tag_status_html, tags_panel_html],
                api_name=False,
            )
            tag_refresh_btn.click(refresh_tags_only_ui, tag_filter_in, tags_panel_html, api_name=False)

            def preview_backup_ui(zip_path, request: gr.Request):
                from src.services.workspace_backup import render_config_restore
                if not zip_path:
                    raise gr.Error("请先上传配置备份 ZIP 文件。")
                raw = _invoke(facade, "read_config_backup_upload", request, zip_path)
                result = _invoke(facade, "preview_workspace_config_backup", request, raw)
                return render_config_restore(result), result["preview_token"], gr.Button(interactive=result["can_apply"])

            def restore_backup_ui(zip_path, token, request: gr.Request):
                from src.services.workspace_backup import render_config_restore
                if not zip_path or not token:
                    raise gr.Error("请先预检当前备份。")
                raw = _invoke(facade, "read_config_backup_upload", request, zip_path)
                result = _invoke(facade, "restore_workspace_config_backup", request, raw, preview_token=token)
                return render_config_restore(result), "", gr.Button(interactive=False)

            backup_upload_file.change(
                lambda: ("", "", gr.Button(interactive=False)), None,
                [backup_status_html, backup_token, backup_restore_btn], api_name=False, queue=False,
            )
            backup_preview_btn.click(
                preview_backup_ui, backup_upload_file, [backup_status_html, backup_token, backup_restore_btn], api_name=False,
            )
            backup_restore_btn.click(
                restore_backup_ui,
                [backup_upload_file, backup_token],
                [backup_status_html, backup_token, backup_restore_btn],
                api_name=False,
            ).success(refresh_tags_only_ui, tag_filter_in, tags_panel_html, api_name=False)

            def load_law_sync_status_ui(request: gr.Request):
                try:
                    res = _invoke(facade, "law_sync_status", request)
                    return (res.get("html") or "", gr.Button(interactive=res.get("can_publish") is True))
                except gr.Error as error:
                    return notice("法规库状态读取失败：" + error.message), gr.Button(interactive=False)

            def check_law_sync_ui(request: gr.Request, confirmed_online: bool = False):
                _require_cloud_confirmation(confirmed_online, "联网检测最新法规更新")
                res = _invoke(facade, "check_law_updates", request, confirmed_online=True)
                return res.get("html") or ""

            def run_law_sync_ui(request: gr.Request, confirmed_online: bool = False):
                _require_cloud_confirmation(confirmed_online, "执行在线法规更新/同步工具")
                res = _invoke(facade, "sync_online_laws", request, confirmed_online=True)
                return res.get("html") or ""

            page.load(load_law_sync_status_ui, None, [law_sync_status_html, law_sync_run_btn], queue=False, api_name=False)
            law_sync_refresh_btn.click(load_law_sync_status_ui, None, [law_sync_status_html, law_sync_run_btn], api_name=False)
            _bind_cloud_action(
                law_sync_check_btn,
                law_sync_confirm,
                check_law_sync_ui,
                [],
                law_sync_status_html,
            )
            _bind_cloud_action(
                law_sync_run_btn,
                law_sync_confirm,
                run_law_sync_ui,
                [],
                law_sync_status_html,
            )
    pages[PAGE_PATHS["auth-library"]] = page

    with _blocks("合同履约提醒") as page:
        with design_shell("obligation", "合同履约提醒", "查看即将到期的履约事项。录入前请核对原文日期和依据。"):
            _index_status(facade, page, "obligation")
            status = gr.HTML(elem_id="obligation-status", elem_classes="od-html")
            metrics = gr.HTML(elem_id="obligation-metrics", elem_classes="od-html")
            with gr.Tabs(elem_classes="od-tabs") as obligation_tabs:
                with gr.Tab("履约列表与通知", id="schedule"):
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 履约列表")
                        with gr.Row(elem_classes="od-compact-actions"):
                            refresh = gr.Button("刷新履约列表", size="sm", scale=0, elem_id="obligation-refresh")
                            trigger = gr.Button("手动检查30／60／90天窗口", size="sm", scale=0, elem_id="obligation-trigger")
                            ics_link = gr.HTML(
                                protected_link("/api/obligations/calendar.ics", "导出履约日历（.ics）"),
                                elem_id="obligation-ics-link",
                                elem_classes="od-html",
                            )
                        run_status = gr.HTML(elem_id="obligation-run-status", elem_classes="od-html")
                        listing = gr.HTML(pending(), elem_id="obligation-rows", elem_classes="od-html")
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 到期时间轴（逾期／30／60／90 天分层）\n直观查看各时间窗口内的到期履约事项，便于排期预警与协同处置。")
                        timeline_html = gr.HTML(pending(), elem_id="obligation-timeline", elem_classes="od-html")
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 站内通知\n调度仅在服务运行期间执行；外部邮件需要单独配置和授权。")
                        notifications = gr.HTML(elem_id="obligation-notifications", elem_classes="od-html")
                with gr.Tab("录入履约事项", id="entry"):
                    with gr.Column(elem_classes="od-panel"):
                        gr.Markdown("## 核对日期后录入\n可以自行填写，也可以先从正文查找候选。候选结果不会自动保存。")
                        with gr.Row(elem_classes="od-form-toolbar"):
                            contract = gr.Dropdown(label="所属真实合同", choices=[], value=None, elem_id="obligation-contract")
                            extract_date = gr.Button("从所选合同最新正文抽取日期候选", size="md", scale=0, elem_id="obligation-extract-date")
                        with gr.Accordion("日期抽取依据与详情", open=False):
                            date_candidate = gr.JSON(value={}, label="日期原文、偏移与抽取结果", elem_id="obligation-date-candidate")
                        obligation_llm_items = gr.State([])
                        gr.Markdown("云端拆解会将所选合同的正文片段发送至已配置的云模型。保存履约事项前需核对原文。")
                        obligation_llm_cloud_confirm = gr.Checkbox(
                            label="确认本次将所选合同的正文片段发送至已配置的云模型",
                            value=False,
                            elem_id="obligation-llm-cloud-confirm",
                        )
                        with gr.Row(elem_classes="od-compact-actions"):
                            obligation_llm_extract = gr.Button(
                                "用云模型拆解里程碑与条件义务",
                                size="sm",
                                scale=0,
                                elem_id="obligation-llm-extract",
                            )
                        obligation_llm_result = gr.HTML("", elem_id="obligation-llm-result", elem_classes="od-html")
                        with gr.Row(elem_classes="od-form-toolbar"):
                            obligation_llm_pick = gr.Dropdown(
                                label="选择拆解出的里程碑填入下方表单",
                                choices=[],
                                value=None,
                                interactive=False,
                                elem_id="obligation-llm-pick",
                            )
                            obligation_llm_fill = gr.Button(
                                "填入下方待核对表单",
                                size="sm",
                                scale=0,
                                interactive=False,
                                elem_id="obligation-llm-fill",
                            )
                        with gr.Row(elem_classes="od-grid-2"):
                            description = gr.Textbox(label="履约事项", placeholder="填写责任方及须完成的事项", elem_id="obligation-description")
                            due = gr.Textbox(label="到期日期 YYYY-MM-DD", value="", elem_id="obligation-due-date")
                        note = gr.Textbox(label="日期来源与依据（必填）", lines=2,
                                          placeholder="填写起算事实、核对的原文或已确认的安排", elem_id="obligation-source-note")
                        gr.Markdown("请填写具体事项，核对日期与依据后保存。OCR 合同请对照原 PDF 手工填写。")
                        with gr.Row(elem_classes="od-compact-actions"):
                            save = gr.Button("保存真实履约事项", variant="primary", size="md", scale=0, elem_id="obligation-save")
                        operation = gr.HTML(elem_id="obligation-operation", elem_classes="od-html")
                with gr.Tab("维护履约事项", id="maintenance"):
                    with gr.Column(elem_classes="od-panel"):
                        managed = gr.Dropdown(label="选择待履约事项", choices=[], value=None, elem_id="obligation-manage-item")
                        managed_state = gr.State({})
                        managed_summary = gr.HTML(elem_id="obligation-manage-current", elem_classes="od-html")
                        action = gr.Dropdown(label="维护操作", value="reschedule",
                                             choices=[("更正到期日期", "reschedule"), ("标记完成", "complete"), ("取消事项", "cancel")],
                                             elem_id="obligation-manage-action")
                        with gr.Group() as corrected_date_fields:
                            corrected_due = gr.Textbox(label="更正后的到期日期 YYYY-MM-DD", elem_id="obligation-manage-date")
                            corrected_note = gr.Textbox(label="更正后的日期依据（必填）", lines=2, elem_id="obligation-manage-source")
                        confirmed = gr.Checkbox(label="确认对所选事项生效", value=False, elem_id="obligation-manage-confirm")
                        apply_change = gr.Button("保存履约变更", variant="primary", size="md", elem_id="obligation-manage-save")
                        change_notice = gr.HTML(elem_id="obligation-manage-result", elem_classes="od-html")
                    with gr.Column(elem_classes="od-panel", elem_id="obligation-batch-panel"):
                        gr.Markdown("## 批量状态维护（批量完成／批量顺延／批量取消）\n勾选多条待履约事项后可一次标记完成或按天数整体顺延到期日（顺延时须填写真实变更依据）。")
                        batch_select = gr.CheckboxGroup(label="勾选要批量维护的待履约事项", choices=[], value=[], elem_id="obligation-batch-select")
                        batch_action = gr.Dropdown(
                            label="批量操作类型",
                            value="complete",
                            choices=[("批量标记完成", "complete"), ("批量顺延到期日（按天数）", "shift_days"), ("批量取消事项", "cancel")],
                            elem_id="obligation-batch-action",
                        )
                        with gr.Group(visible=False) as batch_shift_group:
                            with gr.Row(elem_classes="od-grid-2"):
                                batch_shift_days = gr.Number(label="顺延天数（正数延后、负数提前）", value=30, precision=0, elem_id="obligation-batch-shift-days")
                                batch_note = gr.Textbox(label="批量顺延依据（必填）", lines=2, elem_id="obligation-batch-note")
                        batch_confirm = gr.Checkbox(label="确认对勾选事项执行批量维护", value=False, elem_id="obligation-batch-confirm")
                        batch_apply = gr.Button("执行批量履约维护", variant="primary", size="md", scale=0, elem_id="obligation-batch-apply")
                        batch_result = gr.HTML("", elem_id="obligation-batch-result", elem_classes="od-html")

            def load_obligations(request: gr.Request):
                data = _invoke(facade, "obligations", request)
                m = data.get("metrics") or {}
                cards = metric_cards([("30天内", m.get("within_30"), "有明确日期的真实义务"),
                                      ("60天内", m.get("within_60"), "包含30天窗口"),
                                      ("90天内", m.get("within_90"), "包含30／60天窗口"),
                                      ("已过期", m.get("expired"), "不推断未录入日期")])
                items = data.get("items", [])
                rows = [[item.get("contract_title", item.get("contract_id")), item.get("description", item.get("content")),
                         item.get("due_date"),
                         _SOURCE_KIND_LABELS.get(str(item.get("source_kind") or ""), item.get("source_kind")),
                         item.get("source_note"),
                         OBLIGATION_STATUS.get(item.get("status"), "状态未确认")] for item in items]
                active_records = {item["id"]: item for item in items
                                  if item.get("status") == "open" and item.get("id")}
                active_items = [
                    (f"{item.get('contract_title', '合同')} · {item.get('due_date')} · "
                     f"{str(item.get('content') or item.get('description') or '')[:65]} · {item['id'][:8]}", item["id"])
                    for item in active_records.values()]
                open_revisions = {identifier: item["revision"] for identifier, item in active_records.items()}
                contracts = data.get("contracts") or []
                query = request.query_params
                source_contract = next((item["id"] for item in contracts if item["id"] == query.get("source_contract_id")
                                        and query.get("source_review_id") in {row.get("review_id") for row in item.get("reviews", [])}), None)
                ready = (data.get("db_status") or {}).get("status") == "ready"
                return (database_notice(data), cards,
                        table(["合同", "履约事项", "到期日", "日期来源", "依据", "状态"], rows,
                                                            message="暂无履约事项。可在「录入履约事项」中填写已核对的日期。"
                                                            if ready else "履约记录暂不可读。"),
                        notification_table(data.get("notifications", []), ready=ready, open_revisions=open_revisions),
                        reminder_run_status(data),
                        gr.Dropdown(choices=library_choices({"items": contracts}), value=source_contract),
                        gr.Dropdown(choices=active_items, value=request.query_params.get("obligation_id")
                                    if request.query_params.get("obligation_id") in active_records else None),
                        active_records)

            def save_obligation(selected_contract, desc, date, source_note, candidate, request: gr.Request):
                data = save_obligation_from_form(facade, request, selected_contract, desc, date, source_note, candidate)
                *views, _, refreshed_items, edit_records = load_obligations(request)
                return (notice(data.get("message", "履约事项已保存，列表已更新。")), *views,
                        gr.skip(), refreshed_items, edit_records)

            def trigger_reminders(request: gr.Request):
                _invoke(facade, "run_reminders", request)
                *views, _, _, _ = load_obligations(request)
                return *views, gr.skip(), gr.skip(), gr.skip()

            def show_edit_item(identifier, records):
                item = records.get(identifier)
                if not item:
                    return ""
                markup = notice(f"当前到期日期 {item['due_date']}。现有依据：{item['source_note']}")
                if evidence := item.get("source_evidence"):
                    from src.services.source_evidence import evidence_url
                    markup += workspace_action(evidence_url(evidence), "核对录入时的合同原文")
                return markup

            def edit_obligation(identifier, records, selected_action, revised_due, revised_note, confirm, request: gr.Request):
                selection = records.get(identifier)
                if selection is None:
                    raise gr.Error("请先选择当前要维护的履约事项。")
                if not confirm:
                    raise gr.Error("请确认本次变更后再保存。")
                updated = _invoke(facade, "change_obligation", request, identifier, action=selected_action,
                                  expected_revision=selection["revision"], due_date=revised_due, source_note=revised_note)
                label = {"reschedule": f"到期日期已更新为 {updated['due_date']}", "complete": "履约事项已完成，后续不再提醒",
                         "cancel": "履约事项已取消，后续不再提醒"}[selected_action]
                *views, _, refreshed_items, edit_records = load_obligations(request)
                return (notice(f"{label}。当前版本 {updated['revision']}。"), *views, gr.skip(), refreshed_items,
                        edit_records, "", "", "", False)

            outputs = [status, metrics, listing, notifications, run_status, contract, managed, managed_state]
            loaded_obligations = page.load(load_obligations, None, outputs, queue=False, api_name=False)

            def open_requested_obligation(identifier, records, request: gr.Request):
                if not request.query_params.get("obligation_id"):
                    return gr.skip(), gr.skip()
                label = show_edit_item(identifier, records) if identifier else notice("该事项已结束或当前账号无法维护。")
                return gr.Tabs(selected="maintenance"), label

            loaded_obligations.success(open_requested_obligation, [managed, managed_state],
                                       [obligation_tabs, managed_summary], queue=False, api_name=False)

            def open_source_entry(selected, request: gr.Request):
                if not request.query_params.get("source_review_id"):
                    return gr.skip(), gr.skip()
                if selected:
                    href = PAGE_PATHS["review"] + "?" + urlencode({"review_id": request.query_params["source_review_id"]})
                    return gr.Tabs(selected="entry"), workspace_action(href, "核对来源审查，填写已确认的到期日")
                return gr.Tabs(selected="entry"), notice("来源合同不可用。请选择当前账号的合同。")

            loaded_obligations.success(open_source_entry, contract, [obligation_tabs, operation], queue=False, api_name=False)
            refresh.click(load_obligations, None, outputs, api_name=False)
            def extract_date_fields(selected_contract, request: gr.Request):
                if not selected_contract:
                    raise gr.Error("请先选择所属真实合同。")
                candidate = _invoke(facade, "due_date_candidate", request, selected_contract)
                return candidate, *due_date_fields(candidate), notice(candidate["message"])

            def run_obligation_llm(selected_contract, request: gr.Request, confirmed_cloud: bool = False):
                _require_cloud_confirmation(confirmed_cloud, "用云模型拆解里程碑与条件义务")
                if not selected_contract:
                    raise gr.Error("请先选择所属真实合同。")
                res = _invoke(facade, "extract_contract_obligations_llm", request, selected_contract)
                items = [{**item, "review_id": res["review_id"], "contract_id": res["contract_id"]}
                         for item in res.get("items") or []]
                choices = [
                    (f"{i + 1}. [{item.get('obligor') or '待确认'}] {item.get('title') or '履约事项'}", str(i))
                    for i, item in enumerate(items)
                ]
                return (
                    items,
                    res.get("html") or "",
                    gr.Dropdown(choices=choices, value="0" if choices else None, interactive=bool(choices)),
                    gr.Button(interactive=bool(choices)),
                )

            def fill_obligation_llm(pick_idx, items):
                if not items or pick_idx is None or not str(pick_idx).isdigit():
                    return gr.skip(), gr.skip(), gr.skip(), "", gr.skip()
                pos = int(pick_idx)
                if not (0 <= pos < len(items)):
                    return gr.skip(), gr.skip(), gr.skip(), "", gr.skip()
                item = items[pos]
                desc = f"[{item.get('obligor') or '待确认'}] {item.get('title') or ''}（{item.get('trigger_condition') or ''}）"
                due_val = item.get("suggested_due_date") or ""
                basis_val = f"{item.get('basis_note') or ''} | 原句：{item.get('source_excerpt') or ''}"
                hint_html = notice("已按所选里程碑预填待核对表单；请人工核对/补全到期日后点击保存（系统未自动入库）。")
                origin = {key: item.get(key) for key in ("review_id", "contract_id", "source_clause_index")}
                return desc, due_val, basis_val, hint_html, origin

            contract.input(
                lambda: ({}, "", "", "", "", [], "", gr.Dropdown(choices=[], value=None, interactive=False), gr.Button(interactive=False)),
                None,
                [
                    date_candidate,
                    description,
                    due,
                    note,
                    operation,
                    obligation_llm_items,
                    obligation_llm_result,
                    obligation_llm_pick,
                    obligation_llm_fill,
                ],
                api_name=False,
            )
            extract_date.click(extract_date_fields, contract,
                               [date_candidate, due, note, operation], api_name=False)
            _bind_cloud_action(
                obligation_llm_extract,
                obligation_llm_cloud_confirm,
                run_obligation_llm,
                [contract],
                [obligation_llm_items, obligation_llm_result, obligation_llm_pick, obligation_llm_fill],
                reset_triggers=(contract.input,),
            )
            obligation_llm_fill.click(
                fill_obligation_llm,
                [obligation_llm_pick, obligation_llm_items],
                [description, due, note, operation, date_candidate],
                queue=False,
                api_name=False,
            )
            save.click(save_obligation, [contract, description, due, note, date_candidate], [operation, *outputs], api_name=False)
            trigger.click(trigger_reminders, None, outputs, api_name=False)
            # 切换时先在浏览器重置草稿。读取摘要的响应只更新摘要，不会清空输入。
            managed.input(None, None, [corrected_due, corrected_note, confirmed, change_notice],
                          js="() => ['', '', false, '']", queue=False, api_name=False)
            managed.input(show_edit_item, [managed, managed_state], managed_summary, queue=False,
                          trigger_mode="always_last", api_name=False)
            action.input(lambda value: gr.Group(visible=value == "reschedule"), action, corrected_date_fields,
                         api_name=False)
            apply_change.click(edit_obligation, [managed, managed_state, action, corrected_due, corrected_note, confirmed],
                               [change_notice, *outputs, managed_summary, corrected_due, corrected_note, confirmed],
                               api_name=False)

            def load_obligation_extras(request: gr.Request):
                from src.services.obligation_calendar import render_obligation_timeline_html
                data = _invoke(facade, "obligations", request)
                items = data.get("items") or []
                active_choices = [
                    (f"{item.get('contract_title', '合同')} · {item.get('due_date')} · "
                     f"{str(item.get('content') or item.get('description') or '')[:55]} · {item['id'][:8]}", item["id"])
                    for item in items
                    if item.get("status") == "open" and item.get("id")
                ]
                return (
                    render_obligation_timeline_html(items),
                    gr.CheckboxGroup(choices=active_choices, value=[]),
                )

            def run_batch_obligations(selected_ids, selected_action, shift_days_val, shift_note, confirm_flag, request: gr.Request):
                if not confirm_flag:
                    raise gr.Error("请先勾选确认对选中事项执行批量维护。")
                ids_list = [str(x).strip() for x in (selected_ids or []) if str(x).strip()]
                if not ids_list:
                    raise gr.Error("请至少勾选一条待履约事项。")
                days_arg = None
                if selected_action == "shift_days":
                    try:
                        days_arg = int(shift_days_val)
                        if days_arg != shift_days_val:
                            raise ValueError
                    except (TypeError, ValueError, OverflowError):
                        raise gr.Error("顺延天数须为非零整数。") from None
                res = _invoke(
                    facade,
                    "batch_change_obligations",
                    request,
                    ids_list,
                    action=selected_action or "complete",
                    shift_days=days_arg,
                    source_note=shift_note,
                )
                *views, _, refreshed_items, edit_records = load_obligations(request)
                timeline_markup, batch_dd = load_obligation_extras(request)
                return (
                    notice(res.get("message") or "批量维护完成。") + details("逐条跳过或失败原因", res.get("skipped") or []),
                    *views,
                    gr.skip(),
                    refreshed_items,
                    edit_records,
                    timeline_markup,
                    batch_dd,
                    False,
                )

            page.load(load_obligation_extras, None, [timeline_html, batch_select], queue=False, api_name=False)
            refresh.click(load_obligation_extras, None, [timeline_html, batch_select], api_name=False)
            save.click(None, None, None, api_name=False).then(
                load_obligation_extras, None, [timeline_html, batch_select], api_name=False
            )
            apply_change.click(None, None, None, api_name=False).then(
                load_obligation_extras, None, [timeline_html, batch_select], api_name=False
            )
            batch_action.change(
                lambda val: gr.Group(visible=val == "shift_days"),
                batch_action,
                batch_shift_group,
                queue=False,
                api_name=False,
            )
            batch_apply.click(
                run_batch_obligations,
                [batch_select, batch_action, batch_shift_days, batch_note, batch_confirm],
                [batch_result, *outputs, timeline_html, batch_select, batch_confirm],
                api_name=False,
            )
    pages[PAGE_PATHS["obligation"]] = page
    if include_human_review:
        from src.ui.human_review import build_human_review_page
        pages[PAGE_PATHS['human-review']] = build_human_review_page(facade, human_review_store)
    return pages


def render_diff(result: dict) -> str:
    """Display explicit added/deleted/modified labels and exact returned text."""
    from src.version_diff.revision_report import build_revision_impact, render_revision_impact_html

    content = notice(result.get("message") or "文本提取差异不自动代表合同条款法律修订。")
    if result.get("comparability_warnings"):
        content += notice("待核对 · " + "、".join(result["comparability_warnings"]) + "。")
    left_rid = (result.get("left") or {}).get("review_id")
    right_rid = (result.get("right") or {}).get("review_id")
    actions: list[str] = []
    if result.get("comparison_saved") and left_rid and right_rid:
        query = urlencode({"left_id": left_rid, "right_id": right_rid})
        href = text(PAGE_PATHS["version-diff"] + "?" + query)
        actions.append('<a class="btn btn-secondary" href="' + href + '">重开已保存的比较</a>')
    if left_rid and right_rid:
        exp_query = urlencode({"left_id": left_rid, "right_id": right_rid})
        actions.append(protected_link("/api/compare/export.html?" + exp_query, "下载离线差异 HTML"))
        actions.append(protected_link("/api/compare/export.docx?" + exp_query, "下载版本对比 Word（.docx）"))
    if actions:
        content += '<div class="od-actions">' + "".join(actions) + "</div>"
    elif result.get("comparison_save_message"):
        content += notice(result["comparison_save_message"])
    if (result.get("left") or {}).get("label") and (result.get("right") or {}).get("label"):
        content += notice("左侧：" + str(result["left"]["label"]) + "　／　右侧：" + str(result["right"]["label"]))
    if result.get("clause_diff") or result.get("counts"):
        content += render_revision_impact_html(build_revision_impact(result))
    counts = result.get("counts") or {}
    if counts:
        content += '<div class="od-diff-counts">' + ''.join(
            '<span class="badge diff-' + css + '">' + label + ' <span class="numeric">' + text(counts[key])
            + '</span></span>' for key, label, css in (("added", "新增", "add"), ("removed", "删除", "remove"),
                                                    ("modified", "修改", "change"), ("unchanged", "未变", "unchanged"))
            if key in counts) + '</div>'
    content += details("比较来源与统计", {key: result.get(key) for key in
                                        ("left", "right", "counts", "comparison_scope", "warnings", "verification",
                                         "summary", "source", "risk_changes")})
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
        if entry.get("alignment_needs_review"):
            label += " · 对齐待核对"
        content += '<section class="panel od-diff-block"><h3 class="diff-' + css + '">' + text(label) + '</h3><div class="grid-2">'
        for side, caption in (("left", "左侧原文"), ("right", "右侧原文")):
            value = entry.get(side + "_text", entry.get(side, ""))
            content += ('<div><p class="source-note">' + caption + '</p><pre tabindex="0" aria-label="' + caption
                        + '" class="json-box diff-' + css + '">' + text(value) + '</pre></div>')
        content += '</div>' + details("条款对齐与真实风险变化", entry) + '</section>'
    unified = result.get("unified_diff", result.get("text_diff", ""))
    if unified:
        content += '<h3>逐行文本差异</h3><pre class="document-scroll" tabindex="0" aria-label="逐行文本差异">' + text(unified) + '</pre>'
    if not entries and not unified:
        content += empty("未返回差异条目", "可能为相同文本，详细比较结果请展开原始返回。")
    return content
