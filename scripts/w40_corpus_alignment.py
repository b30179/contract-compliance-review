"""W40 offline snapshot inventory and paired, frozen-query retrieval measurement.

Run in an external verification copy. Existing indexes are opened only through
W28's physical-copy reader. No ingestion, expected-answer selection, or repair.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import unicodedata

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w40_evidence_reference import load_receipt,make_reference,SCHEMA
from scripts import w28_retrieval_gate as gate
from scripts.w30_independent_eval import load_frozen
from src.data_loader.preprocess import FLK_KINDS
from src.rag import index as rag
from src.rag.citation import family_key,load_citation_map
from src.rag.resources import peak_memory

AS_OF='2026-11-17'
R5=ROOT/'.runtime/w29/narrow-20261111-r5'
PATHS={'default':(ROOT/'data/processed/laws.jsonl',ROOT/'data/indexes/laws-chroma'),
       'r5':(R5/'data/processed/laws.jsonl',R5/'indexes')}
CMAP=ROOT/'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise ValueError('use a fresh receipt path')
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def safe_root():
    original=Path(os.environ.get('W40_ORIGINAL_ROOT',str(ROOT))).resolve()
    if ROOT==original:raise ValueError('an external source/data/index copy is required')


def eligible_rows(path):
    for _,row in gate.jsonl(path):
        if rag.eligible_law(row,AS_OF)[0]:yield row


def normalized_text(value):
    # A diagnostic join only, never evidence of legal currency or applicability.
    return ''.join(x for x in unicodedata.normalize('NFKC',value) if x.isalnum())


def unknown_audit(default,r5):
    rows=[r for _,r in gate.jsonl(default) if rag.eligible_law(r,AS_OF)==(False,'unknown_validity_or_unsupported_source')]
    authority=defaultdict(list)
    for row in eligible_rows(r5):
        for ref in row.get('law_ref',[]):
            key=(family_key(ref['law_title']),gate.article_key(ref['article_number']))
            authority[key].append(row)
    classes=Counter();details=[];datasets=Counter();paths=Counter();titles=Counter();direct=0
    for row in rows:
        source=row.get('source') or {};meta=row.get('law_metadata') or {};raw=row.get('raw_fields') or {}
        datasets[str(source.get('dataset'))]+=1;paths[str(source.get('path'))]+=1
        refs=row.get('law_ref') or [];candidates={}
        for ref in refs:
            titles[ref['law_title']]+=1
            for found in authority.get((family_key(ref['law_title']),gate.article_key(ref['article_number'])),[]):
                candidates[found['record_id']]=found
        exact=[r for r in candidates.values() if r['text']==row['text']]
        layout=[r for r in candidates.values() if normalized_text(r['text'])==normalized_text(row['text'])]
        versions={(r.get('law_metadata') or {}).get('version_date') for r in layout}
        group='byte_exact_reference' if exact else 'presentation_normalized_reference' if layout else 'same_family_article_only' if candidates else 'no_local_reference'
        classes[group]+=1
        # Original policy excludes unsupported source before inspecting metadata.
        # Never re-label CCL rows as FLK or import dates from expected answers.
        if (source.get('dataset') in {'china-law-mcp','yuki-regulations'} and
                meta.get('kind') in FLK_KINDS and raw.get('status')==meta.get('status')=='现行有效' and
                all(isinstance(meta.get(k),str) and meta[k]<=AS_OF for k in ('publish_date','effective_date','version_date'))):
            direct+=1
        details.append({'record_id':row['record_id'],'text_sha256':gate.text_digest(row['text']),
                        'source_dataset':source.get('dataset'),'has_nested_status':bool(raw.get('status') and meta.get('status')),
                        'has_three_dates':all(meta.get(k) for k in ('publish_date','effective_date','version_date')),
                        'join_class':group,'reference_record_ids':sorted(r['record_id'] for r in layout),
                        'reference_versions':sorted(str(v) for v in versions),'ambiguous_reference_versions':len(versions)>1})
    count=len(rows)
    return {'count':count,'source_datasets':dict(datasets),'source_paths':dict(paths),'title_counts':dict(titles),
            'existing_FLK_KINDS':sorted(FLK_KINDS),'directly_supported_status_repairs':direct,
            'directly_supported_status_repair_ratio':direct/count if count else None,
            'local_reference_classes':dict(classes),'local_reference_ratio':sum(classes[k] for k in ('byte_exact_reference','presentation_normalized_reference'))/count if count else None,
            'details':details,'data_changes':0,
            'interpretation':'本地family/条号/正文一致仅提供补证线索；来源不支持、版本日期缺失，不可直接改状态或移植来源。',
            'recommendations':['优先核验正文一致的候选：回查原法发布机关、FLK source_id、来源文件指纹、种类、状态与发布/施行/版本三日期。',
                '新补证应生成带权威来源的新记录并保留CCL原始身份；不能把CCL来源改写为FLK。',
                '仅family条号相同但正文不同者按版本差异处理；无本地对应和多版本歧义继续pending。',
                'FLK_KINDS只控制支持种类，不证明具体文书有效；不得用评测答案、生成标签或标题年份倒推日期。']}


def inventory(out):
    result={'as_of':AS_OF,'filter_policy':rag.FILTER_POLICY,'same_project_corpus_different_snapshots':True,'snapshots':{}}
    for name,(laws,indexes) in PATHS.items():
        directory,spec=rag._snapshot(laws,indexes,AS_OF)
        result['snapshots'][name]={'path':str(laws),'source_sha256':spec['source_sha256'],'fingerprint':spec['fingerprint'],
            'eligible_sha256':spec['eligible_sha256'],'input_count':spec['input_count'],'eligible_count':len(spec['record_hashes']),
            'eligible_record_hashes':spec['record_hashes'],'excluded_count':spec['excluded_count'],
            'exclusion_counts':spec['exclusion_counts'],'excluded_records':spec['excluded_records'],
            'existing_index_manifest':str(directory/'manifest.json'),'index_present':(directory/'manifest.json').is_file()}
    a,b=(result['snapshots'][n]['eligible_record_hashes'] for n in ('default','r5'));common=set(a)&set(b)
    result['sets']={'intersection_count':len(common),'default_only_count':len(set(a)-set(b)),'r5_only_count':len(set(b)-set(a)),
        'default_only_record_ids':sorted(set(a)-set(b)),'r5_only_record_ids':sorted(set(b)-set(a)),
        'changed_record_ids_in_intersection':sorted(k for k in common if a[k]!=b[k]),
        'intersection_ids_sha256':sha256(('\n'.join(sorted(common))+'\n').encode()).hexdigest()}
    result['unknown_validity']=unknown_audit(PATHS['default'][0],PATHS['r5'][0])
    save(out,result)
    print(json.dumps({'eligible':{n:v['eligible_count'] for n,v in result['snapshots'].items()},'intersection':len(common),'r5_only':result['sets']['r5_only_count'],'unknown':result['unknown_validity']['count']},ensure_ascii=False))


def measure(snapshot,mode,out):
    laws,indexes=PATHS[snapshot];gold=gate.validated_gold(gate.EVIDENCE/'gold.json')
    queries,_,_=gate.materialize_gold(gold,ROOT/'data/processed/cases.jsonl')
    _,independent=load_frozen(ROOT/'docs/reports/evidence/W30/independent_20261112/freeze.json')
    aliases,alias_info=gate.load_aliases(gate.EVIDENCE/'alias_map.json');cmap,cmap_info=load_citation_map(CMAP)
    aliases=cmap.article_aliases(aliases);available=defaultdict(set)
    for row in eligible_rows(laws):
        for ref in row.get('law_ref',[]):available[gate.legal_key(ref['law_title'],ref['article_number'],aliases)].add(ref['law_title'])
    datasets={'gold':[{'id':r['id'],'expected':r['expected'],'query':queries[r['id']]} for r in gold['samples']],
              'independent':[{'id':r['id'],'expected':[r['expected']],'query':r['query']} for r in independent]}
    results={}
    with rag.ranking_policy(mode) as workers:
        with gate.read_only_retriever(laws,indexes,AS_OF) as (retriever,index):
            for dataset,rows in datasets.items():
                cases=[]
                for row in rows:
                    matches=[sorted(available.get(gate.legal_key(e['law_title'],e['article_number'],aliases),())) for e in row['expected']]
                    returned=gate.ranked(retriever,row['query'],10) if any(matches) else []
                    production=gate.ranked(retriever,row['query'],3) if any(matches) else []
                    cases.append({'id':row['id'],'query_sha256':gate.text_digest(row['query']),
                        'returned':returned,'production_returned':production,
                        'expected':[gate.expectation(e,m,returned,production,aliases) for e,m in zip(row['expected'],matches)]})
                coverage,recall=gate.summarize(cases);results[dataset]={'coverage':coverage,'recall':recall,'cases':cases}
    result={'snapshot':snapshot,'mode':mode,'as_of':AS_OF,'frozen_gold_as_of':gold['as_of'],'index':index,'results':results,
        'worker_profiles':workers,'peak_memory':peak_memory(),'alias_table':alias_info,'citation_map':cmap_info,
        'source_sha256':{n:gate.digest(ROOT/n) for n in ('src/rag/index.py','src/rag/ranking.py','src/rag/law_names.py','src/rag/citation.py','scripts/w40_corpus_alignment.py')},
        'external_requests':0,'provider_response_calls':0,'actual_model':None,'index_rebuilt':False,
        'method':'原eligible_law筛选覆盖；冻结查询及答案不变，W28 expectation/summarize；相同r5 alias map；原生已有索引的物理副本；top10与生产top3独立调用。',
        'limits':['带显式引文的自监督检索，不是无引文真实合同法律准确率。','判定日期更新到2026-11-17，冻结gold审查日仍保留2026-11-01；不可改写旧结果。']}
    save(out,result)
    print(json.dumps({k:result[k] for k in ('snapshot','mode','as_of','peak_memory')},ensure_ascii=False))
    print(json.dumps({k:{a:v[a] for a in ('coverage','recall')} for k,v in results.items()},ensure_ascii=False))


def aggregate(inventory_path,measurements,out):
    origin=Path(os.environ.get('W40_ORIGINAL_ROOT',str(ROOT))).resolve()
    descriptor=gate.json_file(inventory_path)
    base=origin/descriptor['base_inventory']['path'] if descriptor.get('$schema')==SCHEMA else inventory_path
    result=load_receipt(inventory_path,root=origin);runs={}
    for path in measurements:
        row=gate.json_file(path);runs[(row['snapshot'],row['mode'])]=row
    comparisons={}
    for mode in ('lexical','prior','prior_law'):
        comparisons[mode]={}
        for dataset in ('gold','independent'):
            left=runs['default',mode]['results'][dataset];right=runs['r5',mode]['results'][dataset]
            common_left=[];common_right=[];changes=[];lost=[];gained=[]
            for a,b in zip(left['cases'],right['cases']):
                assert a['id']==b['id'] and a['query_sha256']==b['query_sha256']
                aa=[];bb=[]
                for x,y in zip(a['expected'],b['expected']):
                    assert (x['law_title'],x['article_number'])==(y['law_title'],y['article_number'])
                    present_a=x['status']!='not_in_corpus';present_b=y['status']!='not_in_corpus'
                    if present_a and present_b:
                        aa.append(x);bb.append(y)
                        if (x['hit_position'],x['production_hit_position'])!=(y['hit_position'],y['production_hit_position']):
                            changes.append({'case_id':a['id'],'law_title':x['law_title'],'article_number':x['article_number'],
                                            'default_rank':x['hit_position'],'r5_rank':y['hit_position'],
                                            'default_production_rank':x['production_hit_position'],'r5_production_rank':y['production_hit_position']})
                    if present_b and not present_a:gained.append({'case_id':a['id'],'law_title':x['law_title'],'article_number':x['article_number']})
                    if present_a and not present_b:lost.append({'case_id':a['id'],'law_title':x['law_title'],'article_number':x['article_number']})
                common_left.append({'expected':aa});common_right.append({'expected':bb})
            comparisons[mode][dataset]={'default':{k:left[k] for k in ('coverage','recall')},'r5':{k:right[k] for k in ('coverage','recall')},
                'common_denominator_default':gate.summarize(common_left)[1],'common_denominator_r5':gate.summarize(common_right)[1],
                'coverage_gained_pairs':gained,'coverage_lost_pairs':lost,'common_rank_changes':changes,
                'metrics_identical':left['coverage']==right['coverage'] and left['recall']==right['recall']}
    result['retrieval_comparisons']=comparisons;result['measurement_receipts']=[str(p) for p in measurements]
    changed=any(not c['metrics_identical'] for m in comparisons.values() for c in m.values())
    result['extra_records_change_thesis_metrics']=changed
    d,r=(result['snapshots'][n] for n in ('default','r5'));sets=result['sets']
    summary=f"本轮2026-11-17按{rag.FILTER_POLICY}实测：default输入{d['input_count']}、可入库{d['eligible_count']}；r5输入{r['input_count']}、可入库{r['eligible_count']}；交集{sets['intersection_count']}，default独有{sets['default_only_count']}，r5独有{sets['r5_only_count']}，交集内容变化{len(sets['changed_record_ids_in_intersection'])}。同一项目语料的两个阶段快照，不是两套独立语料。"
    summary+=' 固定查询与代码，对比lexical/prior/prior_law后，额外记录'+('会改变部分覆盖或排序指标，不能把两快照论文数字混用。' if changed else '未改变本轮gold/独立集指标；结论仅限这两个冻结集与三种模式。')
    summary+='\n\n| 模式/集合 | default覆盖 | r5覆盖 | default hit@3 / MRR | r5 hit@3 / MRR | 同分母位次变化对数 |\n|---|---|---|---|---|---|\n'
    for mode,by_dataset in comparisons.items():
        for dataset,c in by_dataset.items():
            a,b=c['default'],c['r5']
            summary+=f"| {mode}/{dataset} | {a['coverage']['expected_articles_in_corpus']}/{a['coverage']['expected_articles_total']} | {b['coverage']['expected_articles_in_corpus']}/{b['coverage']['expected_articles_total']} | {a['recall']['hit_at_3']} / {a['recall']['mrr']} | {b['recall']['hit_at_3']} / {b['recall']['mrr']} | {len(c['common_rank_changes'])} |\n"
    unknown=result['unknown_validity']
    summary+=f"\n时效/来源未知{unknown['count']}条，来源分布{json.dumps(unknown['source_datasets'],ensure_ascii=False)}；直接可据现有状态/来源/三日期修复{unknown['directly_supported_status_repairs']}条（{unknown['directly_supported_status_repair_ratio']:.2%}）。正文对应比例{unknown['local_reference_ratio']:.2%}只是补证线索，不能当可入库比例；没有修改原数据。指纹、排除逐行明细与每对位次见W40/corpus_alignment.json。"
    result['documentation_summary']=summary;save(out,make_reference(result,base,root=origin))
    print(json.dumps({'extra_records_change_thesis_metrics':changed,'out':str(out)},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['inventory','measure','aggregate'])
    parser.add_argument('--snapshot',choices=PATHS);parser.add_argument('--mode',choices=['lexical','prior','prior_law'])
    parser.add_argument('--inventory',type=Path);parser.add_argument('--measurements',nargs='*',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();date.fromisoformat(AS_OF)
    if args.action=='aggregate':aggregate(args.inventory,args.measurements,args.out);return
    safe_root()
    if args.action=='inventory':inventory(args.out)
    else:measure(args.snapshot,args.mode,args.out)


if __name__=='__main__':main()
