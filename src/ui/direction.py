"""Candidate-bound direction views, kept separate from the existing report."""
from html import escape


def panel(value):
    if not value:
        return '<p>尚未读取候选条文的方向标注。</p>'
    items = value.get('items') or []
    head = ('<p><strong>方向标注需人工核对。</strong> 三字段只说明相对承担主体的效果；'
            '没有依据时保留不确定，不以中性代替缺失。</p>')
    unknown = sum(all(row.get(key) == '不确定' for key in ('obligor', 'direction', 'condition')) for row in items)
    head += '<p>候选对 ' + str(len(items)) + ' · 全部不确定 ' + str(unknown) + '</p>'
    if value.get('uncovered_clauses'):
        head += '<p>没有候选、尚未覆盖的条款：' + '、'.join(str(r['clause_index'] + 1) for r in value['uncovered_clauses']) + '。</p>'
    if not items:
        return head + '<p>当前没有可标注的候选条文。</p>'
    output = [head]
    for row in items:
        def text(key):return escape(str(row.get(key) or '—'))
        output.append('<article class="od-panel"><h3>条款 ' + str(row['clause_index'] + 1)
            + ' · 候选 ' + text('law_title') + ' ' + text('article_number') + '</h3>'
            + '<dl><dt>承担主体</dt><dd>' + text('obligor') + '</dd><dt>相对效果</dt><dd>' + text('direction')
            + '</dd><dt>条件</dt><dd>' + text('condition') + '</dd></dl>'
            + ('<blockquote>' + text('evidence') + '</blockquote>' if row.get('evidence') else '<p>尚无可复核的方向原文依据。</p>')
            + '</article>')
    return ''.join(output)


def offline_html(value):
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">'
            '<title>候选条文方向标注</title><style>body{font:16px/1.65 system-ui;color:#142443;background:#f2f5f9;'
            'margin:0}main{max-width:960px;margin:auto;padding:28px}.od-panel{background:white;border:1px solid #d6dfec;'
            'border-radius:10px;padding:20px;margin:16px 0}h1{color:#1e3a8a}dt{font-weight:bold}blockquote{white-space:pre-wrap}</style>'
            '</head><body><main><h1>候选条文方向标注</h1>' + panel(value) + '</main></body></html>')
