"""Original adviser -> validation -> actual UI actions -> file ledger -> ZIP export.

Only generated responses, a constructor-only noncredential placeholder and
MockTransport are used. No environment LLM switch/key is set or read.
"""
from pathlib import Path
import argparse
from datetime import datetime
import hashlib
import json
import socket
import sys
import threading
import time
from urllib.parse import urlsplit
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    out = args.out_dir.resolve(); out.mkdir(parents=True, exist_ok=False)
    directory = ROOT/'.runtime/w18'/('offline-c-'+uuid4().hex)
    directory.mkdir(parents=True)
    from tests.test_w17_adoption_log import api_fixture, simulated_config
    from tests.test_w18_llm_replay import CASES, replay_case
    from src.services.human_review import ADOPTION_LOG, ADOPTION_FIELDS, HUMAN_CSV, HumanReviewStore, advisory_items
    from src.services.llm import LLMConfig
    from playwright.sync_api import sync_playwright, expect
    import uvicorn
    before = {path.as_posix():digest(path) for path in [ADOPTION_LOG, HUMAN_CSV, ROOT/'src/services/llm.py']}
    human_before = HumanReviewStore().summary()
    receipt = {'recorded_at':datetime.now().astimezone().isoformat(),
        'run_type':'offline_constructed_responses_sqlite_and_local_browser_not_model_quality',
        'actual_llm_enabled_before':LLMConfig.from_environment(read_key=False).enabled,
        'constructor_fixture_only':True, 'real_key_read_or_written':False,
        'samples':[], 'ui_negative_checks':[], 'steps':[], 'external_requests':[], 'page_errors':[], 'exit_code':1}
    assert receipt['actual_llm_enabled_before'] is False
    steps = []
    def step(value):
        steps.append(datetime.now().astimezone().isoformat()+' '+value)
        (out/'steps.txt').write_text('\n'.join(steps)+'\n', encoding='utf-8')
    with api_fixture(directory/'app', with_ui=True) as f:
        store = f['store']; store.adoption_path = directory/'data/eval/w17_llm_adoptions.jsonl'
        outcomes = {}
        for case, expected_code in CASES.items():
            outcome = replay_case(directory/'responses'/case, case)
            advice = outcome['result']['llm_result']
            assert outcome['real_transport_calls'] == 0 and outcome['mock_transport_calls'] == 1
            assert advice['status'] == ('success' if case == 'positive' else 'failed')
            if expected_code:
                assert advice['failure_code'] == expected_code and advice['suggestions'] == []
            (out/(case+'.json')).write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding='utf-8')
            f['app'].state.workspace._record(outcome['result'], f['actor'])
            outcomes[case] = outcome
            receipt['samples'].append({'case':case, 'initial_status':outcome['original_advice']['status'],
                'final_status':advice['status'], 'failure_code':advice.get('failure_code'),
                'mock_transport_calls':1, 'real_transport_calls':0, 'evidence':case+'.json'})
            step(f"adviser.advise / {case}: original={outcome['original_advice']['status']}, final={advice['status']}, code={advice.get('failure_code')}")
        listener = socket.socket(); listener.bind(('127.0.0.1', 0))
        origin = 'http://127.0.0.1:'+str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(f['app'], log_level='error', access_log=False, timeout_graceful_shutdown=5))
        thread = threading.Thread(target=server.run, kwargs={'sockets':[listener]}, daemon=True); thread.start()
        deadline = time.monotonic()+45
        while not server.started and time.monotonic() < deadline:
            time.sleep(.1)
        try:
            assert server.started
            with patch.object(LLMConfig, 'from_environment', return_value=simulated_config()):
                for case, outcome in outcomes.items():
                    if case == 'positive':
                        continue
                    rid = outcome['result']['review_id']
                    response = f['client'].post('/api/review/'+rid+'/adoptions',
                        json={'suggestion_id':rid+':'+('0'*24), 'decision':'adopted'})
                    assert response.status_code == 422 and not store.adoption_path.exists()
                    step(f'negative adoption / {case}: HTTP422; no ledger created')
                with sync_playwright() as engine:
                    browser = engine.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe', headless=True)
                    cookies = [{'name':c.name, 'value':c.value, 'url':origin} for c in f['client'].cookies.jar]
                    def context():
                        value = browser.new_context(viewport={'width':1440, 'height':1000}, accept_downloads=True)
                        value.add_cookies(cookies)
                        def route(handler):
                            host = urlsplit(handler.request.url).hostname
                            if host in {'127.0.0.1','localhost'} or urlsplit(handler.request.url).scheme in {'data','blob','about'}:
                                handler.continue_()
                            else:
                                receipt['external_requests'].append(host); handler.abort()
                        value.route('**/*', route)
                        return value
                    first = context(); page = first.new_page()
                    page.on('pageerror', lambda error:receipt['page_errors'].append(str(error)))
                    for case in ['fabricated_evidence','fabricated_law','bare_judgment_invalid','malformed_json']:
                        rid = outcomes[case]['result']['review_id']
                        page.goto(origin+'/ui/05-report/?review_id='+rid, wait_until='domcontentloaded')
                        expect(page.locator('#workspace-report-summary')).to_contain_text(rid, timeout=45000)
                        page.get_by_role('tab', name='模型建议', exact=True).click()
                        slot = page.locator('#workspace-report-llm')
                        expect(slot).to_contain_text('本次未返回可展示的模型建议', timeout=45000)
                        assert slot.locator('[data-advisory-id]').count() == 0
                        receipt['ui_negative_checks'].append(case)
                        step(f'browser / {case}: no suggestion controls; empty ledger')
                    result = outcomes['positive']['result']
                    target = origin+'/ui/05-report/?review_id='+result['review_id']
                    page.goto(target, wait_until='domcontentloaded')
                    page.get_by_role('tab', name='模型建议', exact=True).click()
                    slot = page.locator('#workspace-report-llm')
                    expect(slot.locator('[data-advisory-persist-url]')).to_have_count(1, timeout=45000)
                    for decision, wording in [('adopted','模型建议已采纳'), ('rejected','模型建议不采纳')]:
                        slot.locator('[data-advisory-action="'+decision+'"]').click()
                        expect(slot.locator('[data-advisory-decision]')).to_have_text(wording+'（已入采纳台账；不等于人工已复核）', timeout=30000)
                        step('browser / '+decision+': appended to injected physical JSONL ledger')
                    first.close()
                    second = context(); page = second.new_page()
                    page.goto(target, wait_until='domcontentloaded')
                    page.get_by_role('tab', name='模型建议', exact=True).click()
                    slot = page.locator('#workspace-report-llm')
                    expect(slot.locator('[data-adoption-rows] tr')).to_have_count(2, timeout=45000)
                    step('fresh browser context: two ledger records read from file')
                    with page.expect_download(timeout=30000) as download:
                        page.locator('#adoption-export-button').click()
                    package = directory/'export.zip'; download.value.save_as(str(package))
                    with ZipFile(package) as archive:
                        json_data = archive.read('annotations.json'); csv_data = archive.read('annotations.csv')
                    records = json.loads(json_data)['records']
                    assert [row['decision'] for row in records] == ['adopted','rejected']
                    assert all(set(row) == set(ADOPTION_FIELDS) and not row['human_review_completed'] for row in records)
                    (out/'export.json').write_bytes(json_data); (out/'export.csv').write_bytes(csv_data)
                    (out/'fixture-adoption-log.jsonl').write_bytes(store.adoption_path.read_bytes())
                    (out/'history.html').write_text(slot.locator('section[aria-label="建议采纳台账"]').inner_html(), encoding='utf-8')
                    page.screenshot(path=str(directory/'ui.png'), full_page=True)
                    receipt['screenshot'] = (directory/'ui.png').relative_to(ROOT).as_posix()
                    step('native Gradio export: ZIP downloaded; JSON/CSV contain two complete non-gold records')
                    second.close(); browser.close()
            log_before = store.adoption_path.read_bytes()
            item = advisory_items(outcomes['positive']['result'])[0]
            url = '/api/review/'+outcomes['positive']['result']['review_id']+'/adoptions'
            response = f['client'].post(url, json={'suggestion_id':item['id'], 'decision':'adopted'})
            assert response.status_code == 403 and store.adoption_path.read_bytes() == log_before
            assert store.summary()['reviewed_pairs'] == 0 and not store.csv_path.exists()
            receipt.update(records=2, closed_configuration_http_status=403,
                fixture_ledger=store.adoption_path.relative_to(ROOT).as_posix(),
                real_transport_calls=0, mock_transport_calls=7, human_reviewed_pairs=0, exit_code=0)
            step('mock configuration removed: actual closed API HTTP403; existing ledger bytes unchanged')
        except Exception as error:
            receipt['error'] = {'type':type(error).__name__, 'message':str(error)}
            step('probe failed: '+type(error).__name__+' '+str(error))
        finally:
            server.should_exit=True; thread.join(timeout=15); listener.close()
    receipt['actual_llm_enabled_after'] = LLMConfig.from_environment(read_key=False).enabled
    receipt['production_files_unchanged'] = before == {path:digest(Path(path)) for path in before}
    receipt['human_gold_before'] = {key:human_before[key] for key in ['reviewed_pairs','reviewed_edits','metrics']}
    human_after = HumanReviewStore().summary()
    receipt['human_gold_after'] = {key:human_after[key] for key in ['reviewed_pairs','reviewed_edits','metrics']}
    assert receipt['production_files_unchanged'] and not receipt['actual_llm_enabled_after']
    assert receipt['human_gold_before'] == receipt['human_gold_after']
    receipt['finished_at'] = datetime.now().astimezone().isoformat()
    receipt['file_sha256'] = {path.name:digest(path) for path in out.iterdir() if path.is_file()}
    (out/'checks.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    return receipt['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
