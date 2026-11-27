"""已保存 PDF 的页码导航与抽取文本对照。"""
from __future__ import annotations

from html import escape
from urllib.parse import quote, urlencode

from src.ui.advisory import render_original, verified_evidence_span


def page_ranges(rule):
    """页范围必须能覆盖整份抽取文本，并保留原有分页分隔符。"""
    original = rule.get('text')
    pages = rule.get('input_ocr_pages')
    if not isinstance(original, str) or not isinstance(pages, list) or not pages:
        return []
    expected_start = 0
    for number, page in enumerate(pages, 1):
        if not isinstance(page, dict) or type(page.get('page')) is not int or page['page'] != number:
            return []
        start, end = page.get('text_start_offset'), page.get('text_end_offset')
        if (type(start) is not int or type(end) is not int or start != expected_start
                or not start <= end <= len(original)):
            return []
        if number < len(pages) and original[end:end + 2] != '\n\n':
            return []
        expected_start = end + 2
    return pages if end == len(original) else []


def pages_for_span(pages, start, end):
    return [page['page'] for page in pages
            if max(page['text_start_offset'], start) < min(page['text_end_offset'], end)]


def render_pdf_evidence(result, query, path, *, archived=False, separate_navigation=False):
    rule = result.get('rule_result') or {}
    if (rule.get('input_format') or str(result.get('filename', '')).split('.')[-1].lower()) != 'pdf':
        return render_original(result, query)
    pages = page_ranges(rule)
    review_id = result.get('review_id')
    if not pages or not review_id:
        return ('<p class="source-note" data-page-map-unavailable><strong>页码待核</strong> · '
                '这份审查没有可核对的分页记录，以下显示已保存的完整抽取文本。'
                '如需逐页比对，请核对本机原件，或重新上传生成分页记录。</p>' + render_original(result, query))

    evidence = verified_evidence_span(rule, query)
    matches = pages_for_span(pages, *evidence[1:]) if evidence else []
    try:
        requested = int(query.get('pdf_page', ''))
    except (ValueError, TypeError):
        requested = 0
    current = requested if 1 <= requested <= len(pages) else (matches[0] if matches else 1)
    selected = pages[current - 1]

    params = {'review_id': review_id}
    if archived:
        params['tab'] = 'archive'
    if evidence:
        params.update(zip(('clause_index', 'evidence_start', 'evidence_end'), evidence, strict=True))

    def page_href(number):
        return escape(path + '?' + urlencode({**params, 'pdf_page': number}), quote=True)

    link_target = ' target="_blank" rel="noopener"' if separate_navigation else ''
    link_hint = '（新标签页）' if separate_navigation else ''
    nav = ['<nav class="od-source-nav" aria-label="PDF 分页">']
    if current > 1:
        nav.append(f'<a class="btn btn-secondary" href="{page_href(current - 1)}"'
                   f'{link_target or " rel=prev"}>上一页{link_hint}</a>')
    nav.append(f'<span class="tag od-source-count" aria-current="page">第 {current} / {len(pages)} 页</span>')
    if current < len(pages):
        nav.append(f'<a class="btn btn-secondary" href="{page_href(current + 1)}"'
                   f'{link_target or " rel=next"}>下一页{link_hint}</a>')
    nav.append('</nav>')

    focus = ''
    if matches:
        page_numbers = '、'.join(map(str, matches))
        focus = f'<p class="source-note">本次定位在第 {page_numbers} 页的抽取文本中标黄。'
        if current not in matches:
            focus += f' <a href="{page_href(matches[0])}"{link_target}>回到定位页{link_hint}</a>'
        focus += '</p>'
    elif any(key in query for key in ('clause_index', 'evidence_start', 'evidence_end')):
        focus = '<p class="source-note">这条证据的文本位置未能核对，请按页查看原件。</p>'

    label = {'ocr': '本页 OCR 识别文本', 'text_layer': '本页 PDF 文字层'}.get(selected.get('source'), '本页抽取文本')
    if selected.get('structure_lost'):
        message = '本页识别时丢失了表格结构，请在左侧核对行列、金额和日期。'
    elif selected.get('source') == 'ocr':
        message = '请对照左侧原页核对文字、金额、日期与阅读顺序。'
    elif selected.get('source') == 'not_reviewed':
        message = '本页未提取到可审查文字，请直接核对 PDF 原页。'
    else:
        message = '右侧保留审查使用的文字层，排版和顺序可能与原页有差异。'

    endpoint = '/api/review/' + quote(str(review_id), safe='') + f'/original-page/{current}'
    if archived:
        endpoint += '?archived=true'
    endpoint = escape(endpoint, quote=True)
    start, end = selected['text_start_offset'], selected['text_end_offset']
    extracted = (render_original(result, query, text_range=(start, end), label=label)
                 if rule['text'][start:end].strip() else '<p class="od-source-empty">本页没有已保存的抽取文本。</p>')
    return (''.join(nav) + focus + '<div class="od-source-grid">'
            '<section class="od-source-pane" aria-label="PDF 原页"><header><h3>PDF 原页</h3>'
            f'<a href="{endpoint}" target="_blank" rel="noopener">放大原页<span class="sr-only">（新标签页）</span></a></header>'
            f'<img class="od-source-image" data-source-preview src="{endpoint}" alt="合同 PDF 第 {current} 页原页">'
            '<p class="od-source-empty" data-source-preview-error role="status" hidden>原页暂不可预览。'
            f'<a href="{page_href(current)}"{link_target}>重新加载此页{link_hint}</a>，也可以使用本机原 PDF 核对。</p></section>'
            f'<section class="od-source-pane" aria-label="{label}"><header><h3>{label}</h3></header>{extracted}</section>'
            f'</div><p class="source-note od-source-note">{message}</p>')
