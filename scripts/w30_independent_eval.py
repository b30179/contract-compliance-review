"""Evaluate a frozen, new-public-case holdout offline; never select ingestion records."""
from __future__ import annotations
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if not (ROOT/'src').is_dir():ROOT=Path.cwd().resolve()
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w30_ranking_bench import block_network
from src.rag.index import ranking_policy
from src.rag.citation import load_citation_map,family_key
from src.rag.resources import peak_memory


def load_frozen(freeze):
    descriptor=gate.json_file(Path(freeze))
    path=Path(descriptor['manifest']['path'])
    if gate.digest(path)!=descriptor['manifest']['sha256']:raise ValueError('独立集manifest已变化')
    manifest=gate.json_file(path)
    if manifest['status']!='frozen' or manifest['selected_pairs']<100:raise ValueError('独立集未冻结或不足100对')
    data=path.parent/'pairs.jsonl'
    if gate.digest(data)!=manifest['pairs_sha256']:raise ValueError('独立集题面对摘要不符')
    rows=[r for _,r in gate.jsonl(data)]
    if len(rows)!=manifest['selected_pairs'] or len({r['id'] for r in rows})!=len(rows):raise ValueError('独立集重复或缺题')
    if len({(family_key(r['expected']['law_title']),str(gate.article_key(r['expected']['article_number']))) for r in rows})<100:
        raise ValueError('独立集不同标题条号对不足100')
    expected={r['id']:r for r in descriptor['pairs']}
    texts={}
    for source in manifest['sources']:
        p=Path(source['text_path'])
        if gate.digest(p)!=source['text_sha256']:raise ValueError('公开文书快照变化')
        texts[source['id']]=p.read_text('utf-8')
    for row in rows:
        meta=expected[row['id']]
        if (row['expected']!=meta['expected'] or row['query_sha256']!=meta['query_sha256']
                or gate.text_digest(row['query'])!=row['query_sha256']
                or texts[row['source_id']][row['start']:row['end']]!=row['query']):
            raise ValueError('独立集题面、答案或公开原文定位不一致')
    return descriptor,rows


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--freeze',type=Path,default=ROOT/'docs/reports/evidence/W30/independent_20261112/freeze.json')
    p.add_argument('--mode',choices=['lexical','prior','rrf'],required=True)
    p.add_argument('--semantic-index',type=Path);p.add_argument('--model-dir',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(argv);out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W30'):p.error('请使用W30内新证据目录')
    block_network();descriptor,rows=load_frozen(a.freeze);out.mkdir(parents=True)
    began=time.perf_counter()
    laws=ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    indexes=ROOT/'.runtime/w29/narrow-20261111-r5/indexes'
    cmap_path=ROOT/'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'
    cmap,_=load_citation_map(cmap_path);aliases,_=gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    aliases=cmap.article_aliases(aliases)
    normalized,_,_,_=gate.load_corpus(laws,aliases,[])
    results=[]
    with ranking_policy(a.mode,semantic_index=a.semantic_index,model_dir=a.model_dir) as workers:
        with gate.read_only_retriever(laws,indexes,gate.AS_OF) as (retriever,index):
            for row in rows:
                expected=row['expected']
                available=sorted(normalized.get(gate.legal_key(expected['law_title'],expected['article_number'],aliases),()))
                returned=gate.ranked(retriever,row['query'],10) if available else []
                production=gate.ranked(retriever,row['query'],3) if available else []
                results.append({'id':row['id'],'source_id':row['source_id'],'query_sha256':row['query_sha256'],
                    'returned':returned,'production_returned':production,
                    'expected':[gate.expectation(expected,available,returned,production,aliases)]})
    coverage,recall=gate.summarize(results)
    result={'as_of':gate.AS_OF,'mode':a.mode,'dataset':'new public court case excerpts, automatic reference labels',
        'freeze_sha256':gate.digest(a.freeze),'pairs':len(rows),'coverage':coverage,'recall':recall,'cases':results,
        'index':index,'human_reviewed':0,'human_agreement':None,'not_used_for_tuning_or_ingest':True,
        'limitations':['人工抽检尚未执行，自动原文定位检查不等于人工法律核验。',
            '引用保留在题面，属独立文书的自监督检索评测，不代表无引文合同准确率。',
            '来源含法院公开典型/指导案例裁判段落，不声称全部为完整裁判文书。'],
        'network_access':False,'seconds':round(time.perf_counter()-began,3),'peak_memory':peak_memory(),
        'worker_profiles':workers,'code':{s:gate.digest(ROOT/s) for s in
            ('src/rag/index.py','src/rag/ranking.py','src/rag/semantic.py','scripts/w30_independent_eval.py')}}
    gate.atomic_json(out/'checks.json',result)
    print(json.dumps({k:result[k] for k in ('mode','pairs','coverage','recall','seconds','peak_memory')},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
