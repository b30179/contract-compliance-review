"""Offline W34c adapter; explicitly selects corpus policy and optional aliases."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as internal
from scripts import w35_ccl_bench as public
from scripts.w34b_aliases import load_aliases, OLD, CMAP
from src.rag import index as rag
from src.rag.domain_tier import DomainTier, domain_priority
from src.rag.resources import peak_memory
from scripts.w34c_audit import Collector
from scripts.w34c_io import append_event

BASE = ROOT / 'docs/reports/evidence/W34c'
CORPORA = {'r5': ROOT / '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl',
           'w34': ROOT / '.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', choices=['internal', 'test', 'dev'], required=True)
    p.add_argument('--corpus', choices=CORPORA, required=True)
    p.add_argument('--mode', choices=['lexical', 'prior', 'prior_law'], required=True)
    p.add_argument('--domain-priority', choices=['off', 'on'], default='off')
    p.add_argument('--domain-version', choices=['domain-tier-v1', 'domain-tier-v2'], default='domain-tier-v2')
    p.add_argument('--audit', action='store_true')
    p.add_argument('--extra-aliases', type=Path)
    p.add_argument('--out', type=Path, required=True)
    return p


def internal_run(args, laws, indexes):
    # The existing frozen validator and independent dataset loader remain intact.
    path = ROOT / 'docs/reports/evidence/W34/evaluate.py'
    spec = importlib.util.spec_from_file_location('w34_read_only_evaluation', path)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    alias_path = args.extra_aliases or OLD
    gold = adapter.gold_result(args.mode, laws, indexes, alias_path, CMAP)
    independent = adapter.independent_result(args.mode, laws, indexes, alias_path, CMAP, gold)
    return {'gold': gold, 'independent': independent,
            'evaluation_adapter': {'path': path.relative_to(ROOT).as_posix(), 'sha256': gate.digest(path)}}


class TracedRetriever:
    def __init__(self, retriever):
        self.retriever = retriever
        self.samples = []

    def search(self, query, top_k):
        rows = self.retriever.search(query, top_k=top_k)
        if len(self.samples) < 12:
            fields = ('score', 'prior_bonus', 'law_tier', 'article_tier', 'domain_tier',
                      'domain_priority_version', 'domain_new_record', 'domain_priority_reason',
                      'domain_family_article_named',
                      'domain_baseline_sha256', 'domain_current_sha256')
            self.samples.append({'query_sha256': public.text_digest(query), 'top_k': top_k,
                                 'returned': [{'record_id': row['record_id'],
                                               'ranking': {k:v for k,v in row.get('ranking', {}).items() if k in fields}}
                                              for row in rows]})
        return rows


def ccl_run(args, laws, indexes, aliases, alias_info):
    began = time.perf_counter()
    source = public.DATA / (args.dataset + '.json')
    data = gate.json_file(source)
    prepared = public.prepare_rows(data, args.dataset, 0)
    normalized, _, _, corpus = gate.load_corpus(laws, aliases, [])

    def progress(done, total):
        row = {'processed_rows': done, 'rows': total, 'completed': False,
               'seconds': round(time.perf_counter() - began, 3)}
        append_event(args.out / 'progress_events.jsonl', row)
        print(json.dumps(row), flush=True)

    with rag.ranking_policy(args.mode) as workers:
        with gate.read_only_retriever(laws, indexes, gate.AS_OF) as (retriever, index):
            traced = TracedRetriever(retriever)
            cases = public.evaluate_cases(prepared, traced, normalized, aliases, progress)
    row = public.make_receipt(mode=args.mode, split=args.dataset, rows=len(prepared), source_rows=len(data),
                              cases=cases, corpus=corpus, index=index,
                              seconds=round(time.perf_counter() - began, 6), memory=peak_memory())
    row.update(version='w34c-ccl-bench-v1', dataset={'path': source.relative_to(ROOT).as_posix(),
                                                  'sha256': gate.digest(source)},
               full_split=True, limit_requested=0, worker_profiles=workers,
               alias_table=alias_info, candidate_trace_samples=traced.samples,
               source_benchmark_sha256=gate.digest(Path(public.__file__)))
    return row


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    args.out = args.out.resolve()
    if args.out.exists() or not args.out.is_relative_to(BASE):
        p.error('fresh W34c output directory required')
    args.out.mkdir(parents=True)
    internal.block_network()
    sources = {path.relative_to(ROOT).as_posix(): gate.digest(path)
               for path in (ROOT / 'src/rag').glob('*.py')}
    laws = CORPORA[args.corpus]
    aliases, alias_info = load_aliases(args.extra_aliases)
    enabled = args.domain_priority == 'on'
    policy = DomainTier.from_corpora(CORPORA['r5'], laws, gate.AS_OF) if enabled else None
    collector = Collector(laws, args.out) if args.audit and enabled and args.mode != 'lexical' else None
    began = time.perf_counter()
    with domain_priority(policy, enabled=enabled, version=args.domain_version, observer=collector) as config:
        if args.dataset == 'internal':
            row = internal_run(args, laws, laws.parents[2] / 'indexes')
            for name in ('gold', 'independent'):
                gate.atomic_json(args.out / (name + '.json'), row[name])
            summary = {name: {k: row[name][k] for k in ('coverage', 'recall', 'frozen_gate_exit_code')}
                       for name in ('gold', 'independent')}
        else:
            row = ccl_run(args, laws, laws.parents[2] / 'indexes', aliases, alias_info)
            summary = {k: row[k] for k in ('coverage', 'recall', 'status')}
    if collector is not None:
        collector.close()
        gate.atomic_json(args.out / 'audit_summary.json', collector.summary())
    common = {'corpus': args.corpus, 'mode': args.mode, 'dataset_name': args.dataset,
              'domain_priority': config, 'domain_effective_backend': enabled and args.mode != 'lexical',
              'requested_domain_version': args.domain_version,
              'extra_aliases': alias_info, 'laws_sha256': gate.digest(laws),
              'seconds': round(time.perf_counter() - began, 6), 'peak_memory': peak_memory(),
              'code_sha256': sources, 'code_unchanged': all(gate.digest(ROOT / name) == sha for name, sha in sources.items()),
              'network_access': False, 'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None,
              'new_index_builds': 0, 'formal_writes': 0, 'activated': False}
    gate.atomic_json(args.out / 'checks.json', {**row, **common})
    gate.atomic_json(args.out / 'summary.json', {**summary, **common})
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
