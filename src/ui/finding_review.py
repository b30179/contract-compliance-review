"""Human review controls for findings in one saved contract report."""
import gradio as gr


def mount_finding_review(facade, invoke, review_id):
    with gr.Tab("条款人工复核", id="finding-review"):
        with gr.Column(elem_classes="od-panel"):
            gr.Markdown("## 复核本次审查条款\n登录后可记录人工意见。意见在本页单独保存，历史报告保留生成时的内容。")
            refresh = gr.Button("读取本次审查条款", size="sm", elem_id="finding-review-refresh")
            finding = gr.Dropdown(choices=[], label="选择条款", elem_id="finding-review-item")
            source = gr.Textbox(label="条款原文或模型证据", lines=5, interactive=False)
            status = gr.Markdown("请选择待复核条款。", elem_id="finding-review-status")
            note = gr.Textbox(label="人工复核意见", lines=4, elem_id="finding-review-note")
            confirm = gr.Checkbox(label="我已核对当前条款并确认本次人工意见", elem_id="finding-review-confirm")
            save = gr.Button("保存人工意见", variant="primary", interactive=False, elem_id="finding-review-save")
            message = gr.Markdown(elem_id="finding-review-message")

    def items(current, request):
        if not current:
            raise gr.Error("请在本页载入一份已保存的审查。")
        return invoke(facade, "finding_reviews", request, current)["items"]

    def selected(rows, choice):
        return next((item for item in rows if str(item["finding_id"]) == choice), None)

    def values(item):
        if item is None:
            return "", "请选择已保存的条款。", "", False, gr.Button(interactive=False)
        label = "已复核" if item["status"] == "reviewed" else "待复核"
        return item["text"], "复核状态 **" + label + "**", item["note"], False, gr.Button(interactive=True)

    def choices(rows, current=None):
        labels = [
            (f"条款 {item['clause_index'] + 1} · {item['clause_type']} · "
             + ("规则信号" if item["origin"] == "rule" else "模型建议")
             + (" · 已复核" if item["status"] == "reviewed" else " · 待复核"), str(item["finding_id"]))
            for item in rows
        ]
        return gr.Dropdown(choices=labels, value=current)

    def load(current, request: gr.Request):
        rows = items(current, request)
        item = next((row for row in rows if row["status"] == "pending"), rows[0] if rows else None)
        return (choices(rows, str(item["finding_id"]) if item else None), *values(item),
                "" if rows else "该审查未返回可复核条款。")

    def change(current, choice, request: gr.Request):
        return (*values(selected(items(current, request), choice)), "")

    def submit(current, choice, opinion, checked, request: gr.Request):
        if not current or not isinstance(choice, str) or not choice.isdecimal():
            raise gr.Error("请先选择本次审查的一条条款。")
        item = invoke(facade, "save_finding_review", request, current, int(choice), opinion, confirmed=checked)
        return choices(items(current, request), choice), *values(item), "人工意见已保存。"

    fields = [source, status, note, confirm, save, message]
    outputs = [finding, *fields]
    refresh.click(load, review_id, outputs, api_name=False)
    finding.input(change, [review_id, finding], fields, api_name=False)
    save.click(submit, [review_id, finding, note, confirm], outputs, api_name=False)
    review_id.change(lambda: (choices([]), *values(None), ""), None, outputs, queue=False, api_name=False)
