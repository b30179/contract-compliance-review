"""Bind the frozen direction replay to scope-checked labels without provider calls."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import chdir
import csv
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import w37_direction_human_eval as w37
from scripts import w45_direction_eval as w45
from scripts import w47_direction_metrics as w47
from src.services.direction import (
    FIELDS, PROMPT_VERSION, SYSTEM_PROMPT, DirectionAnnotator, DirectionConfig, canonical, digest,
)

BASE = ROOT / 'docs/reports/evidence'
EVIDENCE = BASE / 'W38'
RATERS = ROOT / 'docs/labels/direction_merged_r1_r2.csv'
HUMAN = w47.HUMAN_CSV
FIXTURE = 'synthetic_test_fixture'
PRONOUN_SOURCE = 'owner_pronoun_task_2026-11-18'
# A human_* column alone cannot certify where the judgment came from.
SAME_TASK = frozenset(('human_direction_same_task', 'human_direction_adjudication'))
PROVENANCE = ('human_label_source', 'human_labeled_by', 'human_labeled_at')
PENDING = 'pending_human_labels'
UNCERTAIN = w37.UNCERTAIN
InputError = w37.InputError
DOMAINS = w37.DOMAINS
GROUPS = w37.GROUPS
FORMATS = {'r1': w37.R1_MAP, 'r2': w37.R2_MAP,
           'model_merge': w37.ADJUDICATED_MAP, 'human': w37.HUMAN_MAP}


def describe(path, raw):
    path = path.resolve()
    return {'path': path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path),
            'bytes': len(raw), 'sha256': digest(raw)}


def load(path):
    if not path.is_file():
        raise InputError(f'缺少输入文件：{path}')
    raw = path.read_bytes()
    return json.loads(raw), describe(path, raw)


def inventory(cache_root):
    if not cache_root.is_dir():
        raise InputError(f'缺少真实录制缓存目录：{cache_root}')
    found = {w45.RECORDED: {}, FIXTURE: {}}
    for path in sorted(cache_root.glob('*.json')):
        if path.is_symlink() or path.resolve().parent != cache_root or not path.is_file():
            raise InputError(f'缓存条目不是普通文件：{path.name}')
        if path.stat().st_size > 2 * 1024 * 1024:
            raise InputError(f'缓存文件超过方向层限制：{path.name}')
        raw = path.read_bytes()
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get('provider_response'), dict):
            raise InputError(f'缓存条目缺少响应对象：{path.name}')
        origin = data.get('origin')
        model = data['provider_response'].get('model')
        if (origin not in found or not isinstance(model, str) or not model.strip()
                or not re.fullmatch(r'[a-f0-9]{64}', path.stem) or data.get('cache_key') != path.stem):
            raise InputError(f'缓存来源、键或 provider_response.model 无效：{path.name}')
        found[origin][path.name] = {'sha256': digest(raw), 'origin': origin, 'model': model}
    models = {row['model'] for row in found[w45.RECORDED].values()}
    if not models:
        raise InputError('缺少 origin=recorded_provider_response 的有效录制，测试夹具不能代替')
    if len(models) != 1:
        raise InputError('冻结回放要求真实录制只对应一个实际模型', sorted(models))
    return found, models.pop()


def frozen_pairs():
    pairs, ref = load(w45.PAIRS)
    pin, _ = load(w45.EVIDENCE / 'pairs_receipt.json')
    if ref['sha256'] != pin['output']['sha256'] or len(pairs) != pin['sample_count']:
        raise InputError('W45 冻结配对已偏离原收据')
    return pairs, ref, pin


def case_items(result):
    return [(case, item, proof) for case in result['cases']
            for item, proof in zip(case['items'], case['provenance'], strict=True)]


def replay_statistics(result, found, pin):
    summary = w45.replay_summary(result, found[w45.RECORDED])
    if not summary['recorded_pairs']:
        raise InputError('缺少与当前冻结提示词、实际模型及候选对绑定的真实响应')
    if (summary['total_pairs'] != pin['pair_count'] or summary['unused_recordings']
            or result['schema_errors'] or not result['rule_outputs_unchanged']
            or not result['location_outputs_unchanged'] or summary['cache_binding_mismatch']
            or summary['actual_model_pending'] or summary['fallback'] != result['fallback_count']):
        raise InputError('冻结回放的来源绑定、分母或规则校验失败', [summary])
    positions = case_items(result)
    populations, changed = w47.replay_populations(
        [(case['id'], item['record_id'], item, proof) for case, item, proof in positions], summary,
    )
    groups = {name: w47.population([(item, proof) for case, item, proof in positions if w37.group(case) == name])
              for name in GROUPS}
    uses = Counter(proof['cache_key'] + '.json' for _, _, proof in positions if w45.is_recorded(proof))
    return summary, populations, groups, changed, dict(uses)


def replay(cache_root):
    cache_root = cache_root.resolve()
    found, model = inventory(cache_root)
    pairs, ref, pin = frozen_pairs()
    fixture_hits = 0
    # The frozen evaluator imports retrieval modules, but only evaluates supplied pairs.
    # Use an empty working directory so dependency settings do not discover the real .env.
    with tempfile.TemporaryDirectory(prefix='w38-replay-') as scratch, chdir(scratch):
        from scripts.w32_direction_bench import evaluate_rows, no_network

        source = cache_root
        if found[FIXTURE]:
            source = Path(scratch) / 'recorded-only'
            source.mkdir()
            for name in found[w45.RECORDED]:
                shutil.copyfile(cache_root / name, source / name)
        config = DirectionConfig(model=model, model_alias=model, temperature=0.0, cache_root=source)
        with no_network() as network:
            first, second = (evaluate_rows(pairs, config) for _ in range(2))
            if found[FIXTURE]:
                fixture_config = DirectionConfig(model=model, model_alias=model, temperature=0.0, cache_root=cache_root)
                testing = DirectionAnnotator(fixture_config, testing=True)
                fixture_hits = sum(proof['origin'] == FIXTURE and proof['status'] == 'cached'
                                   for row in pairs for proof in testing.annotate(row['review'])['provenance'])
    if inventory(cache_root) != (found, model) or describe(w45.PAIRS, w45.PAIRS.read_bytes()) != ref:
        raise InputError('回放期间输入发生变化')
    expected = {name: row['sha256'] for name, row in found[w45.RECORDED].items()}
    for result in (first, second):
        if result['cache_inventory'] != expected:
            raise InputError('冻结评估器读取的缓存摘要与原始录制不符')
        # Match W45's canonical wrapper, not W32 replay()'s historical model=None default.
        result.update(model=model, actual_model=model, status='offline_recorded_replay', paired_inputs_sha256=ref['sha256'])
    one, two = canonical(first), canonical(second)
    summary, populations, groups, changed, uses = replay_statistics(first, found, pin)
    calls = sum(result['provider_response_calls'] for result in (first, second))
    if one != two or calls or any(network.values()):
        raise InputError('回放字节不一致或发生外部调用', [{'bytes_equal': one == two, 'calls': calls, **network}])
    receipt = {
        'status': 'offline_recorded_replay', 'actual_model': model, 'model_source': 'provider_response.model',
        'prompt_version': PROMPT_VERSION, 'prompt_sha256': digest(SYSTEM_PROMPT), 'paired_inputs': ref,
        'sample_count': len(pairs), 'cache_root': str(cache_root), 'cache_inventory': found[w45.RECORDED],
        'origin_counts_recorded': len(found[w45.RECORDED]), 'source_inventory_sha256': digest(canonical(found)),
        'pairs_total': summary['total_pairs'], 'pairs_with_recorded_response': summary['recorded_pairs'],
        'distinct_recorded_entries_used': summary['distinct_recorded_entries_used'], 'recording_pair_uses': uses,
        'pairs_fallback': summary['fallback'], 'fallback_reasons': summary['fallback_reasons'],
        'actual_model_pending': summary['actual_model_pending'], 'cache_binding_mismatch': summary['cache_binding_mismatch'],
        'schema_errors': len(first['schema_errors']), 'populations': populations, 'by_dataset': groups,
        'per_field': coverage_fields(populations['all_candidate_pairs']), 'replay_bytes_equal': one == two,
        'pass_1': {'path': 'replay/pass1.json', 'sha256': digest(one)},
        'pass_2': {'path': 'replay/pass2.json', 'sha256': digest(two)},
        'changed_replay_classifications': changed, 'provider_response_calls': calls, **network,
    }
    appendix = {'origin': FIXTURE, 'unique_entries': len(found[FIXTURE]), 'pairs_with_test_fixture': fixture_hits,
                'entries': found[FIXTURE], 'excluded_from_real_responses_and_accuracy': True}
    return {'replay/pass1.json': one, 'replay/pass2.json': two, 'replay/checks.json': canonical(receipt),
            'replay/fixture_appendix.json': canonical(appendix)}, receipt


def coverage_fields(population):
    return {field: {'determinate': values['determinate']['count'], 'uncertain': values['uncertain']['count'],
                   'coverage_denominator': values['determinate']['denominator'],
                   'determinate_rate': values['determinate']['rate'], 'coverage_rate': values['determinate']['rate'],
                   'uncertain_rate': values['uncertain']['rate'], 'model_refusal': values['model_refusal']}
            for field, values in population['fields'].items()}


def read_labels(path):
    if not path.is_file():
        raise InputError(f'缺少标注表：{path}')
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
    columns = reader.fieldnames or []
    names = set(columns)
    if len(names) != len(columns) or not set(w37.KEY_COLUMNS) <= names:
        raise InputError(f'标注表列重复或缺少三元键：{path.name}')
    roles = set()
    for role, mapping in FORMATS.items():
        required = set(mapping.values())
        if names & required:
            if not required <= names:
                raise InputError(f'标注列不完整：{path.name}', sorted(required - names))
            roles.add(role)
    if not ('human' in roles or {'r1', 'r2'} <= roles) or ('r1' in roles) != ('r2' in roles):
        raise InputError('须提供完整 human_* 或完整 r1/r2 双列')
    ref = {**describe(path, raw), 'columns': columns, 'roles': sorted(roles)}
    rows, previous = {}, reader.line_num
    for ordinal, values in enumerate(reader, 1):
        location = {'file': ref['path'], 'csv_record_number': ordinal,
                    'csv_line_start': previous + 1, 'csv_line_end': reader.line_num}
        previous = reader.line_num
        if None in values or any(value is None for value in values.values()):
            raise InputError('标注行列数与表头不符', [location])
        key = w37.key_from_row(values)
        if key in rows:
            raise InputError('标注三元键重复', [{'key': key, **location}])
        rows[key] = {'values': values, 'location': location}
    if not rows:
        raise InputError(f'标注表无数据行：{path.name}')
    return rows, ref


def join_labels(index, proofs, primary, primary_ref, raters, rater_ref, expected):
    if len(primary) != expected or set(primary) != set(raters):
        raise InputError('标注表的分母或三元键集合与基准不一致', [
            {'expected_rows': expected, 'primary_rows': len(primary), 'rater_rows': len(raters),
             'missing_rater_keys': sorted(set(primary) - set(raters)),
             'extra_rater_keys': sorted(set(raters) - set(primary))}])
    joined, failures, invalid = [], [], []
    for key, source in sorted(primary.items()):
        target = index.get(key, [])
        other = raters[key]
        if len(target) != 1:
            failures.append({'key': key, 'matches': len(target), **source['location']})
            continue
        target, = target
        context = {**{name: target[name] for name in ('dataset', 'clause_text')},
                   **{name: target['item'][name] for name in ('law_title', 'article_number')}}
        for row in (source,) if source is other else (source, other):
            for name, value in context.items():
                if name in row['values'] and row['values'][name] != value:
                    failures.append({'key': key, 'field': name, 'reason': 'context_mismatch', **row['location']})
        if source is not other:
            for role in (set(primary_ref['roles']) & set(rater_ref['roles'])) - {'human'}:
                for column in FORMATS[role].values():
                    if source['values'][column] != other['values'][column]:
                        failures.append({'key': key, 'field': column, 'reason': 'rater_copy_mismatch', **source['location']})
        recorded = len(proofs.get(key, [])) == 1 and w45.is_recorded(proofs[key][0])
        fields = {role: {} for role in FORMATS}
        for role, mapping in FORMATS.items():
            row = source if role == 'human' else other
            for field, column in mapping.items():
                value = row['values'].get(column, '').strip() or None
                if value is not None and value not in DOMAINS[field]:
                    invalid.append({'key': key, 'column': column, 'value': value, 'field': field,
                                    'allowed': list(DOMAINS[field]), **row['location']})
                    value = None
                fields[role][field] = value
        label_source = source['values'].get(PROVENANCE[0], '').strip()
        verified = all(source['values'].get(column, '').strip() for column in PROVENANCE)
        human_scope = (label_source if verified and (label_source in SAME_TASK or label_source == PRONOUN_SOURCE) else None)
        if human_scope == PRONOUN_SOURCE and any(fields['human'][name] for name in ('direction', 'condition')):
            raise InputError('人工代词题不能提供方向或条件真值', [source['location']])
        truth, statuses = {}, {}
        for field in FIELDS:
            value = fields['human'][field]
            truth[field] = value if human_scope in SAME_TASK and value not in (None, UNCERTAIN) else None
            a, b = (fields[role][field] for role in ('r1', 'r2'))
            conflict = a not in (None, UNCERTAIN) and b not in (None, UNCERTAIN) and a != b
            statuses[field] = ('same_task_human' if truth[field] is not None else
                               'needs_manual' if conflict else 'pending_label')
        joined.append({'key': key, 'group': target['group'], 'sources': [source['location']] if source is other
                       else [source['location'], other['location']], **fields, 'human_scope': human_scope,
                       'truth': truth, 'field_status': statuses, 'is_recorded': recorded,
                       'model': {field: target['item'][field] for field in FIELDS}})
    if failures:
        raise InputError('标注行未唯一绑定或上下文不符', failures)
    return joined, invalid


def field_metrics(rows, population):
    fields = coverage_fields(population)
    matrices = {}
    for field in FIELDS:
        matrix = {truth: dict.fromkeys(DOMAINS[field], 0) for truth in DOMAINS[field]}
        for row in rows:
            truth, prediction = row['truth'][field], row['model'][field]
            if (row['field_status'][field] == 'same_task_human' and row['is_recorded']
                    and truth not in (None, UNCERTAIN) and prediction not in (None, UNCERTAIN)):
                matrix[truth][prediction] += 1
        denominator = sum(sum(row.values()) for row in matrix.values())
        numerator = sum(row[label] for label, row in matrix.items())
        accuracy = w47.rate(numerator, denominator)['rate']
        fields[field].update(accuracy=accuracy, accuracy_rate=accuracy, accuracy_denominator=denominator,
                             accuracy_numerator=numerator, accuracy_status='measured' if denominator else PENDING)
        matrices[field] = matrix
    return fields, matrices


def accuracy_scope(fields):
    return ({field: row['accuracy'] for field, row in fields.items()}, 'measured_per_field') if any(
        row['accuracy_denominator'] for row in fields.values()) else (None, PENDING)


def agreement(rows):
    complete, determinate = {}, {}
    for field in FIELDS:
        pairs = [(row['r1'][field], row['r2'][field]) for row in rows]
        filled = [(a, b) for a, b in pairs if a is not None and b is not None]
        decided = [(a, b) for a, b in filled if a != UNCERTAIN and b != UNCERTAIN]
        complete[field] = w47.rate(sum(a == b for a, b in filled), len(filled))
        determinate[field] = w47.rate(sum(a == b for a, b in decided), len(decided))
    return complete, determinate


def pronoun_metrics(joined, positions, quiz):
    selected = {(row['key'][0], row['key'][2]): row for row in joined
                if row['human_scope'] == PRONOUN_SOURCE and row['human']['obligor'] not in (None, UNCERTAIN)}
    if not selected:
        return {'pronoun_resolution_agreement': w47.rate(0, 0), 'whole_clause_obligor_cross_task': None}
    if not quiz.is_file():
        raise InputError(f'缺少 W47 已冻结的人工代词题输入：{quiz}')
    result = w47.pronoun_comparison(positions, quiz)
    bound = {(row['sample_id'], row['record_id']): row['human_referent'] for row in result['rows']}
    if any(bound.get(key) != row['human']['obligor'] or row['key'][1] != 0 for key, row in selected.items()):
        raise InputError('人答标注与 W47 固定代词题的键、范围或答案不符')
    if len(selected) != len(bound):
        rows = [row for row in result['rows'] if (row['sample_id'], row['record_id']) in selected]
        paired = [row for row in rows if row['model_whole_clause_obligor'] is not None]
        equal = sum(row['model_whole_clause_obligor'] == row['human_referent'] for row in paired)
        result.update(rows=rows, human_reviewed=len(rows),
                      pronoun_resolution_agreement=w47.rate(sum(row['parties_agreed'] for row in rows), len(rows)),
                      whole_clause_obligor_cross_task={'same_task': False, 'compared': len(paired),
                          'equal_labels': equal, 'different_labels': len(paired) - equal, 'accuracy': None})
    return result


def accuracy(labels, rater_labels, replay_dir, cache_root, quiz):
    primary, primary_ref = read_labels(labels)
    raters, rater_ref = read_labels(rater_labels) if rater_labels is not None else (primary, primary_ref)
    if rater_labels is not None and not {'r1', 'r2'} <= set(rater_ref['roles']):
        raise InputError('--rater-labels 必须含两份模型标注列')
    replay_checks, replay_ref = load(replay_dir / 'checks.json')
    first, second = (replay_dir / f'pass{number}.json' for number in (1, 2))
    result, first_ref = load(first)
    if not second.is_file():
        raise InputError(f'缺少第二遍回放：{second}')
    if (first.read_bytes() != second.read_bytes() or first_ref['sha256'] != replay_checks['pass_1']['sha256']
            or first_ref['sha256'] != replay_checks['pass_2']['sha256'] or replay_checks['replay_bytes_equal'] is not True):
        raise InputError('回放收据的字节绑定不符')
    found, model = inventory(cache_root.resolve())
    pairs, pair_ref, pin = frozen_pairs()
    if (replay_checks['source_inventory_sha256'] != digest(canonical(found))
            or replay_checks['cache_inventory'] != found[w45.RECORDED]
            or result['cache_inventory'] != {key: entry['sha256'] for key, entry in found[w45.RECORDED].items()}
            or result['actual_model'] != model or replay_checks['actual_model'] != model
            or result['paired_inputs_sha256'] != pair_ref['sha256'] or result['prompt_sha256'] != digest(SYSTEM_PROMPT)
            or result['prompt_version'] != PROMPT_VERSION
            or any(replay_checks[k] != 0 for k in ('provider_response_calls', 'external_requests', 'blocked_external_attempts'))):
        raise InputError('回放、提示词、实际模型或只读缓存身份不符')
    summary, populations, groups, _, _ = replay_statistics(result, found, pin)
    samples, sample_ref = load(w37.SAMPLES)
    expected, expected_ref = load(w37.EVIDENCE / 'direction_human_eval.json')
    # The old template pins the selection only. Its target cells are not truth.
    pinned_labels, pinned_ref = read_labels(w37.LABELS / 'direction_spotcheck_from_labels.csv')
    if set(primary) != set(pinned_labels):
        raise InputError('标注表更换了 W37 已冻结的三元键', [
            {'missing_keys': sorted(set(pinned_labels) - set(primary)),
             'unexpected_keys': sorted(set(primary) - set(pinned_labels))}])
    _, index, _ = w37.model_index(samples, pairs, result)
    positions = case_items(result)
    proofs = {}
    for case, item, proof in positions:
        proofs.setdefault((case['id'], item['clause_index'], item['record_id']), []).append(proof)
    joined, invalid = join_labels(index, proofs, primary, primary_ref, raters, rater_ref, expected['label_rows'])
    pronoun = pronoun_metrics(joined, [(c['id'], i['record_id'], i, p) for c, i, p in positions], quiz)
    all_fields, all_matrices = field_metrics(joined, populations['all_candidate_pairs'])
    full_agreement, decided_agreement = agreement(joined)
    limited, matrices = {}, {'all': all_matrices}
    for name, popul in groups.items():
        fields, matrices[name] = field_metrics([row for row in joined if row['group'] == name], popul)
        value, status = accuracy_scope(fields)
        limited[name] = {'pairs_total': popul['denominator'], 'accuracy': value, 'accuracy_status': status, 'per_field': fields}
    value, status = accuracy_scope(all_fields)
    needs = [{'key': row['key'], 'fields': [f for f in FIELDS if row['field_status'][f] == 'needs_manual']}
             for row in joined if 'needs_manual' in row['field_status'].values()]
    pending = [{'key': row['key'], 'fields': [f for f in FIELDS if row['field_status'][f] == 'pending_label']}
               for row in joined if 'pending_label' in row['field_status'].values()]
    unresolved = {row['key'] for row in needs}
    pending_only = [row for row in pending if row['key'] not in unresolved]
    human_rows = [row for row in joined if (row['human_scope'] in SAME_TASK and any(row['human'].values())) or
                  (row['human_scope'] == PRONOUN_SOURCE and row['human']['obligor'] not in (None, UNCERTAIN))]
    model_rows = [row for row in joined if any(row[role][field] for role in ('r1', 'r2') for field in FIELDS)]
    human_only_labels = [row for row in human_rows if row['human_scope'] in SAME_TASK]
    sources = {field: ('mixed' if any(row['human'][field] for row in human_rows) and
                       any(row[role][field] for row in model_rows for role in ('r1', 'r2')) else
                       'human' if any(row['human'][field] for row in human_rows) else
                       'model_generated' if any(row[role][field] for row in model_rows for role in ('r1', 'r2')) else None)
               for field in FIELDS}
    report = {
        'accuracy': value, 'accuracy_rate': value, 'accuracy_status': status, 'per_field': all_fields,
        'by_dataset': limited, 'coverage_rate': {f: all_fields[f]['coverage_rate'] for f in FIELDS},
        'uncertain_rate': {f: all_fields[f]['uncertain_rate'] for f in FIELDS},
        'denominator_note': ('Accuracy: same-task determinate human judgment intersected with determinate recorded model output. '
                             'Coverage and uncertainty: frozen candidate pairs per W47, excluding validation rejections.'),
        'label_source': sources, 'label_roles': {'r1': 'model_generated', 'r2': 'model_generated',
            'adjudicated_*': 'model-derived merge, not human arbitration', 'pronoun_*': 'human, parties extraction task only'},
        'agreement_full_row': full_agreement, 'agreement_both_determinate': decided_agreement,
        **{f'agreement_{f}': full_agreement[f]['rate'] for f in FIELDS},
        'agreement_rate': {f: decided_agreement[f]['rate'] for f in FIELDS},
        'human_reviewed': len(human_rows), 'same_task_human_rows': len(human_only_labels),
        'model_annotated_rows': len(model_rows), 'annotated_rows': len({row['key'] for row in human_rows + model_rows}),
        'adjudicated_rows': sum(row['human_scope'] == 'human_direction_adjudication' and any(row['truth'].values()) for row in joined),
        'model_merge_rows': sum(any(row['model_merge'].values()) for row in joined),
        'pending_label': len(pending_only), 'needs_manual': len(needs), 'rows_with_pending_fields': len(pending),
        'invalid_values': invalid, 'invalid_value_count': len(invalid),
        'recorded_model_responses': len(found[w45.RECORDED]), 'pairs_with_recorded_response': summary['recorded_pairs'],
        'pairs_total': summary['total_pairs'],
        'pairs_fallback': summary['fallback'], 'sample_count': len(samples), 'actual_model': model,
        'provider_response_calls': 0, 'external_requests': 0, 'blocked_external_attempts': 0,
        'pronoun_resolution_agreement': pronoun['pronoun_resolution_agreement'], 'pronoun_comparison': pronoun,
        'inputs': {'labels': primary_ref, 'model_labels': rater_ref, 'replay_checks': replay_ref,
                   'replay_pass1': first_ref, 'frozen_pairs': pair_ref, 'samples': sample_ref,
                   'label_rows_basis': expected_ref, 'frozen_join_keys_basis': pinned_ref},
    }
    join = {'label_rows': len(primary), 'unique_matches': len(joined), 'unmatched': [], 'duplicate_matches': 0,
            'key_columns': list(w37.KEY_COLUMNS), 'source_rows': joined, 'pending_label': pending_only,
            'rows_with_pending_fields': pending, 'needs_manual': needs,
            'invalid_values': invalid, 'input_files': [primary_ref, rater_ref]}
    return {'accuracy/checks.json': canonical(report), 'accuracy/confusion_matrices.json': canonical({
                'row_axis': 'same_task_human', 'column_axis': 'recorded_model', 'domains': DOMAINS, 'matrices': matrices}),
            'labels_join_report.json': canonical(join)}, report


def write_or_verify(out, artifacts, verify):
    out = out.resolve()
    if not out.is_relative_to(EVIDENCE.resolve()):
        raise InputError('只允许写入 W38 证据目录下的新结果')
    paths = {out / name: data for name, data in artifacts.items()}
    if any(not path.resolve().is_relative_to(out) for path in paths):
        raise InputError('证据文件路径跳出了指定目录')
    if verify:
        for path, data in paths.items():
            if not path.is_file() or path.read_bytes() != data:
                raise InputError(f'复算字节不符或文件不存在：{path}')
        return
    if any(path.exists() for path in paths):
        raise InputError('已有收据，请使用 --verify 或另选 W38 中的新目录')
    for path, data in paths.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    evaluate = commands.add_parser('accuracy')
    for command in (commands.add_parser('replay'), evaluate):
        command.add_argument('--cache-root', type=Path, default=w45.CACHE)
        command.add_argument('--out-dir', type=Path, default=EVIDENCE)
        command.add_argument('--verify', action='store_true')
    evaluate.add_argument('--labels', type=Path, help='默认使用仓库内的主标注表。')
    evaluate.add_argument('--rater-labels', type=Path, help='可选独立双列表；当前主表默认与冻结双列表交叉核对。')
    evaluate.add_argument('--replay-dir', type=Path)
    evaluate.add_argument('--pronoun-quiz', type=Path, default=w47.DEFAULT_QUIZ)
    args = parser.parse_args(argv)
    try:
        if args.command == 'replay':
            artifacts, result = replay(args.cache_root)
            fields = ('actual_model', 'pairs_total', 'pairs_with_recorded_response', 'pairs_fallback', 'replay_bytes_equal')
        else:
            raters = args.rater_labels or (RATERS if args.labels is None else None)
            artifacts, result = accuracy(args.labels or HUMAN, raters, args.replay_dir or args.out_dir / 'replay',
                                         args.cache_root, args.pronoun_quiz)
            fields = ('actual_model', 'human_reviewed', 'same_task_human_rows', 'accuracy', 'accuracy_status')
        write_or_verify(args.out_dir, artifacts, args.verify)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        print(json.dumps({'status': 'input_error', 'reason': str(error), 'details': getattr(error, 'details', [])},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({**{field: result[field] for field in fields}, 'verified_existing_bytes': args.verify}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
