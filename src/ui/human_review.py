"""Opt-in tenth workspace page; no default answer and no writes on load."""
import json
import gradio as gr
from src.ui.layout import design_shell
from src.services.human_review import HumanReviewStore


def build_human_review_page(facade, store=None):
    store=store or HumanReviewStore()
    with gr.Blocks(title='人工复核工作台',analytics_enabled=False) as page:
        with design_shell('human-review','人工复核工作台','请本人核对差异并录入标签；未复核条目不计入人工评测。'):
            gr.Markdown('登录后才能保存。行号为零起点、区间为左闭右开。三选一保留您的判断；定位指标只使用您录入的范围，不从三选一推测位置。')
            selected=gr.Dropdown(choices=list(store.edits),value=next(iter(store.edits)),label='评测编辑ID')
            with gr.Row():
                left=gr.Textbox(label='原文片段（带行号）',lines=9,interactive=False)
                right=gr.Textbox(label='修改后片段（带行号）',lines=9,interactive=False)
            proposal=gr.JSON(label='预期差异类型/范围（程序台账，非人工标签）')
            predicted=gr.JSON(label='程序判定位置（本组全部差异块）')
            with gr.Row():
                reviewer=gr.Textbox(label='复核者姓名或代号',value='')
                role=gr.Textbox(label='实际复核角色',value='')
            decision=gr.Radio(choices=['对','错','边界差异'],value=None,label='本人的人工判定')
            gold=gr.Textbox(label='本人确认的差异范围JSON数组（必填，可用[]明确无差异）',lines=4,value='')
            gr.Markdown('数组字段：change、left_start、left_end、right_start、right_end。请逐处人工输入；范围不由页面自动填入。')
            note=gr.Textbox(label='人工备注',value='')
            confirmed=gr.Checkbox(label='我已亲自核对原文、修改文本和范围，确认提交本人标签',value=False)
            with gr.Row():
                refresh=gr.Button('读取／刷新本条')
                save=gr.Button('保存本人人工判定',variant='primary')
            status=gr.JSON(label='实际复核进度与人工范围指标')
            revision=gr.State('missing')

            def load_record(edit_id):
                v=store.view(edit_id);h=v['human'] or {}
                return (v['snippets']['left'],v['snippets']['right'],v['proposal'],v['program_positions'],
                        h.get('reviewer',''),h.get('reviewer_role',''),h.get('decision'),h.get('human_gold_json',''),
                        h.get('note',''),False,v['revision'],store.summary())

            def save_human(edit_id,name,actual_role,choice,comment,locations,confirm,token,request:gr.Request):
                try:
                    actor=facade.principal(request)
                    store.save(edit_id,name,actual_role,choice,comment,locations,confirm,token,actor)
                    return load_record(edit_id)
                except (ValueError,KeyError,json.JSONDecodeError) as error: raise gr.Error(str(error)) from None

            outputs=[left,right,proposal,predicted,reviewer,role,decision,gold,note,confirmed,revision,status]
            page.load(load_record,selected,outputs,api_name=False)
            selected.change(load_record,selected,outputs,api_name=False)
            refresh.click(load_record,selected,outputs,api_name=False)
            save.click(save_human,[selected,reviewer,role,decision,note,gold,confirmed,revision],outputs,api_name=False)
    return page
