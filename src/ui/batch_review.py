"""A native package form inside Gradio; keeps the single-file upload cap intact."""
import gradio as gr

PACKAGE_HTML = '''<section class="od-panel" aria-label="合同包批量审查">
<h2>合同包 · 正文、附件与补充协议</h2>
<p>支持多份文字型 PDF、DOCX 或单个 ZIP 混包；最多20件、合计200页，单件仍限5 MiB／100页。TXT 等其余格式请走单件入口。批量不调用OCR；图片型PDF须单独开启 OCR 审查。</p>
<label>① 选择合同包 <input data-batch-files type="file" multiple accept=".pdf,.docx,.zip" aria-label="选择多份PDF、DOCX或一个ZIP"></label>
<div class="od-batch-options" style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:8px 0 10px;">
  <label style="display:flex;align-items:center;gap:6px;">审查立场
    <select data-batch-stance aria-label="合同包批量审查立场">
      <option value="neutral" selected>中立审校</option>
      <option value="party_a">我方为甲方</option>
      <option value="party_b">我方为乙方</option>
    </select>
  </label>
  <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
    <input type="checkbox" data-batch-rag-calibrate> 开启 RAG 主题校准重排（regs + 场景定向）
  </label>
</div>
<div class="od-actions"><button type="button" class="btn btn-secondary" data-batch-inspect>② 读取清单与角色</button>
<button type="button" class="btn btn-primary" data-batch-start disabled>③ 按表中角色开始离线审查</button>
<button type="button" class="btn btn-primary" data-batch-export-zip hidden>下载合同包交付汇总包（.zip）</button></div>
<p data-batch-status role="status" aria-live="polite">尚未提交。角色可人工修改；系统推断表示由文件名与页数自动识别，请核对主合同。</p>
<div class="od-table-wrap" data-batch-manifest></div><div class="od-actions" data-batch-links></div>
<div class="od-batch-conflict-bar" data-batch-conflict-bar hidden>
  <label>跨文档深审立场
    <select data-batch-conflict-stance aria-label="跨文档深审谈判立场">
      <option value="neutral" selected>中立审校（核查条款打架与口径矛盾）</option>
      <option value="party_a">我方为甲方（重点核对供方减责或价款变化）</option>
      <option value="party_b">我方为乙方（重点核对加码义务或付款苛刻条件）</option>
    </select>
  </label>
  <p>此操作会将本合同包已审查文件的正文片段、文件角色和立场发送至已配置的云模型。</p>
  <label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:6px 0;">
    <input type="checkbox" data-batch-conflict-confirm> 确认本次将本合同包已审查文件的正文片段、文件角色与立场发送至已配置的云模型
  </label>
  <button type="button" class="btn btn-primary" data-batch-conflict-btn>④ 发送至云端核对跨文件冲突</button>
</div>
<div data-batch-conflict-result></div>
<a data-batch-download class="btn btn-secondary" hidden download="contract-package.md">下载本合同包合并报告</a>
<details data-batch-report-box hidden><summary>查看合并报告（含失败项）</summary><pre data-batch-report style="white-space:pre-wrap;overflow-wrap:anywhere"></pre></details>
</section>'''

