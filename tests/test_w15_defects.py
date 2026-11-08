"""W15 fault injection and scope checks; all writes are disposable fixtures."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import SQLAlchemyError

from src.agents.compliance_checker import compliance_checker, evaluate_rules
from src.agents.report_generator import report_generator
from src.api.workspace import create_workspace_app
from src.persistence.database import Database, StoreError
from src.persistence.repository import Principal
from src.runtime import ROOT
from src.services.human_review import HumanReviewStore, _lock_path
from src.services.review import ReviewService
from src.services.workspace import WorkspaceFacade
from tests.test_w4_persistence import fixture_result


@pytest.fixture
def workspace():
    parent = ROOT / '.runtime/tests'
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='w15-defects-', dir=parent) as folder:
        db = Database.for_sqlite_fixture(':memory:')
        db.migrate()
        facade = WorkspaceFacade(ReviewService(Path(folder)), db)
        yield facade
        db.dispose()


def pending_claim(facade):
    anonymous, user = Principal('anonymous', 'a' * 64), Principal('user', 'fixture-user')
    result = fixture_result()
    with patch.object(facade.repository, 'save_review', side_effect=StoreError(503, 'database_unavailable', 'fixture outage')):
        facade._record(result, anonymous)
    return anonymous, user, result


def test_pending_write_failure_does_not_abort_claim_or_transfer_memory_owner(workspace):
    anon, user, result = pending_claim(workspace)
    with patch.object(workspace, 'principal', return_value=user), patch.object(workspace, 'anonymous', return_value=anon), \
            patch.object(workspace.repository, 'save_review', side_effect=StoreError(503, 'database_unavailable', 'fixture retry failed')), \
            patch.object(workspace.repository, 'claim_anon') as claim:
        response = workspace.claim(None)
    assert response['status'] == 'pending' and response['claimed_reviews'] == 0
    assert response['errors'][0]['error_code'] == 'database_unavailable'
    assert 'fixture retry failed' in response['errors'][0]['message']
    assert result['review_id'] in workspace._pending
    assert workspace._owners[result['review_id']] == anon
    claim.assert_not_called()


def test_pending_recovery_is_retryable_and_successful_claim_is_not_duplicated(workspace):
    anon, user, result = pending_claim(workspace)
    with patch.object(workspace, 'principal', return_value=user), patch.object(workspace, 'anonymous', return_value=anon):
        first = workspace.claim(None)
        second = workspace.claim(None)
    assert first == {'claimed_contracts': 1, 'claimed_reviews': 1}
    assert second == {'claimed_contracts': 0, 'claimed_reviews': 0}
    assert not workspace._pending
    assert workspace._owners[result['review_id']] == user
    assert workspace.persistence_metrics[result['review_id']]['persisted'] is True


def test_direct_database_exception_is_returned_without_leaking_driver_details(workspace):
    anon, _, result = pending_claim(workspace)
    with patch.object(workspace.repository, 'save_review', side_effect=SQLAlchemyError('private driver parameters')):
        response = workspace._flush_pending(anon)
    assert response['failures'][0]['error_code'] == 'database_unavailable'
    assert 'private driver parameters' not in json.dumps(response)
    assert result['review_id'] in workspace._pending


def test_claim_transaction_failure_keeps_anonymous_ownership(workspace):
    anon, user, result = pending_claim(workspace)
    with patch.object(workspace, 'principal', return_value=user), patch.object(workspace, 'anonymous', return_value=anon), \
            patch.object(workspace.repository, 'claim_anon', side_effect=StoreError(503, 'database_unavailable', 'fixture claim failure')):
        response = workspace.claim(None)
    assert response['status'] == 'not_claimed'
    assert workspace._owners[result['review_id']] == anon
    assert len(workspace.repository.list(anon)) == 1


def test_anonymous_memory_message_and_http_payload_explicitly_deny_persistence(workspace):
    app = create_workspace_app(workspace.service, database=Database(), with_ui=False, prepare=False)
    result = fixture_result()
    with patch.object(workspace.service, 'review_bytes', return_value=result), \
            patch.object(workspace.service, 'get', return_value=result), TestClient(app) as client:
        response = client.post('/api/review', files={'file': ('fixture.txt', b'fixture', 'text/plain')})
        persistence = client.get('/api/workspace/status').json()['latest_persistence']
    assert response.status_code == 200
    body = response.json()
    assert body == result  # Saved review bytes remain independent of mutable persistence state.
    assert response.headers['X-Persisted'] == 'false'
    assert persistence['persisted'] is False
    assert response.headers['X-Persistence-Status'] == 'pending'
    message = persistence['message']
    assert '会话内存' in message and '进程重启即失效' in message and '登录后再审一次' in message
    assert '已保存' not in message


@pytest.mark.parametrize('path', [ROOT / '.env', ROOT / 'scripts/preflight_env.py', ROOT / 'README.md'])
def test_comparison_denies_repository_configuration_and_code_without_reading(workspace, path):
    with patch.object(Path, 'read_bytes', side_effect=AssertionError('rejected paths must never be read')):
        with pytest.raises(StoreError) as caught:
            workspace.compare(None, left_path=path, right_path=path)
    assert caught.value.code == 'invalid_comparison_path'
    assert str(path) not in caught.value.message


def test_comparison_accepts_real_uploaded_archive_files_and_rejects_traversal(workspace):
    folder = workspace.service.storage / 'fixture-upload'
    folder.mkdir(parents=True)
    left, right = folder / 'left.txt', folder / 'right.txt'
    left.write_text('fixture old', encoding='utf-8')
    right.write_text('fixture new', encoding='utf-8')
    with patch('src.version_diff.service.compare_files', return_value={'fixture': True}) as compare:
        assert workspace.compare(None, left_path=left, right_path=right) == {'fixture': True}
    compare.assert_called_once_with(left.resolve(), right.resolve())
    outside = folder / '../../../private.txt'
    with pytest.raises(StoreError) as caught:
        workspace.compare(None, left_path=outside, right_path=right)
    assert caught.value.code == 'invalid_comparison_path'


@pytest.fixture
def human_store(tmp_path):
    edit = dict(edit_id='fixture-edit', change='modified', left_start=0, left_end=1, right_start=0, right_end=1)
    dataset = tmp_path / 'dataset.json'
    dataset.write_text(json.dumps({'cases': [dict(id='fixture-case', left_text='A\n', right_text='B\n', oracle=[edit])]}), encoding='utf-8')
    return HumanReviewStore(dataset, tmp_path / 'fixture-labels.csv')


def save_annotation(store, actor_id='synthetic-test-not-human'):
    return store.save('fixture-edit', 'synthetic fixture', 'automated test, not human', '对', 'fixture',
                      '[{"change":"modified","left_start":0,"left_end":1,"right_start":0,"right_end":1}]',
                      True, store.read()[1], SimpleNamespace(kind='user', id=actor_id))


def test_annotation_lock_is_runtime_only_and_reading_creates_no_lock(human_store):
    lock = _lock_path(human_store.csv_path)
    assert lock.is_relative_to(ROOT / '.runtime/locks/human-review')
    assert _lock_path(human_store.csv_path.parent / '.' / human_store.csv_path.name) == lock
    assert not lock.exists()
    human_store.summary()
    assert not lock.exists()
    save_annotation(human_store)
    assert lock.exists()
    assert not human_store.csv_path.with_suffix('.csv.lock').exists()


@pytest.mark.parametrize('damage', ['decision', 'gold', 'columns', 'digest'])
def test_one_damaged_row_keeps_page_and_export_usable_with_line_reason(human_store, damage):
    save_annotation(human_store)
    from src.services.human_review import FIELDS
    valid = human_store.read()[0][0]
    bad = dict(valid)
    if damage == 'decision': bad['decision'] = 'invalid fixture decision'
    if damage == 'gold': bad['human_gold_json'] = 'broken JSON'
    if damage == 'digest': bad['dataset_sha256'] = '0' * 64
    with human_store.csv_path.open('a', encoding='utf-8', newline='') as stream:
        if damage == 'columns': csv.writer(stream, lineterminator='\n').writerow(['short row'])
        else: csv.DictWriter(stream, fieldnames=FIELDS, lineterminator='\n').writerow(bad)
    original = human_store.csv_path.read_bytes()
    summary = human_store.summary()
    assert summary['reviewed_edits'] == 1 and summary['skipped_rows'] == 1
    assert summary['skipped_row_reasons'][0]['line'] == 3
    assert summary['skipped_row_reasons'][0]['reason']
    assert human_store.view('fixture-edit')['human'] == valid
    data, csv_data = human_store.export_package()
    package = json.loads(data)
    assert len(package['annotations']) == 1
    assert package['skipped_rows'] == 1 and package['skipped_row_reasons'] == summary['skipped_row_reasons']
    assert len(list(csv.DictReader(io.StringIO(csv_data.decode('utf-8-sig'))))) == 1
    with pytest.raises(ValueError, match='未删除任何坏行'):
        save_annotation(human_store, 'second-synthetic-actor')
    assert human_store.csv_path.read_bytes() == original


def test_unusable_csv_header_and_encoding_are_file_level_errors(human_store):
    human_store.csv_path.write_bytes(b'wrong,header\n')
    with pytest.raises(ValueError, match='字段不匹配'): human_store.summary()
    human_store.csv_path.write_bytes(b'\xff\xfe\xfa')
    with pytest.raises(UnicodeDecodeError): human_store.export_package()


def test_damaged_row_warning_reaches_page_callback(human_store):
    save_annotation(human_store)
    with human_store.csv_path.open('a', encoding='utf-8') as stream: stream.write('broken,row\n')
    from src.ui.human_review import build_human_review_page
    facade = SimpleNamespace(principal=lambda _r: SimpleNamespace(kind='user', id='synthetic-test-not-human'))
    page = build_human_review_page(facade, human_store)
    load = next(fn.fn for fn in page.fns.values() if getattr(fn.fn, '__name__', '') == 'load_record')
    result = load('fixture-edit')
    assert 'role="alert"' in result[-1] and '第3行' in result[-1]


class FixtureRetriever:
    def __init__(self, *_args):
        self.manifest = {key: None for key in ('source_sha256', 'fingerprint', 'index_directory', 'vector_config',
            'filter_policy', 'storage_policy', 'similarity_threshold', 'min_bigram_overlap', 'validity_scope')}
        self.manifest['indexed_count'] = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def search(self, query, top_k):
        if query == 'fixture scenario term':
            raise RuntimeError('fixture retrieval failure')
        return []


def test_scenario_retrieval_failure_is_visible_without_changing_base_rule_results():
    text = '甲方不承担任何责任。'
    state = dict(mode='rule_based', text=text, clauses=[dict(text=text, start_offset=0, end_offset=len(text))],
                 extraction_result={'status': 'success'}, scenario='采购',
                 scenario_policy={'retrieval_terms': ['fixture scenario term']})
    with patch('src.agents.compliance_checker.LawRetriever', FixtureRetriever):
        result = compliance_checker(state)['compliance_result']
        baseline = compliance_checker({**state, 'scenario_policy': {}})['compliance_result']
    assert result['findings'] == baseline['findings']
    assert result['risk_score'] == baseline['risk_score'] == 80
    assert result['findings'][0]['matched_rules'] == evaluate_rules(text)
    assert result['scenario_focus']['retrieval_errors'][0]['reason'] == 'fixture retrieval failure'
    assert '规则检索失败' in result['warnings'][0]
    assert '规则检索失败' in result['message']
    report = report_generator({**state, 'compliance_result': result})['report_result']['markdown']
    assert '规则检索失败' in report


def test_scenario_retrieval_error_redacts_configured_secrets(monkeypatch):
    from src.agents.compliance_checker import _scenario_focus
    retriever = SimpleNamespace(search=lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError('fixture-token-value')))
    monkeypatch.setenv('CONTRACT_REVIEW_LLM_API_KEY', 'fixture-token-value')
    focus, _ = _scenario_focus({'scenario': '采购', 'scenario_policy': {'retrieval_terms': ['fixture']}}, retriever, [])
    assert 'fixture-token-value' not in json.dumps(focus)
    assert '[REDACTED]' in focus['retrieval_errors'][0]['reason']
