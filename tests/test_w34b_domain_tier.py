"""Synthetic policy invariants; no local corpus or evaluation labels required."""
from types import SimpleNamespace
import json

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from src.rag.domain_tier import DomainTier, domain_priority, domain_order, domain_trace
from src.rag.law_names import LiteralLawNames
from src.rag.article_priority import literal_article_references


@pytest.fixture
def policy():
    return DomainTier({'retained-a', 'retained-b'}, {
        'retained-a': ('甲法', (1, 0)), 'retained-b': ('乙法', (2, 0)),
        'new-a': ('新增甲法', (3, 0)), 'new-b': ('新增乙法', (4, 0)),
    })


def run(policy, query='', lexical=None, audit=None, refs=()):
    ids = np.array(['new-a', 'retained-a', 'new-b', 'retained-b'], dtype=object)
    ordered = np.array([0, 1, 2, 3])
    scores = np.array([.8, .7, .6, .5]) if lexical is None else lexical
    with domain_priority(policy, enabled=True):
        order, trace = domain_order(ordered, ids, query, audit, refs, scores)
    return ids[order].tolist(), trace


def test_disabled_is_identical_object_without_alignment_or_metadata_io(policy, monkeypatch):
    monkeypatch.setattr(policy, 'align', lambda ids: pytest.fail('disabled must not inspect metadata'))
    ids, order = np.array(['anything']), np.array([0])
    result, trace = domain_order(order, ids, '', None, [], np.array([1.]))
    assert result is order and trace is None and domain_trace(0, trace) == {}


def test_new_records_move_after_old_and_old_subsequence_is_unchanged(policy):
    result, trace = run(policy)
    assert result == ['retained-a', 'retained-b', 'new-a', 'new-b']
    assert trace.tiers.tolist() == [-1, 0, -1, 0]
    assert domain_trace(0, trace)['domain_priority_version'] == 'domain-tier-v1'
    assert domain_trace(1, trace)['domain_priority_reason'] == 'retained_record'


@pytest.mark.parametrize('query', ['《新增甲法》', '新增甲法第三条', '《新增甲法》第三条'])
def test_literal_name_exempts_current_family_without_labels(policy, query):
    result, trace = run(policy, query)
    assert result[:3] == ['new-a', 'retained-a', 'retained-b']
    assert domain_trace(0, trace)['domain_priority_reason'] == 'literal_law_family'
    assert domain_trace(2, trace)['domain_tier'] == -1


def test_bare_article_number_does_not_exempt_unrelated_family(policy):
    result, trace = run(policy, '根据第三条处理')
    assert result[:2] == ['retained-a', 'retained-b']
    assert trace.tiers[0] == -1


def test_passed_existing_law_audit_is_used_without_reclassification(policy, monkeypatch):
    monkeypatch.setattr(policy.names, 'extract', lambda q: pytest.fail('reuse existing law audit'))
    result, _ = run(policy, audit={'families': ['新增乙法']})
    assert result == ['retained-a', 'new-b', 'retained-b', 'new-a']


def test_literal_article_identity_exempts_only_matching_family_and_suffix(policy):
    refs = [{'family': '新增甲法', 'article_key': [3, 0]}]
    result, trace = run(policy, audit={'families': []}, refs=refs)
    assert result[0] == 'new-a'
    assert trace.reasons[0] == 'literal_law_article'
    refs[0]['article_key'] = [3, 1]
    result, _ = run(policy, audit={'families': []}, refs=refs)
    assert result[0] == 'retained-a'


@pytest.mark.parametrize('value,exempt', [(.9989, False), (.999, True), (1., True)])
def test_existing_exact_source_threshold_retained(policy, value, exempt):
    result, trace = run(policy, lexical=np.array([value, .7, .6, .5]))
    assert (result[0] == 'new-a') == exempt
    assert trace.tiers[0] == (0 if exempt else -1)


def test_nested_switch_restores_and_exception_does_not_leak(policy):
    with domain_priority(policy, enabled=True):
        with pytest.raises(RuntimeError):
            with domain_priority():
                raise RuntimeError('synthetic')
        ids, order = np.array(list(policy.records), dtype=object), np.arange(4)
        _, audit = domain_order(order, ids, '', None, [], np.zeros(4))
        assert audit is not None
    assert domain_order(order, ids, '', None, [], np.zeros(4))[1] is None


