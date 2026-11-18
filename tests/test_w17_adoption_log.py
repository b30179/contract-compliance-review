"""Adoption actions use synthetic records; never write real labels or call LLMs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
from dataclasses import replace
from decimal import Decimal
import io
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
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, select

from src.services import human_review
from src.services.human_review import ADOPTION_FIELDS, HumanReviewStore, advisory_items, annotation_zip
from src.services.llm import LLMConfig


def synthetic_result():
    from tests.test_w4_persistence import fixture_result
    original = ('合成采纳验证夹具，不是业务事实\n第一条 联系约定\n'
                '联系人：合成甲；电话：13800000000；邮箱：fixture@example.invalid；金额：12345元。')
    result = fixture_result(original.encode())
    clause = {'text': original, 'start_offset': 0, 'end_offset': len(original)}
    result['filename'] = 'synthetic-adoption-not-model-output.txt'
    result['mode_label'] = '合成界面验证（未调用模型，非业务事实）'
    result['rule_result'].update(clauses=[clause], extraction_result={'status': 'success', 'clauses': [clause]})
    result['rule_result']['compliance_result']['status'] = 'success'
    result['llm_result'] = {'status': 'success', 'model': 'synthetic-model-not-real-call',
                            'attempted_calls': 0, 'successful_calls': 0,
                            'usage': {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0},
                            'suggestions': [{'clause_index': 0, 'evidence': original.splitlines()[-1],
                                             'opinion': '建议人工核对联系人：合成甲；电话：13800000000。',
                                             'suggested_type': '其他', 'risk_level': '未判定', 'law_record_ids': []}]}
    result['report_markdown'] = '# 合成UI夹具\n未调用模型，不是人工复核结果。'
    return result


def simulated_config():
    # Constructor-only fixture; never sets real environment gates or reads a key.
    return replace(LLMConfig(), enabled=True, approved=True, budget_cny=Decimal('1'), max_requests=1)


def make_store(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    dataset = directory / 'dataset.json'
    dataset.write_text('{"cases": []}', encoding='utf-8')
    return HumanReviewStore(dataset, directory / 'gold.csv', adoption_path=directory / 'adoptions.jsonl')


@pytest.fixture
def fixture(tmp_path):
    return (make_store(tmp_path), synthetic_result(), SimpleNamespace(kind='user', id='synthetic-operator'))


def save(fixture, *, decision='adopted', config=None):
    store, result, actor = fixture
    return store.save_adoption(result, advisory_items(result)[0]['id'], decision, actor,
                               config=simulated_config() if config is None else config)


def test_disabled_llm_never_creates_a_ledger_or_gold_file(fixture):
    store, _, actor = fixture
    with pytest.raises(ValueError, match='LLM未启用'):
        save(fixture, config=LLMConfig())
    assert not store.adoption_path.exists() and not store.csv_path.exists()
    assert store.read_adoptions(actor)['records'] == []


def test_write_restart_read_and_export_have_complete_provenance(fixture):
    store, result, actor = fixture
    saved = save(fixture)
    fresh = HumanReviewStore(store.dataset_path, store.csv_path, adoption_path=store.adoption_path)
    row = fresh.read_adoptions(actor, result['review_id'])['records'][0]
    assert saved['created'] and row == saved['record']
    assert set(row) == set(ADOPTION_FIELDS)
    assert row['model'] == result['llm_result']['model'] != simulated_config().model
    assert row['review_created_at_utc'] == result['created_at_utc']
    assert row['recorded_at_utc'] and row['source_start'] < row['source_end']
    assert row['operator_id'] != actor.id and row['human_review_completed'] is False
    json_data, csv_data = fresh.export_adoptions(actor)
    package = json.loads(json_data)
    csv_rows = list(csv.DictReader(io.StringIO(csv_data.decode('utf-8-sig'))))
    assert package['records'] == [row] and set(csv_rows[0]) == set(ADOPTION_FIELDS)
    with ZipFile(io.BytesIO(annotation_zip(json_data, csv_data))) as archive:
        assert set(archive.namelist()) == {'annotations.json', 'annotations.csv'}
        assert archive.read('annotations.json') == json_data


def test_evidence_is_masked_without_changing_original_offsets(fixture):
    store, result, actor = fixture
    row = save(fixture)['record']
    raw = store.adoption_path.read_text(encoding='utf-8')
    for private in ('合成甲', '13800000000', 'fixture@example.invalid', '12345元'):
        assert private not in raw
    item = advisory_items(result)[0]
    assert len(row['evidence']) == row['source_end'] - row['source_start'] == len(item['evidence'])
    assert row['source_start'] == item['evidence_start'] and row['source_end'] == item['evidence_end']
    assert row['evidence_sha256'] != row['source_text_sha256']
    assert store.read_adoptions(actor)['records'][0]['evidence'] == row['evidence']


def test_adoption_does_not_complete_any_human_gold_review(fixture):
    store, _, _ = fixture
    before = store.summary()
    save(fixture)
    assert store.summary() == before
    assert before['reviewed_pairs'] == before['reviewed_edits'] == 0 and before['metrics'] is None
    assert not store.csv_path.exists()


def test_repeat_is_idempotent_and_changed_choice_is_append_only(fixture):
    store, _, actor = fixture
    first = save(fixture)
    original = store.adoption_path.read_bytes()
    assert save(fixture)['created'] is False
    assert store.adoption_path.read_bytes() == original
    second = save(fixture, decision='rejected')
    assert second['record']['previous_record_id'] == first['record']['record_id']
    assert store.adoption_path.read_bytes().startswith(original)
    assert [row['decision'] for row in store.read_adoptions(actor)['records']] == ['adopted', 'rejected']


def test_bad_rows_degrade_read_export_and_render_without_deleting_bytes(fixture):
    from src.ui.advisory import render_advisory
    store, result, actor = fixture
    save(fixture)
    with store.adoption_path.open('ab') as stream:
        stream.write(b'not json\n{"unexpected":true}\n')
    original = store.adoption_path.read_bytes()
    history = store.read_adoptions(actor)
    assert len(history['records']) == 1 and len(history['skipped_rows']) == 2
    assert len(json.loads(store.export_adoptions(actor)[0])['records']) == 1
    assert '已跳过 2 条损坏行' in render_advisory(result, config=simulated_config(), history=history)
    assert store.adoption_path.read_bytes() == original
    save(fixture, decision='rejected')
    assert store.adoption_path.read_bytes().startswith(original)


def test_anonymous_actor_and_other_operator_cannot_access_or_write(fixture):
    store, result, actor = fixture
    save(fixture)
    assert store.read_adoptions(SimpleNamespace(kind='user', id='different-operator'))['records'] == []
    with pytest.raises(ValueError, match='请先登录'):
        store.save_adoption(result, advisory_items(result)[0]['id'], 'adopted',
                            SimpleNamespace(kind='anonymous', id='fixture'), config=simulated_config())


def test_unverified_source_and_missing_actual_model_cannot_be_logged(fixture):
    store, result, actor = fixture
    item_id = advisory_items(result)[0]['id']
    result['llm_result']['model'] = None
    with pytest.raises(ValueError, match='模型标识'):
        store.save_adoption(result, item_id, 'adopted', actor, config=simulated_config())
    result['llm_result']['model'] = 'synthetic'
    result['llm_result']['suggestions'][0]['evidence'] = '原文没有的内容'
    with pytest.raises(ValueError, match='不可核验'):
        store.save_adoption(result, item_id, 'adopted', actor, config=simulated_config())
    assert not store.adoption_path.exists()


def test_concurrent_threads_preserve_every_distinct_record(fixture):
    store, _, actor = fixture
    def worker(index):
        result = synthetic_result()
        return store.save_adoption(result, advisory_items(result)[0]['id'], 'adopted', actor,
                                   config=simulated_config())
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(worker, range(12)))
    assert len(store.read_adoptions(actor)['records']) == 12
    assert len({row['record']['record_id'] for row in rows}) == 12


def test_concurrent_processes_share_the_existing_file_lock(fixture):
    store, _, actor = fixture
    code = ('from pathlib import Path; from types import SimpleNamespace; '
            'from tests.test_w17_adoption_log import synthetic_result, simulated_config; '
            'from src.services.human_review import HumanReviewStore, advisory_items; '
            'import sys; p=Path(sys.argv[1]); '
            's=HumanReviewStore(p/"dataset.json",p/"gold.csv",adoption_path=p/"adoptions.jsonl"); '
            'r=synthetic_result(); '
            's.save_adoption(r,advisory_items(r)[0]["id"],"adopted",'
            'SimpleNamespace(kind="user",id="synthetic-operator"),config=simulated_config())')
    children = [subprocess.Popen([sys.executable, '-B', '-c', code, str(store.dataset_path.parent)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(3)]
    for child in children:
        output, error = child.communicate(timeout=60)
        assert child.returncode == 0, error.decode('utf-8', errors='replace')
    assert len(store.read_adoptions(actor)['records']) == 3


def test_three_adoption_writers_wait_for_held_byte_without_lost_rows(fixture, monkeypatch):
    store, _, actor = fixture
    directory = store.adoption_path.parent
    monkeypatch.setattr(human_review, 'ROOT', directory)
    code = """
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import sys
import time