PACKAGE_JS = '''
const input = element.querySelector('[data-batch-files]');
const inspect = element.querySelector('[data-batch-inspect]');
const start = element.querySelector('[data-batch-start]');
const exportZipBtn = element.querySelector('[data-batch-export-zip]');
const batchStance = element.querySelector('[data-batch-stance]');
const batchRagCalibrate = element.querySelector('[data-batch-rag-calibrate]');
const status = element.querySelector('[data-batch-status]');
const manifest = element.querySelector('[data-batch-manifest]');
const links = element.querySelector('[data-batch-links]');
const conflictBar = element.querySelector('[data-batch-conflict-bar]');
const conflictStance = element.querySelector('[data-batch-conflict-stance]');
const conflictConfirm = element.querySelector('[data-batch-conflict-confirm]');
const conflictBtn = element.querySelector('[data-batch-conflict-btn]');
const conflictResult = element.querySelector('[data-batch-conflict-result]');
const download = element.querySelector('[data-batch-download]');
const reportBox = element.querySelector('[data-batch-report-box]');
const ROLE_LABELS = { primary: '主合同', attachment: '附件', supplement: '补充协议' };
let prepared = [];
let lastCompleted = [];
let lastBatchOverview = null;
let lastConflictData = null;
function reset() {
  prepared = []; lastCompleted = []; lastBatchOverview = null; lastConflictData = null; start.disabled = true;
  if (exportZipBtn) { exportZipBtn.hidden = true; exportZipBtn.disabled = false; }
  manifest.replaceChildren(); links.replaceChildren(); conflictResult.replaceChildren();
  conflictBar.hidden = true; conflictBtn.disabled = false;
  if (conflictConfirm) conflictConfirm.checked = false;
  download.hidden = true; download.removeAttribute('href'); reportBox.hidden = true;
  status.textContent = '文件已选择，请先读取清单并核对角色。';
}
input.addEventListener('change', reset);
if (conflictStance) {
  conflictStance.addEventListener('change', () => {
    if (conflictConfirm) conflictConfirm.checked = false;
  });
}
function cell(row, value, head = false) {
  const td = document.createElement(head ? 'th' : 'td'); td.textContent = String(value ?? '—'); row.append(td); return td;
}
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}
function showManifest(items, editable) {
  manifest.replaceChildren(); const table = document.createElement('table');
  table.className = 'od-data-table'; const head = document.createElement('tr');
  ['文件','页数/估算页','角色','来源','状态／原因','风险指数','命中条次'].forEach(v => cell(head,v,true)); table.append(head);
  for (const item of items) {
    const tr = document.createElement('tr'); cell(tr,item.filename); cell(tr,item.page_count);
    const td = cell(tr,'');
    if (editable) {
      const select = document.createElement('select'); select.dataset.batchRole = item.filename;
      select.setAttribute('aria-label', item.filename + ' 的角色');
      for (const [value,label] of [['primary','主合同'],['attachment','附件'],['supplement','补充协议']]) {
        const option = document.createElement('option'); option.value=value; option.textContent=label; select.append(option);
      }
      select.value=item.role; td.append(select);
    } else { td.textContent = ROLE_LABELS[item.role] || item.role; }
    cell(tr,item.inferred ? '系统推断（待核对）' : '用户指定');
    const statusText = item.status === 'ok' ? '已完成' : (item.error || item.reason || (editable ? '待审查' : item.status));
    const statusCell = cell(tr, statusText);
    const guideText = String(item.error || item.reason || '');
    if (guideText.includes('单件入口') || /OCR/i.test(guideText)) {
      const guideBtn = document.createElement('button');
      guideBtn.type = 'button';
      guideBtn.className = 'od-batch-guide-btn';
      guideBtn.textContent = '去单件审查';
      guideBtn.addEventListener('click', () => {
        const target = document.querySelector('#workspace-contract-file');
        if (!target) return;
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        const focusTarget = target.querySelector('input, button, [tabindex]') || target;
        if (focusTarget === target && !target.hasAttribute('tabindex')) {
          target.setAttribute('tabindex', '-1');
        }
        if (typeof focusTarget.focus === 'function') {
          try {
            focusTarget.focus({ preventScroll: true });
          } catch (_err) {
            focusTarget.focus();
          }
        }
      });
      statusCell.append(' ', guideBtn);
    }
    cell(tr,item.risk_score); cell(tr,item.hit_count); table.append(tr);
  }
  manifest.append(table);
}
function renderConflictResult(data) {
  conflictResult.replaceChildren();
  const statusVal = String(data?.status || '');
  const section = el('section', 'od-conflict-panel' + (statusVal === 'error' ? ' is-error' : statusVal !== 'success' ? ' is-disabled' : ''));
  if (statusVal !== 'success') {
    section.append(el('h3', '', '大模型跨文档冲突深审'), el('p', '', data?.message || '跨文档冲突深审未执行。'));
    conflictResult.append(section);
    return;
  }
  const head = el('header', 'od-conflict-head');
  const titleWrap = el('div');
  titleWrap.append(el('h3', '', '大模型跨文档冲突深审报告'));
  const audit = data.guardrail_audit || {};
  const rate = (Number(audit.grounding_pass_rate ?? 1) * 100).toFixed(1);
  const tok = data.usage?.total_tokens ? (' | Token：' + data.usage.total_tokens) : '';
  titleWrap.append(el('div', 'od-conflict-meta',
    `模型：${data.provider || ''} / ${data.model || ''} | 核验文件：${data.document_count || 0} 份 | 耗时：${data.elapsed_seconds ?? '—'} s${tok} | 双文件摘录护栏：${rate}%（拦截 ${audit.rejected_count || 0} 条）`));
  head.append(titleWrap, el('span', 'od-qa-guard', '已通过双文件原文护栏'));
  section.append(head);
  const sum = el('div', 'od-conflict-summary');
  sum.append(el('strong', '', '总体评估：'), document.createTextNode(String(data.overall_summary || '')));
  section.append(sum);
  const conflicts = Array.isArray(data.conflicts) ? data.conflicts : [];
  if (conflicts.length) {
    const list = el('div', 'od-conflict-list');
    conflicts.forEach((c, idx) => {
      const card = el('article', 'od-conflict-card');
      const cardHead = el('div', 'od-conflict-card-head');
      cardHead.append(el('strong', '', `${idx + 1}. [${c.dimension || '冲突'}] ${c.title || ''}`));
      const sevCls = c.severity === '高' ? 'is-high' : (c.severity === '低' ? 'is-low' : 'is-med');
      cardHead.append(el('span', 'od-sev ' + sevCls, (c.severity || '中') + '冲突风险'));
      card.append(cardHead);
      const pair = el('div', 'od-conflict-pair');
      const boxA = el('div', 'od-conflict-doc');
      boxA.append(el('div', 'od-conflict-doc-name', c.doc_a_name || ''), el('p', '', '「' + (c.doc_a_excerpt || '') + '」'));
      const boxB = el('div', 'od-conflict-doc');
      boxB.append(el('div', 'od-conflict-doc-name', c.doc_b_name || ''), el('p', '', '「' + (c.doc_b_excerpt || '') + '」'));
      pair.append(boxA, boxB);
      card.append(pair);
      card.append(el('p', 'od-conflict-analysis', c.conflict_analysis || ''));
      card.append(el('p', 'od-conflict-advice', '处理建议：' + (c.resolution_advice || '')));
      list.append(card);
    });
    section.append(list);
  } else {
    section.append(el('p', 'od-conflict-empty', '未检出已核验的跨文件原文矛盾条目。'));
  }
  const actions = Array.isArray(data.priority_actions) ? data.priority_actions : [];
  if (actions.length) {
    const sub = el('div', 'od-conflict-sub');
    sub.append(el('h4', '', '优先确认动作'));
    const ol = el('ol');
    actions.forEach(a => ol.append(el('li', '', a)));
    sub.append(ol);
    section.append(sub);
  }
  section.append(el('p', 'od-qa-disclaimer', data.disclaimer || ''));
  conflictResult.append(section);
}
async function send(inspectOnly) {
  if (!input.files.length) {status.textContent='请先选择PDF、DOCX或一个ZIP。'; return;}
  if (input.files.length > 20) {status.textContent='超过20件，请拆分后提交。'; return;}
  const form = new FormData(); for (const file of input.files) form.append('files',file);
  form.append('inspect_only',String(inspectOnly));
  const roles = Object.create(null);
  if (!inspectOnly) for (const select of manifest.querySelectorAll('[data-batch-role]')) {
    const original = prepared.find(item => item.filename === select.dataset.batchRole);
    if (original && select.value !== original.role) roles[original.filename] = select.value;
  }
  form.append('roles',JSON.stringify(roles));
  form.append('stance', batchStance ? batchStance.value : 'neutral');
  form.append('rag_calibrate', String(Boolean(batchRagCalibrate && batchRagCalibrate.checked)));
  inspect.disabled=true; start.disabled=true; input.disabled=true;
  if (exportZipBtn) exportZipBtn.hidden = true;
  conflictBar.hidden = true; conflictResult.replaceChildren(); lastConflictData = null;
  if (conflictConfirm) conflictConfirm.checked = false;
  status.textContent=inspectOnly ? '正在核实件数、页数和角色；尚未开始审查…' : '正在逐件离线审查；个别失败会保留原因，不调用OCR…';
  try {
    const response = await fetch('/api/review/batch',{method:'POST',body:form,credentials:'same-origin'});
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail?.message || '请求未完成，请核对文件。');
    if (inspectOnly) {
      prepared=result.items; showManifest(prepared,true); start.disabled=false;
      status.textContent='清单已读取，尚未审查。请核对角色后点击③；自动识别角色会标记为待核对。';
    } else {
      showManifest(result.items,false); prepared=[];
      const o=result.overview;
      lastBatchOverview = o;
      status.textContent=`共${o.file_count}件，成功${o.ok_count}件，失败${o.failed_count}件；主合同：${o.primary || '未指定'}；规则总命中${o.total_hit_count}条次。附件仅解析原文，空值不代表低风险。`;
      links.replaceChildren();
      lastCompleted = result.items.filter(item=>item.status==='ok');
      for (const item of lastCompleted) {
        const a=document.createElement('a'); a.className='btn btn-secondary'; a.textContent='打开报告：'+item.filename;
        a.href='/ui/05-report/?review_id='+encodeURIComponent(item.review_id); links.append(a);
      }
      if (lastCompleted.length >= 1 && exportZipBtn) { exportZipBtn.hidden = false; }
      if (lastCompleted.length >= 2) {
        if (conflictStance && batchStance) conflictStance.value = batchStance.value;
        conflictBar.hidden = false;
      }
      download.href='data:text/markdown;charset=utf-8,'+encodeURIComponent(result.report_markdown); download.hidden=false;
      element.querySelector('[data-batch-report]').textContent=result.report_markdown; reportBox.hidden=false;
    }
  } catch(error) {status.textContent=error.message || '请求失败，未确认完成，请刷新核对。';}
  finally {inspect.disabled=false; input.disabled=false; if (prepared.length) start.disabled=false;}
}
async function runCrossAnalysis() {
  if (lastCompleted.length < 2) return;
  if (!conflictConfirm || !conflictConfirm.checked) {
    renderConflictResult({ status: 'error', message: '请先勾选确认本次发送范围，再发送至云端核对跨文件冲突。' });
    return;
  }
  conflictConfirm.checked = false;
  conflictBtn.disabled = true;
  conflictResult.replaceChildren(el('p', 'od-conflict-loading', '正在调用大模型核对主合同、补充协议与附件的关键条款一致性…'));
  const rolesById = Object.create(null);
  lastCompleted.forEach(item => { rolesById[item.review_id] = item.role; });
  try {
    const resp = await fetch('/api/review/batch/cross-analysis', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({
        review_ids: lastCompleted.map(item => item.review_id),
        roles: rolesById,
        stance: conflictStance ? conflictStance.value : 'neutral',
        confirmed_cloud: true,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail?.message || '跨文档冲突深审调用失败。');
    lastConflictData = data;
    renderConflictResult(data);
  } catch (err) {
    renderConflictResult({ status: 'error', message: err.message || '跨文档冲突深审失败，请稍后重试。' });
  } finally {
    conflictBtn.disabled = false;
  }
}
async function exportBatchZip() {
  if (!lastCompleted.length || !exportZipBtn) return;
  exportZipBtn.disabled = true;
  const rolesById = Object.create(null);
  lastCompleted.forEach(item => { rolesById[item.review_id] = item.role; });
  try {
    const resp = await fetch('/api/review/batch/export.zip', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({
        review_ids: lastCompleted.map(item => item.review_id),
        roles: rolesById,
        conflict_analysis: lastConflictData,
        batch_overview: lastBatchOverview,
      }),
    });
    if (!resp.ok) {
      let msg = '导出合同包 ZIP 失败。';
      try { const err = await resp.json(); msg = err.detail?.message || msg; } catch (_e) {}
      throw new Error(msg);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'contract-package-dossier.zip';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    status.textContent = '合同包交付汇总 ZIP 已打包并触发下载。';
  } catch (err) {
    status.textContent = err.message || '合同包 ZIP 下载失败，请重试。';
  } finally {
    exportZipBtn.disabled = false;
  }
}
inspect.addEventListener('click',()=>send(true)); start.addEventListener('click',()=>send(false));
conflictBtn.addEventListener('click', runCrossAnalysis);
if (exportZipBtn) exportZipBtn.addEventListener('click', exportBatchZip);
element.dataset.batchReady = '1';
'''


def mount_batch_review():
    with gr.Accordion('合同包批量审查（PDF／DOCX／ZIP · 支持跨文档冲突深审）', open=False):
        gr.HTML(PACKAGE_HTML, js_on_load=PACKAGE_JS, elem_id='workspace-batch-review', elem_classes='od-html')
