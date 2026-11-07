"""W13 batch, independent reviewer and export regressions using disposable fixtures."""
import csv
import io
import json
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from src.services.human_review import EXPORT_FIELDS, HumanReviewStore


FIRST = dict(change='modified', left_start=0, left_end=1, right_start=0, right_end=1)
SECOND = dict(change='modified', left_start=1, left_end=2, right_start=1, right_end=2)


@pytest.fixture
def store(tmp_path):
    dataset = tmp_path / 'fixture.json'
    cases = [dict(id='fixture-pair', left_text='A\nB\n', right_text='C\nD\n',
                  oracle=[dict(FIRST, edit_id='fixture-a'), dict(SECOND, edit_id='fixture-b')])]
    dataset.write_text(json.dumps({'cases': cases}), encoding='utf-8')
    return HumanReviewStore(dataset, tmp_path / 'fixture-labels.csv')


def submit(store, actor_id, edit_id='fixture-a', decision='对', reviewer='fixture alias'):
    _, revision = store.read()
    return store.save(edit_id, reviewer, 'test fixture', decision, 'isolated',
                      json.dumps([FIRST if edit_id == 'fixture-a' else SECOND]), True, revision,
                      SimpleNamespace(kind='user', id=actor_id))


def cli(store, *options):
    return subprocess.run([sys.executable, '-B', 'scripts/w12_human_review.py',
                           '--dataset', str(store.dataset_path), '--csv', str(store.csv_path), *options],
                          capture_output=True)


def test_no_reviews_have_null_agreement_and_read_only_progress(store):
    original = set(store.csv_path.parent.iterdir())
    result = cli(store, '--progress')
    assert result.returncode == 0, result.stderr
    progress = json.loads(result.stdout)
    assert progress['agreement']['rate'] is None
    assert '尚无人工复核' in progress['agreement']['reason']
    assert progress['reviewed_pairs'] == 0 and progress['unreviewed_pairs'] == 1
    assert progress['batch']['status'] == '未开始'
    assert set(store.csv_path.parent.iterdir()) == original


@pytest.mark.parametrize('last_decision,expected', [('对', 1.0), ('边界差异', 0.0)])
def test_complete_pair_agreement_counts_distinct_authenticated_reviewers(store, last_decision, expected):
    for edit_id in ('fixture-a', 'fixture-b'):
        submit(store, 'fixture-user-a', edit_id)
        submit(store, 'fixture-user-b', edit_id, last_decision if edit_id == 'fixture-b' else '对')
    summary = store.summary()
    assert summary['agreement'] == dict(rate=expected, comparable_pairs=1,
                                        agreed_pairs=int(expected), reason=None)
    assert len(summary['reviewer_distribution']) == 2
    assert all(row['reviewed_edits'] == 2 for row in summary['reviewer_distribution'])


def test_partial_pair_or_renamed_single_author_cannot_create_agreement(store):
    submit(store, 'fixture-user-a')
    submit(store, 'fixture-user-a', reviewer='renamed fixture')
    single = store.summary()['agreement']
    assert single['rate'] is None and '单人' in single['reason']
    submit(store, 'fixture-user-b', 'fixture-b')
    result = store.summary()['agreement']
    assert result['rate'] is None and result['comparable_pairs'] == 0
    assert '各自完成同一个版本对' in result['reason']


def test_batch_progress_filters_and_unfilled_other_author(store):
    batch = store.parse_batch(b'{"name":"fixture-batch","edit_ids":["fixture-b","fixture-a"]}')
    assert store.queue(batch, '未复核')[0] == ['fixture-b', 'fixture-a']
    submit(store, 'fixture-user-a')
    assert store.queue(batch, '已完成')[0] == ['fixture-a']
    assert store.queue(batch, '未复核')[1]['status'] == '进行中'
    assert store.queue(batch, '我复核的', 'fixture-user-b')[0] == []
    assert store.queue(batch, '我复核的', 'fixture-user-a')[0] == ['fixture-a']
    assert store.view('fixture-a', actor_user_id='fixture-user-b')['human'] is None
    assert store.view('fixture-a', actor_user_id='fixture-user-a')['human']['decision'] == '对'
    submit(store, 'fixture-user-b', 'fixture-b')
    assert store.queue(batch)[1]['status'] == '已完成'


def test_exports_exact_snippets_lines_author_time_and_revision(store, tmp_path):
    submit(store, 'fixture-user-a')
    submit(store, 'fixture-user-b', 'fixture-b')
    original = store.csv_path.read_bytes()
    batch = tmp_path / 'fixture-batch.csv'
    batch.write_bytes(b'edit_id\nfixture-a\n')
    output = tmp_path / 'annotations.zip'
    result = cli(store, '--batch', str(batch), '--export', str(output))
    assert result.returncode == 0, result.stderr
    with ZipFile(output) as bundle:
        data = json.loads(bundle.read('annotations.json'))
        rows = list(csv.DictReader(io.StringIO(bundle.read('annotations.csv').decode('utf-8-sig'))))
    assert len(data['annotations']) == len(rows) == 1
    record = data['annotations'][0]
    assert set(record) == set(rows[0]) == set(EXPORT_FIELDS)
    assert record['left_snippet'] == '0: A\n1: B\n'
    assert record['right_start'] == 0 and record['right_end'] == 1
    assert record['actor_user_id'] == 'fixture-user-a'
    assert record['decision'] == '对' and record['reviewed_at_utc']
    assert record['revision'] == data['revision'] == store.read()[1]
    assert store.csv_path.read_bytes() == original


@pytest.mark.parametrize('content', [b'edit_id\nunknown\n', b'["fixture-a","fixture-a"]'])
def test_invalid_batch_rejected_before_any_output(store, tmp_path, content):
    batch = tmp_path / 'invalid.batch'
    batch.write_bytes(content)
    output = tmp_path / 'should-not-exist.json'
    original = set(tmp_path.iterdir())
    result = cli(store, '--batch', str(batch), '--progress', '--export', str(output))
    assert result.returncode != 0
    assert set(tmp_path.iterdir()) == original
