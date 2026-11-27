"""A native package form inside Gradio; keeps the single-file upload cap intact."""
import gradio as gr

PACKAGE_HTML = '''<section class="od-panel" aria-label="合同包批量审查">
<h2>合同包 · 正文、附件与补充协议</h2>
<p>支持多份文字型 PDF 或单个 ZIP；最多20件、合计200页，单件仍限5 MiB／100页。TXT、DOCX请走单件入口或先转PDF。批量不调用OCR；图片型PDF须单独开启 OCR 审查。</p>
<label>① 选择合同包 <input data-batch-files type="file" multiple accept=".pdf,.zip" aria-label="选择多份PDF或一个ZIP"></label>
<div class="od-actions"><button type="button" class="btn btn-secondary" data-batch-inspect>② 读取清单与角色</button>
<button type="button" class="btn btn-primary" data-batch-start disabled>③ 按表中角色开始离线审查</button></div>
<p data-batch-status role="status" aria-live="polite">尚未提交。角色可人工修改；inferred表示系统推断，请核对主合同。</p>
<div class="od-table-wrap" data-batch-manifest></div><div class="od-actions" data-batch-links></div>
<a data-batch-download class="btn btn-secondary" hidden download="contract-package.md">下载本合同包合并报告</a>
<details data-batch-report-box hidden><summary>查看合并报告（含失败项）</summary><pre data-batch-report style="white-space:pre-wrap;overflow-wrap:anywhere"></pre></details>
</section>'''

PACKAGE_JS = '''
const input = element.querySelector('[data-batch-files]');
const inspect = element.querySelector('[data-batch-inspect]');
const start = element.querySelector('[data-batch-start]');
const status = element.querySelector('[data-batch-status]');
const manifest = element.querySelector('[data-batch-manifest]');
const links = element.querySelector('[data-batch-links]');
const download = element.querySelector('[data-batch-download]');
const reportBox = element.querySelector('[data-batch-report-box]');
let prepared = [];
function reset() {
  prepared = []; start.disabled = true; manifest.replaceChildren(); links.replaceChildren();
  download.hidden = true; download.removeAttribute('href'); reportBox.hidden = true;
  status.textContent = '文件已选择，请先读取清单并核对角色。';
}
input.addEventListener('change', reset);
function cell(row, value, head = false) {
  const td = document.createElement(head ? 'th' : 'td'); td.textContent = String(value ?? '—'); row.append(td); return td;
}
function showManifest(items, editable) {
  manifest.replaceChildren(); const table = document.createElement('table');
  table.className = 'od-data-table'; const head = document.createElement('tr');
  ['文件','实际页数','角色','来源','状态／原因','风险指数','命中条次'].forEach(v => cell(head,v,true)); table.append(head);
  for (const item of items) {
    const tr = document.createElement('tr'); cell(tr,item.filename); cell(tr,item.page_count);
    const td = cell(tr,'');
    if (editable) {
      const select = document.createElement('select'); select.dataset.batchRole = item.filename;
      select.setAttribute('aria-label', item.filename + ' 的角色');
      for (const [value,label] of [['primary','主合同 primary'],['attachment','附件 attachment'],['supplement','补充协议 supplement']]) {
        const option = document.createElement('option'); option.value=value; option.textContent=label; select.append(option);
      }
      select.value=item.role; td.append(select);
    } else { td.textContent = item.role; }
    cell(tr,item.inferred ? 'inferred（待核对）' : '用户指定');
    const reasonText = item.error || item.reason || (editable ? '待审查' : item.status);
    const statusCell = cell(tr, reasonText);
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
async function send(inspectOnly) {
  if (!input.files.length) {status.textContent='请先选择PDF或一个ZIP。'; return;}
  if (input.files.length > 20) {status.textContent='超过20件，请拆分后提交。'; return;}
  const form = new FormData(); for (const file of input.files) form.append('files',file);
  form.append('inspect_only',String(inspectOnly));
  const roles = Object.create(null);
  if (!inspectOnly) for (const select of manifest.querySelectorAll('[data-batch-role]')) {
    const original = prepared.find(item => item.filename === select.dataset.batchRole);
    if (original && select.value !== original.role) roles[original.filename] = select.value;
  }
  form.append('roles',JSON.stringify(roles)); inspect.disabled=true; start.disabled=true; input.disabled=true;
  status.textContent=inspectOnly ? '正在核实件数、页数和角色；尚未开始审查…' : '正在逐件离线审查；个别失败会保留原因，不调用OCR…';
  try {
    const response = await fetch('/api/review/batch',{method:'POST',body:form,credentials:'same-origin'});
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail?.message || '请求未完成，请核对文件。');
    if (inspectOnly) {
      prepared=result.items; showManifest(prepared,true); start.disabled=false;
      status.textContent='清单已读取，尚未审查。请核对角色后点击③；推断角色仍会保留inferred标记。';
    } else {
      showManifest(result.items,false); prepared=[];
      const o=result.overview;
      status.textContent=`共${o.file_count}件，成功${o.ok_count}件，失败${o.failed_count}件；主合同：${o.primary || '未指定'}；规则总命中${o.total_hit_count}条次。附件仅解析原文，空值不代表低风险。`;
      links.replaceChildren();
      for (const item of result.items.filter(item=>item.status==='ok')) {
        const a=document.createElement('a'); a.className='btn btn-secondary'; a.textContent='打开报告：'+item.filename;
        a.href='/ui/05-report/?review_id='+encodeURIComponent(item.review_id); links.append(a);
      }
      download.href='data:text/markdown;charset=utf-8,'+encodeURIComponent(result.report_markdown); download.hidden=false;
      element.querySelector('[data-batch-report]').textContent=result.report_markdown; reportBox.hidden=false;
    }
  } catch(error) {status.textContent=error.message || '请求失败，未确认完成，请刷新核对。';}
  finally {inspect.disabled=false; input.disabled=false; if (prepared.length) start.disabled=false;}
}
inspect.addEventListener('click',()=>send(true)); start.addEventListener('click',()=>send(false));
element.dataset.batchReady = '1';
'''


def mount_batch_review():
    with gr.Accordion('合同包批量审查（PDF／ZIP）', open=False):
        gr.HTML(PACKAGE_HTML, js_on_load=PACKAGE_JS, elem_id='workspace-batch-review', elem_classes='od-html')
