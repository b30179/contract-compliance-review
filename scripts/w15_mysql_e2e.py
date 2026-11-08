"""Exercise real MySQL in a freshly owned disposable database, never the main DB."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import csv
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class NoCloudAdviser:
    def __init__(self): self.local_invocations = 0

    def advise(self, _state, *, mode, **_kwargs):
        if mode != 'rule_based': raise AssertionError('Cloud mode is forbidden in this regression')
        self.local_invocations += 1
        return {'status': 'disabled', 'mode_label': '真实离线规则审查', 'model': None, 'configured_model': None,
                'fallback_reason': 'MySQL隔离回归使用本地无网络LLM夹具', 'attempted_calls': 0, 'successful_calls': 0,
                'provider_response_calls': 0, 'usage': {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0},
                'suggestions': [], 'coverage': {}, 'disclaimer': '合成验收输入；待人工确认，不代表真实业务。'}


class NoIndexRetriever:
    calls = 0

    def __init__(self, *_args):
        self.manifest = {'indexed_count': 0, 'source_sha256': None, 'fingerprint': 'no-index-e2e-fixture',
                         'index_directory': None, 'vector_config': {}, 'filter_policy': {}, 'storage_policy': {},
                         'similarity_threshold': None, 'min_bigram_overlap': None, 'validity_scope': 'fixture only'}

    def __enter__(self): return self
    def __exit__(self, *_args): pass

    def search(self, *_args, **_kwargs):
        type(self).calls += 1
        return []


def row_counts(database):
    from sqlalchemy import inspect, text
    from src.auth.models import SecurityBase
    from src.persistence.models import Base
    names = sorted(set(Base.metadata.tables) | set(SecurityBase.metadata.tables))
    present = set(inspect(database.engine).get_table_names())
    with database.engine.connect() as connection:
        return {name: connection.execute(text('SELECT COUNT(*) FROM `' + name + '`')).scalar_one()
                if name in present else None for name in names}


def ledger_sha():
    from src.services.human_review import HUMAN_CSV
    return hashlib.sha256(HUMAN_CSV.read_bytes()).hexdigest() if HUMAN_CSV.exists() else None


def require(response, status=200):
    if response.status_code != status:
        raise AssertionError(f'HTTP {response.status_code}, expected {status}: {response.text[:400]}')
    return response


def runtime_auditor():
    proof = {'formal_index_attempts': 0, 'external_socket_attempts': 0}
    protected = os.path.normcase(os.path.abspath(ROOT / 'data/indexes'))

    def audit(event, args):
        if event in {'open', 'os.listdir', 'os.scandir'} and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.normcase(os.path.abspath(os.fsdecode(args[0])))
            if path == protected or path.startswith(protected + os.sep):
                proof['formal_index_attempts'] += 1
                raise AssertionError('Formal index access is forbidden in MySQL e2e')
        if event == 'socket.connect' and len(args) > 1 and isinstance(args[1], tuple):
            if args[1][0] not in {'127.0.0.1', 'localhost', '::1'}:
                proof['external_socket_attempts'] += 1
                raise AssertionError('External network access is forbidden in MySQL e2e')
    return proof, audit


def exercise(database, scratch, run):
    from fastapi.testclient import TestClient
    from src.api.workspace import create_workspace_app
    from src.persistence.repository import Principal
    from src.services.human_review import HumanReviewStore
    from src.services.review import ReviewService
    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    due = (today + timedelta(days=7)).isoformat()
    content = ('W15自动化合成采购合同，仅用于隔离数据库验收，不是真实交易。\n'
               '第一条 适用依据\n本合同参照《合同法》拟定，需人工核对适用年代。\n'
               '第二条 责任\n甲方不承担任何责任。\n'
               f'第三条 交付\n乙方应于{due}交付隔离测试样品。\n').encode('utf-8')
    adviser = NoCloudAdviser()
    NoIndexRetriever.calls = 0
    service = ReviewService(scratch, adviser=adviser)
    service._state = {'status': 'ready', 'as_of': today.isoformat(), 'indexed_count': 0,
                      'message': 'MySQL回归：检索器为无索引夹具，规则图真实执行。'}
    smtp_attempts = []

    def forbid_mail(*_args, **_kwargs):
        smtp_attempts.append(True)
        raise AssertionError('External messages are forbidden')

    with patch('src.agents.compliance_checker.LawRetriever', NoIndexRetriever), \
            patch('src.services.review.prepared_snapshot', side_effect=lambda *_a, **_k: nullcontext()), \
            patch.object(ReviewService, 'start_preparation', side_effect=AssertionError('No law index may be opened')), \
            patch('src.notify.service.ReminderService.start', return_value=None), \
            patch('src.notify.mail.SMTPMailer.send', side_effect=forbid_mail):
        app = create_workspace_app(service, database=database, with_ui=False, prepare=False)
        with TestClient(app) as owner, TestClient(app) as other, TestClient(app) as anonymous:
            password = secrets.token_urlsafe(24)
            registration = require(owner.post('/api/auth/register', json={'email': 'w15-owner@example.invalid', 'password': password}))
            user_id = registration.json()['user']['id']
            require(other.post('/api/auth/register', json={'email': 'w15-other@example.invalid', 'password': password}))
            run['stages'].append({'stage': 'two_authenticated_fixture_users', 'owner_user_id': user_id,
                                  'rows': row_counts(database)})
            response = require(owner.post('/api/review', files={'file': ('w15-synthetic.txt', content, 'text/plain')},
                                          data={'mode': 'rule_based'}))
            review = response.json()
            if response.headers.get('X-Persisted') != 'true' or review['llm_result']['attempted_calls'] != 0:
                raise AssertionError('Review must persist without any cloud LLM request')
            review_id = review['review_id']
            fetched = require(owner.get('/api/review/' + review_id)).json()
            contract_id = fetched['db_contract_id']
            findings = fetched['rule_result']['compliance_result']['findings']
            run['review'] = {'review_id': review_id, 'contract_id': contract_id, 'status': review['status'],
                             'input_sha256': review['input_sha256'], 'clauses': len(findings),
                             'persisted_header': response.headers['X-Persisted'],
                             'rule_ids': sorted({r['rule_id'] for f in findings for r in f['matched_rules']}),
                             'llm_attempted_calls': review['llm_result']['attempted_calls']}
            if review['status'] != 'success' or not run['review']['rule_ids']:
                raise AssertionError('Real rule graph did not produce the expected synthetic review')
            run['stages'].append({'stage': 'review_saved', 'rows': row_counts(database)})
            obligation = require(owner.post('/api/obligations', json={'contract_id': contract_id,
                'content': '交付隔离测试样品', 'due_date': due,
                'source_note': f'W15自动化合成夹具原文第三条交付日期{due}；不是人工业务确认。'})).json()
            run['obligation'] = {'id': obligation['id'], 'due_date': due, 'source': 'synthetic text third clause'}
            run['stages'].append({'stage': 'obligation_and_audit_saved', 'rows': row_counts(database)})
            first = require(owner.post('/api/reminders/run')).json()
            second = require(owner.post('/api/reminders/run')).json()
            if first['created_count'] != 1 or second['created_count'] != 0:
                raise AssertionError('Reminder persistence or idempotency failed')
            run['reminders'] = {'first': first, 'idempotent_second': second}
            run['stages'].append({'stage': 'reminders_saved', 'rows': row_counts(database)})
            dataset = scratch / 'annotation-dataset.json'
            edit = {'edit_id': 'w15-synthetic-edit', 'change': 'modified', 'left_start': 0, 'left_end': 1,
                    'right_start': 0, 'right_end': 1}
            dataset.write_text(json.dumps({'cases': [{'id': 'w15-synthetic-pair', 'left_text': 'A\n', 'right_text': 'B\n',
                                                       'oracle': [edit]}]}), encoding='utf-8')
            store = HumanReviewStore(dataset, scratch / 'annotation-fixture.csv')
            gold = [{k: v for k, v in edit.items() if k != 'edit_id'}]
            store.save(edit['edit_id'], 'W15自动化合成夹具', '自动化脚本，非真人复核', '对', '仅验证台账写入，不计人工评测',
                       json.dumps(gold), True, 'missing', Principal('user', user_id))
            json_data, csv_data = store.export_package()
            run['annotation_fixture'] = {'rows': len(store.read()[0]), 'json_bytes': len(json_data), 'csv_bytes': len(csv_data),
                                         'csv_sha256': hashlib.sha256(store.csv_path.read_bytes()).hexdigest(),
                                         'real_human_pairs_added': 0, 'scope': 'disposable synthetic ledger only'}
            denied = []
            paths = ['/api/contracts/' + contract_id, '/api/review/' + review_id,
                     '/api/review/' + review_id + '/report', '/api/contracts/' + contract_id + '/export?confirmed=true']
            for identity, client in [('other_registered_user', other), ('anonymous', anonymous)]:
                for path in paths:
                    blocked = require(client.get(path), 404)
                    denied.append({'identity': identity, 'path': path, 'status_code': blocked.status_code, 'body': blocked.json()})
            run['cross_identity_responses'] = denied
            archive = require(owner.delete('/api/contracts/' + contract_id + '?confirmed=true')).json()
            run['archive'] = archive
            require(owner.get('/api/contracts/' + contract_id), 404)
            run['stages'].append({'stage': 'archived', 'rows': row_counts(database)})
            exported = require(owner.get('/api/contracts/' + contract_id + '/export?confirmed=true'))
            if exported.json()['contract']['id'] != contract_id:
                raise AssertionError('Export scope mismatch')
            run['export'] = {'bytes': len(exported.content), 'sha256': hashlib.sha256(exported.content).hexdigest(),
                             'status_code': exported.status_code, 'after_archive': True}
            run['guards'] = {'cloud_llm_requests': 0, 'local_adviser_invocations': adviser.local_invocations,
                             'smtp_send_attempts': len(smtp_attempts), 'retriever_fixture_calls': NoIndexRetriever.calls,
                             'law_index_opened': False, 'real_human_pairs_added': 0}
            if smtp_attempts: raise AssertionError('Unexpected external messaging attempt')


def run_isolated(out, audit_proof=None):
    from sqlalchemy import event
    from src.persistence.database import Database, LEGACY_MIGRATION_CHECKSUM, StoreError, utc_now
    from src.persistence.models import Base, SchemaMigration
    from src.auth.security import migrate_auth_v2
    from scripts.migrate_w15_schema import load_database_environment
    load_database_environment()
    primary = Database.from_environment()
    if primary._url is None: raise StoreError(503, 'database_unconfigured', 'Dedicated local MySQL credentials are required')
    name = 'contract_review_e2e_' + uuid4().hex
    database = Database.for_mysql_isolated(primary._url.set(database=name))
    scratch = ROOT / '.runtime/w15' / name
    scratch.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    run = {'database': name, 'started_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
           'command': [sys.executable, '-B', 'scripts/w15_mysql_e2e.py', '--run-isolated', '--out-dir', out.as_posix()],
           'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
           'api_transport': 'FastAPI TestClient ASGI with real MySQL; not browser timing',
           'stages': [], 'status': 'RUNNING'}
    checks = {'status': 'FAIL', 'cleanup': {'attempted': False}, 'main_database_written': False,
              'runtime_audit': audit_proof}
    old_ledger = ledger_sha()

    def primary_read_only(_c, _cur, sql, *_args):
        if not sql.lstrip().upper().startswith(('SELECT', 'SHOW')):
            raise AssertionError('Main database is strictly read-only')

    event.listen(primary.engine, 'before_cursor_execute', primary_read_only)
    before = None
    try:
        before = row_counts(primary)
        run['primary_rows_before'] = before
        database.create_database()  # Strict CREATE, never IF NOT EXISTS for this fresh isolated name.
        Base.metadata.create_all(database.engine)
        with database.session() as session:
            session.add(SchemaMigration(version=1, checksum=LEGACY_MIGRATION_CHECKSUM, applied_at_utc=utc_now()))
        refusal = database.health()
        upgraded = database.upgrade_legacy_schema()
        repeated = database.upgrade_legacy_schema()
        migrate_auth_v2(database)
        run['legacy_upgrade'] = {'before': refusal, 'first': upgraded, 'second': repeated, 'after': database.health()}
        run['stages'].append({'stage': 'before_business_write', 'rows': row_counts(database)})
        sanitized = {key: value for key, value in os.environ.items() if not key.startswith('CONTRACT_REVIEW_')}
        sanitized.update(CONTRACT_REVIEW_JWT_SECRET=secrets.token_urlsafe(48), GRADIO_ANALYTICS_ENABLED='False')
        with patch.dict(os.environ, sanitized, clear=True): exercise(database, scratch, run)
        run['status'] = 'PASS'
    except Exception as error:
        run['status'] = 'FAIL'
        run['error'] = {'type': type(error).__name__, 'code': getattr(error, 'code', None),
                        'message': error.message if isinstance(error, StoreError) else 'MySQL e2e step failed; see assertion context below'}
        if isinstance(error, AssertionError): run['error']['message'] = str(error)
    finally:
        if database._owns_isolated_database:
            try: run['stages'].append({'stage': 'before_cleanup', 'rows': row_counts(database)})
            except Exception: run['final_count_error'] = True
            checks['cleanup']['attempted'] = True
            try: checks['cleanup'].update(database.drop_owned_isolated_database())
            except StoreError as error: checks['cleanup'].update(error_code=error.code, message=error.message)
        database.dispose()
        try:
            run['primary_rows_after'] = row_counts(primary)
            checks['primary_rows_unchanged'] = before is not None and before == run['primary_rows_after']
        except Exception: checks['primary_rows_unchanged'] = False
        primary.dispose()
        checks['real_annotation_ledger_unchanged'] = old_ledger == ledger_sha()
        checks['status'] = ('PASS' if run['status'] == 'PASS' and checks['cleanup'].get('verified_absent')
                            and checks['primary_rows_unchanged'] and checks['real_annotation_ledger_unchanged'] else 'FAIL')
        checks['seconds'] = round(time.perf_counter() - started, 6)
        checks['finished_at'] = datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
        checks['database'] = name
        for filename, value in [('run.json', run), ('checks.json', checks)]:
            with (out / filename).open('x', encoding='utf-8', newline='\n') as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2); stream.write('\n')
        stages = {stage['stage']: stage['rows'] for stage in run['stages'] if 'rows' in stage}
        names = sorted(set().union(*(set(rows) for rows in stages.values())))
        with (out / 'row_counts.csv').open('x', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(['table', *stages])
            writer.writerows([name, *(rows.get(name) for rows in stages.values())] for name in names)
    return checks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-isolated', action='store_true')
    parser.add_argument('--out-dir', type=Path)
    args = parser.parse_args(argv)
    if not args.run_isolated:
        print(json.dumps({'mode': 'plan_only', 'database': 'contract_review_e2e_<fresh uuid>',
                          'writes_main': False, 'cleanup': 'drop only the database successfully CREATED by this instance'}))
        return 0
    if not args.out_dir: parser.error('Run requires a new W15 evidence directory')
    out = args.out_dir.resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'docs/reports/evidence/W15'):
        parser.error('Output must be a NEW W15 evidence directory')
    out.mkdir(parents=True, exist_ok=False)
    proof, audit = runtime_auditor()
    sys.addaudithook(audit)
    checks = run_isolated(out, proof)
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0 if checks['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
