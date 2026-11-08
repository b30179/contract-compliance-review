"""合成夹具验证采纳落盘、跨浏览器读回及ZIP导出；不调用模型或真库。"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import io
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
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--api-only', action='store_true', help='只核验实际关闭配置拒写，不运行浏览器。')
    args = parser.parse_args()
    output = args.out_dir.resolve(); output.mkdir(parents=True, exist_ok=False)
    directory = ROOT / '.runtime/w17' / ('adoption-browser-' + secrets.token_hex(8))
    directory.mkdir(parents=True, exist_ok=False)
    os.environ.update(GRADIO_ANALYTICS_ENABLED='False', ANONYMIZED_TELEMETRY='False', PYTHONDONTWRITEBYTECODE='1')
    import uvicorn
    from playwright.sync_api import sync_playwright, expect
    from tests.test_w17_adoption_log import api_fixture, simulated_config
    from src.services.human_review import ADOPTION_LOG, ADOPTION_FIELDS
    from src.services.llm import LLMConfig, LLMAdviser
    if args.api_only:
        from src.services.human_review import advisory_items
        with api_fixture(directory) as fixture:
            result = fixture['result']
            response = fixture['client'].post('/api/review/' + result['review_id'] + '/adoptions',
                json={'suggestion_id': advisory_items(result)[0]['id'], 'decision': 'adopted'})
            assert response.status_code == 403
            assert not fixture['store'].adoption_path.exists() and not fixture['store'].csv_path.exists()
            receipt = {'recorded_at': datetime.now().astimezone().isoformat(), 'command': sys.argv,
                       'run_type': 'synthetic_api_fixture_actual_closed_configuration',
                       'llm_enabled': LLMConfig.from_environment(read_key=False).enabled,
                       'status_code': response.status_code, 'response': response.json(),
                       'adoption_file_exists': False, 'human_gold_file_exists': False,
                       'human_review_completed_pairs': fixture['store'].summary()['reviewed_pairs'],
                       'model_requests': 0, 'exit_code': 0}
            (output / 'checks.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(json.dumps(receipt, ensure_ascii=False))
            return 0
    production_exists = ADOPTION_LOG.exists()
    receipt = {'recorded_at': datetime.now().astimezone().isoformat(), 'command': sys.argv,
               'run_type': 'synthetic_ui_and_sqlite_fixture_not_model_or_human_review',
               'real_llm_enabled': False, 'key_written': False, 'model_requests': 0,
               'configuration_override': '仅本探针进程用构造器夹具模拟已授权条件；不设置真实LLM开关或key',
               'checks': [], 'exit_code': None}
    with api_fixture(directory, with_ui=True) as fixture, \
            patch.object(LLMConfig, 'from_environment', return_value=simulated_config()), \
            patch.object(LLMAdviser, 'advise', side_effect=AssertionError('probe forbids model calls')) as adviser:
        listener = socket.socket(); listener.bind(('127.0.0.1', 0))
        origin = 'http://127.0.0.1:' + str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(fixture['app'], log_level='warning', access_log=False,
                                             timeout_graceful_shutdown=5))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 45
        while not server.started and time.monotonic() < deadline:
            time.sleep(.1)
        cookies = [{'name': cookie.name, 'value': cookie.value, 'url': origin} for cookie in fixture['client'].cookies.jar]
        try:
            assert server.started
            with sync_playwright() as engine:
                browser = engine.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe', headless=True)
                def context():
                    value = browser.new_context(viewport={'width': 1440, 'height': 960}, accept_downloads=True)
                    value.add_cookies(cookies)
                    value.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname
                                in {'127.0.0.1', 'localhost'} or urlsplit(route.request.url).scheme
                                in {'data', 'blob', 'about'} else route.abort())
                    return value
                first = context(); page = first.new_page()
                target = origin + '/ui/05-report/?review_id=' + fixture['result']['review_id']
                page.goto(target, wait_until='domcontentloaded')
                page.get_by_role('tab', name='模型建议', exact=True).click()
                slot = page.locator('#workspace-report-llm')
                expect(slot.locator('[data-advisory-persist-url]')).to_have_count(1, timeout=45000)
                for decision, wording in (('adopted', '模型建议已采纳'), ('rejected', '模型建议不采纳')):
                    slot.locator('[data-advisory-action="' + decision + '"]').click()
                    expect(slot.locator('[data-advisory-decision]')).to_have_text(
                        wording + '（已入采纳台账；不等于人工已复核）', timeout=30000)
                    receipt['checks'].append(decision + '_saved_via_actual_browser_post')
                first.close()
                second = context(); page = second.new_page()
                receipt['export_responses'] = []
                page.on('response', lambda response: receipt['export_responses'].append(
                    {'status': response.status, 'path': urlsplit(response.url).path,
                     'content_type': response.headers.get('content-type'),
                     'content_disposition': response.headers.get('content-disposition')})
                    if '/adoptions/export' in response.url else None)
                page.goto(target, wait_until='domcontentloaded')
                page.get_by_role('tab', name='模型建议', exact=True).click()
                slot = page.locator('#workspace-report-llm')
                expect(slot.locator('[data-adoption-rows] tr')).to_have_count(2, timeout=45000)
                expect(slot.locator('[data-advisory-decision]')).to_contain_text('已入采纳台账', timeout=30000)
                receipt['checks'].append('fresh_browser_context_reads_two_file_records')
                export_url = '/api/review/' + fixture['result']['review_id'] + '/adoptions/export'
                receipt['export_link'] = export_url
                probe = second.request.get(origin + export_url)
                receipt['direct_export_status'] = probe.status
                assert probe.status == 200
                # Chromium download interception can cancel a native attachment.
                # Release only the probe's route hook after the local page loaded;
                # observe all subsequent origins and fail if any is nonlocal.
                second.unroute('**/*')
                seen = []
                second.on('request', lambda request: seen.append(urlsplit(request.url).hostname)
                          if urlsplit(request.url).scheme in {'http', 'https'} else None)
                with page.expect_download(timeout=30000) as download:
                    page.locator('#adoption-export-button').click()
                archive_path = directory / 'export.zip'
                download.value.save_as(str(archive_path))
                receipt['download_request_origins'] = sorted(set(seen))
                assert all(host in {'127.0.0.1', 'localhost'} for host in seen)
                with ZipFile(archive_path) as archive:
                    raw = archive.read('annotations.json'); csv_data = archive.read('annotations.csv')
                    package = json.loads(raw)
                assert len(package['records']) == 2
                assert all(set(row) == set(ADOPTION_FIELDS) and row['human_review_completed'] is False
                           for row in package['records'])
                assert '@' not in raw.decode() and '13800000000' not in raw.decode()
                (output / 'export.json').write_bytes(raw)
                (output / 'export.csv').write_bytes(csv_data)
                history = slot.locator('section[aria-label="建议采纳台账"]')
                (output / 'history.html').write_text(history.inner_html(), encoding='utf-8')
                receipt['checks'].append('downloaded_json_csv_complete_and_masked')
                second.close(); browser.close()
            assert fixture['store'].summary()['reviewed_pairs'] == 0
            assert not fixture['store'].csv_path.exists()
            assert adviser.call_count == 0
            receipt['checks'].append('human_gold_untouched_and_zero_model_calls')
            receipt['exit_code'] = 0
        except Exception as error:
            receipt['exit_code'] = 1
            receipt['error'] = {'type': type(error).__name__, 'message': str(error)}
        finally:
            server.should_exit = True; thread.join(timeout=15); listener.close()
            receipt['server_stopped'] = not thread.is_alive()
            receipt['model_requests'] = adviser.call_count
    assert ADOPTION_LOG.exists() == production_exists
    actual = LLMConfig.from_environment(read_key=False)
    assert not actual.enabled
    receipt['actual_llm_enabled_after_fixture'] = actual.enabled
    receipt['production_log_created'] = ADOPTION_LOG.exists() and not production_exists
    receipt['finished_at'] = datetime.now().astimezone().isoformat()
    receipt['file_sha256'] = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in output.iterdir()}
    (output / 'checks.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    return receipt['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
