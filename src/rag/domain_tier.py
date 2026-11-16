"""Opt-in corpus-membership priority, independent of retrieval scores or labels."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from types import MappingProxyType

import numpy as np

from src.rag.article_priority import article_key, literal_article_references
from src.rag.citation import family_key
from src.rag.law_names import LAW_PRIORITY_PARAMETERS, LiteralLawNames

DOMAIN_PRIORITY_PARAMETERS = MappingProxyType({
    'version': 'domain-tier-v1',
    'enabled_by_default': False,
    'retained_tier': 0,
    'new_unaddressed_tier': -1,
    'membership': 'eligible current record IDs minus eligible baseline record IDs',
    'order': 'corpus membership key, then the entire unchanged existing order',
    'explicit_signal': 'observed literal law family or literal law/article identity',
    'exact_text': 'retain the existing exact-source threshold without changing it',
})
_ACTIVE = ContextVar('corpus_domain_priority', default=None)
VERSIONS = ('domain-tier-v1', 'domain-tier-v2')


def _corpus(path, as_of):
    from src.rag.index import eligible_law

    records = {}
    digest = sha256()
    with Path(path).open('rb') as stream:
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            if not eligible_law(row, as_of)[0]:
                continue
            ident = row['record_id']
            if ident in records:
                raise ValueError('duplicate eligible record identity')
            reference = row['law_ref'][0]
            records[ident] = (family_key(reference['law_title']), article_key(reference['article_number']))
    return records, digest.hexdigest()


class DomainTier:
    """Metadata only: no query set, annotation, expectation, score or target list."""

    def __init__(self, baseline_ids, current_records, *, baseline_sha256=None, current_sha256=None):
        self.baseline_ids = frozenset(baseline_ids)
        self.records = MappingProxyType(dict(current_records))
        if not self.baseline_ids <= self.records.keys():
            raise ValueError('current corpus must retain every eligible baseline record')
        self.new_ids = frozenset(self.records.keys() - self.baseline_ids)
        self.baseline_sha256 = baseline_sha256
        self.current_sha256 = current_sha256
        self.names = LiteralLawNames({identity[0] for identity in self.records.values()})
        self._aligned_ids = None
        self._new = self._families = self._articles = None

    @classmethod
    def from_corpora(cls, baseline_path, current_path, as_of):
        baseline, old_sha = _corpus(baseline_path, as_of)
        current, new_sha = _corpus(current_path, as_of)
        if any(current.get(ident) != identity for ident, identity in baseline.items()):
            raise ValueError('baseline record legal identity changed')
        return cls(baseline, current, baseline_sha256=old_sha, current_sha256=new_sha)

    def describe(self, version='domain-tier-v1'):
        if version not in VERSIONS:
            raise ValueError('unknown domain priority version')
        return {**DOMAIN_PRIORITY_PARAMETERS, 'version': version, 'baseline_records': len(self.baseline_ids),
                'current_records': len(self.records), 'new_records': len(self.new_ids),
                'baseline_sha256': self.baseline_sha256, 'current_sha256': self.current_sha256,
                'new_record_ids_sha256': sha256('\n'.join(sorted(self.new_ids)).encode('utf-8')).hexdigest()}

    def align(self, ids):
        if self._aligned_ids is ids:
            return self._new, self._families, self._articles
        if len(ids) != len(self.records) or set(ids) != self.records.keys():
            raise ValueError('ranking and domain metadata record identities differ')
        self._new = np.fromiter((ident in self.new_ids for ident in ids), dtype=np.bool_, count=len(ids))
        self._families = [self.records[ident][0] for ident in ids]
        self._articles = [self.records[ident][1] for ident in ids]
        self._aligned_ids = ids
        return self._new, self._families, self._articles


@dataclass(frozen=True)
class _Selection:
    policy: DomainTier
    version: str
    observer: object


@contextmanager
def domain_priority(policy=None, *, enabled=False, version='domain-tier-v1', observer=None):
    if version not in VERSIONS:
        raise ValueError('unknown domain priority version')
    if enabled and not isinstance(policy, DomainTier):
        raise ValueError('enabled domain priority requires explicit corpus metadata')
    if observer is not None and not callable(observer):
        raise ValueError('domain observer must be callable')
    token = _ACTIVE.set(_Selection(policy, version, observer) if enabled else None)
    try:
        yield policy.describe(version) if enabled else {'enabled': False, 'version': version}
    finally:
        _ACTIVE.reset(token)


@dataclass
class DomainAudit:
    policy: DomainTier
    new: np.ndarray
    tiers: np.ndarray
    reasons: list
    version: str
    article_named: np.ndarray


@dataclass(frozen=True)
class TightenedRecord:
    record_id: str
    family_article_named: bool
    rank_v1: int
    rank_v2: int
    passes_similarity_gate: bool


@dataclass(frozen=True)
class DomainObservation:
    query_sha256: str
    version: str
    exempt_v1: tuple
    exempt_v2: tuple
    tightened: tuple
    law_audit_json: str
    articles_json: str


def _decisions(new, families, articles, named, addressed, exact, version):
    reasons = ['retained_record'] * len(new)
    tiers = np.full(len(new), DOMAIN_PRIORITY_PARAMETERS['retained_tier'], dtype=np.int8)
    article_families = {family for family, _ in addressed}
    for position in np.flatnonzero(new):
        family, number = families[position], articles[position]
        if version == 'domain-tier-v2' and family in article_families:
            # A specific citation closes the whole-family exemption, including
            # an exact-text escape for a different article in that family.
            reason = 'literal_law_article' if (family, number) in addressed else 'new_unaddressed_record'
        else:
            # Keep the v1 predicate order verbatim for explicit rollback.
            reason = ('literal_law_family' if family in named else
                      'literal_law_article' if (family, number) in addressed else
                      'existing_exact_source_signal' if exact[position] else 'new_unaddressed_record')
        reasons[position] = reason
        if reason == 'new_unaddressed_record':
            tiers[position] = DOMAIN_PRIORITY_PARAMETERS['new_unaddressed_tier']
    return tiers, reasons


def _ordered(ordered, tiers):
    return ordered[np.lexsort((np.arange(len(ordered)), -tiers[ordered]))]


def domain_order(ordered, ids, query, law_audit, article_references, lexical):
    selection = _ACTIVE.get()
    if selection is None:
        return ordered, None
    policy = selection.policy
    new, families, articles = policy.align(ids)
    literal = law_audit if law_audit is not None else policy.names.extract(query)
    named = set(literal['families'])
    addressed = {(row['family'], tuple(row['article_key'])) for row in article_references}
    exact = lexical >= LAW_PRIORITY_PARAMETERS['exact_text_threshold']
    parsed_articles = article_references
    if law_audit is None:
        parsed_articles = literal_article_references(query, policy.names)
    precise = {(row['family'], tuple(row['article_key'])) for row in parsed_articles}
    article_families = {family for family, _ in precise}
    article_named = np.fromiter((family in article_families for family in families), dtype=np.bool_, count=len(ids))
    active_addresses = precise if selection.version == 'domain-tier-v2' else addressed
    tiers, reasons = _decisions(new, families, articles, named, active_addresses, exact, selection.version)
    # This is an additional independent key. The original order is an opaque,
    # stable tie-breaker: no old score, tier, threshold or branch is reconstructed.
    result = _ordered(ordered, tiers)
    if selection.observer is not None:
        v1 = tiers if selection.version == 'domain-tier-v1' else _decisions(new, families, articles, named, addressed, exact, 'domain-tier-v1')[0]
        v2 = tiers if selection.version == 'domain-tier-v2' else _decisions(new, families, articles, named, precise, exact, 'domain-tier-v2')[0]
        tightened = np.flatnonzero(new & (v1 == 0) & (v2 < 0))
        rank1 = np.empty(len(ids), dtype=np.int32)
        rank2 = np.empty(len(ids), dtype=np.int32)
        if len(tightened):
            rank1[_ordered(ordered, v1)] = np.arange(1, len(ids)+1)
            rank2[_ordered(ordered, v2)] = np.arange(1, len(ids)+1)
        from src.rag.index import SIMILARITY_THRESHOLD
        event = DomainObservation(
            sha256(query.encode('utf-8')).hexdigest(), selection.version,
            tuple(ids[i] for i in np.flatnonzero(new & (v1 == 0))),
            tuple(ids[i] for i in np.flatnonzero(new & (v2 == 0))),
            tuple(TightenedRecord(str(ids[i]), bool(article_named[i]), int(rank1[i]), int(rank2[i]),
                                  bool(lexical[i] >= SIMILARITY_THRESHOLD)) for i in tightened),
            json.dumps(literal, ensure_ascii=False), json.dumps(parsed_articles, ensure_ascii=False))
        # Immutable observations and ignored return values keep statistics out
        # of the decision path. The actual sorted result is already computed.
        selection.observer(event)
    return result, DomainAudit(policy, new, tiers, reasons, selection.version, article_named)


def domain_trace(position, audit):
    if audit is None:
        return {}
    return {'domain_tier': int(audit.tiers[position]),
            'domain_priority_version': audit.version,
            'domain_new_record': bool(audit.new[position]),
            'domain_priority_reason': audit.reasons[position],
            'domain_family_article_named': bool(audit.article_named[position]),
            'domain_baseline_sha256': audit.policy.baseline_sha256,
            'domain_current_sha256': audit.policy.current_sha256}
