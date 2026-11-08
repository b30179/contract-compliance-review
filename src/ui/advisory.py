"""模型建议的纯展示契约：原文定位与浏览器会话内选择，不写业务库。"""
from __future__ import annotations

import hashlib
from html import escape
import json
from urllib.parse import urlencode

from src.services.llm import LLMConfig


ADVISORY_ACTIONS_JS = """
const paint = (card, decision) => {
  card.querySelectorAll('button[data-advisory-action]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.advisoryAction === decision));
  });
  const status = card.querySelector('[data-advisory-decision]');
  if (status) status.textContent = decision === 'adopted' ? '已采纳（仅当前浏览器会话）'
    : decision === 'rejected' ? '不采纳（仅当前浏览器会话）' : '待人工确认';
};
const restore = () => element.querySelectorAll('[data-advisory-id]').forEach(card => {
  try { paint(card, sessionStorage.getItem('contract-advisory:' + card.dataset.advisoryId)); }
  catch (_) { paint(card, null); }
});
element.addEventListener('click', event => {
  const button = event.target.closest('button[data-advisory-action]');
  if (!button || !element.contains(button)) return;
  const card = button.closest('[data-advisory-id]');
  const decision = button.dataset.advisoryAction;
  paint(card, decision);
  try { sessionStorage.setItem('contract-advisory:' + card.dataset.advisoryId, decision); }
  catch (_) { card.querySelector('[data-advisory-decision]').textContent += '；浏览器禁止保存，刷新后不保留'; }
});
watch('value', restore);
restore();
"""

ORIGINAL_POSITION_JS = """
const reveal = () => element.querySelector('[data-evidence-target]')?.scrollIntoView({block: 'center'});
watch('value', reveal);
reveal();
"""


def _integer(value):
    return type(value) is int and value >= 0


def advice_items(result):
    """Offsets are original Unicode [start,end); decisions are deliberately not server records."""
    llm = result.get('llm_result') or {}
    if llm.get('status') != 'success':
        return []
    rule = result.get('rule_result') or {}
    clauses = (rule.get('extraction_result') or {}).get('clauses') or rule.get('clauses') or []
    original = rule.get('text') or ''
    review_id = str(result.get('review_id') or '')
    items = []
    for suggestion in llm.get('suggestions') or []:
        index, evidence = suggestion.get('clause_index'), suggestion.get('evidence')
        if not _integer(index) or index >= len(clauses) or not isinstance(evidence, str) or not evidence:
            continue
        clause = clauses[index]
        fragment, offset = clause.get('text', ''), clause.get('start_offset')
        found = fragment.find(evidence)
        if found < 0:
            continue
        located = (_integer(offset) and original[offset:offset + len(fragment)] == fragment and bool(review_id))
        start = offset + found if located else None
        end = start + len(evidence) if located else None
        identity = hashlib.sha256(json.dumps([review_id, index, evidence, suggestion.get('opinion')],
                                             ensure_ascii=False).encode()).hexdigest()[:24]
        query = {'review_id': review_id, 'clause_index': index, 'evidence_start': start, 'evidence_end': end}
        items.append({'id': review_id + ':' + identity, 'clause_index': index,
                      'opinion': str(suggestion.get('opinion') or '待人工复核'), 'evidence': evidence,
                      'suggested_type': str(suggestion.get('suggested_type') or '未建议'),
                      'risk_level': str(suggestion.get('risk_level') or '未判定'),
                      'law_record_ids': list(suggestion.get('law_record_ids') or []),
                      'evidence_start': start, 'evidence_end': end,
                      'source_href': '/ui/03-review/?' + urlencode(query) if located else None,
                      'confirmation': '待人工确认', 'decision': None,
                      'decision_storage': 'browser_session_only', 'persisted': False})
    return items


def render_advisory(result, *, config=None):
    config = config or LLMConfig.from_environment(read_key=False)
    status = ('未启用（作者未开启）' if not config.enabled else
              '尚未获得独立授权，未调用模型' if not config.approved else '当前配置已授权；本次结果以实际调用记录为准')
    parts = ['<section class="od-scope-note" aria-label="LLM辅助建议状态"><strong>' + escape(status)
             + '</strong><p>模型建议独立于规则分数，均待人工确认；以下若有建议，来自所选审查存档。</p></section>']
    items = advice_items(result)
    if not items:
        return ''.join(parts) + '<p class="source-note">本次未返回可展示的模型建议。</p>'
    parts.append('<p class="source-note">“已采纳／不采纳”仅保存于当前浏览器会话，未写入业务库或人工金标准。</p>')
    for item in items:
        parts += ['<article class="od-panel" data-advisory-id="' + escape(item['id'], quote=True) + '">',
                  '<h3>条款 ' + str(item['clause_index'] + 1) + ' · ' + escape(item['suggested_type']) + '</h3>',
                  '<p><span class="tag">待人工确认</span> 建议等级：' + escape(item['risk_level']) + '</p>',
                  '<p><strong>复核结论／建议：</strong>' + escape(item['opinion']) + '</p>',
                  '<p><strong>证据原文片段：</strong></p><blockquote>' + escape(item['evidence']) + '</blockquote>']
        if item['source_href']:
            parts.append('<a class="btn" data-advisory-source href="' + escape(item['source_href'], quote=True)
                         + '">跳回原文位置</a>')
        else:
            parts.append('<p class="source-note">原文偏移尚未核验，未提供定位链接。</p>')
        parts += ['<p class="source-note">候选法条ID：' + escape('；'.join(map(str, item['law_record_ids'])) or '未引用') + '</p>',
                  '<div class="od-toolbar"><button type="button" class="btn" data-advisory-action="adopted" aria-pressed="false">已采纳</button>'
                  '<button type="button" class="btn" data-advisory-action="rejected" aria-pressed="false">不采纳</button></div>',
                  '<p role="status" data-advisory-decision>待人工确认</p></article>']
    return ''.join(parts)


def render_original(result, query):
    rule = result.get('rule_result') or {}
    original = str(rule.get('text') or '')
    clauses = (rule.get('extraction_result') or {}).get('clauses') or rule.get('clauses') or []
    highlighted = False
    try:
        index, start, end = (int(query[name]) for name in ('clause_index', 'evidence_start', 'evidence_end'))
        clause = clauses[index] if index >= 0 else {}
        clause_start, clause_end = clause['start_offset'], clause['end_offset']
        highlighted = (0 <= clause_start <= start < end <= clause_end <= len(original)
                       and original[clause_start:clause_end] == clause.get('text'))
    except (KeyError, ValueError, TypeError, IndexError):
        pass
    content = (escape(original[:start]) + '<mark data-evidence-target tabindex="-1">' + escape(original[start:end])
               + '</mark>' + escape(original[end:])) if highlighted else escape(original)
    return '<pre class="document-scroll" tabindex="0" aria-label="合同原文">' + content + '</pre>'
