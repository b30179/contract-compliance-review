"""W8 real read-only UI regression, with no credential-file access.

DB credentials use a dedicated process env or hidden input. A fresh in-memory
probe cookie maps only this isolated app to an existing contract owner's scope.
This is a layout/data regression, not authentication acceptance. No DB writes.
"""
from pathlib import Path
import argparse, getpass, hashlib, json, os, re, shutil, sys, threading, time, secrets
from urllib.request import urlopen,Request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
MEASURE_JS = r"""
() => {
  const deepQuery = (sel) => {
    const found = [];
    const walk = (node) => {
      if (!node) return;
      if (node.querySelectorAll) {
        node.querySelectorAll(sel).forEach(el => found.push(el));
        node.querySelectorAll('*').forEach(el => { if (el.shadowRoot) walk(el.shadowRoot); });
      }
    };
    walk(document);
    return found;
  };
  // 锁定仪表板「最近合同记录」组件（elem_id="dashboard-contracts"），别量错表
  const hosts = deepQuery('#dashboard-contracts');
  if (!hosts.length) {
    return {ok: false, reason: 'no #dashboard-contracts host',
            anyId: deepQuery('[id]').map(e => e.id).filter(Boolean).slice(0, 40)};
  }
  const host = hosts[0];
  const scope = host.shadowRoot || host;
  const table = scope.querySelector('table.data-table') || host.querySelector('table.data-table');
  if (!table) {
    return {ok: false, reason: 'no table inside dashboard-contracts', hosts: hosts.length};
  }
  const wrap = table.closest('.data-table-wrap') || table.parentElement;
  const rows = [...table.querySelectorAll('tbody tr')];
  if (!rows.length) {
    return {ok: false, reason: 'table has no tbody row'};
  }
  const tds = [...rows[0].querySelectorAll('td')];
  if (!tds.length) {
    return {ok: false, reason: 'first row has no td (placeholder row?)',
            html: table.outerHTML.slice(0, 400)};
  }
  const lines = (el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    const rects = [...range.getClientRects()].filter(r => r.height > 0);
    return new Set(rects.map(r => Math.round(r.top))).size;
  };
  // 逐字符归并出行文本：用来判「断在哪」而不只是「断了几行」
  const lineTexts = (el) => {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const lines = new Map();
    let node;
    while ((node = walker.nextNode())) {
      const s = node.nodeValue;
      for (let i = 0; i < s.length; i++) {
        const r = document.createRange();
        r.setStart(node, i); r.setEnd(node, i + 1);
        const rect = r.getBoundingClientRect();
        if (!rect.height) continue;
        const key = Math.round(rect.top);
        if (!lines.has(key)) lines.set(key, {top: key, text: ''});
        lines.get(key).text += s[i];
      }
    }
    return [...lines.values()].sort((a, b) => a.top - b.top).map(l => l.text);
  };
  const isCjk = (t) => /[一-鿿　-〿＀-￯]/.test(t);
  const SAFE_END = /[-:]$/;
  const cs = getComputedStyle(tds[0]);
  const rowHeights = rows.map(r => Math.round(r.getBoundingClientRect().height));
  return {
    ok: true,
    wrapW: Math.round(wrap.clientWidth),
    tableW: Math.round(table.getBoundingClientRect().width),
    hasHScroll: wrap.scrollWidth > wrap.clientWidth + 1,
    rowCount: rows.length,
    rowH: rowHeights[0],
    maxRowH: Math.max(...rowHeights),
    overflowWrap: cs.overflowWrap,
    wordBreak: cs.wordBreak,
    tableMinWidth: getComputedStyle(table).minWidth,
    cells: tds.map(el => {
      const lt = lineTexts(el);
      const text = (el.textContent || '');
      // 拉丁/数字类单元格（UUID、时间戳、anonymous）：除最后一行外，每行必须断在安全边界
      let badBreak = 0;
      if (!isCjk(text)) {
        for (let i = 0; i < lt.length - 1; i++) {
          if (!SAFE_END.test(lt[i])) badBreak++;
        }
      }
      return {
        text: text.slice(0, 40),
        w: Math.round(el.getBoundingClientRect().width),
        lines: lt.length,
        lineTexts: lt,
        badBreaks: badBreak,
      };
    }),
  };
}
"""
BASELINES=(612,555,6304,1283,15007,461,620,788,722)
ROUTES=('01-dashboard','02-upload','03-review','04-collaboration','05-report','06-version-diff','07-analytics','08-auth-library','09-obligation')

