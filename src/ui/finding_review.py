"""在同一份合同审查中定位证据、保存人工意见和推进待复核项。"""
from html import escape
from urllib.parse import quote

import gradio as gr

from src.services.finding_review_report import review_progress
from src.ui.advisory import ORIGINAL_POSITION_JS, verified_evidence_span
from src.ui.pdf_evidence import render_pdf_evidence


def pending_finding(rows, after=None):
    position = next((i for i, row in enumerate(rows) if row['finding_id'] == after), -1) + 1
    return next((row for row in rows[position:] + rows[:position] if row['status'] == 'pending'), None)


def finding_evidence_query(result, item):
    rule = result.get('rule_result') or {}
    clauses = (rule.get('extraction_result') or {}).get('clauses') or rule.get('clauses') or []
    index, fragment = item['clause_index'], item['text']
    if 0 <= index < len(clauses) and fragment:
        clause = clauses[index] if isinstance(clauses[index], dict) else {}
        clause_text, offset = clause.get('text'), clause.get('start_offset')
        if isinstance(clause_text, str) and type(offset) is int:
            position = clause_text.find(fragment)
            if position >= 0 and clause_text.find(fragment, position + 1) < 0:
                start = offset + position
                candidate = {'clause_index': index, 'evidence_start': start, 'evidence_end': start + len(fragment)}
                if verified_evidence_span(rule, candidate):
                    return candidate
    return {}


def finding_review_download(review_id, *, archived=False):
    href = '/api/review/' + quote(str(review_id), safe='') + '/findings/report.html'
    if archived:
        href += '?archived=true'
    return f'<a class="btn btn-secondary" href="{href}" download>下载人工复核清单</a>'


def render_finding_evidence(result, item, source_path):
    query = finding_evidence_query(result, item)
    if query:
        return render_pdf_evidence(result, query, source_path, separate_navigation=True)
    return ('<p class="source-note">证据位置待核。以下显示保存的条款片段，可从报告打开完整原文。</p>'
            '<pre class="document-scroll" tabindex="0" aria-label="保存的条款片段">'
            + escape(item['text']) + '</pre>')


