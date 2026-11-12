"""One-command W31: exclusive local MySQL, real browser UI, screenshots and offline HTML."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
from html import escape
import importlib.metadata
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.w19_delivery_walkthrough import DeliveryWalkthrough
from scripts import w16_delivery_walkthrough as shared
from scripts.w31_e2e_server import local_network_only
from src.rag.resources import peak_memory

SAMPLE = ROOT / 'data/raw/chinese_contracts/beijing-market-contracts/texts/t20191129_722937.txt'
ATTRIBUTION = ROOT / 'docs/reports/evidence/W30/demo/source_attribution.json'
REGRESSION = ROOT / 'docs/reports/evidence/W31/scoring_validation/checks.json'


def evidence_page(destination):
    rows, sources = [], {}
    for dataset in ('gold', 'independent'):
        for mode in ('lexical', 'prior', 'prior_law'):
            source = ROOT / f'docs/reports/evidence/W31/ranking/{dataset}_{mode}/checks.json'
            value = json.loads(source.read_text('utf-8'))
            sources[source.relative_to(ROOT).as_posix()] = shared.sha(source)
            coverage, recall = value['coverage'], value['recall']
            rows.append('<tr>' + ''.join('<td>' + escape(str(x)) + '</td>' for x in
                (dataset, mode, f"{coverage['expected_articles_in_corpus']}/{coverage['expected_articles_total']}",
                 recall['hit_at_3'], recall['mrr'])) + '</tr>')
    regression = json.loads(REGRESSION.read_text('utf-8'))
    sources[REGRESSION.relative_to(ROOT).as_posix()] = shared.sha(REGRESSION)
    tests = regression['pytest.txt']
    body = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>W31 验收证据说明</title>'
            '<style>body{font:18px/1.6 system-ui;background:#f4f6fa;color:#132848;margin:36px}main{background:white;padding:28px;max-width:1200px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd5df;padding:8px}code{font-size:12px;overflow-wrap:anywhere}h1{color:#1e3a8a}</style>'
            '<main><h1>W31 验收证据说明</h1><p>这是验收附页；下列数字直接读取收据，不写入产品页面。</p>'
            '<table><tr><th>数据集</th><th>排序</th><th>在库覆盖</th><th>hit@3</th><th>MRR</th></tr>' + ''.join(rows) + '</table>'
            '<p>评分改动后全量回归：' + escape(tests['summary']) + '；failed=' + str(tests['failed']) + '，skipped=' + str(tests['skipped']) + '</p>'
            '<p>日期固定2026-11-01；候选仅供复核。独立集保留引用，人工抽检仍为0。</p><h2>数字来源与 SHA256</h2>'
            + ''.join('<p><code>' + escape(path) + '<br>' + sha + '</code></p>' for path, sha in sources.items()) + '</main></html>')
    destination.write_text(body, encoding='utf-8')
    return sources


class W31Walkthrough(DeliveryWalkthrough):
    def __init__(self, output, base, *, timeout=300):
        super().__init__(output, base, timeout=timeout)
        self.workspace = ROOT / '.runtime/w31' / self.output.name
        self.workspace.mkdir(parents=True, exist_ok=False)
        self.state.update(scope='real exclusive MySQL + actual uvicorn/Gradio clicks + existing candidate snapshot copy; no main database connections',
                          workspace=self.workspace.as_posix(), capture='Playwright page.screenshot + complete step/service/MySQL/request logs; no video dependency',
                          shots=[], expected_actual=[], dependencies={name: importlib.metadata.version(name)
                              for name in ('PyMySQL', 'playwright', 'gradio', 'fastapi', 'uvicorn', 'chromadb')})
        self.state['source_hashes'] = {p: shared.sha(ROOT / p) for p in ('scripts/w31_delivery_walkthrough.py', 'scripts/w31_e2e_server.py',
            'src/api/workspace.py', 'src/ui/workspace.py', 'src/rag/index.py', 'src/rag/ranking.py', 'src/rag/law_names.py')}
        self.login_password = secrets.token_urlsafe(24)
        self.private.append(self.login_password)

    def prepare(self):
        from pymysql.err import OperationalError
        with self.step('初始化独占MySQL数据目录', ['mysqld --no-defaults --initialize-insecure (new datadir)']) as row:
            row['result'] = self.run_command([str(shared.MYSQL), '--no-defaults', '--initialize-insecure',
                '--basedir=' + str(shared.MYSQL.parents[1]), '--datadir=' + str(self.datadir), '--console'])
        with self.step('启动独占MySQL并确认归属', ['mysqld --no-defaults (owned new loopback port)']) as row:
            command = [str(shared.MYSQL), '--no-defaults', '--basedir=' + str(shared.MYSQL.parents[1]),
                '--datadir=' + str(self.datadir), '--bind-address=127.0.0.1', f'--port={self.db_port}',
                '--mysqlx=OFF', '--pid-file=' + str(self.base / 'mysql.pid'), '--console']
            with (self.logs / 'mysql.txt').open('xb') as log:
                self.mysql = subprocess.Popen(command, env=self.environment, stdout=log, stderr=subprocess.STDOUT,
                                              creationflags=subprocess.CREATE_NO_WINDOW)
            deadline = time.monotonic() + 60
            while True:
                if self.mysql.poll() is not None:
                    raise RuntimeError('owned MySQL exited; see mysql.txt')
                try:
                    connection = self.connection(password='')
                    break
                except (OSError, OperationalError):
                    if time.monotonic() > deadline:
                        raise TimeoutError('owned MySQL readiness timeout')
                    time.sleep(0.3)
            with connection:
                row['identity'] = self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (self.db_password,))
            row.update(command=command, pid=self.mysql.pid)
        self.environment.update(CONTRACT_REVIEW_DB_HOST='127.0.0.1', CONTRACT_REVIEW_DB_PORT=str(self.db_port),
            CONTRACT_REVIEW_DB_USER='root', CONTRACT_REVIEW_DB_NAME='contract_review', CONTRACT_REVIEW_DB_PASSWORD=self.db_password,
            CONTRACT_REVIEW_JWT_SECRET=self.private[1], CONTRACT_REVIEW_LLM_ENABLED='0', CONTRACT_REVIEW_LLM_APPROVED='0',
            CONTRACT_REVIEW_SMTP_ENABLED='0', CONTRACT_REVIEW_SMTP_APPROVED='0', CONTRACT_REVIEW_OCR_ENABLED='0',
            CONTRACT_REVIEW_VERIFY_NUMBERS='0')
        for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS', 'RAYON_NUM_THREADS'):
            self.environment[key] = '1'
        with self.step('运行既有数据库初始化与迁移', [sys.executable, '-B', 'scripts/prepare_database.py']) as row:
            row['result'] = self.run_command([sys.executable, '-B', 'scripts/prepare_database.py'], cwd=ROOT)
            with self.connection() as connection:
                row['identity'] = self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute('SELECT @@version, CURRENT_USER()')
                    version, account = cursor.fetchone()
                    cursor.execute('SELECT version FROM contract_review.schema_migrations ORDER BY version')
                    versions = [r[0] for r in cursor.fetchall()]
                    cursor.execute('SELECT COUNT(*) FROM contract_review.reviews')
                    empty = cursor.fetchone()[0] == 0
            row.update(mysql_version=version, account=account, database='contract_review', migration_versions=versions, initially_empty=empty)
            # Fresh creation records business v1 + auth v2; v3 is a forward upgrade
            # for legacy databases, not a mandatory extra row on a current fresh schema.
            assert empty and {1, 2}.issubset(versions)
            assert 'database.health=ready auth=ready' in row['result']['output']

    def start(self):
        command = [sys.executable, '-B', 'scripts/w31_e2e_server.py', '--workspace', str(self.workspace),
                   '--port', str(self.app_port), '--evidence', str(self.output)]
        with self.step('启动真实uvicorn与九页Gradio', command) as row:
            with (self.logs / 'service.txt').open('xb') as log:
                self.app = subprocess.Popen(command, cwd=ROOT, env=self.environment, stdout=log, stderr=subprocess.STDOUT,
                                            creationflags=subprocess.CREATE_NO_WINDOW)
            deadline = time.monotonic() + 120
            while True:
                if self.app.poll() is not None:
                    raise RuntimeError('real server exited: see service.txt')
                try:
                    health = self.request_health()
                    if health.get('status') == 'ready':
                        break
                except OSError:
                    pass
                if time.monotonic() > deadline:
                    raise TimeoutError('real server readiness timeout')
                time.sleep(0.5)
            listeners = self.listeners(self.app_port)
            row.update(health=health, listener=listeners, launch_pid=self.app.pid)
            server_pids = {int(pid) for pid in re.findall(r'Started server process \[(\d+)\]',
                          (self.logs / 'service.txt').read_text('utf-8', errors='replace'))}
            assert len(listeners) == 1 and listeners[0]['pid'] in server_pids
            # Windows venv python.exe may be a redirector with a child interpreter.
            if listeners[0]['pid'] != self.app.pid:
                query = ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                         f'Get-CimInstance Win32_Process -Filter "ProcessId={listeners[0]["pid"]}" -ErrorAction Stop | Select-Object -ExpandProperty ParentProcessId']
                parent = int(self.run_command(query, timeout=15)['output'].strip())
                row.update(parent_pid=parent, parent_query=query)
                assert parent == self.app.pid
            assert health['database']['status'] == 'ready' and health['indexed_count'] == 23784

    def shot(self, page, name, expected, actual, *, full_page=False):
        path = self.output / (name + '.png')
        # Keep report/trace captures readable and avoid Chrome stitching a >16k
        # pixel page; the complete downloaded HTML is retained alongside them.
        page.screenshot(path=str(path), full_page=full_page, timeout=30000)
        item = {'step': name, 'path': path.relative_to(ROOT).as_posix(), 'sha256': shared.sha(path)}
        self.state['shots'].append(item)
        self.state['expected_actual'].append({'step': name, 'expected': expected, 'actual': actual, 'screenshot': item['path']})
        self.save()

    def browser(self):
        from playwright.sync_api import sync_playwright, expect
        from scripts.w30_demo import verify_offline
        metric_sources = evidence_page(self.output / 'evidence.html')
        self.state['displayed_metric_sources'] = metric_sources
        blocked, errors = set(), []
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=str(shared.CHROME), headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
            def route(request):
                address = urlsplit(request.request.url)
                if address.scheme in {'file', 'data', 'blob', 'about'} or address.hostname in {'127.0.0.1', 'localhost'}:
                    request.continue_()
                else:
                    blocked.add(address.hostname or address.scheme)
                    request.abort()
            context.route('**/*', route)
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            def response_log(response):
                parsed = urlsplit(response.url)
                if parsed.hostname in {'127.0.0.1', 'localhost'}:
                    with (self.output / 'requests.txt').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps({'method': response.request.method, 'path': parsed.path, 'status': response.status,
                                                 'at': shared.now()}, ensure_ascii=False) + '\n')
            page.on('response', response_log)
            try:
                with self.step('展示直接读取收据的验收数字', ['file evidence.html']) as row:
                    page.goto((self.output / 'evidence.html').as_uri(), wait_until='load')
                    self.shot(page, '00-metrics', '显示三组覆盖/hit@3/MRR和评分回归数，并列来源', '已从7个JSON读取，页面附逐文件SHA256', full_page=True)
                    row['sources'] = metric_sources
                with self.step('在真实页面注册隔离账户', ['UI register form; no credentials logged']) as row:
                    page.goto(self.origin + '/ui/08-auth-library/', wait_until='domcontentloaded', timeout=60000)
                    page.get_by_role('tab', name='账户与认领', exact=True).click(timeout=45000)
                    form = page.locator('form[action="/api/auth/register"]')
                    form.locator('input[name=login]').fill('w31-' + secrets.token_hex(6) + '@example.invalid')
                    form.locator('input[name=password]').fill(self.login_password)
                    with page.expect_response(lambda response: urlsplit(response.url).path == '/api/auth/register') as registration:
                        form.get_by_role('button', name='注册', exact=True).click()
                    assert registration.value.status == 303
                    # After redirect the default contracts tab is active; Gradio
                    # unmounts the account tab, so its hidden form is not a readiness signal.
                    expect(page.locator('#library-rows')).to_be_visible(timeout=45000)
                    identity = context.request.get(self.origin + '/api/auth/me').json()
                    assert identity['kind'] == 'user', identity
                    row['identity'] = {'kind': identity['kind']}
                    self.shot(page, '01-account-registered', '真实注册返回用户身份，资料库初始为空', 'GET /api/auth/me kind=' + identity['kind'])
                with self.step('真实浏览器访问上传页并选择公开合同', ['UI file input']) as row:
                    page.goto(self.origin + '/ui/02-upload/', wait_until='domcontentloaded', timeout=60000)
                    expect(page.locator('#workspace-review-submit')).to_be_visible(timeout=45000)
                    self.shot(page, '01-upload-ready', '真实MySQL和候选快照就绪，默认仅离线规则', page.locator('#workspace-review-mode').inner_text())
                    page.locator('#workspace-contract-file input[type=file]').set_input_files(str(SAMPLE))
                    expect(page.get_by_text(SAMPLE.name, exact=False).first).to_be_visible(timeout=30000)
                    self.shot(page, '02-file-selected', '公开道路货物运输模板成功上传，未改原文', SAMPLE.name + ' SHA256=' + shared.sha(SAMPLE))
                    row.update(input_path=SAMPLE.relative_to(ROOT).as_posix(), input_sha256=shared.sha(SAMPLE))
                with self.step('点击审查并打开本次报告', ['click #workspace-review-submit', 'click 查看本次合规报告']) as row:
                    clicked = time.perf_counter()
                    page.locator('#workspace-review-submit').click()
                    link = page.locator('#workspace-review-result a[href*="/ui/05-report/?review_id="]')
                    expect(link).to_be_visible(timeout=180000)
                    result_seconds = round(time.perf_counter() - clicked, 6)
                    rid = parse_qs(urlsplit(link.get_attribute('href')).query)['review_id'][0]
                    self.shot(page, '03-review-returned', '实际规则链路返回本次报告入口', page.locator('#workspace-review-result').inner_text())
                    link.click()
                    page.wait_for_url('**/ui/05-report/**', wait_until='domcontentloaded', timeout=60000)
                    expect(page.locator('#workspace-report-summary')).to_contain_text(SAMPLE.name, timeout=60000)
                    self.state['click_to_report_seconds'] = round(time.perf_counter() - clicked, 6)
                    response = context.request.get(self.origin + '/api/review/' + rid)
                    assert response.status == 200
                    payload = response.json()
                    state = payload['rule_result']
                    findings = state['compliance_result']['findings']
                    candidates = [c for finding in findings for c in finding.get('candidates', [])]
                    assert candidates and all(c.get('ranking', {}).get('backend') == 'topic-prior-law-v1' for c in candidates)
                    assert payload['llm_result']['attempted_calls'] == 0
                    self.state.update(review_id=rid, candidate_occurrences=len(candidates),
                        clauses=len(state['clauses']), findings=len(findings), risk_score=state['compliance_result']['risk_score'],
                        rule_signals=state['compliance_result']['summary'], llm_attempted_calls=0)
                    (self.output / 'review.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                    row.update(review_id=rid, click_to_result_seconds=result_seconds, click_to_report_seconds=self.state['click_to_report_seconds'])
                    self.shot(page, '04-report', '本次合规报告显示真实规则信号、未判定和人工复核提示', page.locator('#workspace-report-summary').inner_text())
                with self.step('真实点击导出离线HTML', ['confirm export', 'click prepare download', 'click protected HTML link']) as row:
                    page.locator('#report-export-confirm input').check()
                    expect(page.locator('#report-export')).to_be_enabled(timeout=30000)
                    page.locator('#report-export').click()
                    html_link = page.locator('#workspace-report-download a[href$="/report.html"]')
                    expect(html_link).to_be_visible(timeout=30000)
                    self.shot(page, '05-export-ready', '确认后提供受身份保护的Markdown和HTML下载', page.locator('#workspace-report-download').inner_text())
                    with page.expect_download(timeout=30000) as download_event:
                        html_link.click()
                    download = download_event.value
                    assert not download.failure()
                    download.save_as(str(self.output / 'report.html'))
                    row.update(filename=download.suggested_filename, sha256=shared.sha(self.output / 'report.html'))
                with self.step('核对真实MySQL持久化与跨身份拒绝', ['SQL on verified own datadir', 'GET protected HTML from another context']) as row:
                    with self.connection() as connection:
                        row['identity'] = self.identity(connection)
                        with connection.cursor() as cursor:
                            cursor.execute('SELECT id,filename,input_sha256,JSON_UNQUOTE(JSON_EXTRACT(result_json,"$.review_id")) FROM contract_review.reviews WHERE id=%s', (rid,))
                            persisted = cursor.fetchone()
                            cursor.execute('SELECT owner_kind FROM contract_review.contracts WHERE id=(SELECT contract_id FROM contract_review.reviews WHERE id=%s)', (rid,))
                            owner = cursor.fetchone()[0]
                            cursor.execute('SELECT COUNT(*) FROM contract_review.users')
                            users = cursor.fetchone()[0]
                    assert persisted == (rid, SAMPLE.name, shared.sha(SAMPLE), rid) and owner == 'user' and users == 1
                    row.update(persisted_review=list(persisted), owner_kind=owner, registered_users=users)
                    other = browser.new_context()
                    try:
                        denied = other.request.get(self.origin + '/api/review/' + rid + '/report.html')
                        assert denied.status == 404
                        row['other_identity_status'] = denied.status
                    finally:
                        other.close()
                with self.step('断网打开已下载HTML并核对溯源', ['offline browser file report.html']) as row:
                    offline = browser.new_context(viewport={'width': 1440, 'height': 1000}, offline=True)
                    try:
                        viewer = offline.new_page()
                        external = []
                        viewer.on('request', lambda request: external.append(request.url) if urlsplit(request.url).scheme in {'http', 'https'} else None)
                        viewer.goto((self.output / 'report.html').as_uri(), wait_until='load')
                        assert viewer.evaluate('navigator.onLine') is False and not external
                        self.shot(viewer, '06-offline-report', '断网阅读真实下载文件，候选与时效提示保留', 'navigator.onLine=false；external_requests=0')
                        viewer.locator('.trace').first.scroll_into_view_if_needed()
                        self.shot(viewer, '07-offline-trace', '每个候选附独立溯源面板', f"trace_panels={viewer.locator('.trace').count()}，候选={len(candidates)}")
                        row.update(navigator_online=viewer.evaluate('navigator.onLine'), external_requests=len(external),
                                   trace_panels=viewer.locator('.trace').count(), candidate_occurrences=len(candidates))
                    finally:
                        offline.close()
                self.state.update(browser_version=browser.version, browser_page_errors=errors, blocked_external_domains=sorted(blocked), peak_memory=peak_memory())
                assert not errors
                # Source attribution is copied byte-for-byte; no raw source documents are staged.
                (self.output / 'source_attribution.json').write_bytes(ATTRIBUTION.read_bytes())
            finally:
                if self.state['errors']:
                    page.screenshot(path=str(self.output / 'failure.png'), full_page=True)
                context.close()
                browser.close()
        # The W30 helper owns its own Sync Playwright manager. Run it only after
        # this manager closes, rather than nesting two sync managers in one loop.
        with self.step('按W30原口径完整复核离线文件', ['w30_demo.verify_offline(downloaded HTML)']) as row:
            self.state['offline'] = verify_offline(self.output / 'report.html', len(candidates))
            row.update(**self.state['offline'])

    def stop_app(self):
        with self.step('优雅停止本轮真实服务并收集OS峰值', ['owned workspace stop request; uvicorn should_exit']) as row:
            if self.app is None:
                row['started'] = False
                return
            if self.app.poll() is None:
                (self.workspace / 'server-stop.request').write_bytes(b'stop owned W31 server\n')
                try:
                    self.app.wait(timeout=40)
                except subprocess.TimeoutExpired:
                    super().stop_app()
                    raise
            row.update(exit_code=self.app.returncode, listeners_after=self.listeners(self.app_port))
            assert self.app.returncode == 0 and not row['listeners_after']
            memory_path = self.output / 'server_memory.json'
            assert memory_path.is_file()
            memory = json.loads(memory_path.read_text('utf-8'))
            row['peak_memory'] = memory['peak_memory']
            assert row['peak_memory']['peak_working_set_bytes'] <= 1_300_000_000


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--out-root', type=Path, default=ROOT / 'docs/reports/evidence/W31')
    args = parser.parse_args(argv)
    if not args.run:
        print('Plan: exclusive local MySQL -> existing migrations -> real uvicorn -> browser register/upload/review/export -> offline HTML -> screenshots/logs -> stop only owned processes')
        return 0
    out_root = args.out_root.resolve()
    if not out_root.is_relative_to(ROOT / 'docs/reports/evidence/W31'):
        parser.error('W31 evidence root required')
    local_network_only()
    stamp = datetime.now().strftime('%Y%m%dT%H%M%S') + '-' + secrets.token_hex(4)
    output = out_root / ('e2e_' + stamp)
    base = Path(tempfile.gettempdir()) / ('w31-mysql-' + secrets.token_hex(10))
    runner = W31Walkthrough(output, base)
    result = runner.execute()
    print(json.dumps({'evidence': output.relative_to(ROOT).as_posix(), 'exit_code': result}, ensure_ascii=False))
    return result


if __name__ == '__main__':
    raise SystemExit(main())