def database_snapshot(db):
    # Business tables only; no password hashes, auth tokens or credential files.
    from sqlalchemy import select
    from src.persistence.models import Contract,Review,ReviewFinding,Obligation,ObligationAudit,Notification
    result={}
    with db.session() as session:
        for model in (Contract,Review,ReviewFinding,Obligation,ObligationAudit,Notification):
            rows=session.scalars(select(model).order_by(model.id)).all()
            values=[{column.name:getattr(row,column.name) for column in model.__table__.columns} for row in rows]
            digest=hashlib.sha256(json.dumps(values,ensure_ascii=False,sort_keys=True,default=str).encode('utf-8')).hexdigest()
            result[model.__tablename__]={'count':len(rows),'sha256':digest}
    return result


def obligation_inventory(db):
    """Counts only: do not mistake two empty-state table rows for real records."""
    from sqlalchemy import select,func
    from src.persistence.models import Contract,Obligation
    with db.session() as session:
        total=session.scalar(select(func.count()).select_from(Obligation))
        rows=session.execute(select(Contract.id,Contract.owner_kind,Contract.archived_at_utc,
            func.count(Obligation.id)).join(Obligation,Obligation.contract_id==Contract.id)
            .group_by(Contract.id,Contract.owner_kind,Contract.archived_at_utc)).all()
    return {'total_obligations':total,'by_contract':[{'contract_id':r[0],
        'owner_kind':r[1],'archived':r[2] is not None,'count':r[3]} for r in rows],
        'credential_files_read':False,'production_writes_allowed':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=('before','after','final'),required=True)
    parser.add_argument('--tag',required=True)
    parser.add_argument('--label',default='')
    parser.add_argument('--inventory-only',action='store_true')
    args=parser.parse_args()
    if not re.fullmatch('[a-zA-Z0-9-]+',args.tag):parser.error('Invalid tag')
    if args.label and not re.fullmatch('[a-zA-Z0-9-]+',args.label):parser.error('Invalid label')
    out=ROOT/'docs/reports/evidence/W8/table-wrap'/(args.phase+('-'+args.label if args.label else ''))
    if out.exists():parser.error('New output required; no overwrite')
    for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy'):os.environ.pop(k,None)
    os.environ.update(NO_PROXY='*',no_proxy='*',CONTRACT_REVIEW_LLM_ENABLED='0',CONTRACT_REVIEW_LLM_APPROVED='0')
    if 'CONTRACT_REVIEW_DB_PASSWORD' not in os.environ:
        os.environ['CONTRACT_REVIEW_DB_PASSWORD']=getpass.getpass('Local project DB credential (hidden): ')
    os.environ.pop('CONTRACT_REVIEW_DATABASE_URL',None)
    os.environ.update(CONTRACT_REVIEW_DB_HOST='127.0.0.1',CONTRACT_REVIEW_DB_PORT='3306',CONTRACT_REVIEW_DB_USER='root',CONTRACT_REVIEW_DB_NAME='contract_review')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    from src.runtime import configure_runtime
    configure_runtime()
    runtime=ROOT/'.runtime/w8-ui'/args.tag
    laws=runtime/'data/processed/laws.jsonl'
    laws.parent.mkdir(parents=True)
    shutil.copyfile(ROOT/'data/processed/laws.jsonl',laws)
    from src.persistence.database import Database
    from sqlalchemy import event
    db=Database.from_environment()
    blocked=[]
    @event.listens_for(db.engine,'before_cursor_execute')
    def readonly(_conn,_cursor,statement,_params,_context,_many):
        if not statement.lstrip().upper().startswith(('SELECT','SHOW','DESCRIBE','EXPLAIN')):
            blocked.append(statement.lstrip().split()[0]);raise RuntimeError('Read-only UI probe rejected a write')
    before=database_snapshot(db)
    if args.inventory_only:
        target=ROOT/'docs/reports/evidence/W8/obligation_inventory.json'
        if target.exists():raise RuntimeError('Inventory evidence already exists; no overwrite')
        inventory=obligation_inventory(db)
        inventory['db_before_equals_after']=database_snapshot(db)==before
        inventory['blocked_write_verbs']=blocked
        target.write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
        db.dispose();print(json.dumps(inventory,ensure_ascii=True));return 0
    from src.services.review import ReviewService
    from src.api.workspace import create_workspace_app
    service=ReviewService(root=runtime)
    service.index_path=runtime/'indexes'/args.tag
    import socket
    port=None
    for candidate_port in (17878,17879,17880):
        try:
            with socket.socket() as check:check.bind(('127.0.0.1',candidate_port))
            port=candidate_port;break
        except OSError:continue
    if port is None:raise RuntimeError('No free dedicated loopback probe port; no service stopped')
    app=create_workspace_app(service,database=db,prepare=True)
    from sqlalchemy import select
    from src.persistence.models import Contract
    from src.persistence.repository import Principal
    with db.session() as session:
        owner=session.execute(select(Contract.owner_kind,Contract.owner_id).where(Contract.id=='46fc2fb4-365d-44cd-820f-2577c2198139')).one_or_none()
    if owner is None:raise RuntimeError('Requested existing regression contract is unavailable; no fixture rows created')
    principal=Principal(owner.owner_kind,owner.owner_id)
    probe_cookie=secrets.token_urlsafe(32)
    facade=app.state.workspace;original_principal=facade.principal
    def probe_principal(request,*,allow_fallback=False):
        if facade._cookies(request).get('contract_anon')==probe_cookie:return principal
        return original_principal(request,allow_fallback=allow_fallback)
    facade.principal=probe_principal

    # Keep the mounted Gradio queue lifespan intact. Suppress only the scheduler.
    app.state.reminders.start=app.state.reminders.status
    import uvicorn
    url=f'http://127.0.0.1:{port}'
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,access_log=False,log_level='error'))
    thread=threading.Thread(target=server.run,daemon=True);thread.start()
    until=time.monotonic()+90
    while not server.started:
        if not thread.is_alive() or time.monotonic()>until:raise RuntimeError('UI listener not ready')
        time.sleep(.2)
    out.mkdir(parents=True)
    evidence={'phase':args.phase,'tag':args.tag,'port':port,'index_root':str(service.index_path.relative_to(ROOT)),
              'production_writes_allowed':False,'credential_files_read':False,'scope_mode':'fresh in-memory probe cookie maps this app only to existing contract owner; not authentication acceptance','measure_method':'Yuki TreeWalker+Range line texts, safe endings [-:]', 'widths':[],'pages':[]}
    start=time.perf_counter()
    with urlopen(Request(url+'/ui/01-dashboard/',headers={'Cookie':'contract_anon='+probe_cookie}),timeout=30) as response:response.read();code=response.status
    evidence['startup_ui_latency']={'elapsed_s':time.perf_counter()-start,'status':code}
    with urlopen(url+'/api/ocr/status',timeout=5) as response:
        evidence['ocr_at_first_dashboard']=json.load(response)
    evidence['ocr_enabled_for_probe']=os.environ.get('CONTRACT_REVIEW_OCR_ENABLED')=='1'
    evidence['model_modules_in_web_process']=[name for name in ('paddle','paddleocr','paddlex') if name in sys.modules]
    from playwright.sync_api import sync_playwright
    def settle(page,path):
        response=page.goto(url+'/ui/'+path+'/',wait_until='domcontentloaded',timeout=60000)
        page.locator('#od-shell .sidebar').wait_for(timeout=30000)
        page.wait_for_function("() => {let s=document.body.innerText;return !s.includes('正在读取真实记录')&&!s.includes('正在读取当前身份')}",timeout=90000)
        page.evaluate('() => document.fonts.ready')
        return response.status
    finished=False
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,args=['--disable-background-networking'])
            context=browser.new_context(viewport={'width':1440,'height':1000})
            context.add_cookies([{'name':'contract_anon','value':probe_cookie,'domain':'127.0.0.1','path':'/','httpOnly':True}])
            context.route('**/*',lambda r:r.continue_() if r.request.url.startswith((url+'/','data:','blob:')) else r.abort())
            page=context.new_page()
            for width in ((1440,) if args.phase=='before' else (1024,1280,1440,1920)):
                page.set_viewport_size({'width':width,'height':1000})
                settle(page,'01-dashboard')
                page.locator('#dashboard-contracts tbody td').first.wait_for(timeout=30000)
                row=page.evaluate(MEASURE_JS);row['width']=width
                row['screenshot']=str((out/f'dashboard-{width}.png').relative_to(ROOT))
                page.screenshot(path=str(ROOT/row['screenshot']),full_page=True)
                if args.phase!='before':
                    cells=row['cells'];limit=75 if width==1920 else 95;lines=2 if width==1920 else 3
                    row['pass']=(row['maxRowH']<=limit and cells[0]['lines']<=lines and cells[1]['lines']<=lines and cells[5]['lines']==1 and not row['hasHScroll'] and cells[1]['badBreaks']==0 and cells[3]['badBreaks']<=(0 if width==1920 else 1) and row['overflowWrap']=='break-word')
                evidence['widths'].append(row)
            page.set_viewport_size({'width':1440,'height':1000})
            for i,route in enumerate(ROUTES):
                if args.phase=='before' and route not in ('08-auth-library','09-obligation'):continue
                code=settle(page,route)
                text=page.inner_text('body')
                heights=page.locator('table.data-table tbody tr').evaluate_all('(rows)=>rows.map(r=>r.getBoundingClientRect().height)')
                row={'route':route,'http_status':code,'body_chars':len(text),'minimum_chars':(BASELINES[i]-14)*.98,'row_heights':heights,'iframe_count':page.locator('iframe').count()}
                row['table_row_texts']=page.locator('table.data-table tbody tr').all_text_contents()
                row['empty_state_row_count']=page.locator('table.data-table tbody tr td[colspan]').count()
                row['data_row_count']=len(heights)-row['empty_state_row_count']
                row['pass']=code==200 and row['body_chars']>=row['minimum_chars'] and row['iframe_count']==0
                if route in ('08-auth-library','09-obligation'):
                    row['screenshot']=str((out/(route+'.png')).relative_to(ROOT));page.screenshot(path=str(ROOT/row['screenshot']),full_page=True)
                evidence['pages'].append(row)
            context.close();browser.close();finished=True
            with urlopen(url+'/api/ocr/status',timeout=5) as response:
                evidence['ocr_after_pages']=json.load(response)
    finally:
        server.should_exit=True;thread.join(20)
        evidence['db_before_equals_after']=database_snapshot(db)==before
        baseline=json.loads((ROOT/'docs/reports/evidence/W7/table-wrap/final/measure.json').read_text(encoding='utf-8'))
        old={r['route']:r['row_heights'] for r in baseline['pages']}
        evidence['table_regression']=[{'route':r['route'],'before':old[r['route']],'after':r['row_heights'],'pass':old[r['route']]==r['row_heights']} for r in evidence['pages'] if r['route'] in ('08-auth-library','09-obligation')]
        evidence['blocked_write_verbs']=blocked
        evidence['completed']=finished
        evidence['all_pass']=(finished and len(evidence['table_regression'])==2 and all(r['pass'] for r in evidence['table_regression']) and len(evidence['widths'])==(1 if args.phase=='before' else 4) and len(evidence['pages'])==(2 if args.phase=='before' else 9) and all(r.get('pass',True) for r in evidence['widths']) and all(r['pass'] for r in evidence['pages']) and evidence['db_before_equals_after'] and not blocked and evidence['startup_ui_latency']['elapsed_s']<=1 and not evidence['model_modules_in_web_process'] and (not evidence['ocr_enabled_for_probe'] or evidence['ocr_at_first_dashboard']['state'] not in ('disabled','not_started','unavailable')))
        (out/'measure.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
        db.dispose()
    print(json.dumps({'evidence':str((out/'measure.json').relative_to(ROOT)),'all_pass':evidence['all_pass'],'widths':[{k:r.get(k) for k in ('width','maxRowH','pass')} for r in evidence['widths']],'pages':[(r['route'],r['body_chars'],r['pass']) for r in evidence['pages']]},ensure_ascii=True))
    return 0 if evidence['all_pass'] else 1

if __name__=='__main__':raise SystemExit(main())
