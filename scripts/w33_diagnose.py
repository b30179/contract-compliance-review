"""Pre-change attribution of every frozen gold pair, never used by ranking code."""
from __future__ import annotations
from collections import Counter
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench
from src.rag.index import ranking_policy,_bigrams,SIMILARITY_THRESHOLD,MIN_BIGRAM_OVERLAP

def main():
    base=ROOT/'docs/reports/evidence/W33'
    if not (base/'before/baseline.md').exists():raise ValueError('seal before baseline first')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=base/'diagnosis')
    out=parser.parse_args().out.resolve()
    if not out.is_relative_to(base):raise ValueError('W33 evidence path required')
    if out.exists():raise ValueError('new diagnosis directory required')
    out.mkdir();bench.block_network()
    gold=gate.validated_gold(gate.EVIDENCE/'gold.json')
    queries,_,_=gate.materialize_gold(gold,ROOT/'data/processed/cases.jsonl')
    cmap,_=bench.load_citation_map(bench.CMAP)
    aliases,_=gate.load_aliases(gate.EVIDENCE/'alias_map.json');aliases=cmap.article_aliases(aliases)
    frozen=gate.json_file(base/'before/gold_ranking.json')
    expected_keys={gate.legal_key(e['law_title'],e['article_number'],aliases) for row in frozen['cases'] for e in row['expected']}
    records={key:[] for key in expected_keys}
    from src.rag.index import eligible_law
    with bench.LAWS.open(encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);ref=row['law_ref'][0];key=gate.legal_key(ref['law_title'],ref['article_number'],aliases)
            if key in records and eligible_law(row,gate.AS_OF)[0]:records[key].append(row)
    result=[]
    with ranking_policy('prior_law'):
        with gate.read_only_retriever(bench.LAWS,bench.INDEXES,gate.AS_OF) as (retriever,_):
            for case in frozen['cases']:
                text=queries[case['id']]
                returned=retriever.search(text,top_k=100) if any(e['corpus_titles'] for e in case['expected']) else []
                if [r['record_id'] for r in returned[:10]]!=[r['record_id'] for r in case['returned']]:
                    raise ValueError('diagnostic order differs from before receipt')
                ranker=retriever._ranking;terms=_bigrams(text);qv=retriever.vectorizer.transform([text]).T
                positions={ident:i for i,ident in enumerate(ranker.ids)}
                current_positions={r['record_id']:i+1 for i,r in enumerate(returned)}
                literal=ranker.law_names.extract(text)
                explicit={gate.legal_key(m['title'],m['number'],aliases) for m in gate.CITATION.finditer(text)}
                for expected in case['expected']:
                    key=gate.legal_key(expected['law_title'],expected['article_number'],aliases)
                    candidates=[]
                    for row in records[key]:
                        index=positions[row['record_id']]
                        similarity=float((ranker.matrix[index]@qv).toarray()[0,0]);overlap=len(terms&_bigrams(row['text']))
                        candidates.append({'record_id':row['record_id'],'law_title':row['law_ref'][0]['law_title'],
                            'article_number':row['law_ref'][0]['article_number'],'similarity':similarity,'bigram_overlap':overlap,
                            'eligible_lexical':similarity>=SIMILARITY_THRESHOLD and overlap>=MIN_BIGRAM_OVERLAP,
                            'diagnostic_top100_rank':current_positions.get(row['record_id']),
                            'original_text':row['text'],'chapter':row.get('raw_fields',{}).get('chapter'),
                            'section':row.get('raw_fields',{}).get('section')})
                    hit=expected['hit_position']
                    if not candidates:reason='not_in_corpus'
                    elif hit is not None and hit<=3:reason='already_top3'
                    elif any(c['eligible_lexical'] for c in candidates):reason='eligible_but_ranked_below_top3'
                    elif all(c['similarity']<SIMILARITY_THRESHOLD for c in candidates):reason='lexical_threshold_excluded'
                    else:reason='bigram_overlap_excluded'
                    result.append({'sample_id':case['id'],'query':text,'query_sha256':gate.text_digest(text),
                        'law_title':expected['law_title'],'article_number':expected['article_number'],
                        'baseline_top10_rank':hit,'baseline_production_rank':expected['production_hit_position'],
                        'status':expected['status'],'literal_law_audit':literal,
                        'query_explicitly_cites_expected_article':key in explicit,'reason':reason,'candidate_records':candidates})
    misses=[row for row in result if row['reason'] not in {'not_in_corpus','already_top3'}]
    counts=Counter(row['reason'] for row in result)
    # Five representative rows are explanatory only; all 35 misses remain listed.
    representative=[]
    for row in misses:
        if not any(r['reason']==row['reason'] for r in representative):representative.append(row)
    for row in misses:
        if len(representative)>=5:break
        if row not in representative:representative.append(row)
    payload={'performed_before_implementation':True,'source_sha256':bench.sources(),
        'baseline_sha256':gate.digest(base/'before/gold_ranking.json'),'counts':dict(counts),
        'all_pairs':result,'top3_misses':len(misses),'five_representatives':[
            {'sample_id':row['sample_id'],'law_title':row['law_title'],'article_number':row['article_number']} for row in representative],
        'limits':['Diagnostic top100 does not change frozen evaluation top10 or production top3.',
                  'Expected labels are used only in this diagnostic, never loaded by production ranking.'],
        'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(out/'attribution.json',payload)
    lines=['# W33 排序实现修改前逐条归因','',
        f'实际在库46对中top3未命中{len(misses)}对；指令的“5条”不是总分母，以下列全，并选择五条代表项。','',
        '| 样本 | 期望法条 | record_id | 原top10位次 | 字面相似度 | 二元重合 | 归因 | 显式引文 |',
        '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for row in misses:
        evidence=row['candidate_records'];best=max(evidence,key=lambda c:c['similarity'])
        lines.append('| '+' | '.join([row['sample_id'],row['law_title']+row['article_number'],
            ', '.join(c['record_id'] for c in evidence),str(row['baseline_top10_rank']),f"{best['similarity']:.6f}",
            str(best['bigram_overlap']),row['reason'],str(row['query_explicitly_cites_expected_article'])])+' |')
    lines.extend(['','## 五条代表项',''])
    for row in representative:
        lines.extend([f"- {row['sample_id']} / {row['law_title']}{row['article_number']}：{row['reason']}；原位次{row['baseline_top10_rank']}；",
                      '  query原文：'+row['query'].replace('\n',' '),
                      '  候选原文：'+row['candidate_records'][0]['original_text'].replace('\n',' ')])
    lines.extend(['','不归因为标注错误，不改期望或删除缺失样本；未假定所有未命中都可仅靠重排解决。',''])
    (out/'attribution.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    print(json.dumps({'counts':dict(counts),'top3_misses':len(misses),'representatives':payload['five_representatives']},ensure_ascii=False))
    return 0

if __name__=='__main__':raise SystemExit(main())
