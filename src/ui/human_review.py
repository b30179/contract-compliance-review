"""Opt-in tenth workspace page; no default answer and no writes on load."""
import base64
import csv
from uuid import uuid4

import gradio as gr
from src.ui.layout import design_shell
from src.services.human_review import ALL_BATCH, QUEUE_FILTERS, annotation_zip, optional_human_review_store
from src.ui.workspace import text


def build_human_review_page(facade, store=None):
    store = store if store is not None else optional_human_review_store()
    with gr.Blocks(title='人工复核工作台',analytics_enabled=False,fill_width=True) as page:
        with design_shell('human-review','人工复核工作台','核对评测语料中的版本差异，记录本人判定。未复核条目不计入人工评测。'):
            if store is None:
                gr.Markdown('复核台账不可用。请部署完整的 `data/eval/w11_version_pairs_complete.json` 后重启服务。')
                return page
            progress=gr.HTML(elem_classes='od-html')
            batches = gr.State({})
            with gr.Column(elem_classes='od-panel'):
                gr.Markdown('## 批次与进度')
                with gr.Row(elem_classes='od-grid-2'):
                    batch = gr.Dropdown(choices=[ALL_BATCH], value=ALL_BATCH, label='复核批次',
                                        elem_id='human-review-batch')
                    selection = gr.Dropdown(choices=list(QUEUE_FILTERS), value='全部', label='筛选条目',
                                            elem_id='human-review-filter')
                batch_progress = gr.HTML(elem_id='human-review-batch-progress', elem_classes='od-html')
                with gr.Accordion('导入批次清单', open=False):
                    gr.Markdown('CSV 使用单列 `edit_id`，JSON 使用 `edit_ids` 数组。批次保存在当前页面会话。')
                    batch_file = gr.File(file_types=['.csv', '.json'], type='binary', label='选择批次清单',
                                         height=100, elem_id='human-review-batch-file')
                    add_batch = gr.Button('添加批次', size='sm')
                    import_notice = gr.HTML(elem_classes='od-html')
                with gr.Row(elem_classes='od-compact-actions'):
                    export = gr.Button('导出本批标注包', size='sm', scale=0, elem_id='human-review-export')
                    download = gr.HTML(elem_id='human-review-download', elem_classes='od-html',
                                       js_on_load="watch('value', () => element.querySelector('a[download]')?.click());")
            with gr.Column(elem_classes='od-panel'):
                gr.Markdown('## 核对两侧原文')
                with gr.Row(elem_classes='od-form-toolbar'):
                    selected=gr.Dropdown(choices=list(store.edits),value=next(iter(store.edits), None),
                                         label='评测编辑 ID', elem_id='human-review-edit')
                    refresh=gr.Button('读取／刷新本条',size='md',scale=0)
                with gr.Row(elem_classes='od-grid-2'):
                    left=gr.Textbox(label='原文片段（带行号）',lines=9,interactive=False)
                    right=gr.Textbox(label='修改后片段（带行号）',lines=9,interactive=False)
                with gr.Accordion('参考：程序判定与编辑台账',open=False):
                    gr.Markdown('下面是程序记录，请以您对照原文后的判断为准。')
                    proposal=gr.JSON(label='预期差异类型与范围')
                    predicted=gr.JSON(label='程序判定位置（本组全部差异块）')
            with gr.Column(elem_classes='od-panel'):
                gr.Markdown('## 提交本人判定\n登录后可保存。定位指标只使用您手工填写的差异范围。')
                with gr.Row(elem_classes='od-grid-2'):
                    reviewer=gr.Textbox(label='复核者姓名或代号',value='')
                    role=gr.Textbox(label='实际复核角色',value='')
                decision=gr.Radio(choices=['对','错','边界差异'],value=None,label='本人的人工判定')
                gold=gr.Textbox(label='本人确认的差异范围 JSON 数组（必填）',lines=4,value='')
                gr.Markdown('行号从 0 开始，区间左闭右开。字段为 `change`、`left_start`、`left_end`、`right_start`、`right_end`。若确认没有差异，请填写 `[]`。')
                note=gr.Textbox(label='人工备注',value='')
                confirmed=gr.Checkbox(label='我已亲自核对原文、修改文本和范围，确认提交本人标签',value=False)
                with gr.Row(elem_classes='od-compact-actions'):
                    save=gr.Button('保存本人人工判定',variant='primary',size='md',scale=0)
            with gr.Accordion('评测口径与实际范围指标',open=False):
                status=gr.JSON(label='实际复核进度与人工范围指标')
            revision=gr.State('missing')

            def user_id(request):
                actor = facade.principal(request)
                return str(actor.id) if getattr(actor, 'kind', None) == 'user' else ''

            def load_record(edit_id, request: gr.Request = None):
                actor_id = user_id(request)
                counts=store.summary()
                if not actor_id:
                    counts['reviewer_distribution'] = []
                agreement = counts['agreement']
                agreement_label = (agreement['reason'] if agreement['rate'] is None
                                   else f"判定一致率 {agreement['rate']:.1%}（{agreement['comparable_pairs']} 组）")
                progress_html=('<div class="od-scope-note" role="status">'
                               '<span class="tag">已复核条目 <span class="numeric">'
                               + text(counts['reviewed_edits']) + ' / ' + text(counts['total_edits'])
                               + '</span></span><span class="tag">已完整复核版本对 <span class="numeric">'
                               + text(counts['reviewed_pairs']) + ' / ' + text(counts['total_pairs'])
                               + '</span></span><span>' + text(agreement_label) + '</span></div>')
                if counts.get('skipped_rows'):
                    skipped = '；'.join('第' + str(row['line']) + '行：' + row['reason']
                                       for row in counts['skipped_row_reasons'])
                    progress_html += ('<p role="alert">已跳过 ' + text(counts['skipped_rows'])
                                      + ' 条损坏记录：' + text(skipped) + '。原文件未修改。</p>')
                if edit_id is None:
                    return '', '', {}, [], '', '', None, '', '', False, 'missing', counts, progress_html
                v=store.view(edit_id, actor_user_id=actor_id);h=v['human'] or {}
                return (v['snippets']['left'],v['snippets']['right'],v['proposal'],v['program_positions'],
                        h.get('reviewer',''),h.get('reviewer_role',''),h.get('decision'),h.get('human_gold_json',''),
                        h.get('note',''),False,v['revision'],counts,progress_html)

            def save_human(edit_id,name,actual_role,choice,comment,locations,confirm,token,request:gr.Request):
                try:
                    if edit_id is None:
                        raise ValueError('请先选择一条待复核记录。')
                    actor=facade.principal(request)
                    store.save(edit_id,name,actual_role,choice,comment,locations,confirm,token,actor)
                    return load_record(edit_id, request)
                except (ValueError, KeyError) as error:
                    raise gr.Error(str(error)) from None

            def import_batch(content, existing):
                try:
                    loaded = store.parse_batch(content, name=f'导入批次 {len(existing)+1}')
                    if loaded.name in existing:
                        raise ValueError('已有同名批次，请修改清单名称。')
                except (ValueError, csv.Error) as error:
                    raise gr.Error(str(error)) from None
                updated = {**existing, loaded.name: loaded}
                return updated, gr.Dropdown(choices=[ALL_BATCH, *updated], value=loaded.name), (
                    '<p role="status">已导入 ' + text(len(loaded.edit_ids)) + ' 条。</p>')

            def update_queue(batch_name, view_filter, available, previous, request: gr.Request):
                choices, count = store.queue(available.get(batch_name), view_filter, user_id(request))
                new_selection = previous if previous in choices else (choices[0] if choices else None)
                done, total = count['reviewed_edits'], count['total_edits']
                progress_text = text(count['status']) + f' · 已复核 {done} / {total}'
                bar = (f'<progress max="{total}" value="{done}" aria-label="批次复核进度"></progress> ' if total else '')
                if not choices:
                    progress_text += ' · 当前筛选没有记录。'
                return gr.Dropdown(choices=choices, value=new_selection), (
                    '<div role="status">' + bar + progress_text + '</div>'), ''

            def export_batch(batch_name, available, request: gr.Request):
                if not user_id(request):
                    raise gr.Error('请登录后导出标注包。')
                json_data, csv_data = store.export_package(available.get(batch_name))
                payload = base64.b64encode(annotation_zip(json_data, csv_data)).decode('ascii')
                return (f'<a class="btn btn-secondary" data-export="{uuid4().hex}" download="human-review-annotations.zip" '
                        'href="data:application/zip;base64,' + payload + '">下载 JSON 与 CSV</a>')

            outputs=[left,right,proposal,predicted,reviewer,role,decision,gold,note,confirmed,revision,status,progress]
            queue_inputs = [batch, selection, batches, selected]
            queue_outputs = [selected, batch_progress, download]
            page.load(load_record,selected,outputs,queue=False,api_name=False)
            page.load(update_queue,queue_inputs,queue_outputs,queue=False,api_name=False)
            selected.change(load_record,selected,outputs,queue=False,api_name=False)
            refresh.click(load_record,selected,outputs,api_name=False)
            gr.on([batch.input, selection.input], update_queue, queue_inputs, queue_outputs, api_name=False)
            add_batch.click(import_batch, [batch_file, batches], [batches, batch, import_notice], api_name=False).success(
                update_queue, queue_inputs, queue_outputs, api_name=False)
            save.click(save_human,[selected,reviewer,role,decision,note,gold,confirmed,revision],outputs,api_name=False).success(
                update_queue, queue_inputs, queue_outputs, api_name=False)
            export.click(export_batch, [batch, batches], download, api_name=False)
    return page
