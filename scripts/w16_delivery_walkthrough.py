"""Windows 交付走查：新源码目录、独占 MySQL 实例、冷建法规索引。

仅 --run 执行。复用已安装的依赖，不安装软件，不连接现有数据库，保留临时目录。
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit, parse_qs
from urllib.request import ProxyHandler, build_opener
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MYSQL = Path('C:/Program Files/MySQL/MySQL Server 9.5/bin/mysqld.exe')
CHROME = Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
SAMPLE = ('W16交付合成采购合同（自动化测试，无真实交易或个人信息）\n'
          '合同编号：W16-DEMO\n出卖人：合成供方甲\n买受人：合成采购方乙\n'
          '金额：100元（合成金额）\n期限：自交付验收后十日内履行\n'
          '第一条 交付与验收\n双方核对合成清单后办理验收。\n'
          '第二条 违约责任\n乙方在任何情况下均不承担任何责任。\n')


def now():
    return datetime.now().astimezone().isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean_environment(environment):
    result = {key: value for key, value in environment.items()
              if not key.startswith('CONTRACT_REVIEW_')}
    result.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
                  GRADIO_ANALYTICS_ENABLED='False', ANONYMIZED_TELEMETRY='False',
                  HF_HUB_DISABLE_TELEMETRY='1', LANGSMITH_TRACING='false',
                  LANGCHAIN_TRACING_V2='false', NO_PROXY='127.0.0.1,localhost')
    return result


def fresh_directory(path, source=ROOT):
    path, source = Path(path).resolve(), Path(source).resolve()
    if path.exists() or path == source or path.is_relative_to(source):
        raise ValueError('走查根必须是仓库之外尚不存在的新目录。')
    path.mkdir(parents=True, exist_ok=False)
    return path


def extract_source(archive, target):
    target = Path(target).resolve()
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            relative = PurePosixPath(entry.filename)
            if (relative.is_absolute() or '..' in relative.parts or '\\' in entry.filename
                    or ':' in entry.filename or (entry.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError('源码归档包含不安全路径或链接。')
            if not (target / entry.filename).resolve().is_relative_to(target):
                raise ValueError('源码归档路径越界。')
        source.extractall(target)


def verify_mysql_identity(row, directory, port):
    if (int(row[1]) != port or port == 3306
            or Path(str(row[0])).resolve() != Path(directory).resolve()):
        raise RuntimeError('MySQL 端口或数据目录不属于本次走查，拒绝操作。')


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


class Walkthrough:
    def __init__(self, output, base, *, timeout=1800):
        self.output = Path(output).resolve()
        self.output.mkdir(parents=True, exist_ok=False)
        self.base = fresh_directory(base)
        self.project, self.datadir = self.base / 'fresh project', self.base / 'mysql-data'
        self.logs = self.base / 'logs'
        self.logs.mkdir()
        self.timeout = timeout
        self.records, self.private = [], []
        self.app = self.mysql = None
        self.db_password = secrets.token_hex(24)
        self.private.extend((self.db_password, secrets.token_hex(48)))
        self.environment = clean_environment(os.environ)
        self.db_port, self.app_port = free_port(), free_port()
        while self.app_port == self.db_port:
            self.app_port = free_port()
        self.origin = f'http://127.0.0.1:{self.app_port}'
        self.head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        self.state = {'recorded_at': now(), 'head': self.head, 'command': sys.argv,
                      'scope': '本机新目录、新物理MySQL实例、新索引；复用现有venv与软件',
                      'base': self.base.as_posix(), 'project': self.project.as_posix(),
                      'db_port': self.db_port, 'app_port': self.app_port, 'steps': self.records,
                      'completed': False, 'exit_code': None, 'errors': []}
        self.save()

    def safe(self, value):
        text = json.dumps(value, ensure_ascii=False)
        for secret in self.private:
            text = text.replace(secret, '[REDACTED]')
        return json.loads(text)

    def save(self):
        (self.output / 'checks.json').write_text(
            json.dumps(self.safe(self.state), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    @contextmanager
    def step(self, name, command):
        row = {'step': name, 'command': command, 'started_at': now(), 'status': 'running'}
        self.records.append(row)
        started = time.perf_counter()
        self.save()
        print(name, flush=True)
        try:
            yield row
            row['status'] = 'ok'
        except Exception as error:
            row['status'] = 'failed'
            row['error'] = {'type': type(error).__name__, 'message': str(error)}
            self.state['errors'].append({'step': name, **row['error']})
            raise
        finally:
            row.update(ended_at=now(), seconds=round(time.perf_counter() - started, 3))
            self.save()

    def run_command(self, command, *, cwd=None, timeout=300):
        result = subprocess.run(command, cwd=cwd or self.base, env=self.environment,
                                capture_output=True, text=True, encoding='utf-8', errors='replace',
                                timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
        detail = {'command': command, 'exit_code': result.returncode,
                  'output': result.stdout, 'error_output': result.stderr}
        if result.returncode:
            raise RuntimeError(json.dumps(self.safe(detail), ensure_ascii=False))
        return detail

    def connection(self, password=None):
        import pymysql
        return pymysql.connect(host='127.0.0.1', port=self.db_port, user='root',
                               password=self.db_password if password is None else password,
                               connect_timeout=2, read_timeout=5, write_timeout=5, autocommit=True)

    def identity(self, connection):
        with connection.cursor() as cursor:
            cursor.execute('SELECT @@datadir, @@port')
            row = cursor.fetchone()
        verify_mysql_identity(row, self.datadir, self.db_port)
        return {'datadir': Path(row[0]).as_posix(), 'port': int(row[1])}

    def request_health(self):
        opener = build_opener(ProxyHandler({}))
        with opener.open(self.origin + '/api/health', timeout=4) as response:
            return json.load(response)

    def prepare(self):
        from pymysql.err import OperationalError

        with self.step('准备全新源码目录', ['git', 'archive', self.head]) as row:
            archive = self.base / 'source.zip'
            row['archive'] = self.run_command(['git', 'archive', '--format=zip', '-o', str(archive), self.head], cwd=ROOT)
            extract_source(archive, self.project)
            assert not (self.project / '.runtime').exists()
            assert not (self.project / 'data/indexes').exists()
            laws = ROOT / 'data/processed/laws.jsonl'
            destination = self.project / 'data/processed/laws.jsonl'
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(laws, destination)
            assert sha(laws) == sha(destination)
            row['laws'] = {'bytes': destination.stat().st_size, 'sha256': sha(destination),
                           'source': '仅复制公开法规JSONL，不复制已有索引或业务数据库'}
            row['venv'] = self.run_command([os.environ.get('COMSPEC', 'cmd.exe'), '/d', '/c',
                                            'mklink', '/J', str(self.project / '.venv'), str(ROOT / '.venv')])
            assert (self.project / '.venv').resolve() == (ROOT / '.venv').resolve()
        with self.step('初始化独占MySQL数据目录', [str(MYSQL), '--no-defaults', '--initialize-insecure']) as row:
            row['result'] = self.run_command([str(MYSQL), '--no-defaults', '--initialize-insecure',
                                             '--basedir=' + str(MYSQL.parents[1]),
                                             '--datadir=' + str(self.datadir), '--console'])
        with self.step('启动独占MySQL并确认归属', [str(MYSQL), '--no-defaults', f'--port={self.db_port}']) as row:
            args = [str(MYSQL), '--no-defaults', '--basedir=' + str(MYSQL.parents[1]),
                    '--datadir=' + str(self.datadir), '--bind-address=127.0.0.1',
                    f'--port={self.db_port}', '--mysqlx=OFF',
                    '--pid-file=' + str(self.base / 'mysql.pid'), '--console']
            with (self.logs / 'mysql.txt').open('wb') as stream:
                self.mysql = subprocess.Popen(args, stdout=stream, stderr=subprocess.STDOUT,
                                              env=self.environment, creationflags=subprocess.CREATE_NO_WINDOW)
            deadline = time.monotonic() + 60
            while True:
                if self.mysql.poll() is not None:
                    raise RuntimeError('独占MySQL进程退出；见mysql.txt。')
                try:
                    connection = self.connection(password='')
                    break
                except (OSError, OperationalError):
                    if time.monotonic() >= deadline:
                        raise TimeoutError('独占MySQL启动超时。')
                    time.sleep(0.5)
            with connection:
                row['identity'] = self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (self.db_password,))
            row['pid'] = self.mysql.pid
        with self.step('准备.env', ['复制env.example并只设置走查专用配置；密码不回显']) as row:
            settings = {
                'CONTRACT_REVIEW_PORT': str(self.app_port), 'CONTRACT_REVIEW_HOST': '127.0.0.1',
                'CONTRACT_REVIEW_DB_HOST': '127.0.0.1', 'CONTRACT_REVIEW_DB_PORT': str(self.db_port),
                'CONTRACT_REVIEW_DB_USER': 'root', 'CONTRACT_REVIEW_DB_NAME': 'contract_review',
                'CONTRACT_REVIEW_DB_PASSWORD': self.db_password, 'CONTRACT_REVIEW_JWT_SECRET': self.private[1],
                'CONTRACT_REVIEW_LLM_ENABLED': '0', 'CONTRACT_REVIEW_LLM_APPROVED': '0',
                'CONTRACT_REVIEW_SMTP_ENABLED': '0', 'CONTRACT_REVIEW_SMTP_APPROVED': '0',
                'CONTRACT_REVIEW_OCR_ENABLED': '0', 'CONTRACT_REVIEW_VERIFY_NUMBERS': '0',
            }
            example = (self.project / 'env.example').read_text(encoding='utf-8')
            # Replace active values in the template, then append the explicit closed gates.
            lines = [line for line in example.splitlines() if line.partition('=')[0] not in settings]
            lines.extend(f'{key}={value}' for key, value in settings.items())
            (self.project / '.env').write_text('\n'.join(lines) + '\n', encoding='utf-8')
            row.update(keys=sorted(settings), llm_enabled=False, llm_key_written=False,
                       mysql='本轮新建物理实例，未连接3306')

    def start(self):
        command = [os.environ.get('COMSPEC', 'cmd.exe'), '/d', '/c', r'.\start.bat']
        with self.step('按README启动服务', command) as row:
            with (self.logs / 'service.txt').open('wb') as stream:
                self.app = subprocess.Popen(command, cwd=self.project, env=self.environment,
                                            stdout=stream, stderr=subprocess.STDOUT,
                                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            row['pid'] = self.app.pid
            deadline = time.monotonic() + 120
            while True:
                if self.app.poll() is not None:
                    raise RuntimeError('start.bat进程退出；见service.txt。')
                try:
                    health = self.request_health()
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError('服务健康接口未在120秒内可访问。')
                    time.sleep(1)
            row['first_health'] = health
            assert health['database']['status'] == 'ready', health['database']
        with self.step('等待首次冷建索引就绪', ['GET ' + self.origin + '/api/health']) as row:
            samples, start = [], time.perf_counter()
            deadline = time.monotonic() + self.timeout
            while True:
                health = self.request_health()
                samples.append({'at': now(), 'elapsed_seconds': round(time.perf_counter() - start, 3),
                                'status': health['status']})
                row['samples'] = samples
                self.save()
                if health['status'] == 'ready':
                    row['final_health'] = health
                    break
                if health['status'] == 'failed':
                    raise RuntimeError(json.dumps(health, ensure_ascii=False))
                if time.monotonic() >= deadline:
                    raise TimeoutError('新索引准备超出走查等待上限；不修改产品门槛。')
                time.sleep(5)
            with self.connection() as connection:
                row['mysql_identity'] = self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute('SELECT version FROM contract_review.schema_migrations ORDER BY version')
                    row['schema_versions'] = [entry[0] for entry in cursor.fetchall()]

    def browser(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=str(CHROME), headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 960})
            blocked = set()
            def route(request):
                address = urlsplit(request.request.url)
                if address.scheme in {'data', 'blob', 'about'} or address.hostname in {'127.0.0.1', 'localhost'}:
                    request.continue_()
                else:
                    blocked.add(address.hostname or address.scheme)
                    request.abort()
            context.route('**/*', route)
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            try:
                with self.step('访问上传页面', ['GET ' + self.origin + '/ui/02-upload/']) as row:
                    response = page.goto(self.origin + '/ui/02-upload/', wait_until='domcontentloaded', timeout=60000)
                    expect(page.locator('#workspace-review-submit')).to_be_visible(timeout=45000)
                    row.update(status_code=response.status, title=page.title(), url=page.url)
                sample = self.base / 'w16-synthetic-contract.txt'
                sample.write_text(SAMPLE, encoding='utf-8')
                with self.step('浏览器上传合成合同', ['file input: w16-synthetic-contract.txt']) as row:
                    page.locator('#workspace-contract-file input[type=file]').set_input_files(str(sample))
                    expect(page.get_by_text('w16-synthetic-contract.txt', exact=False).first).to_be_visible(timeout=30000)
                    row.update(sha256=sha(sample), bytes=sample.stat().st_size, synthetic=True)
                with self.step('点击开始审查并等待真实结果', ['click #workspace-review-submit']) as row:
                    page.locator('#workspace-review-submit').click()
                    report = page.locator('#workspace-review-result a[href*="/ui/05-report/?review_id="]')
                    expect(report).to_be_visible(timeout=180000)
                    href = report.get_attribute('href')
                    review_id = parse_qs(urlsplit(href).query)['review_id'][0]
                    response = context.request.get(self.origin + '/api/review/' + review_id)
                    assert response.status == 200
                    result = response.json()
                    state = result['rule_result']
                    row.update(review_id=review_id, status=result['status'],
                               assessment_status=result.get('assessment_status'),
                               risk_score=state['compliance_result']['risk_score'], extracted=len(state['extraction_result']['clauses']),
                               checked=state['compliance_result']['total_clauses'],
                               llm_status=result['llm_result']['status'],
                               llm_attempted_calls=result['llm_result']['attempted_calls'],
                               upload_result=page.locator('#workspace-review-result').inner_text(),
                               automatic_navigation=('/ui/05-report/' in page.url))
                    assert row['llm_attempted_calls'] == 0
                    assert row['checked'] > 0
                with self.step('打开并核对报告与下载', ['click 查看本次合规报告', 'GET /api/review/{id}/report']) as row:
                    report.click()
                    page.wait_for_url('**/ui/05-report/**', timeout=45000, wait_until='domcontentloaded')
                    expect(page.locator('#workspace-report-summary')).to_contain_text('w16-synthetic-contract.txt', timeout=45000)
                    page.get_by_role('tab', name='报告正文', exact=True).click()
                    expect(page.locator('#workspace-report-body')).to_contain_text('合同', timeout=30000)
                    download = context.request.get(self.origin + '/api/review/' + review_id + '/report')
                    assert download.status == 200
                    body = download.body()
                    disk = self.project / 'data/reviews' / review_id / 'report.md'
                    assert disk.is_file() and body == disk.read_bytes()
                    row.update(status_code=download.status, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                               disk_consistent=True, summary=page.locator('#workspace-report-summary').inner_text(),
                               document_excerpt=page.locator('#workspace-report-body').inner_text()[:200],
                               page_errors=errors, blocked_external_domains=sorted(blocked))
            finally:
                context.close()
                browser.close()

    def stop(self):
        with self.step('停止本轮服务进程树', ['CTRL_BREAK_EVENT own_pid; fallback taskkill /PID own_pid /T /F']) as row:
            if self.app is None:
                row['started'] = False
            elif self.app.poll() is None:
                try:
                    self.app.send_signal(signal.CTRL_BREAK_EVENT)
                    self.app.wait(timeout=15)
                    row['method'] = 'CTRL_BREAK_EVENT'
                except (OSError, subprocess.TimeoutExpired):
                    row['method'] = 'taskkill_owned_tree'
                    row['result'] = self.run_command(['taskkill.exe', '/PID', str(self.app.pid), '/T', '/F'], timeout=30)
                    self.app.wait(timeout=10)
                row['exit_code'] = self.app.returncode
            try:
                self.request_health()
            except OSError:
                row['health_unreachable'] = True
            else:
                raise RuntimeError('本轮服务停止后健康接口仍可访问。')
        with self.step('停止独占MySQL实例', ['SELECT @@datadir,@@port; SHUTDOWN only verified own instance']) as row:
            if self.mysql is None or self.mysql.poll() is not None:
                row['running'] = False
            else:
                with self.connection() as connection:
                    row['identity'] = self.identity(connection)
                    with connection.cursor() as cursor:
                        cursor.execute('SHUTDOWN')
                row['exit_code'] = self.mysql.wait(timeout=30)

    def execute(self):
        error = None
        try:
            self.prepare()
            self.start()
            self.browser()
            self.state['completed'] = True
        except Exception as caught:
            error = caught
        finally:
            try:
                self.stop()
            except Exception as caught:
                error = error or caught
            for source in self.logs.glob('*.txt'):
                raw = source.read_text(encoding='utf-8', errors='replace')
                (self.output / source.name).write_text(self.safe(raw), encoding='utf-8')
            self.state['exit_code'] = 1 if error else 0
            self.state['completed'] = self.state['completed'] and error is None
            self.state['finished_at'] = now()
            self.state['log_sha256'] = {p.name: sha(p) for p in self.output.glob('*.txt')}
            self.save()
        return self.state['exit_code']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--out-dir', type=Path)
    parser.add_argument('--temp-root', type=Path)
    parser.add_argument('--index-timeout', type=int, default=1800)
    args = parser.parse_args(argv)
    if not args.run:
        print('只读计划：新临时目录 → 独占MySQL → .env → start.bat → 冷索引 → 浏览器上传/报告 → 停止；--run 才执行。')
        return 0
    if os.name != 'nt' or not MYSQL.is_file() or not CHROME.is_file():
        raise RuntimeError('需要本机已有的Windows、MySQL 9.5及Chrome；脚本不会安装。')
    if args.out_dir is None or args.index_timeout <= 0:
        parser.error('--run 需要新的 --out-dir，且等待秒数必须为正。')
    base = args.temp_root or Path(tempfile.gettempdir()) / ('w16-delivery-' + secrets.token_hex(8))
    return Walkthrough(args.out_dir, base, timeout=args.index_timeout).execute()


if __name__ == '__main__':
    raise SystemExit(main())