def test_context_requires_explicit_metadata():
    with pytest.raises(ValueError):
        with domain_priority(enabled=True):
            pass


def test_alignment_rejects_missing_or_duplicate_ids(policy):
    with domain_priority(policy, enabled=True):
        for ids in (np.array(['retained-a']), np.array(['retained-a'] * 4)):
            with pytest.raises(ValueError, match='identities'):
                domain_order(np.arange(len(ids)), ids, '', None, [], np.zeros(len(ids)))


def test_requires_retained_baseline_membership():
    with pytest.raises(ValueError, match='retain'):
        DomainTier({'old'}, {'new': ('合成法', (1, 0))})


def test_policy_description_derived_only_from_set_difference(policy):
    row = policy.describe()
    assert row['baseline_records'] == 2 and row['current_records'] == 4 and row['new_records'] == 2
    assert len(row['new_record_ids_sha256']) == 64


def test_same_record_order_when_no_new_members():
    identities = {'z': ('甲法', (1, 0)), 'a': ('乙法', (2, 0))}
    policy = DomainTier(identities, identities)
    ids, order = np.array(['z', 'a']), np.array([1, 0])
    with domain_priority(policy, enabled=True):
        observed, _ = domain_order(order, ids, '', None, [], np.zeros(2))
    assert observed.tolist() == order.tolist()


@pytest.mark.parametrize('permutation', [[3, 2, 1, 0], [1, 3, 0, 2], [0, 3, 2, 1]])
def test_all_existing_keys_remain_opaque_stable_tiebreakers(policy, permutation):
    ids = np.array(list(policy.records), dtype=object)
    order = np.array(permutation)
    with domain_priority(policy, enabled=True):
        observed, _ = domain_order(order, ids, '', None, [], np.zeros(4))
    assert [ids[i] for i in observed if ids[i] in policy.baseline_ids] == [ids[i] for i in order if ids[i] in policy.baseline_ids]


def test_prior_search_integrates_key_and_candidate_trace_without_changing_score():
    from src.rag.ranking import PriorRanking
    from src.rag.index import _vectorizer
    rows = [{'record_id': ident, 'text': '合成合同支付价款及时履行责任',
             'law_ref': [{'law_title': title, 'article_number': '第一条'}]}
            for ident, title in [('a-new', '新增法'), ('z-old', '保留法')]]
    vectorizer = _vectorizer()
    prior = object.__new__(PriorRanking)
    prior.ids = np.array([r['record_id'] for r in rows], dtype=object)
    prior.profiles = np.zeros((2, 4), dtype=np.uint32)
    prior.titles, prior.law_names = {}, None
    prior.matrix = csr_matrix(vectorizer.transform([r['text'] for r in rows]))

    class Collection:
        def get(self, ids, include):
            selected = [r for r in rows if r['record_id'] in ids]
            return {'ids': [r['record_id'] for r in selected], 'documents': [r['text'] for r in selected],
                    'metadatas': [{'provenance_json': json.dumps({'law_ref': r['law_ref']})} for r in selected]}

    retriever = SimpleNamespace(vectorizer=vectorizer, collection=Collection(), manifest={'as_of': '2026-11-01', 'fingerprint': '0' * 64})
    query = '合同双方应当及时支付价款并履行责任'
    before = prior.search(retriever, query, 2)
    policy = DomainTier({'z-old'}, {'a-new': ('新增法', (1, 0)), 'z-old': ('保留法', (1, 0))})
    with domain_priority(policy, enabled=True):
        after = prior.search(retriever, query, 2)
    assert [r['record_id'] for r in before] == ['a-new', 'z-old']
    assert [r['record_id'] for r in after] == ['z-old', 'a-new']
    assert 'domain_tier' not in before[0]['ranking']
    assert after[0]['ranking']['domain_tier'] == 0 and after[1]['ranking']['domain_tier'] == -1
    assert {r['record_id']: r['ranking']['score'] for r in before} == {r['record_id']: r['ranking']['score'] for r in after}
