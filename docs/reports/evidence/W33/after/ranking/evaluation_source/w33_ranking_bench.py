"""Fresh offline W33 ranking receipts using unchanged frozen evaluation functions."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w31_ranking_bench as bench
from scripts import w28_retrieval_gate as gate
from src.rag.resources import peak_memory

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--modes',nargs='+',choices=['lexical','prior','prior_law','rrf'],default=['prior_law'])
    p.add_argument('--semantic-index',type=Path);p.add_argument('--model-dir',type=Path)
    p.add_argument('--alias-expansion',action='store_true',help='isolated known-rejected alias prototype; never edits production source')
    a=p.parse_args(argv);out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W33'):p.error('fresh W33 path required')
    if 'rrf' in a.modes:
        if not a.semantic_index or not a.model_dir:p.error('RRF requires existing local index and weights')
        original=bench.ranking_policy
        bench.ranking_policy=lambda mode:original(mode,semantic_index=a.semantic_index,model_dir=a.model_dir)
    if a.alias_expansion:
        import re
        import src.rag.law_names as names
        from src.rag.citation import ARTICLE,family_key,noise_reason
        original_names=names.LiteralLawNames
        rules=gate.json_file(bench.CMAP)['rules']['alias']
        class Expanded(original_names):
            def __init__(self,titles):
                super().__init__(titles)
                known={family_key(title) for title in titles}
                for rule in rules:
                    target=family_key(rule['canonical'])
                    if target in known and not noise_reason(rule['citation']):self.names[family_key(rule['citation'])].add(target)
                self.adjacent=re.compile('(?:'+'|'.join(re.escape(name) for name in sorted(self.names,key=lambda x:(-len(x),x)))+
                    ')(?='+ARTICLE.pattern+')') if self.names else None
        names.LiteralLawNames=Expanded
    out.mkdir(parents=True);bench.block_network();receipts=[]
    source_names=('scripts/w33_ranking_bench.py','scripts/w33_runner.py')
    source_versions={name:gate.digest(ROOT/name) for name in source_names}
    snapshot=out/'evaluation_source';snapshot.mkdir()
    for name in source_names:(snapshot/Path(name).name).write_text((ROOT/name).read_text(encoding='utf-8'),encoding='utf-8',newline='\n')
    for mode in a.modes:
        folder=out/mode;folder.mkdir()
        for dataset in ('gold','independent'):
            target=folder/dataset;target.mkdir();began=time.perf_counter()
            row=bench.evaluate_gold(mode,target) if dataset=='gold' else bench.evaluate_independent(mode,folder/'gold/checks.json')
            row.update(mode=mode,as_of=gate.AS_OF,dataset=dataset,sources=bench.sources(),parameters=bench.parameters(mode),
                seconds=round(time.perf_counter()-began,6),peak_memory=peak_memory(),external_requests=0,provider_response_calls=0,
                activated=False,formal_writes=0,new_index_builds=0,
                known_rejected_control=mode=='rrf',
                runtime_prototype='verified-alias-expansion' if a.alias_expansion else None,
                w33_sources=source_versions)
            if mode=='prior_law':
                from src.rag.article_priority import ARTICLE_PRIORITY_PARAMETERS
                row['w33_article_priority']=ARTICLE_PRIORITY_PARAMETERS
                row['w33_article_priority_source_sha256']=gate.digest(ROOT/'src/rag/article_priority.py')
            row['accepted_frozen_gate']=row['frozen_gate_exit_code']==0
            gate.atomic_json(target/'checks.json',row)
            receipts.append({'mode':mode,'dataset':dataset,'path':(target/'checks.json').relative_to(ROOT).as_posix(),
                'sha256':gate.digest(target/'checks.json'),'coverage':row['coverage'],'recall':row['recall'],
                'frozen_gate_exit_code':row['frozen_gate_exit_code'],'self_hit_at_1':row['self_retrieval']['self_hit_at_1']})
            print(json.dumps({k:receipts[-1][k] for k in ('mode','dataset','coverage','recall','frozen_gate_exit_code')},ensure_ascii=False),flush=True)
            if not row['accepted_frozen_gate'] and mode!='rrf':return 1
    gate.atomic_json(out/'retrieval_gate.json',{'receipts':receipts,'external_requests':0,'provider_response_calls':0,
        'formal_writes':0,'new_index_builds':0,'evaluation_sources':source_versions,
        'evaluation_sources_unchanged':all(gate.digest(ROOT/name)==value for name,value in source_versions.items())})
    if not all(gate.digest(ROOT/name)==value for name,value in source_versions.items()):raise ValueError('evaluation source changed during execution')
    return 0

if __name__=='__main__':raise SystemExit(main())
