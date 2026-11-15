"""Evaluation-only fixed-pair accounting. Never imported by retrieval decisions."""
from __future__ import annotations

from copy import deepcopy
from scripts import w28_retrieval_gate as gate


def pairs(receipt):
    rows = {}
    for case in receipt['cases']:
        for ordinal, expected in enumerate(case['expected']):
            key = (case['id'], ordinal)
            if key in rows:
                raise ValueError('duplicate case identity')
            rows[key] = expected
    return rows


def fixed_keys(baseline):
    return [key for key, row in pairs(baseline).items() if row['status'] != 'not_in_corpus']


def subset(receipt, keys):
    mapping = pairs(receipt)
    if any(key not in mapping for key in keys):
        raise ValueError('a frozen pair is missing')
    cases = [{'id': f'{key[0]}:expectation-{key[1]}', 'expected': [mapping[key]]} for key in keys]
    if any(case['expected'][0]['status'] == 'not_in_corpus' for case in cases):
        raise ValueError('a frozen judged pair lost corpus availability')
    return gate.summarize(cases)[1]


def rank_changes(before, after, keys):
    old, new = pairs(before), pairs(after)
    changes, exact_deltas, censored_bounds = [], [], []
    top3_losses = top3_gains = both_unobserved = 0
    for key in keys:
        left, right = old[key], new[key]
        for field in ('law_title', 'article_number'):
            if left[field] != right[field]:
                raise ValueError('pair expectation identity changed')
        a, b = left['hit_position'], right['hit_position']
        ah, bh = a is not None and a <= 3, b is not None and b <= 3
        top3_losses += ah and not bh
        top3_gains += bh and not ah
        if a is None and b is None:
            both_unobserved += 1
        if a != b:
            delta = b - a if a is not None and b is not None else None
            bound = 11 - (a if a is not None else b) if delta is None else None
            if delta is not None:
                exact_deltas.append(abs(delta))
            else:
                censored_bounds.append(bound)
            changes.append({'id': key[0], 'expectation_ordinal': key[1], 'before': a, 'after': b,
                            'signed_delta_when_observed': delta, 'absolute_delta_lower_bound_when_censored': bound})
    return {'fixed_pairs': len(keys), 'changed_observed_pairs': len(changes),
            'top3_losses': top3_losses, 'top3_gains': top3_gains,
            'max_absolute_delta_both_observed': max(exact_deltas, default=0),
            'max_absolute_delta_lower_bound_censored': max(censored_bounds, default=None),
            'both_outside_observation': both_unobserved,
            'censoring': 'None means outside returned top10, including unchanged lexical/bigram gates; exact rank unknown',
            'changes': changes}


def compare(baseline, candidate):
    old, new = pairs(baseline), pairs(candidate)
    if set(old) != set(new):
        raise ValueError('case/expectation membership changed')
    keys = fixed_keys(baseline)
    newly_covered = [key for key in old if old[key]['status'] == 'not_in_corpus'
                     and new[key]['status'] != 'not_in_corpus']
    bins = {'1_3': 0, '4_10': 0, 'outside_top10_or_gate': 0}
    for key in newly_covered:
        rank = new[key]['hit_position']
        bins['outside_top10_or_gate' if rank is None else '1_3' if rank <= 3 else '4_10'] += 1
    return {'fixed_pair_keys': [list(key) for key in keys],
            'before': subset(baseline, keys), 'after': subset(candidate, keys),
            'rank_changes': rank_changes(baseline, candidate, keys),
            'newly_covered': {'count': len(newly_covered), 'bins': bins,
                              'recall': subset(candidate, newly_covered),
                              'pair_keys': [list(key) for key in newly_covered]}}
