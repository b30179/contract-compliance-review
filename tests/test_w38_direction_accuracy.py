import csv
import json

import pytest

from scripts import w38_direction_accuracy as w38


KEY = ('sample-1', 0, 'article-1')
NOW = {'human_labeled_by': 'local-test-fixture', 'human_labeled_at': '2026-01-01'}


def table(path, columns, rows):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def row(values=None, filename='fixture.csv'):
    return {'values': values or {}, 'location': {'file': filename, 'csv_record_number': 1}}


def result_target(values=None):
    return {'group': 'B', 'dataset': 'B', 'clause_text': '文本', 'item': {
        'article_number': '第一条', 'law_title': '测试依据',
        **dict.fromkeys(w38.FIELDS, w38.UNCERTAIN), **(values or {}),
    }}


@pytest.mark.parametrize(('command', 'switch', 'message'), [
    ('replay', '--cache-root', '缺少真实录制缓存目录'),
    ('accuracy', '--labels', '缺少标注表'),
])
def test_cli_reports_missing_inputs_with_exit_code_two(command, switch, message, tmp_path, capsys):
    assert w38.main([command, switch, str(tmp_path / 'missing'), '--out-dir', str(tmp_path)]) == 2
    payload = json.loads(capsys.readouterr().err)
    assert payload['status'] == 'input_error' and message in payload['reason']
    assert not list(tmp_path.iterdir())


def test_fixture_only_cache_cannot_be_reported_as_real(tmp_path):
    key = 'a' * 64
    cache = tmp_path / f'{key}.json'
    cache.write_bytes(w38.canonical({'origin': w38.FIXTURE, 'cache_key': key,
                                     'provider_response': {'model': 'test-fixture-only'}}))
    before = cache.read_bytes()
    with pytest.raises(w38.InputError, match='测试夹具不能代替'):
        w38.inventory(tmp_path.resolve())
    assert cache.read_bytes() == before


def test_csv_roles_come_from_columns_and_numbers_are_physical(tmp_path):
    cols = list(w38.w37.KEY_COLUMNS)
    values = dict(zip(cols, ('sample-1', '0', 'article-1'), strict=True))
    human = table(tmp_path / 'rater-model-name.csv', cols + list(w38.w37.HUMAN_MAP.values()) + ['notes'],
                  [{**values, 'human_obligor': '甲方', 'notes': '第一行\n第二行'}])
    model = table(tmp_path / 'human-name.csv', cols + list(w38.w37.R1_MAP.values()) + list(w38.w37.R2_MAP.values()),
                  [{**values, 'obligor_r1': '甲方', 'obligor_r2': '乙方'}])
    parsed, proof = w38.read_labels(human)
    assert proof['roles'] == ['human'] and parsed[KEY]['location']['csv_line_end'] == 3
    assert w38.read_labels(model)[1]['roles'] == ['r1', 'r2']
    with human.open('a', encoding='utf-8', newline='') as stream:
        stream.write('sample-1,0,article-1,,,,' + '\n')
    with pytest.raises(w38.InputError, match='三元键重复'):
        w38.read_labels(human)


@pytest.mark.parametrize('problem', ['missing', 'multiple', 'context', 'rater_sets'])
def test_join_rejects_missing_or_ambiguous_identity(problem):
    target = result_target()
    index = {KEY: [target, target] if problem == 'multiple' else [target]}
    if problem == 'missing':
        index.clear()
    main = {KEY: row({'clause_text': '被替换' if problem == 'context' else '文本'})}
    model = {} if problem == 'rater_sets' else {KEY: row()}
    with pytest.raises(w38.InputError) as caught:
        w38.join_labels(index, {}, main, {'roles': ['human']}, model, {'roles': ['r1', 'r2']}, 1)
    assert caught.value.details


def test_invalid_cell_does_not_remove_other_fields_or_turn_model_votes_into_truth():
    human = row({**NOW, 'human_label_source': 'human_direction_same_task', 'human_obligor': '无效枚举',
                 'human_direction': '限制', 'human_condition': '不确定'})
    model = row({'obligor_r1': '甲方', 'obligor_r2': '乙方', 'adjudicated_obligor': '甲方'}, 'models.csv')
    rows, invalid = w38.join_labels({KEY: [result_target()]}, {}, {KEY: human}, {'roles': ['human']},
                                     {KEY: model}, {'roles': ['r1', 'r2', 'model_merge']}, 1)
    assert [item['column'] for item in invalid] == ['human_obligor']
    assert rows[0]['truth'] == {'obligor': None, 'direction': '限制', 'condition': None}
    assert rows[0]['field_status'] == {'obligor': 'needs_manual', 'direction': 'same_task_human', 'condition': 'pending_label'}


