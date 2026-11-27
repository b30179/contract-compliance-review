"""Native selection controls; source fields are rebuilt on the server at save."""
import gradio as gr


def mount_candidates(page, facade, current, invoke, refresh):
    with gr.Column(elem_classes='od-panel'):
        gr.Markdown('## 候选义务\n候选仅定位原文，尚未入库。勾选并确认日期后才加入履约；缺年份或起算日时请自行核对填写。已入库事项请到履约页编辑。')
        review_id = gr.State('')
        rows = gr.Dataframe(headers=['勾选', '候选ID', '类型', '正文证据', '抽取依据', '到期日 YYYY-MM-DD', '状态'],
            datatype=['bool', 'str', 'str', 'str', 'str', 'str', 'str'], type='array',
            interactive=True, static_columns=[1, 2, 3, 4, 6],
            column_widths=['64px', '110px', '100px', '220px', '220px', '170px', '130px'],
            wrap=True, elem_id='review-obligation-candidates')
        save = gr.Button('将勾选项加入履约', interactive=False, elem_id='review-candidates-save')
        message = gr.Markdown(elem_id='review-candidates-status')

    def load_candidates(request: gr.Request):
        result = current(facade, request)
        if not result:
            return '', [], '暂无当前审查结果。', gr.Button(interactive=False)
        data = invoke(facade, 'obligation_candidates', request, result['review_id'])
        values = [[False, item['id'], item['obligation_type'], item['evidence'], item['basis'],
            item['suggested_due_date'] or '', '已入库' if item['saved'] else '待补日期' if item['needs_date'] else '候选（未入库）']
            for item in data['items']]
        status = data.get('message') or f"{data['count']} 条候选，默认均未勾选。"
        return result['review_id'], values, status, gr.Button(interactive=not data.get('requires_image_review'))

    def save_candidates(identifier, values, request: gr.Request):
        selections = [{'id': row[1], 'due_date': row[5]} for row in values or [] if row[0] is True]
        result = invoke(facade, 'add_obligation_candidates', request, identifier, selections)
        _, updated, _, _ = load_candidates(request)
        return updated, f"本次新增 {result['created']} 条；已选 {result['count']} 条。" + result['message']

    page.load(load_candidates, None, [review_id, rows, message, save], api_name=False)
    refresh.click(load_candidates, None, [review_id, rows, message, save], api_name=False)
    save.click(save_candidates, [review_id, rows], [rows, message], api_name=False)
