"""仅用合成建议验证真实页面的点击与原文定位，不调用模型或真实数据库。"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time
from urllib.parse import urlsplit
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    output = args.out_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    directory = ROOT / '.runtime/w16' / ('advisory-ui-' + secrets.token_hex(8))
    directory.mkdir(parents=True, exist_ok=False)
    for name in tuple(os.environ):
        if name.startswith('CONTRACT_REVIEW_'):
            os.environ.pop(name)
    os.environ.update(CONTRACT_REVIEW_JWT_SECRET=secrets.token_hex(48),
                      GRADIO_ANALYTICS_ENABLED='False', ANONYMIZED_TELEMETRY='False',
                      CONTRACT_REVIEW_LLM_ENABLED='0', CONTRACT_REVIEW_LLM_APPROVED='0')
    import uvicorn
    from playwright.sync_api import sync_playwright, expect
    with patch('src.runtime.configure_runtime'):
        from src.api.workspace import create_workspace_app
        from src.persistence import Database
        from src.services.review import ReviewService, _today
        from tests.test_w16_advisory_ui import synthetic_result
        from tests.test_w4_persistence import fixture_result
        from src.ui.advisory import advice_items

        service = ReviewService(root=directory)
        service._state = {'status': 'ready', 'as_of': _today(), 'message': '合成UI夹具，不准备法规索引'}
        database = Database.for_sqlite_fixture(directory / 'fixture.sqlite3')
        database.migrate()
        app = create_workspace_app(service, database=database, prepare=False)
        facade = app.state.workspace
        principal, cookie = facade.auth.new_anonymous()
        synthetic = synthetic_result()
        result = fixture_result(synthetic['rule_result']['text'].encode())
        result['filename'] = '合成界面夹具-未调用模型.txt'
        result['rule_result'].update(synthetic['rule_result'])
        result['rule_result']['extraction_result']['status'] = 'success'
        result['rule_result']['compliance_result']['status'] = 'success'
        result['llm_result'] = {**synthetic['llm_result'], 'attempted_calls': 0, 'successful_calls': 0,
                                'usage': {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}}
        result['report_markdown'] = '# 合成界面夹具\n\n仅验证呈现契约，未调用模型，不是实际模型建议。'
        facade.repository.save_review(result, principal)
        before_choices = facade.repository.get_review(result['review_id'], principal)
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        origin = 'http://127.0.0.1:' + str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False, timeout_graceful_shutdown=5))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 30
        while not server.started and time.monotonic() < deadline:
            time.sleep(.1)
        receipt = {'recorded_at': datetime.now().astimezone().isoformat(), 'command': sys.argv,
                   'run_type': 'synthetic_ui_fixture_not_model_output', 'llm_enabled': False,
                   'key_configured': False, 'model_requests': 0, 'checks': [], 'exit_code': None}
        try:
            assert server.started
            with sync_playwright() as engine:
                browser = engine.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe', headless=True)
                context = browser.new_context(viewport={'width': 1440, 'height': 960})
                context.add_cookies([{'name': 'contract_anon', 'value': cookie, 'url': origin}])
                context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname in
                              {'127.0.0.1', 'localhost'} or urlsplit(route.request.url).scheme in
                              {'data', 'blob', 'about'} else route.abort())
                page = context.new_page()
                page.goto(origin + '/ui/05-report/?review_id=' + result['review_id'], wait_until='domcontentloaded')
                page.get_by_role('tab', name='模型建议', exact=True).click()
                slot = page.locator('#workspace-report-llm')
                expect(slot).to_contain_text('未启用（作者未开启）', timeout=30000)
                expect(slot.locator('[data-advisory-id]')).to_have_count(1, timeout=30000)
                receipt['checks'].append('closed_slot_and_synthetic_item_visible')
                for choice, label in (('adopted', '已采纳'), ('rejected', '不采纳')):
                    slot.locator('[data-advisory-action="' + choice + '"]').click()
                    expect(slot.locator('[data-advisory-decision]')).to_have_text(label + '（仅当前浏览器会话）')
                    expect(slot.locator('[data-advisory-action="' + choice + '"]')).to_have_attribute('aria-pressed', 'true')
                    receipt['checks'].append(choice + '_clicked')
                fragment = slot.inner_html()
                (output / 'suggestions.html').write_text(fragment, encoding='utf-8')
                slot.locator('[data-advisory-source]').click()
                page.wait_for_url('**/ui/03-review/**', wait_until='domcontentloaded')
                mark = page.locator('#review-document [data-evidence-target]')
                expect(mark).to_have_text(advice_items(result)[0]['evidence'], timeout=30000)
                receipt['checks'].append('exact_original_evidence_highlighted')
                page.go_back(wait_until='domcontentloaded')
                page.get_by_role('tab', name='模型建议', exact=True).click()
                expect(slot.locator('[data-advisory-decision]')).to_have_text('不采纳（仅当前浏览器会话）', timeout=30000)
                receipt['checks'].append('decision_restored_in_same_browser_session')
                saved = facade.repository.get_review(result['review_id'], principal)
                assert saved == before_choices
                receipt['checks'].append('server_review_unchanged_after_choices')
                context.close()
                browser.close()
            receipt['exit_code'] = 0
        except Exception as error:
            receipt['exit_code'] = 1
            receipt['error'] = {'type': type(error).__name__, 'message': str(error)}
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            listener.close()
            database.dispose()
            receipt['server_stopped'] = not thread.is_alive()
            receipt['finished_at'] = datetime.now().astimezone().isoformat()
            receipt['file_sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.glob('*.html')}
            (output / 'checks.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(receipt, ensure_ascii=False))
        return receipt['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
