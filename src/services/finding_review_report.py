"""以保存的条款和人工意见生成只读复核清单。"""
from html import escape


CHECKLIST_CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"


def review_progress(rows):
    reviewed = sum(item['status'] == 'reviewed' for item in rows)
    return (f'<p class="od-finding-progress" role="status"><strong>人工复核</strong> '
            f'<span class="tag">已复核 {reviewed} / {len(rows)} 项</span> '
            f'<span>待复核 {len(rows) - reviewed} 项</span></p>')


def render_review_items(rows, *, include_pending=False, evidence_link=None):
    cards = []
    for item in rows:
        reviewed = item['status'] == 'reviewed'
        if not reviewed and not include_pending:
            continue
        origin = '规则信号' if item['origin'] == 'rule' else '模型建议'
        status = '已复核' if reviewed else '待复核'
        note = ('<h4>人工意见</h4><p class="od-review-note">' + escape(item['note']) + '</p>'
                if reviewed else '<p class="source-note">暂无人工意见。</p>')
        stamp = escape(item['reviewed_at_utc'] or '')
        if stamp:
            note += f'<p class="source-note">最近保存时间（UTC） <time>{stamp}</time></p>'
        href = evidence_link(item) if evidence_link else None
        source = ('<details><summary>查看保存的证据节选</summary><blockquote class="od-review-note">'
                  + escape(item['text']) + '</blockquote></details>') if item['text'] else ''
        if href:
            source += '<p><a href="' + escape(href, quote=True) + '">定位原文证据</a></p>'
        cards.append(f'<article class="od-saved-review"><h3>条款 {item["clause_index"] + 1} · '
                     f'{escape(item["clause_type"])}</h3><p class="source-note">{origin} · {status} · '
                     f'记录编号 {item["finding_id"]}</p>{note}{source}</article>')
    empty = '<p class="source-note">暂无已保存的人工复核意见。</p>' if rows else '<p class="source-note">本次审查没有可复核项。</p>'
    return review_progress(rows) + ('<div class="od-saved-reviews">' + ''.join(cards) + '</div>' if cards else empty)


def render_review_checklist(snapshot, rows, *, archived):
    title = escape(str(snapshot.get('filename') or '文件名未记录'))
    review_id = escape(str(snapshot['review_id']))
    source_hash = escape(str(snapshot.get('input_sha256') or '未记录'))
    state = '归档审查' if archived else '在用审查'
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CHECKLIST_CSP}">
<title>人工复核清单 · {title}</title><style>
  body {{ margin: 0; color: #162236; background: #f4f6fa; font: 16px/1.65 system-ui, "Microsoft YaHei", sans-serif; }}
  main {{ max-width: 960px; margin: auto; padding: 26px; }}
  h1 {{ color: #1e3a8a; }} h2, h3, h4, p {{ margin: 0 0 .55rem; }}
  .source-note {{ color: #45546a; }} .tag {{ margin: 0 .5em; }}
  .od-saved-reviews {{ display: grid; gap: 12px; }}
  .od-saved-review {{ padding: 16px; background: white; border: 1px solid #c8d3e2; border-radius: 8px; }}
  .od-review-note {{ white-space: pre-wrap; overflow-wrap: anywhere; }}
  dd {{ margin: 0 0 .5rem; overflow-wrap: anywhere; }}
  @media print {{ body {{ background: white; }} .od-saved-review {{ break-inside: avoid; }} }}
</style></head><body><main><h1>人工复核清单</h1><h2>{title}</h2>
<p class="source-note">{state}。已复核表示人工意见已保存。规则判定请查看该次审查报告。</p>
<dl><dt>审查标识</dt><dd>{review_id}</dd><dt>输入文件 SHA-256</dt><dd>{source_hash}</dd></dl>
{render_review_items(rows, include_pending=True)}</main></body></html>'''
