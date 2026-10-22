"""Real local browser evidence, never turns failed responses into model success."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.runtime import configure_runtime
configure_runtime()
import httpx
from playwright.sync_api import sync_playwright

def save(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--state',choices=['live','no-key','invalid-key'],required=True)
    ap.add_argument('--repeat-same-input',action='store_true')
    ap.add_argument('--label',default=None)
    args=ap.parse_args()
    label=args.label or args.state
    if not label.replace('-','').replace('_','').isalnum():raise SystemExit('Invalid evidence label')
    out=ROOT/'docs/reports/evidence/W3.1/browser_w3.1'/label
    if out.exists():raise SystemExit('Existing evidence retained. Do not repeat billed operation.')
    out.mkdir(parents=True)
    source=ROOT/'data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt'
    base='http://127.0.0.1:17860'
    with httpx.Client(trust_env=False,timeout=45) as client,sync_playwright() as pw:
        health=client.get(base+'/api/health').json()
        assert health['status']=='ready',health
        before=set((ROOT/'data/reviews').glob('*/result.json'))
        browser=pw.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True,
            args=['--disable-background-networking','--no-first-run'])
        context=browser.new_context(viewport={'width':1440,'height':1100},locale='zh-CN',accept_downloads=True)
        external=[];page_errors=[];failed=[]
        def route(r):
            if r.request.url.startswith((base+'/', 'data:', 'blob:')):r.continue_()
            else:
                external.append({'url':r.request.url,'method':r.request.method,'blocked':True})
                r.abort()
        context.route('**/*',route)
        page=context.new_page()
        page.on('pageerror',lambda e:page_errors.append(str(e)))
        page.on('requestfailed',lambda req:failed.append({'url':req.url,'failure':req.failure}))
        page.goto(base+'/',wait_until='domcontentloaded')
        page.locator('#contract-file input[type=file]').set_input_files(str(source))
        page.locator('#contract-file').get_by_text(source.name,exact=False).first.wait_for(timeout=20000)
        page.screenshot(path=str(out/'01-upload.png'))
        started=time.perf_counter();page.locator('#review-submit').click()
        page.wait_for_function("() => document.querySelector('#review-tabs [role=tab][aria-selected=true]')?.textContent.includes('合规报告')",timeout=60000)
        page.locator('#review-download a').first.wait_for(timeout=10000)
        elapsed=time.perf_counter()-started
        created=set((ROOT/'data/reviews').glob('*/result.json'))-before
        assert len(created)==1,[str(p) for p in created]
        result_path=created.pop();result=json.loads(result_path.read_text(encoding='utf-8'))
        assert client.get(base+'/api/review/'+result['review_id']).json()==result
        with page.expect_download() as info:page.locator('#review-download a').first.click()
        download=out/'actual-report.md';info.value.save_as(str(download))
        assert download.read_bytes()==result_path.with_name('report.md').read_bytes()
        page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(out/'02-report-mode.png'))
        page.locator('#llm-usage').scroll_into_view_if_needed();page.screenshot(path=str(out/'03-llm-usage-and-suggestions.png'))
        page.get_by_role('tab',name='协作审查',exact=True).click()
        page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(out/'04-collaboration.png'))
        page.locator('#collaboration-llm').scroll_into_view_if_needed();page.screenshot(path=str(out/'05-collaboration-llm.png'))
        evidence={'captured_at_utc':datetime.now(timezone.utc).isoformat(),'state':args.state,
            'source_path':source.relative_to(ROOT).as_posix(),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'review_id':result['review_id'],'click_to_report_seconds':round(elapsed,6),'browser_under_30_seconds':elapsed<30,
            'service_seconds':result['elapsed_seconds'],'timing_breakdown':result.get('timing_breakdown'),
            'llm_result':result['llm_result'],'rule_status':result['rule_result']['report_result']['status'],
            'specialist_statuses':{k:result['rule_result'].get(k,{}).get('status') for k in ['extraction_result','compliance_result','report_result']},
            'actual_events':result['rule_result'].get('events'),
            'report_download_sha256':hashlib.sha256(download.read_bytes()).hexdigest(),
            'page_errors':page_errors,'browser_external_requests':external,'browser_failed_requests':failed,
            'browser_network_scope':'browser local-only; authorized backend provider request is recorded in llm_result and ledger, not browser network'}
        save(out/'results.json',evidence)
        if args.state=='live':
            destination=ROOT/'docs/reports/evidence/W3.1'/('full_contract_llm.json' if label=='live' else 'full_contract_llm_'+label+'.json')
            save(destination,{'browser_evidence':str((out/'results.json').relative_to(ROOT)), 'review_result':result})
        print(json.dumps({k:v for k,v in evidence.items() if k!='llm_result'},ensure_ascii=False,indent=2))
        print(json.dumps({'llm_status':result['llm_result'].get('status'),'model':result['llm_result'].get('model'),
            'usage':result['llm_result'].get('usage'),'failure_code':result['llm_result'].get('failure_code'),
            'suggestions':result['llm_result'].get('suggestions')},ensure_ascii=False,indent=2))
        browser.close()
        assert not page_errors,page_errors
        if args.state=='live':
            assert result['llm_result']['status']=='success',result['llm_result'].get('failure_code')
            cov=result['llm_result']['coverage'];assert cov['full_document_provided'] and not cov['omitted_clause_indices'] and not cov['truncated_clause_indices']
            assert result['llm_result']['suggestions'],'No evidence-grounded advice returned; not a completed advice acceptance.'
        elif args.state=='no-key':assert result['llm_result']['attempted_calls']==0
        else:assert result['llm_result']['status']=='failed' and result['llm_result']['attempted_calls']==1
        if args.repeat_same_input:
            assert args.state=='live'
            started=time.perf_counter()
            response=client.post(base+'/api/review',files={'file':(source.name,source.read_bytes(),'text/plain')},data={'mode':'auto'})
            elapsed=time.perf_counter()-started
            repeated=response.json()
            record={'purpose':'Independent same-input reproducibility measurement, not automatic retry',
                'http_status':response.status_code,'http_total_seconds':round(elapsed,6),'first_review_id':result['review_id'],
                'review_result':repeated,'same_input_sha256':repeated.get('input_sha256')==result['input_sha256'],
                'same_suggestions':repeated.get('llm_result',{}).get('suggestions')==result['llm_result']['suggestions'],
                'same_request_body_sha256':repeated.get('llm_result',{}).get('reproducibility',{}).get('request_body_sha256')==result['llm_result'].get('reproducibility',{}).get('request_body_sha256')}
            save(ROOT/'docs/reports/evidence/W3.1/reproducibility.json',record)
            print(json.dumps({k:v for k,v in record.items() if k!='review_result'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
