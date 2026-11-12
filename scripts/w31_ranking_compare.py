"""Readable per-expectation top-10 rank deltas and immutable-data audit for W31."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w30_independent_eval import load_frozen
from scripts.w31_ranking_bench import LAWS, CMAP, FREEZE, parameters
from src.rag.citation import family_key, load_citation_map
from src.rag.law_names import LiteralLawNames


def flattened(receipt):
    return {(case['id'], row['law_title'], row['article_number']): row
            for case in receipt['cases'] for row in case['expected']}


def display(rank, status):
    return '不在库' if status == 'not_in_corpus' else '>10' if rank is None else str(rank)


def compare(before, after):
    left, right = flattened(before), flattened(after)
    if left.keys() != right.keys():
        raise ValueError('expectations changed')
    result = []
    for key, old in left.items():
        new = right[key]
        if old['corpus_titles'] != new['corpus_titles']:
            raise ValueError('corpus availability changed')
        a, b = old['hit_position'], new['hit_position']
        change = ('不在库' if old['status'] == 'not_in_corpus' else
                  '升' if (b or 11) < (a or 11) else '降' if (b or 11) > (a or 11) else '持平')
        result.append({'id': key[0], 'law_title': key[1], 'article_number': key[2],
                       'before': a, 'after': b, 'before_label': display(a, old['status']),
                       'after_label': display(b, new['status']), 'change': change,
                       'censored_both': a is None and b is None and old['status'] != 'not_in_corpus'})
    return result


def failures(receipt, aliases):
    counts = Counter()
    rows = []
    for case in receipt['cases']:
        returned = case['production_returned']
        for expected in case['expected']:
            if expected['status'] == 'not_in_corpus' or expected['production_hit_position'] is not None:
                continue
            same = any(gate.legal_key(row['law_title'], '', aliases)[0] == gate.legal_key(expected['law_title'], '', aliases)[0] for row in returned)
            kind = 'same_law_other_article' if same else 'cross_law'
            counts[kind] += 1
            rows.append({'id': case['id'], **expected, 'failure_class': kind})
    return {'method': 'expected available but missing from production top3; same normalized title in returned top3',
            'counts': dict(counts), 'rows': rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT / 'docs/reports/evidence/W31/ranking')
    args = parser.parse_args(argv)
    out = args.root.resolve()
    if not out.is_relative_to(ROOT / 'docs/reports/evidence/W31') or (out / 'comparison.json').exists():
        parser.error('new W31 comparison only')
    receipts = {dataset: {mode: gate.json_file(out / f'{dataset}_{mode}' / 'checks.json') for mode in ('lexical', 'prior', 'prior_law')}
                for dataset in ('gold', 'independent')}
    cmap, _ = load_citation_map(CMAP)
    aliases, _ = gate.load_aliases(gate.EVIDENCE / 'alias_map.json')
    aliases = cmap.article_aliases(aliases)
    _, holdout = load_frozen(FREEZE)
    gold = gate.validated_gold(gate.EVIDENCE / 'gold.json')
    queries, _, _ = gate.materialize_gold(gold, ROOT / 'data/processed/cases.jsonl')
    names = LiteralLawNames({ref['law_title'] for _, row in gate.jsonl(LAWS) for ref in row['law_ref']})
    audit = {'gold': {key: names.extract(text) for key, text in queries.items()},
             'independent': {row['id']: names.extract(row['query']) for row in holdout}}
    deltas, worse, old_checks = {}, {}, {}
    for dataset, modes in receipts.items():
        if len({m['index']['fingerprint'] for m in modes.values()}) != 1:
            raise ValueError('candidate fingerprints differ')
        deltas[dataset] = compare(modes['prior'], modes['prior_law'])
        worse[dataset] = [row for row in deltas[dataset] if row['change'] == '降']
        for mode in ('lexical', 'prior'):
            path = ROOT / 'docs/reports/evidence/W31/before' / (mode if dataset == 'gold' else 'independent_' + mode) / ('retrieval_checks.json' if dataset == 'gold' else 'checks.json')
            before = gate.json_file(path)
            old_checks[dataset + '_' + mode] = all(before[key] == modes[mode][key] for key in ('recall', 'coverage', 'cases'))
    if not all(old_checks.values()):
        raise ValueError('existing backend behavior changed')
    summary = {'as_of': gate.AS_OF, 'default_changed': False, 'parameters': parameters('prior_law'),
               'before_after_controls_equal': old_checks, 'name_extraction': audit,
               'summary': {d: {m: {k: v[k] for k in ('coverage', 'recall', 'self_retrieval', 'regressions', 'frozen_gate_exit_code', 'seconds', 'peak_memory', 'accepted')}
                                   for m, v in modes.items()} for d, modes in receipts.items()},
               'rank_change_window': 'top10 only; >10 is censored, equal labels do not assert equal full-corpus rank',
               'rank_deltas': deltas, 'worsened': worse,
               'rank_delta_counts': {d: dict(Counter(row['change'] for row in rows)) for d, rows in deltas.items()},
               'production_failure_classes': {d: {m: failures(v, aliases) for m, v in modes.items()} for d, modes in receipts.items()},
               'goals_declared_before_change': {'gold': {'hit_at_3': 12, 'mrr': 0.25}, 'independent': {'hit_at_3': 40, 'mrr': 0.55}},
               'limits': {'independent_pairs': 108, 'missing_retained': 42, 'human_reviewed': 0,
                          'human_agreement': None, 'formal_writes': 0, 'candidate_laws_sha256': gate.digest(LAWS),
                          'freeze_sha256': gate.digest(FREEZE), 'no_ingest_or_label_tuning': True,
                          'proof_scope': 'frozen loader checks all 108 identities/queries/offsets/source hashes; corpus and protected files compared before/after separately'},
               'sources': {str(p.relative_to(ROOT)): gate.digest(p) for p in out.glob('*/checks.json')}}
    gate.atomic_json(out / 'comparison.json', summary)
    lines = ['# W31 逐期望对名次变化', '', 'B → B+显式单法优先；同份 top10，>10 为截断值，双 >10 的“持平”仅指观测档位。', '']
    for dataset, rows in deltas.items():
        for label, selected in ((dataset + ' 全量', rows), (dataset + ' 单列下降样本', worse[dataset])):
            lines += ['## ' + label, '', '| ID | 期望法条 | 前 | 后 | 变化 |', '| --- | --- | --- | --- | --- |']
            lines += ['| ' + ' | '.join([r['id'], r['law_title'] + r['article_number'], r['before_label'], r['after_label'], r['change']]) + ' |' for r in selected]
            if not selected:
                lines += ['| — | 无下降样本 | — | — | — |']
            lines += ['']
    (out / 'rank_changes.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'before_after_controls_equal': old_checks, 'changes': summary['rank_delta_counts'], 'worsened': worse}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