@pytest.mark.parametrize('source', [w38.PRONOUN_SOURCE, 'model_generated', ''])
def test_no_scope_equivalence_from_column_names_or_pronoun_answers(source):
    inputs = {KEY: row({**NOW, 'human_label_source': source, 'human_obligor': '甲方',
                        'obligor_r1': '甲方', 'obligor_r2': '甲方', 'adjudicated_obligor': '甲方'})}
    ref = {'roles': ['r1', 'r2', 'model_merge', 'human']}
    joined, invalid = w38.join_labels({KEY: [result_target({'obligor': '甲方'})]}, {}, inputs, ref, inputs, ref, 1)
    assert not invalid and joined[0]['truth'] == dict.fromkeys(w38.FIELDS)
    assert joined[0]['field_status']['obligor'] == 'pending_label'


def test_accuracy_uses_only_determinate_same_task_and_recorded_intersection():
    population = w38.w47.population([])
    def labeled(prediction, recorded=True, status='same_task_human'):
        return {'truth': {**dict.fromkeys(w38.FIELDS), 'obligor': '甲方'},
                'field_status': {**dict.fromkeys(w38.FIELDS, 'pending_label'), 'obligor': status},
                'model': {**dict.fromkeys(w38.FIELDS, w38.UNCERTAIN), 'obligor': prediction},
                'is_recorded': recorded}

    measured, matrices = w38.field_metrics([
        labeled('甲方'), labeled('乙方'), labeled(w38.UNCERTAIN),
        labeled('甲方', recorded=False), labeled('甲方', status='needs_manual'),
    ], population)
    assert measured['obligor']['accuracy_numerator'] == 1 and measured['obligor']['accuracy_denominator'] == 2
    assert measured['obligor']['accuracy'] == 0.5
    assert measured['condition']['accuracy'] is None and measured['condition']['accuracy_status'] == w38.PENDING
    assert matrices['obligor']['甲方']['乙方'] == 1 and matrices['obligor']['甲方'][w38.UNCERTAIN] == 0
    assert [(len(m), sum(len(v) for v in m.values())) for m in matrices.values()] == [(13, 169), (5, 25), (3, 9)]


def test_agreement_preserves_uncertain_matches_in_legacy_denominator_only():
    rows = [{'r1': dict.fromkeys(w38.FIELDS, a), 'r2': dict.fromkeys(w38.FIELDS, b)} for a, b in [
        ('甲方', '甲方'), (w38.UNCERTAIN, w38.UNCERTAIN), ('甲方', w38.UNCERTAIN), ('甲方', None), ('乙方', '甲方'),
    ]]
    legacy, strict = w38.agreement(rows)
    assert legacy['obligor'] == {'count': 2, 'denominator': 4, 'rate': 0.5}
    assert strict['obligor'] == {'count': 1, 'denominator': 2, 'rate': 0.5}


def test_evidence_verification_never_overwrites_or_accepts_a_different_byte_stream(tmp_path, monkeypatch):
    allowed = tmp_path / 'w38'
    monkeypatch.setattr(w38, 'EVIDENCE', allowed)
    artifacts = {'accuracy/checks.json': b'{"accuracy":null}\n'}
    w38.write_or_verify(allowed, artifacts, False)
    w38.write_or_verify(allowed, artifacts, True)
    with pytest.raises(w38.InputError, match='已有收据'):
        w38.write_or_verify(allowed, artifacts, False)
    with pytest.raises(w38.InputError, match='复算字节不符'):
        w38.write_or_verify(allowed, {'accuracy/checks.json': b'{}'}, True)
    with pytest.raises(w38.InputError, match='只允许写入'):
        w38.write_or_verify(tmp_path, artifacts, False)
    assert (allowed / 'accuracy/checks.json').read_bytes() == artifacts['accuracy/checks.json']
