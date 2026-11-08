from pathlib import Path
import sys,json,socket,threading,time
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tests.test_w17_adoption_log import api_fixture
from tests.test_w18_obligation_candidates import seeded
from playwright.sync_api import sync_playwright,expect
import uvicorn
import argparse
from uuid import uuid4
parser=argparse.ArgumentParser(description='仅本机合成夹具验证候选勾选、日期编辑和幂等写入。')
parser.add_argument('--out-dir',type=Path,required=True)
args=parser.parse_args();out=args.out_dir.resolve();out.mkdir(parents=True,exist_ok=False)
r={'fixture':'synthetic SQLite and local browser only','external_requests':[]}
with api_fixture(ROOT/'.runtime/w18'/('browser-a-'+uuid4().hex),with_ui=True) as f:
 result=seeded(f)
 listener=socket.socket();listener.bind(('127.0.0.1',0));origin='http://127.0.0.1:'+str(listener.getsockname()[1])
 server=uvicorn.Server(uvicorn.Config(f['app'],log_level='error',access_log=False,timeout_graceful_shutdown=5))
 thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
 deadline=time.monotonic()+45
 while not server.started and time.monotonic()<deadline:time.sleep(.1)
 try:
  assert server.started
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
   context=browser.new_context(viewport={'width':1440,'height':1000})
   context.add_cookies([{'name':c.name,'value':c.value,'url':origin} for c in f['client'].cookies.jar])
   def route(handler):
    host=urlsplit(handler.request.url).hostname
    if host in {'127.0.0.1','localhost'} or urlsplit(handler.request.url).scheme in {'data','blob','about'}:handler.continue_()
    else:r['external_requests'].append(host);handler.abort()
   context.route('**/*',route)
   page=context.new_page();page.goto(origin+'/ui/03-review/?review_id='+result['review_id'],wait_until='domcontentloaded')
   expect(page.locator('#review-candidates-status')).to_contain_text('默认均未勾选',timeout=45000)
   grid=page.locator('#review-obligation-candidates')
   r['initial_checkboxes']=grid.locator('input[type=checkbox]').count()
   (ROOT/'.runtime/w18/a-grid.html').write_text(grid.inner_html(),encoding='utf-8')
   r['checkbox_details']=grid.locator('input[type=checkbox]').evaluate_all('(nodes)=>nodes.map(n=>n.outerHTML)')
   r['initial_obligations']=len(f['app'].state.workspace.repository.list_obligations(f['actor']))
   grid.locator('[data-testid=cell-0-5]').dblclick()
   editor=grid.locator('[data-testid=cell-0-5] textarea, [data-testid=cell-0-5] input')
   editor.fill('2026-12-02');editor.press('Enter')
   grid.locator('[data-testid=cell-0-0] input[type=checkbox]').check()
   page.locator('#review-candidates-save').click()
   expect(page.locator('#review-candidates-status')).to_contain_text('本次新增 1 条',timeout=30000)
   expect(grid).to_contain_text('已入库',timeout=30000)
   grid.locator('[data-testid=cell-0-0] input[type=checkbox]').check()
   page.locator('#review-candidates-save').click()
   expect(page.locator('#review-candidates-status')).to_contain_text('本次新增 0 条',timeout=30000)
   r['edited_due_date']=f['app'].state.workspace.repository.list_obligations(f['actor'])[0]['due_date']
   assert r['edited_due_date']=='2026-12-02'
   r['saved_obligations']=len(f['app'].state.workspace.repository.list_obligations(f['actor']))
   r['status']=page.locator('#review-candidates-status').inner_text();r['exit_code']=0
   page.screenshot(path=str(ROOT/'.runtime/w18/a-ui.png'),full_page=True)
   context.close();browser.close()
 except Exception as e:
  r['exit_code']=1;r['error']={'type':type(e).__name__,'message':str(e)}
 finally:
  server.should_exit=True;thread.join(timeout=15);listener.close()
  (out/'checks.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(r,ensure_ascii=False));raise SystemExit(r['exit_code'])
