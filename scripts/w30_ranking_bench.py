"""Offline comparison of fixed W30 backends on unchanged gold and candidate corpus."""
from __future__ import annotations
import argparse,json,os,socket,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w29_narrow_ingest import peak_memory
from src.rag.index import ranking_policy,VECTOR_CONFIG,SIMILARITY_THRESHOLD,MIN_BIGRAM_OVERLAP


def block_network():
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',ANONYMIZED_TELEMETRY='False')
    def blocked(*args,**kwargs):raise RuntimeError('W30评测禁止网络连接')
    socket.socket.connect=blocked;socket.create_connection=blocked;socket.getaddrinfo=blocked


def hard_gate(result):
    recall=result['recall']
    checks={k:recall[k]>=v for k,v in {'hit_at_1':6,'hit_at_3':8,'hit_at_5':8,'hit_at_10':9,
        'recall_at_3':8/46,'mrr':0.151268115942029,'production_hit_at_3':8}.items()}
    checks.update(coverage=result['coverage']['coverage_rate']>=46/55,
                  self_retrieval=result['self_retrieval']['self_hit_at_1']==6,
                  frozen_baseline=result['baseline']['passed'])
    return checks


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['lexical','prior','rrf'],required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--semantic-index',type=Path)
    p.add_argument('--model-dir',type=Path)
    p.add_argument('--formal',action='store_true',help='仅复跑正式库的默认字面实现，刷新CI代码身份收据')
    a=p.parse_args(argv)
    out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W30'):
        p.error('请使用W30证据目录内的新标签')
    if a.formal and a.mode!='lexical':p.error('正式库只读复验仅允许原默认lexical')
    block_network();out.mkdir(parents=True)
    began=time.perf_counter()
    source=ROOT/('.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl' if not a.formal else 'data/processed/laws.jsonl')
    indexes=ROOT/('.runtime/w29/narrow-20261111-r5/indexes' if not a.formal else 'data/indexes/laws-chroma')
    cmap=ROOT/('docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json' if not a.formal else 'docs/reports/evidence/W29/citation_map_20261110/citation_map.json')
    if a.formal:
        from src.rag.citation import DEFAULT_CITATION_MAP
        cmap=DEFAULT_CITATION_MAP
    args=['--laws',str(source),'--index-root',str(indexes),'--citation-map',str(cmap),
          '--probe-laws',str(ROOT/'data/processed/laws.jsonl'),'--out',str(out/'retrieval_checks.json')]
    with ranking_policy(a.mode,semantic_index=a.semantic_index,model_dir=a.model_dir) as workers:
        exit_code=gate.main(args)
    result=gate.json_file(out/'retrieval_checks.json')
    if 'recall' not in result:raise ValueError('门禁未产出有效检索数据')
    checks=hard_gate(result)
    summary={'as_of':gate.AS_OF,'mode':a.mode,'formal':a.formal,'activated':False,
        'coverage':result['coverage'],'recall':result['recall'],'self_retrieval':result['self_retrieval']['self_hit_at_1'],
        'hard_checks':checks,'regressions':[k for k,v in checks.items() if not v],
        'accepted':all(checks.values()),'frozen_gate_exit_code':exit_code,
        'network':'Python socket connect, create_connection and DNS blocked; no download code in encoder',
        'seconds':round(time.perf_counter()-began,3),'peak_memory':peak_memory(),'worker_profiles':workers,
        'parameters':{'vector':VECTOR_CONFIG,'similarity_threshold':SIMILARITY_THRESHOLD,'min_bigram_overlap':MIN_BIGRAM_OVERLAP},
        'sources':{name:gate.digest(ROOT/name) for name in ('src/rag/index.py','src/rag/ranking.py','src/rag/semantic.py',
                    'scripts/w30_ranking_bench.py','docs/reports/evidence/W28/retrieval_gate_20261110/gold.json')},
        'retrieval_sha256':gate.digest(out/'retrieval_checks.json')}
    gate.atomic_json(out/'checks.json',summary)
    print(json.dumps(summary,ensure_ascii=False))
    return (0 if exit_code==0 else exit_code) if a.formal else (0 if all(checks.values()) else 1)
if __name__=='__main__':raise SystemExit(main())
