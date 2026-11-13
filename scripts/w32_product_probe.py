"""Real UI/HTTP direction read and offline download, isolated SQLite fixture only."""
from __future__ import annotations
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit,parse_qs
from urllib.request import ProxyHandler,build_opener
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.w31_e2e_server import local_network_only
from scripts.w16_delivery_walkthrough import clean_environment,CHROME,free_port
from src.rag.resources import peak_memory


def save(path,value):
    from src.services.direction import canonical
    with path.open('xb') as stream:stream.write(canonical(value))


def serve(workspace,port,out):
    local_network_only()
    from src.runtime import configure_runtime
    configure_runtime()
    import src.api.app
    import src.ui.app
    for key,suffix in [('TEMP','tmp'),('TMP','tmp'),('GRADIO_TEMP_DIR','gradio')]:
        folder=workspace/suffix;folder.mkdir(parents=True,exist_ok=True);os.environ[key]=str(folder)
    import tempfile
    tempfile.tempdir=str(workspace/'tmp')
    from src.persistence import Database
    from src.auth.security import migrate_auth_v2
    from src.services.review import ReviewService
    from src.api.workspace import create_workspace_app
    from scripts import w28_retrieval_gate as gate
    from scripts.w31_ranking_bench import LAWS,INDEXES,CMAP
    from src.rag.index import ranking_policy
    import uvicorn
    db=Database.for_sqlite_fixture(workspace/'fixture.sqlite3');db.migrate();migrate_auth_v2(db)
    try:
        with patch('src.services.review._today',return_value=gate.AS_OF),gate.read_only_retriever(LAWS,INDEXES,gate.AS_OF) as (verified,index):
            service=ReviewService(workspace);service.laws_path=LAWS;service.index_path=Path(verified.manifest['index_directory']).parent
            service._index_manifest=dict(verified.manifest)
            stat=LAWS.stat();service._source_stamp=(stat.st_size,stat.st_mtime_ns)
            service._state={'status':'ready','as_of':gate.AS_OF,'message':'隔离候选快照已校验',
                'indexed_count':index['indexed_count'],'fingerprint':index['fingerprint']}
            app=create_workspace_app(service,database=db,prepare=False,citation_map_path=CMAP)
            uploads=[str(route.app.uploaded_file_dir) for route in app.routes if hasattr(getattr(route,'app',None),'uploaded_file_dir')]
            if not uploads or any(not Path(p).resolve().is_relative_to(workspace) for p in uploads):raise ValueError('isolated upload cache mismatch')
            save(out/'server_configuration.json',{'pid':os.getpid(),'port':port,'database':'new explicit SQLite fixture',
                'workspace':str(workspace),'as_of':gate.AS_OF,'upload_directories':uploads,'index':index})
            server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='info'))
            stop=threading.Event()
            def monitor():
                while not stop.wait(0.2):
                    if (workspace/'stop.request').exists():server.should_exit=True;return
            thread=threading.Thread(target=monitor,daemon=True);thread.start()
            try:
                with ranking_policy('prior_law') as workers:server.run()
            finally:
                stop.set();thread.join(timeout=2)
                save(out/'server_memory.json',{'peak_memory':peak_memory(),'worker_profiles':workers,'provider_response_calls':0})
    finally:db.dispose()