def mount_finding_review(facade, invoke, review_id, priority, render_priority, source_path):
    with gr.Tab("条款人工复核", id="finding-review"):
        with gr.Column(elem_classes="od-panel"):
            gr.Markdown("## 复核本次审查条款\n核对证据后填写人工意见。规则信号和人工意见分别保存。")
            progress = gr.HTML(elem_id="finding-review-progress")
            finding = gr.Dropdown(choices=[], label="选择条款", elem_id="finding-review-item")
            with gr.Row(elem_classes="od-finding-grid"):
                with gr.Column(min_width=0):
                    evidence = gr.HTML(elem_id="finding-review-evidence", js_on_load=ORIGINAL_POSITION_JS)
                with gr.Column(elem_classes=["od-panel", "od-finding-editor"], min_width=0):
                    status = gr.Markdown("正在读取复核状态。", elem_id="finding-review-status")
                    note = gr.Textbox(label="人工复核意见", lines=5, max_lines=10, interactive=False,
                                      elem_id="finding-review-note")
                    confirm = gr.Checkbox(label="我已核对当前条款并确认本次人工意见", interactive=False,
                                          elem_id="finding-review-confirm")
                    with gr.Row(elem_classes="od-toolbar"):
                        save = gr.Button("保存意见", interactive=False, elem_id="finding-review-save")
                        advance = gr.Button("保存并继续", variant="primary", interactive=False,
                                            elem_id="finding-review-next")
                    message = gr.HTML(elem_id="finding-review-message")
    loaded = gr.State(None)

    def items(current, request):
        return invoke(facade, "finding_reviews", request, current)["items"]

    def selected(rows, choice):
        return next((item for item in rows if str(item["finding_id"]) == choice), None)

    def choices(rows, current=None):
        labels = [
            (f"条款 {item['clause_index'] + 1} · {item['clause_type']} · "
             + ("规则信号" if item["origin"] == "rule" else "模型建议")
             + (" · 已复核" if item["status"] == "reviewed" else " · 待复核"), str(item["finding_id"]))
            for item in rows
        ]
        return gr.Dropdown(choices=labels, value=current, interactive=bool(labels))

    def render(result, rows, item=None, feedback=""):
        former = str(item['finding_id']) if item else None
        item_status = "请选择本次审查的条款。"
        if item:
            origin = "规则信号" if item['origin'] == 'rule' else "模型建议"
            state = "已复核" if item['status'] == 'reviewed' else "待复核"
            item_status = f"### 条款 {item['clause_index'] + 1}\n\n{origin} · **{state}**"
        summary = (review_progress(rows) + finding_review_download(result['review_id'])) if rows is not None else ""
        return (summary, choices(rows or [], former),
                render_finding_evidence(result, item, source_path) if item else "", item_status,
                gr.Textbox(value=item['note'] if item else "", interactive=bool(item)),
                gr.Checkbox(value=False, interactive=bool(item)), gr.Button(interactive=bool(item)),
                gr.Button(interactive=bool(item)), '<p role="status">' + escape(feedback) + '</p>' if feedback else "",
                (result['review_id'], former) if item else None)

    def prime(result, request):
        rows = None
        feedback = "尚未载入可复核的审查。"
        item = None
        if result and hasattr(facade, 'finding_reviews'):
            try:
                rows = items(result['review_id'], request)
            except gr.Error as error:
                feedback = error.message
            else:
                requested = request.query_params.get('finding_id')
                item = (selected(rows, requested) if requested is not None else
                        pending_finding(rows) or (rows[0] if rows else None))
                feedback = ("该条款不属于本次审查，请从列表重新选择。" if requested is not None and item is None
                            else "该审查未保存可复核项。" if not rows else "")
        return rows, render(result, rows, item, feedback)

    def change(current, choice, request: gr.Request):
        result = invoke(facade, 'get_review', request, current)
        rows = items(current, request)
        return (*render(result, rows, selected(rows, choice)), render_priority(result, rows))

    def submit(current, choice, context, opinion, checked, request, *, move):
        if not choice or context != (current, choice):
            raise gr.Error("请等所选条款的证据载入后再保存。")
        result = invoke(facade, 'get_review', request, current)
        rows = items(current, request)
        item = selected(rows, choice)
        if item is None:
            raise gr.Error("该条款不属于本次审查。")
        saved = invoke(facade, 'save_finding_review', request, current, item['finding_id'], opinion, confirmed=checked)
        rows = [saved if row['finding_id'] == saved['finding_id'] else row for row in rows]
        following = pending_finding(rows, after=saved['finding_id']) if move else None
        feedback = "人工意见已保存。"
        if following:
            feedback += "已载入下一条待复核项。"
        elif not pending_finding(rows):
            feedback += "本次审查的可复核项已全部处理。"
        return (*render(result, rows, following or saved, feedback), render_priority(result, rows))

    def save_current(current, choice, context, opinion, checked, request: gr.Request):
        return submit(current, choice, context, opinion, checked, request, move=False)

    def save_and_continue(current, choice, context, opinion, checked, request: gr.Request):
        return submit(current, choice, context, opinion, checked, request, move=True)

    fields = [progress, finding, evidence, status, note, confirm, save, advance, message, loaded]
    outputs = [*fields, priority]
    inputs = [review_id, finding, loaded, note, confirm]
    finding.input(change, [review_id, finding], outputs, api_name=False, concurrency_id='finding-review')
    save.click(save_current, inputs, outputs, api_name=False, concurrency_id='finding-review')
    advance.click(save_and_continue, inputs, outputs, api_name=False, concurrency_id='finding-review')
    return prime, fields
