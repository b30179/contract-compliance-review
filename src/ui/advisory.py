"""模型建议呈现：原文定位、会话预览及经服务端核验的文件台账。"""
from __future__ import annotations

from html import escape
from urllib.parse import quote

from src.services.llm import LLMConfig
from src.services.human_review import advisory_items


ADVISORY_ACTIONS_JS = """
const paint = (card, decision, persisted = false) => {
  card.querySelectorAll('button[data-advisory-action]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.advisoryAction === decision));
  });
  const status = card.querySelector('[data-advisory-decision]');
  if (!status) return;
  if (persisted && decision) {
    status.textContent = (decision === 'adopted' ? '模型建议已采纳' : '模型建议不采纳') + '（已入采纳台账；不等于人工已复核）';
  } else {
    status.textContent = decision === 'adopted' ? '已采纳（仅当前浏览器会话）'
      : decision === 'rejected' ? '不采纳（仅当前浏览器会话）' : '待人工确认';
  }
};
const paintHistory = (history) => {
  const body = element.querySelector('[data-adoption-rows]');
  if (!body) return;
  body.replaceChildren();
  const records = history.records || [];
  for (const row of [...records].reverse()) {
    const tr = document.createElement('tr');
    const values = [row.recorded_at_utc, String(row.clause_index + 1),
      row.decision === 'adopted' ? '模型建议已采纳' : '模型建议不采纳', row.model,
      row.operator_id.slice(0, 12) + '（脱敏账户标识）', row.suggestion_summary, row.evidence,
      String(row.source_start) + '–' + String(row.source_end)];
    for (const value of values) { const td = document.createElement('td'); td.textContent = value; tr.append(td); }
    body.append(tr);
  }
  if (!records.length) {
    const tr = document.createElement('tr'); const td = document.createElement('td');
    td.colSpan = 8; td.textContent = '暂无已入台账的建议动作。'; tr.append(td); body.append(tr);
  }
  const status = element.querySelector('[data-adoption-history-status]');
  if (status) status.textContent = (history.message || '') + ((history.skipped_rows || []).length
    ? ' 已跳过 ' + history.skipped_rows.length + ' 条损坏行，原文件保留。' : '');
  element.querySelectorAll('[data-advisory-persist-url]').forEach(card => {
    const latest = [...records].reverse().find(row => row.suggestion_id === card.dataset.advisoryId);
    card.dataset.ledgerDecision = latest?.decision || '';
    paint(card, latest?.decision, Boolean(latest));
  });
};
const restore = () => element.querySelectorAll('[data-advisory-id]').forEach(card => {
  if (card.dataset.advisoryPersistUrl) {
    paint(card, card.dataset.ledgerDecision, Boolean(card.dataset.ledgerDecision)); return;
  }
  try { paint(card, sessionStorage.getItem('contract-advisory:' + card.dataset.advisoryId)); }
  catch (_) { paint(card, null); }
});
element.addEventListener('click', async event => {
  const refresh = event.target.closest('button[data-adoption-refresh]');
  if (refresh && element.contains(refresh)) {
    try {
      const response = await fetch(refresh.dataset.adoptionRefresh, {credentials: 'same-origin'});
      if (!response.ok) throw new Error();
      paintHistory(await response.json());
    } catch (_) {
      element.querySelector('[data-adoption-history-status]').textContent = '台账暂不可读，请重新登录或稍后刷新；未改任何记录。';
    }
    return;
  }
  const button = event.target.closest('button[data-advisory-action]');
  if (!button || !element.contains(button)) return;
  const card = button.closest('[data-advisory-id]');
  const decision = button.dataset.advisoryAction;
  if (card.dataset.advisoryPersistUrl) {
    const controls = card.querySelectorAll('button[data-advisory-action]');
    controls.forEach(control => { control.disabled = true; });
    try {
      const response = await fetch(card.dataset.advisoryPersistUrl, {
        method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({suggestion_id: card.dataset.advisoryId, decision})
      });
      const payload = await response.json();
      if (!response.ok || !payload.record || !payload.history) throw new Error();
      paintHistory(payload.history);
    } catch (_) {
      card.querySelector('[data-advisory-decision]').textContent = '保存失败或结果未确认，请刷新台账核对；本次选择未标记为已入台账。';
    } finally { controls.forEach(control => { control.disabled = false; }); }
    return;
  }
  paint(card, decision);
  try { sessionStorage.setItem('contract-advisory:' + card.dataset.advisoryId, decision); }
  catch (_) { card.querySelector('[data-advisory-decision]').textContent += '；浏览器禁止保存，刷新后不保留'; }
});
watch('value', restore);
restore();
"""

