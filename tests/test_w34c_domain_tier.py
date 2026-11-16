"""Synthetic identities only: no local benchmark targets or query files."""
from dataclasses import FrozenInstanceError
import numpy as np
import pytest

from src.rag.domain_tier import DomainTier, domain_priority, domain_order, domain_trace


@pytest.fixture
def policy():
    return DomainTier({'old-a', 'old-b'}, {
        'old-a': ('合成甲法', (1, 0)), 'old-b': ('合成乙法', (2, 0)),
        'new-a': ('合成甲法', (3, 0)), 'new-b': ('合成甲法', (4, 0)),
        'new-suffix': ('合成甲法', (3, 1)), 'new-c': ('合成乙法', (5, 0))})


def run(policy, query, *, version='domain-tier-v2', observer=None, lexical=None):
    ids = np.array(list(policy.records), dtype=object)
    order = np.array([3, 2, 5, 4, 1, 0])
    scores = np.full(6, .5) if lexical is None else lexical
    with domain_priority(policy, enabled=True, version=version, observer=observer):
        result, audit = domain_order(order, ids, query, None, [], scores)
    return ids[result].tolist(), {ident:domain_trace(i, audit) for i, ident in enumerate(ids)}


def test_article_citation_exempts_only_that_article(policy):
    result, trace = run(policy, '依据《合成甲法》第三条办理')
    assert trace['new-a']['domain_tier'] == 0
    assert trace['new-a']['domain_priority_reason'] == 'literal_law_article'
    assert trace['new-b']['domain_tier'] == trace['new-suffix']['domain_tier'] == -1
    assert trace['new-b']['domain_family_article_named'] is True
    assert trace['new-c']['domain_family_article_named'] is False


def test_name_without_article_keeps_whole_family_exemption(policy):
    _, trace = run(policy, '根据《合成甲法》处理合同')
    assert all(trace[name]['domain_tier'] == 0 for name in ('new-a', 'new-b', 'new-suffix'))
    assert trace['new-b']['domain_priority_reason'] == 'literal_law_family'
    assert not trace['new-b']['domain_family_article_named']


@pytest.mark.parametrize('query', ['《合成甲法》第三条、第四条', '合成甲法第三条及第四条'])
def test_article_enumeration_preserves_each_named_article(policy, query):
    _, trace = run(policy, query)
    assert trace['new-a']['domain_tier'] == trace['new-b']['domain_tier'] == 0
    assert trace['new-suffix']['domain_tier'] == -1


def test_article_suffix_is_an_independent_identity(policy):
    _, trace = run(policy, '《合成甲法》第三条之一')
    assert trace['new-suffix']['domain_tier'] == 0 and trace['new-a']['domain_tier'] == -1


def test_each_family_has_its_own_citation_granularity(policy):
    _, trace = run(policy, '《合成甲法》第三条，同时适用《合成乙法》')
    assert trace['new-b']['domain_tier'] == -1
    assert trace['new-c']['domain_tier'] == 0
    assert trace['new-c']['domain_priority_reason'] == 'literal_law_family'


def test_multiple_equally_explicit_families_are_not_guessed(policy):
    _, trace = run(policy, '《合成甲法》第三条与《合成乙法》第五条')
    assert trace['new-a']['domain_tier'] == trace['new-c']['domain_tier'] == 0
    assert trace['new-b']['domain_tier'] == -1


@pytest.mark.parametrize('version', ['domain-tier-v1', 'domain-tier-v2'])
def test_old_record_subsequence_stays_identical(policy, version):
    result, _ = run(policy, '《合成甲法》第三条', version=version)
    assert [name for name in result if name in policy.baseline_ids] == ['old-b', 'old-a']


def test_v1_rollback_and_legacy_default_keep_family_first_behavior(policy):
    old, trace = run(policy, '《合成甲法》第三条', version='domain-tier-v1')
    new, _ = run(policy, '《合成甲法》第三条')
    assert trace['new-b']['domain_tier'] == 0 and trace['new-a']['domain_priority_reason'] == 'literal_law_family'
    assert trace['new-b']['domain_priority_version'] == 'domain-tier-v1' and old != new
    assert trace['new-a']['domain_family_article_named'] is True
    assert policy.describe()['version'] == 'domain-tier-v1'


def test_exact_text_cannot_bypass_specific_different_article(policy):
    scores = np.full(6, .5)
    scores[3] = 1.
    _, old = run(policy, '《合成甲法》第三条', version='domain-tier-v1', lexical=scores)
    _, new = run(policy, '《合成甲法》第三条', lexical=scores)
    assert old['new-b']['domain_tier'] == 0 and new['new-b']['domain_tier'] == -1


def test_bare_number_does_not_bind_an_unrelated_family(policy):
    _, trace = run(policy, '第三条规定如何处理')
    assert trace['new-a']['domain_tier'] == -1


def test_observer_is_immutable_and_its_return_cannot_change_result(policy):
    seen = []
    def observe(event):
        seen.append(event)
        with pytest.raises(FrozenInstanceError):
            event.version = 'changed'
        return ['untrusted-new-order']
    plain, _ = run(policy, '《合成甲法》第三条')
    actual, _ = run(policy, '《合成甲法》第三条', observer=observe)
    assert actual == plain and len(seen) == 1
    event = seen[0]
    assert len(event.exempt_v1) == 3 and len(event.exempt_v2) == 1
    assert {row.record_id for row in event.tightened} == {'new-b', 'new-suffix'}
    assert all(row.family_article_named for row in event.tightened)


def test_disabled_observer_is_not_called(policy):
    with domain_priority(policy, version='domain-tier-v2', observer=lambda event:pytest.fail('disabled')):
        order = np.arange(6)
        result, audit = domain_order(order, np.array(list(policy.records)), '', None, [], np.zeros(6))
    assert result is order and audit is None


def test_unknown_version_is_rejected(policy):
    with pytest.raises(ValueError, match='unknown'):
        with domain_priority(policy, enabled=True, version='unknown'):
            pass


def test_context_version_is_restored_after_nested_failure(policy):
    with domain_priority(policy, enabled=True, version='domain-tier-v1'):
        with pytest.raises(RuntimeError):
            with domain_priority(policy, enabled=True, version='domain-tier-v2'):
                raise RuntimeError('synthetic')
        ids = np.array(list(policy.records))
        _, audit = domain_order(np.arange(6), ids, '《合成甲法》第三条', None, [], np.full(6, .5))
        assert domain_trace(3, audit)['domain_priority_version'] == 'domain-tier-v1'
