"""One-command real multipart upload/rule graph/offline export on isolated SQLite."""
from __future__ import annotations
import argparse,importlib.metadata,json,os,secrets,socket,sys,time
from datetime import datetime,timedelta,timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
if not (ROOT/'src').is_dir():ROOT=Path.cwd().resolve()
sys.path.insert(0,str(ROOT))


def verify_offline(path,expected_candidates):
    from src.agents.report_generator import CANDIDATE_LAW_NOTICE,LAW_CURRENCY_NOTICE
    class Resources(HTMLParser):
        def __init__(self):super().__init__();self.active=[]
        def handle_starttag(self,tag,attrs):
            if tag in {'script','link','img','iframe','object','embed','form','video','audio','source'}:self.active.append(tag)
            self.active.extend(k for k,_ in attrs if k in {'src','srcset','href','action','poster'} or k.startswith('on'))
    parser=Resources();parser.feed(path.read_text('utf-8'))
    if parser.active:raise ValueError('导出含主动或外链资源')
    from playwright.sync_api import sync_playwright
    candidates=[Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),Path('C:/Program Files (x86)/Google/Chrome/Application/chrome.exe'),
                Path(os.environ.get('LOCALAPPDATA',''))/'Google/Chrome/Application/chrome.exe']
    chrome=next((p for p in candidates if p.is_file()),None)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=str(chrome) if chrome else None,
            args=['--disable-background-networking','--no-first-run'])
        context=browser.new_context(offline=True);external=[]
        context.on('request',lambda r:external.append(r.url) if urlsplit(r.url).scheme in {'http','https','ws','wss'} else None)
        page=context.new_page();page.on('websocket',lambda w:external.append(w.url))
        page.goto(path.as_uri(),wait_until='load')
        text=page.locator('body').inner_text()
        assert CANDIDATE_LAW_NOTICE in text and LAW_CURRENCY_NOTICE in text
        count=page.locator('.trace').count();online=page.evaluate('navigator.onLine')
        resources=page.evaluate("performance.getEntriesByType('resource').length")
        assert count==expected_candidates and online is False and not external and resources==0
        proof={'browser':browser.version,'navigator_online':online,'external_requests':len(external),
            'resource_entries':resources,'active_resource_markup':len(parser.active),'trace_panels':count}
        context.close();browser.close()
    return proof


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,default=ROOT/'data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt')
    p.add_argument('--ranking',choices=['lexical','prior','rrf'],default='prior')
    p.add_argument('--model-dir',type=Path);p.add_argument('--semantic-index',type=Path)
    p.add_argument('--out',type=Path,default=ROOT/'docs/reports/evidence/W30/demo')
    a=p.parse_args(argv);out=a.out.resolve()
    if not out.is_relative_to(ROOT/'docs/reports/evidence/W30'):p.error('demo证据只写W30目录')
    if not a.input.is_file():p.error('请提供存在的本地合同文件')
    # Process-local settings; no persistent config edits, keys, cloud calls, mail or real DB.
    for key in list(os.environ):
        if key.startswith('CONTRACT_REVIEW_'):os.environ.pop(key)
    os.environ.update(CONTRACT_REVIEW_JWT_SECRET=secrets.token_urlsafe(48),CONTRACT_REVIEW_LLM_ENABLED='0',
        CONTRACT_REVIEW_SMTP_ENABLED='0',GRADIO_ANALYTICS_ENABLED='False',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    connect=socket.socket.connect
    def local_only(sock,address):
        if isinstance(address,tuple) and address[0] not in {'127.0.0.1','localhost','::1'}:raise RuntimeError('demo禁止外部网络连接')
        return connect(sock,address)
    socket.socket.connect=local_only
    from fastapi.testclient import TestClient
    from src.api.workspace import create_workspace_app
    from src.services.review import ReviewService
    from src.persistence import Database
    from src.rag.index import ranking_policy
    from scripts import w28_retrieval_gate as gate
    from scripts.w28_html_report import render_html
    from src.rag.citation import load_citation_map
    from src.rag.resources import peak_memory
    stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%dT%H%M%S')+'-'+secrets.token_hex(4)
    dest=out/stamp;dest.mkdir(parents=True,exist_ok=False)
    workspace=ROOT/'.runtime/w30'/('demo-'+stamp);workspace.mkdir(parents=True,exist_ok=False)
    started=time.perf_counter();log=[]
    def event(stage,**values):
        value={'stage':stage,'seconds_since_start':round(time.perf_counter()-started,6),**values}
        log.append(value);print(json.dumps(value,ensure_ascii=False),flush=True)
        with (dest/'run.log').open('ab') as stream:stream.write((json.dumps(value,ensure_ascii=False)+'\n').encode('utf-8'))
    laws=ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    indexes=ROOT/'.runtime/w29/narrow-20261111-r5/indexes'
    cmap_path=ROOT/'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'
    database=Database.for_sqlite_fixture(workspace/'demo.sqlite3');database.migrate()
    service=None
    try:
        # Historical review date in this harness only; authentication/UTC/system clocks remain real.
        with patch('src.services.review._today',return_value=gate.AS_OF), \
                gate.read_only_retriever(laws,indexes,gate.AS_OF) as (verified,index):
            service=ReviewService(workspace)
            service.laws_path=laws;service.index_path=Path(verified.manifest['index_directory']).parent
            service._index_manifest=dict(verified.manifest)
            stat=laws.stat();service._source_stamp=(stat.st_size,stat.st_mtime_ns)
            service._state={'status':'ready','as_of':gate.AS_OF,'message':'本轮候选已通过真实只读索引校验',
                'indexed_count':index['indexed_count'],'fingerprint':index['fingerprint']}
            event('snapshot_verified',fingerprint=index['fingerprint'],indexed_count=index['indexed_count'])
            app=create_workspace_app(service,database=database,with_ui=False,prepare=False)
            with ranking_policy(a.ranking,semantic_index=a.semantic_index,model_dir=a.model_dir) as workers:
                with TestClient(app) as client:
                    upload_started=time.perf_counter()
                    response=client.post('/api/review',files={'file':(a.input.name,a.input.read_bytes(),'text/plain')},data={'mode':'rule_based'})
                    if response.status_code!=200:raise ValueError(f'真实上传失败HTTP {response.status_code}: {response.text}')
                    payload=response.json();state=payload['rule_result'];compliance=state['compliance_result']
                    event('multipart_upload_review_complete',http_status=response.status_code,
                        request_seconds=round(time.perf_counter()-upload_started,6),mode=payload['mode'],
                        assessment_status=payload['assessment_status'])
                    download=client.get('/api/review/'+payload['review_id']+'/report')
                    assert download.status_code==200 and download.content.decode('utf-8')==payload['report_markdown']
            clauses=state.get('clauses',[]);findings=compliance.get('findings',[])
            candidates=[r for finding in findings for r in finding.get('candidates',[])]
            assert clauses and all(state['text'][r['start_offset']:r['end_offset']]==r['text'] for r in clauses)
            assert all(r['source_fingerprint']==index['fingerprint'] for r in candidates)
            if a.ranking!='lexical':assert candidates and all(r.get('ranking',{}).get('backend') for r in candidates)
            event('extraction_and_risk',clauses=len(clauses),findings=len(findings),
                rule_signals=compliance.get('summary',{}),risk_score=compliance.get('risk_score'),candidate_occurrences=len(candidates))
            cmap,_=load_citation_map(cmap_path)
            html=render_html(payload,cmap)
            with (dest/'report.html').open('xb') as stream:stream.write(html.encode('utf-8'))
            with (dest/'review.json').open('xb') as stream:stream.write((json.dumps(payload,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
            (dest/'report.md').write_bytes(download.content)
            event('html_exported',sha256=gate.digest(dest/'report.html'),bytes=(dest/'report.html').stat().st_size)
            offline=verify_offline(dest/'report.html',len(candidates))
            event('offline_browser_verified',**offline)
            result={'as_of':gate.AS_OF,'status':'completed','activated':False,'http_path':'POST /api/review multipart + GET actual report',
                'scope':'real current HTTP boundary and unchanged rule graph; isolated SQLite fixture, not real MySQL or UI-click acceptance',
                'input':{'path':str(a.input.resolve()),'sha256':gate.digest(a.input),'kind':'default public unexecuted purchase template' if a.input.name=='t20221017_2837494.txt' else 'explicit local input'},
                'ranking':a.ranking,'index':index,'clauses':len(clauses),'findings':len(findings),'risk_score':compliance.get('risk_score'),
                'candidate_occurrences':len(candidates),'offline':offline,'elapsed_seconds':round(time.perf_counter()-started,6),
                'peak_memory':peak_memory(),'worker_profiles':workers,'files':{name:{'path':str((dest/name).relative_to(ROOT)),'sha256':gate.digest(dest/name)} for name in ('report.html','report.md','review.json','run.log')},
                'dependencies':{name:importlib.metadata.version(name) for name in ('fastapi','starlette','gradio','langgraph','chromadb','scikit-learn','numpy','SQLAlchemy','playwright')},
                'human_reviewed':0,'human_agreement':None,'llm_called':False}
            gate.atomic_json(dest/'checks.json',result)
            print(json.dumps({'artifact':str(dest/'report.html'),'sha256':gate.digest(dest/'report.html'),'offline':offline},ensure_ascii=False))
    finally:
        if service is not None:service.stop_preparation()
        database.dispose()
    return 0
if __name__=='__main__':raise SystemExit(main())