ORIGINAL_POSITION_JS = """
const reveal = () => element.querySelector('[data-evidence-target]')?.scrollIntoView({block: 'center'});
const showPreviewError = (image) => {
  if (!image.matches('[data-source-preview]')) return;
  image.hidden = true;
  image.closest('.od-source-pane').querySelector('[data-source-preview-error]').hidden = false;
};
element.addEventListener('error', event => showPreviewError(event.target), true);
const update = () => {
  const image = element.querySelector('[data-source-preview]');
  if (image?.complete && !image.naturalWidth) showPreviewError(image);
  reveal();
};
watch('value', update);
update();
"""


def advice_items(result, *, persistent=False):
    return advisory_items(result, persistent=persistent)

def render_adoption_history(history, review_id):
    history = history or {'records': [], 'message': '未读取建议采纳台账。', 'revision': 'not_loaded'}
    parts = ['<section class="od-panel" aria-label="建议采纳台账"><h3>建议采纳台账（独立于人工金标准）</h3>',
             '<p class="source-note" data-adoption-history-status>' + escape(history.get('message', ''))
             + (' 已跳过 ' + str(len(history['skipped_rows'])) + ' 条损坏行，原文件保留。'
                if history.get('skipped_rows') else '') + '</p>']
    if review_id and history.get('revision') not in {'login_required', 'not_loaded'}:
        endpoint = '/api/review/' + quote(str(review_id), safe='') + '/adoptions'
        parts += ['<div class="od-toolbar"><button type="button" class="btn" data-adoption-refresh="'
                  + escape(endpoint, quote=True) + '">刷新采纳台账</button></div>']
    parts.append('<div class="data-table-wrap"><table class="data-table"><thead><tr>'
                 + ''.join('<th scope="col">' + label + '</th>' for label in
                           ('记录时间', '条款', '建议动作', '实际模型', '操作账户', '建议摘要', '脱敏证据', '原文偏移'))
                 + '</tr></thead><tbody data-adoption-rows>')
    rows = history.get('records') or []
    for row in reversed(rows):
        values = (row['recorded_at_utc'], str(row['clause_index'] + 1),
                  '模型建议已采纳' if row['decision'] == 'adopted' else '模型建议不采纳', row['model'],
                  row['operator_id'][:12] + '（脱敏账户标识）', row['suggestion_summary'], row['evidence'],
                  str(row['source_start']) + '–' + str(row['source_end']))
        parts.append('<tr>' + ''.join('<td>' + escape(value) + '</td>' for value in values) + '</tr>')
    if not rows:
        parts.append('<tr><td colspan="8">暂无已入台账的建议动作。</td></tr>')
    parts.append('</tbody></table></div></section>')
    return ''.join(parts)