from src.services import human_review as review
from tests.test_w17_adoption_log import simulated_config, synthetic_result

directory, index = Path(sys.argv[1]), sys.argv[2]
review.ROOT = directory
store = review.HumanReviewStore(directory/'dataset.json', directory/'gold.csv',
                                adoption_path=directory/'adoptions.jsonl')
result = synthetic_result()
result['review_id'] = f'lock-writer-{index}'
native_lock = review._write_lock

@contextmanager
def observed_lock(path):
    (directory/f'attempt-{index}').touch()
    with native_lock(path):
        yield

review._write_lock = observed_lock
(directory/f'ready-{index}').touch()
deadline = time.monotonic() + 60
while not (directory/'start').exists():
    if time.monotonic() >= deadline:
        raise TimeoutError('Timed out waiting for the writer start signal')
    time.sleep(.02)
store.save_adoption(result, review.advisory_items(result)[0]['id'], 'adopted',
                    SimpleNamespace(kind='user', id='synthetic-operator'), config=simulated_config())
"""
    children = []

    def wait_for_markers(prefix):
        deadline = time.monotonic() + 60
        while not all((directory/f'{prefix}-{index}').is_file() for index in range(3)):
            if time.monotonic() >= deadline:
                pytest.fail(f'Three writers did not reach {prefix}')
            time.sleep(.02)

    try:
        for index in range(3):
            children.append(subprocess.Popen([sys.executable, '-B', '-c', code, str(directory), str(index)],
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        wait_for_markers('ready')
        lock_path = human_review._lock_path(store.adoption_path)
        lock_path.parent.mkdir(parents=True)
        with lock_path.open('x+b', buffering=0) as held:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(held.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(held, fcntl.LOCK_EX)
            # Lock the empty range before the writers begin to exercise recovery
            # after Windows refuses a write while another handle owns byte zero.
            (directory/'start').touch()
            wait_for_markers('attempt')
            time.sleep(.6)
        for child in children:
            _, error = child.communicate(timeout=60)
            assert child.returncode == 0, error.decode('utf-8', errors='replace')
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)

    lines = [json.loads(line) for line in store.adoption_path.read_bytes().splitlines()]
    record_ids = {row['record_id'] for row in lines}
    expected = {f'lock-writer-{index}' for index in range(3)}
    seen = {row['review_id'] for row in lines}
    assert len(lines) == len(record_ids) == 3
    assert seen == expected
    assert len(store.read_adoptions(actor)['records']) == 3
    assert human_review._lock_path(store.adoption_path).read_bytes() == b'0'
    print(json.dumps({'rows': len(lines), 'unique_record_ids': len(record_ids),
                      'missing_writer_ids': sorted(expected - seen), 'writer_exit_codes': [p.returncode for p in children]}))


def test_adoption_writer_recovers_existing_empty_lock_file(fixture, monkeypatch):
    store, _, actor = fixture
    monkeypatch.setattr(human_review, 'ROOT', store.adoption_path.parent)
    lock_path = human_review._lock_path(store.adoption_path)
    lock_path.parent.mkdir(parents=True)
    lock_path.touch()
    assert lock_path.stat().st_size == 0

    save(fixture)

    assert lock_path.read_bytes() == b'0'
    assert len(store.read_adoptions(actor)['records']) == 1


@contextmanager
def api_fixture(directory, *, with_ui=False):
    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence import Database, Principal
    from src.services.review import ReviewService, _today
    from src.runtime import ROOT
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT / '.runtime'):
        directory = ROOT / '.runtime/tests' / ('w17-adoption-api-' + uuid4().hex)
    environment = {key: value for key, value in os.environ.items() if not key.startswith('CONTRACT_REVIEW_')}
    environment.update(CONTRACT_REVIEW_JWT_SECRET=secrets.token_hex(48), GRADIO_ANALYTICS_ENABLED='False')
    with patch.dict('os.environ', environment, clear=True):
        store = make_store(Path(directory))
        database = Database.for_sqlite_fixture(':memory:')
        database.migrate(); migrate_auth_v2(database)
        service = ReviewService(root=Path(directory))
        service._state = {'status': 'ready', 'as_of': _today(), 'message': '合成台账验证，不使用法规索引'}
        app = create_workspace_app(service, database=database, with_ui=with_ui, prepare=False, human_review_store=store)
        client = TestClient(app)
        password = secrets.token_hex(24)
        response = client.post('/api/auth/register', json={'email': 'w17.fixture@example.invalid', 'password': password})
        assert response.status_code == 200
        user = response.json()['user']
        actor = Principal('user', user['id'])
        result = synthetic_result()
        app.state.workspace._record(result, actor)
        try:
            yield {'store': store, 'database': database, 'app': app, 'client': client, 'actor': actor,
                   'result': result, 'password': password}
        finally:
            client.close(); database.dispose()


def test_api_disabled_write_is_rejected_and_creates_no_ledger(tmp_path):
    with api_fixture(tmp_path) as fixture:
        result = fixture['result'];client = fixture['client'];store = fixture['store']
        response = client.post('/api/review/' + result['review_id'] + '/adoptions',
                               json={'suggestion_id': advisory_items(result)[0]['id'], 'decision': 'adopted'})
        assert response.status_code == 403
        assert response.json()['detail']['code'] == 'llm_adoption_disabled'
        assert not store.adoption_path.exists() and not store.csv_path.exists()


def test_api_roundtrip_export_and_disabled_history_remains_readable(tmp_path):
    with api_fixture(tmp_path) as fixture:
        result, client = fixture['result'], fixture['client']
        url = '/api/review/' + result['review_id'] + '/adoptions'
        with patch.object(LLMConfig, 'from_environment', return_value=simulated_config()):
            response = client.post(url, json={'suggestion_id': advisory_items(result)[0]['id'], 'decision': 'adopted'})
        assert response.status_code == 200 and response.json()['created']
        assert len(client.get(url).json()['records']) == 1
        archive = client.get(url + '/export')
        assert archive.status_code == 200
        with ZipFile(io.BytesIO(archive.content)) as data:
            assert len(json.loads(data.read('annotations.json'))['records']) == 1
        original = fixture['store'].adoption_path.read_bytes()
        assert client.post(url, json={'suggestion_id': advisory_items(result)[0]['id'], 'decision': 'rejected'}).status_code == 403
        assert fixture['store'].adoption_path.read_bytes() == original


def test_api_rejects_client_supplied_operator_and_another_users_review(tmp_path):
    with api_fixture(tmp_path) as fixture:
        result, client = fixture['result'], fixture['client']
        url = '/api/review/' + result['review_id'] + '/adoptions'
        body = {'suggestion_id': advisory_items(result)[0]['id'], 'decision': 'adopted', 'operator_id': 'forged'}
        assert client.post(url, json=body).status_code == 422
        other = TestClient(fixture['app'])
        try:
            assert other.get(url).status_code == 404
            assert other.get(url + '/export').status_code == 404
        finally:
            other.close()
        assert not fixture['store'].adoption_path.exists()


def test_adoption_actions_add_no_database_tables_columns_or_migration_records(tmp_path):
    from src.persistence.models import SchemaMigration
    with api_fixture(tmp_path) as fixture:
        database = fixture['database']
        tables = {name: [column['name'] for column in inspect(database.engine).get_columns(name)]
                  for name in inspect(database.engine).get_table_names()}
        with database.session() as session:
            versions = list(session.execute(select(SchemaMigration.version, SchemaMigration.checksum)))
        result = fixture['result']
        fixture['store'].save_adoption(result, advisory_items(result)[0]['id'], 'adopted', fixture['actor'],
                                        config=simulated_config())
        assert {name: [column['name'] for column in inspect(database.engine).get_columns(name)]
                for name in inspect(database.engine).get_table_names()} == tables
        with database.session() as session:
            assert list(session.execute(select(SchemaMigration.version, SchemaMigration.checksum))) == versions


def test_csv_export_uses_existing_spreadsheet_formula_protection(fixture):
    store, result, actor = fixture
    result['llm_result']['suggestions'][0]['opinion'] = '=1+1'
    save(fixture)
    rows = list(csv.DictReader(io.StringIO(store.export_adoptions(actor)[1].decode('utf-8-sig'))))
    assert rows[0]['suggestion_summary'] == "'=1+1"
