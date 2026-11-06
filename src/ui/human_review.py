"""Opt-in tenth workspace page; no default answer and no writes on load."""
import json
import gradio as gr
from src.ui.layout import design_shell
from src.services.human_review import HumanReviewStore
from src.ui.workspace import text


def build_human_review_page(facade, store=None):
    store=store or HumanReviewStore()
    with gr.Blocks(title='人工复核工作台',analytics_enabled=False,fill_width=True) as page:
        with design_shell('human-review','人工复核工作台','核对评测语料中的版本差异，记录本人判定。未复核条目不计入人工评测。'):
            progress=gr.HTML(elem_classes='od-html')
            with gr.Column(elem_classes='od-panel'):
                gr.Markdown('## 核对两侧原文')
                with gr.Row(elem_classes='od-form-toolbar'):
                    selected=gr.Dropdown(choices=list(store.edits),value=next(iter(store.edits)),label='评测编辑 ID')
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

            def load_record(edit_id):
                v=store.view(edit_id);h=v['human'] or {}
                counts=store.summary()
                progress_html=('<div class="od-scope-note" role="status">'
                               '<span class="tag">已复核条目 <span class="numeric">'
                               + text(counts['reviewed_edits']) + ' / ' + text(counts['total_edits'])
                               + '</span></span><span class="tag">已完整复核版本对 <span class="numeric">'
                               + text(counts['reviewed_pairs']) + ' / ' + text(counts['total_pairs']) + '</span></span></div>')
                return (v['snippets']['left'],v['snippets']['right'],v['proposal'],v['program_positions'],
                        h.get('reviewer',''),h.get('reviewer_role',''),h.get('decision'),h.get('human_gold_json',''),
                        h.get('note',''),False,v['revision'],counts,progress_html)

            def save_human(edit_id,name,actual_role,choice,comment,locations,confirm,token,request:gr.Request):
                try:
                    actor=facade.principal(request)
                    store.save(edit_id,name,actual_role,choice,comment,locations,confirm,token,actor)
                    return load_record(edit_id)
                except (ValueError,KeyError,json.JSONDecodeError) as error: raise gr.Error(str(error)) from None

            outputs=[left,right,proposal,predicted,reviewer,role,decision,gold,note,confirmed,revision,status,progress]
            page.load(load_record,selected,outputs,api_name=False)
            selected.change(load_record,selected,outputs,api_name=False)
            refresh.click(load_record,selected,outputs,api_name=False)
            save.click(save_human,[selected,reviewer,role,decision,note,gold,confirmed,revision],outputs,api_name=False)
    return page