def run(out,workspace):
    local_network_only();out.mkdir(parents=True,exist_ok=False);workspace.mkdir(parents=True,exist_ok=False)
    env=clean_environment(os.environ)
    env.update(CONTRACT_REVIEW_JWT_SECRET=secrets.token_hex(48),CONTRACT_REVIEW_LLM_ENABLED='0',
        CONTRACT_REVIEW_LLM_APPROVED='0',CONTRACT_REVIEW_OCR_ENABLED='0',CONTRACT_REVIEW_SMTP_ENABLED='0')
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','RAYON_NUM_THREADS'):env[key]='1'
    port=free_port();origin=f'http://127.0.0.1:{port}'
    command=[sys.executable,'-B',__file__,'--serve','--workspace',str(workspace),'--port',str(port),'--out',str(out)]
    events=[];started=time.perf_counter();server=None
    def event(name,**values):
        row={'stage':name,'seconds':round(time.perf_counter()-started,6),**values};events.append(row)
        print(json.dumps(row,ensure_ascii=False),flush=True)
    result={'scope':'real uvicorn and Chrome; new explicit SQLite fixture, not another MySQL acceptance',
            'provider_response_calls':0,'external_requests':0,'errors':[]}
    try:
        with (out/'server.txt').open('xb') as stream:
            server=subprocess.Popen(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        deadline=time.monotonic()+120;opener=build_opener(ProxyHandler({}))
        while True:
            if server.poll() is not None:raise RuntimeError('probe server exited')
            try:
                with opener.open(origin+'/api/health',timeout=2) as response:
                    if json.load(response)['status']=='ready':break
            except OSError:pass
            if time.monotonic()>deadline:raise TimeoutError('probe startup timeout')
            time.sleep(0.5)
        event('real_server_ready',port=port)
        from playwright.sync_api import sync_playwright,expect
        from src.services.direction import canonical,digest
        with sync_playwright() as engine:
            browser=engine.chromium.launch(executable_path=str(CHROME),headless=True)
            context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
            blocked=[];page_errors=[]
            def route(request):
                parsed=urlsplit(request.request.url)
                if parsed.scheme in {'file','data','blob','about'} or parsed.hostname in {'127.0.0.1','localhost'}:request.continue_()
                else:blocked.append(request.request.url);request.abort()
            context.route('**/*',route)
            page=context.new_page();page.on('pageerror',lambda error:page_errors.append(str(error)))
            try:
                page.goto(origin+'/ui/02-upload/',wait_until='domcontentloaded',timeout=60000)
                expect(page.locator('#workspace-review-submit')).to_be_visible(timeout=45000)
                sample=ROOT/'data/raw/chinese_contracts/beijing-market-contracts/texts/t20191129_722937.txt'
                with page.expect_response(lambda response:'/gradio_api/upload?' in response.url and response.request.method=='POST') as upload:
                    page.locator('#workspace-contract-file input[type=file]').set_input_files(str(sample))
                assert upload.value.status==200
                clicked=time.perf_counter();page.locator('#workspace-review-submit').click()
                report=page.locator('#workspace-review-result a[href*="/ui/05-report/?review_id="]')
                expect(report).to_be_visible(timeout=120000)
                rid=parse_qs(urlsplit(report.get_attribute('href')).query)['review_id'][0]
                report.click();expect(page.locator('#workspace-report-summary')).to_contain_text(sample.name,timeout=60000)
                before=context.request.get(origin+'/api/review/'+rid).json();before_sha=digest(canonical(before))
                result['click_to_report_seconds']=round(time.perf_counter()-clicked,6)
                event('real_review_saved',review_id=rid)
                page.get_by_role('tab',name='方向标注',exact=True).click()
                page.locator('#direction-read').click()
                expect(page.locator('#workspace-direction')).to_contain_text('候选对',timeout=30000)
                value=context.request.get(origin+'/api/review/'+rid+'/direction').json()
                assert value['pair_count']>0 and value['provider_response_calls']==0
                assert all(all(row[field]=='不确定' for field in ('obligor','direction','condition')) for row in value['items'])
                page.screenshot(path=str(out/'01-direction.png'))
                link=page.locator('#workspace-direction-download a');expect(link).to_be_visible(timeout=30000)
                with page.expect_download() as download_event:link.click()
                download=download_event.value;assert not download.failure();download.save_as(str(out/'direction.html'))
                after=context.request.get(origin+'/api/review/'+rid).json()
                assert before==after
                other=browser.new_context()
                try:denied=other.request.get(origin+'/api/review/'+rid+'/direction');assert denied.status==404
                finally:other.close()
                save(out/'direction.json',value)
                save(out/'saved_review_invariance.json',{'before_sha256':before_sha,'after_sha256':digest(canonical(after)),
                    'equal':True,'original_rule_result_unchanged':True,'original_llm_result_unchanged':True,
                    'original_report_unchanged':True,'other_identity_status':denied.status})
                offline=browser.new_context(viewport={'width':1440,'height':1000},offline=True)
                try:
                    viewer=offline.new_page();external=[]
                    viewer.on('request',lambda req:external.append(req.url) if urlsplit(req.url).scheme in {'http','https'} else None)
                    viewer.goto((out/'direction.html').as_uri(),wait_until='load')
                    online=viewer.evaluate('navigator.onLine');resources=viewer.evaluate('performance.getEntriesByType("resource").length')
                    active=viewer.locator('script,iframe,img,link,object,embed,video,audio').count()
                    assert online is False and not external and resources==0 and active==0
                    assert viewer.locator('article').count()==value['pair_count']
                    viewer.screenshot(path=str(out/'02-offline-direction.png'))
                    result['offline']={'navigator_online':online,'external_requests':len(external),'resource_entries':resources,
                        'active_resource_markup':active,'direction_panels':viewer.locator('article').count()}
                finally:offline.close()
                result.update(pair_count=value['pair_count'],model=None,all_uncertain=True,browser=browser.version,
                    original_review_sha256=before_sha,blocked_external_requests=len(blocked),page_errors=page_errors)
                if blocked or page_errors:raise ValueError('unexpected browser error or remote request')
                event('direction_download_and_offline_verified',pairs=value['pair_count'])
            finally:context.close();browser.close()
    except Exception as error:
        result['errors'].append({'type':type(error).__name__,'message':str(error)})
        event('failed',error_type=type(error).__name__)
    finally:
        if server is not None:
            if server.poll() is None:
                (workspace/'stop.request').write_bytes(b'owned W32 stop\n')
                try:server.wait(timeout=40)
                except subprocess.TimeoutExpired:
                    subprocess.run(['taskkill.exe','/PID',str(server.pid),'/T','/F'],capture_output=True)
                    result['errors'].append({'type':'stop_timeout'})
            result['server_exit_code']=server.returncode
        result.update(completed=not result['errors'],peak_memory=peak_memory(),seconds=round(time.perf_counter()-started,6),events=events)
        save(out/'checks.json',result)
    print(json.dumps({'completed':result['completed'],'out':str(out.relative_to(ROOT))},ensure_ascii=False))
    return 0 if result['completed'] else 1


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serve',action='store_true')
    p.add_argument('--out',type=Path);p.add_argument('--workspace',type=Path);p.add_argument('--port',type=int)
    a=p.parse_args(argv)
    stamp=datetime.now().strftime('%Y%m%dT%H%M%S')+'-'+secrets.token_hex(4)
    out=(a.out or ROOT/'docs/reports/evidence/W32'/('product_'+stamp)).resolve()
    workspace=(a.workspace or ROOT/'.runtime/w32'/('product_'+stamp)).resolve()
    if not out.is_relative_to(ROOT/'docs/reports/evidence/W32') or not workspace.is_relative_to(ROOT/'.runtime/w32'):
        p.error('owned new W32 directories required')
    if a.serve:return serve(workspace,a.port,out)
    return run(out,workspace)
if __name__=='__main__':raise SystemExit(main())