def render_advisory(result, *, config=None, history=None, collapsed: bool = False):
    config = config or LLMConfig.from_environment(read_key=False)
    llm_ma = result.get("llm_multi_agent") if isinstance(result, dict) else None
    has_active_ma = isinstance(llm_ma, dict) and llm_ma.get("status") in {"success", "partial"}
    status = ('当前配置已授权；本次结果以实际调用记录为准' if config.approved else
              '当前由大模型多 Agent 运行时驱动（已通过规则/RAG 护栏校验，待人工确认）' if has_active_ma else
              '未启用（作者未开启）' if not config.enabled else
              '尚未获得独立授权，未调用模型')
    parts = ['<section class="od-scope-note" aria-label="LLM辅助建议状态"><strong>' + escape(status)
             + '</strong><p>模型建议独立于规则分数，均待人工确认；以下若有建议，来自所选审查存档。</p></section>']
    persistent = ((has_active_ma or (config.enabled and config.approved and config.approval_problem() is None))
                  and history is not None and history.get('revision') not in {'login_required', 'unavailable'})
    items = advice_items(result, persistent=persistent)
    if not items:
        return ''.join(parts) + '<p class="source-note">本次未返回可展示的模型建议。</p>' + render_adoption_history(history, result.get('review_id'))
    parts.append('<p class="source-note">“已采纳／不采纳”'
                 + ('经服务端核验后保存至建议采纳台账' if persistent else '仅保存于当前浏览器会话，LLM未启用或未登录时不写台账')
                 + '，未写入业务库或人工金标准；采纳动作不等于人工已复核。</p>')
    for item in items:
        previous = next((row for row in reversed((history or {}).get('records') or [])
                         if row['suggestion_id'] == item['id']), None)
        persistence = (' data-advisory-persist-url="/api/review/' + quote(str(result['review_id']), safe='')
                       + '/adoptions" data-ledger-decision="' + (previous['decision'] if previous else '') + '"') if persistent else ''
        parts += ['<article class="od-panel" data-advisory-id="' + escape(item['id'], quote=True) + '"' + persistence + '>',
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
    body = ''.join(parts) + render_adoption_history(history, result.get('review_id'))
    if collapsed:
        return (
            '<details class="od-legacy-advisory">'
            f'<summary>展开逐条采纳勾选与采纳台账（共 {len(items)} 条）</summary>'
            f'<div class="od-legacy-advisory-body">{body}</div>'
            '</details>'
        )
    return body


def verified_evidence_span(rule, query):
    """仅接受落在已保存条款内、且能与抽取全文逐字对应的范围。"""
    original = str(rule.get('text') or '')
    clauses = (rule.get('extraction_result') or {}).get('clauses') or rule.get('clauses') or []
    try:
        index, start, end = (int(query[name]) for name in ('clause_index', 'evidence_start', 'evidence_end'))
        if index < 0:
            return None
        clause = clauses[index]
        clause_start, clause_end = clause['start_offset'], clause['end_offset']
        if (0 <= clause_start <= start < end <= clause_end <= len(original)
                and original[clause_start:clause_end] == clause.get('text')):
            return index, start, end
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None
    return None


def render_original(result, query, *, text_range=None, label='合同原文'):
    rule = result.get('rule_result') or {}
    original = str(rule.get('text') or '')
    left, right = text_range if text_range is not None else (0, len(original))
    content = escape(original[left:right])
    evidence = verified_evidence_span(rule, query)
    if evidence:
        _, start, end = evidence
        start, end = max(left, start), min(right, end)
        if start < end:
            content = (escape(original[left:start]) + '<mark data-evidence-target tabindex="-1">'
                       + escape(original[start:end]) + '</mark>' + escape(original[end:right]))
    return '<pre class="document-scroll" tabindex="0" aria-label="' + escape(label, quote=True) + '">' + content + '</pre>'


def render_source_risk_overlay_html(result: dict | None) -> str:
    """在 03-review 原文页展示「规则风险命中 + 大模型语义风险」双层协同视图及跳转链接。"""
    from urllib.parse import urlencode

    if not isinstance(result, dict) or not result.get("review_id"):
        return '<div class="od-dual-layer"><p class="source-note">当前尚未加载合同审查记录，请先上传审查或从资料库选择合同。</p></div>'

    rid = str(result["review_id"])
    rule = result.get("rule_result") or {}
    original = str(rule.get("text") or "")
    clauses = (rule.get("extraction_result") or {}).get("clauses") or rule.get("clauses") or []
    comp_findings = ((rule.get("compliance_result") or {}).get("findings")) or []
    llm_ma = result.get("llm_multi_agent") if isinstance(result.get("llm_multi_agent"), dict) else {}
    semantic_findings = [
        sf for sf in (llm_ma.get("semantic_findings") or [])
        if isinstance(sf, dict) and not sf.get("guardrail_rejected")
    ]

    def _clause_locate_url(c_idx: Any, excerpt: str) -> str:
        if type(c_idx) is int and 0 <= c_idx < len(clauses):
            clause = clauses[c_idx]
            cs, ce = clause.get("start_offset"), clause.get("end_offset")
            ctext = str(clause.get("text") or "")
            if (type(cs) is int and type(ce) is int and 0 <= cs < ce <= len(original)
                    and original[cs:ce] == ctext):
                rel = ctext.find(excerpt) if excerpt else -1
                es = cs + rel if rel >= 0 else cs
                ee = es + len(excerpt) if rel >= 0 and excerpt else ce
                if cs <= es < ee <= ce:
                    return "/ui/03-review/?" + urlencode({
                        "review_id": rid,
                        "clause_index": c_idx,
                        "evidence_start": es,
                        "evidence_end": ee,
                    })
        return "/ui/03-review/?" + urlencode({"review_id": rid})

    cards: list[str] = []
    for f in comp_findings:
        if not isinstance(f, dict) or f.get("risk_level") not in {"高", "中", "低"}:
            continue
        c_idx = f.get("clause_index")
        excerpt = str(f.get("text") or "")
        rule_ids = "、".join(
            str(r.get("rule_id") or "")
            for r in (f.get("matched_rules") or [])
            if isinstance(r, dict) and r.get("rule_id")
        )
        loc_href = _clause_locate_url(c_idx, excerpt)
        qa_params = {"review_id": rid, "tab": "qa"}
        if type(c_idx) is int and c_idx >= 0:
            qa_params["clause"] = str(c_idx)
        qa_href = "/ui/05-report/?" + urlencode(qa_params)
        rev_href = "/ui/05-report/?" + urlencode({"review_id": rid, "tab": "finding-review"})
        clause_title = f"第 {c_idx + 1} 条" if type(c_idx) is int and c_idx >= 0 else "条款"
        cards.append(
            '<article class="od-dual-card is-rule">'
            '<div class="od-dual-card-head">'
            f'<span class="od-dual-tag is-rule">规则命中 · {escape(str(f.get("risk_level") or ""))}级</span>'
            f'<strong>{escape(clause_title)} · {escape(str(f.get("clause_type") or "一般条款"))}</strong>'
            '</div>'
            + (f'<p class="od-qa-meta">命中规则：{escape(rule_ids)}</p>' if rule_ids else "")
            + f'<blockquote>{escape(excerpt[:150] + ("…" if len(excerpt) > 150 else ""))}</blockquote>'
            '<div class="od-actions">'
            f'<a class="btn btn-secondary" href="{escape(loc_href, quote=True)}">定位原文</a>'
            f'<a class="btn btn-secondary" href="{escape(qa_href, quote=True)}">追问此条款</a>'
            f'<a class="btn btn-secondary" href="{escape(rev_href, quote=True)}">前往人工复核</a>'
            '</div></article>'
        )

    for sf in semantic_findings:
        c_idx = sf.get("clause_index")
        excerpt = str(sf.get("evidence") or "")
        loc_href = _clause_locate_url(c_idx, excerpt)
        qa_params = {"review_id": rid, "tab": "qa"}
        if type(c_idx) is int and c_idx >= 0:
            qa_params["clause"] = str(c_idx)
        qa_href = "/ui/05-report/?" + urlencode(qa_params)
        rev_href = "/ui/05-report/?" + urlencode({"review_id": rid, "tab": "finding-review"})
        clause_title = f"第 {c_idx + 1} 条" if type(c_idx) is int and c_idx >= 0 else "条款"
        cards.append(
            '<article class="od-dual-card is-llm">'
            '<div class="od-dual-card-head">'
            f'<span class="od-dual-tag is-llm">大模型语义风险 · {escape(str(sf.get("risk_level") or "中"))}级</span>'
            f'<strong>{escape(clause_title)} · {escape(str(sf.get("risk_title") or sf.get("category") or "隐蔽风险"))}</strong>'
            '</div>'
            + (f'<blockquote>{escape(excerpt[:150] + ("…" if len(excerpt) > 150 else ""))}</blockquote>' if excerpt else "")
            + f'<p class="od-qa-tip">{escape(str(sf.get("analysis") or "")[:160])}</p>'
            '<div class="od-actions">'
            f'<a class="btn btn-secondary" href="{escape(loc_href, quote=True)}">定位原文</a>'
            f'<a class="btn btn-secondary" href="{escape(qa_href, quote=True)}">追问此条款</a>'
            f'<a class="btn btn-secondary" href="{escape(rev_href, quote=True)}">前往人工复核</a>'
            '</div></article>'
        )

    rag_policy = str(result.get("rag_policy") or "default")
    policy_badge = "已启用主题门控重排（topic_calibrated）" if rag_policy == "topic_calibrated" else "标准法规检索"
    if not cards:
        return (
            '<div class="od-dual-layer">'
            f'<p class="source-note">检索策略：{escape(policy_badge)} · 暂未发现风险信号或语义风险；未判定条款仍需人工核对。</p>'
            '</div>'
        )
    return (
        '<div class="od-dual-layer">'
        f'<p class="source-note">双层风险协同定位（检索策略：{escape(policy_badge)}）：规则信号 {sum(1 for f in comp_findings if isinstance(f, dict) and f.get("risk_level") in {"高", "中", "低"})} 条 · 大模型语义风险 {len(semantic_findings)} 条。点击按钮可直接标黄定位原文或跳转报告页追问/复核。</p>'
        f'<div class="od-dual-layer-grid">{"".join(cards)}</div>'
        '</div>'
    )

