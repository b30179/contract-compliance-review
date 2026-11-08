"""Verify native batch form with generated PDFs, SQLite and a new tiny law index."""
from pathlib import Path
import argparse
import hashlib
import json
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
    out = args.out_dir.resolve(); out.mkdir(parents=True, exist_ok=False)
    directory = ROOT/'.runtime/w18'/('browser-b-'+uuid4().hex)
    directory.mkdir(parents=True)
    from tests.test_w17_adoption_log import api_fixture
    from tests.test_w18_batch_review import pdf_bytes, image_pdf_bytes, zip_bytes, TEXT, prepare_small_index
    from playwright.sync_api import sync_playwright, expect
    import uvicorn
    receipt = {'run_type': 'generated_fixture_not_business_results', 'external_requests': [], 'page_errors': [], 'cycles': [], 'exit_code': 1}
    files = [('主合同.pdf', pdf_bytes()), ('附件清单.pdf', pdf_bytes(text=TEXT+'附件内容。')),
             ('补充协议.pdf', pdf_bytes(text='合成补充协议，不是业务事实。适用合同法。')),
             ('扫描附件.pdf', image_pdf_bytes())]
    for name, data in files:
        (directory/name).write_bytes(data)
    (directory/'合同包.zip').write_bytes(zip_bytes(files))
    with api_fixture(directory/'app', with_ui=True) as f:
        receipt['index'] = {key: value for key, value in prepare_small_index(f['app'].state.workspace.service).items()
                            if key in {'status', 'as_of', 'indexed_count', 'build_mode'}}
        listener = socket.socket(); listener.bind(('127.0.0.1', 0))
        origin = 'http://127.0.0.1:'+str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(f['app'], log_level='error', access_log=False, timeout_graceful_shutdown=5))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True); thread.start()
        deadline = time.monotonic()+45
        while not server.started and time.monotonic() < deadline:
            time.sleep(.1)
        try:
            assert server.started
            with patch('src.data_loader.ocr_runtime.OcrRuntime.recognize', side_effect=AssertionError('Batch must not call OCR')) as ocr, sync_playwright() as engine:
                browser = engine.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe', headless=True)
                context = browser.new_context(viewport={'width':1440, 'height':1000}, accept_downloads=True)
                context.add_cookies([{'name': c.name, 'value': c.value, 'url': origin} for c in f['client'].cookies.jar])
                def route(handler):
                    host = urlsplit(handler.request.url).hostname
                    if host in {'127.0.0.1', 'localhost'} or urlsplit(handler.request.url).scheme in {'data','blob','about'}:
                        handler.continue_()
                    else:
                        receipt['external_requests'].append(host); handler.abort()
                context.route('**/*', route)
                page = context.new_page()
                page.on('pageerror', lambda error: receipt['page_errors'].append(str(error)))
                page.goto(origin+'/ui/02-upload/', wait_until='domcontentloaded')
                page.get_by_text('合同包批量审查（PDF／ZIP）', exact=True).click()
                area = page.locator('#workspace-batch-review')
                expect(page.locator('[data-batch-ready="1"]')).to_have_count(1, timeout=45000)
                for kind, paths in [('multi_pdf', [directory/name for name, _ in files]), ('zip', [directory/'合同包.zip'])]:
                    area.locator('[data-batch-files]').set_input_files([str(path) for path in paths])
                    area.locator('[data-batch-inspect]').click()
                    expect(area.locator('[data-batch-status]')).to_contain_text('清单已读取', timeout=45000)
                    assert area.locator('[data-batch-role]').count() == 4
                    area.locator('[data-batch-start]').click()
                    expect(area.locator('[data-batch-status]')).to_contain_text('成功3件，失败1件', timeout=60000)
                    expect(area.locator('[data-batch-status]')).to_contain_text('规则总命中2条次')
                    expect(area.locator('[data-batch-manifest]')).to_contain_text('需单独开启 OCR 审查')
                    assert area.locator('[data-batch-links] a').count() == 3
                    with page.expect_download(timeout=30000) as download:
                        area.locator('[data-batch-download]').click()
                    target = directory/(kind+'-report.md'); download.value.save_as(str(target))
                    content = target.read_bytes()
                    assert content.decode('utf-8') == area.locator('[data-batch-report]').text_content()
                    (out/(kind+'-report.md')).write_bytes(content)
                    receipt['cycles'].append({'kind':kind, 'status':area.locator('[data-batch-status]').inner_text(),
                        'reports':3, 'failed_members':1, 'hit_count':2, 'download_sha256':hashlib.sha256(content).hexdigest()})
                receipt['ocr_calls'] = ocr.call_count
                assert ocr.call_count == 0
                page.screenshot(path=str(directory/'ui.png'), full_page=True)
                receipt['screenshot'] = (directory/'ui.png').relative_to(ROOT).as_posix()
                context.close(); browser.close()
            receipt['exit_code'] = 0
        except Exception as error:
            receipt['error'] = {'type':type(error).__name__, 'message':str(error)}
        finally:
            server.should_exit=True; thread.join(timeout=15); listener.close()
            (out/'checks.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    return receipt['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
