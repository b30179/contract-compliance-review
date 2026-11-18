"""Fingerprint both real inputs at task as_of and client date; no native clients."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_runtime_config import load_rag_without_dotenv
rag,settings_scope=load_rag_without_dotenv(ROOT)


def main():
    out=ROOT/'docs/reports/evidence/W42/input_inventory.json'
    if out.exists():raise ValueError('do not overwrite measured input inventory')
    paths={'default':ROOT/'data/processed/laws.jsonl','r5':ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'}
    result={'client_date':'2026-11-18','task_as_of':'2026-11-17','filter_policy':rag.FILTER_POLICY,'snapshots':{},'native_clients_opened':0,'settings_scope':settings_scope}
    for label,laws in paths.items():
        result['snapshots'][label]={}
        for as_of in ('2026-11-17','2026-11-18'):
            _,spec=rag._snapshot(laws,ROOT/'.runtime/w42/fingerprint-only'/label,as_of)
            result['snapshots'][label][as_of]={k:spec[k] for k in ('source_sha256','eligible_sha256','fingerprint','input_count','excluded_count','exclusion_counts')}
            result['snapshots'][label][as_of]['eligible_count']=len(spec['record_hashes'])
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'eligible_counts':{n:{d:v['eligible_count'] for d,v in rows.items()} for n,rows in result['snapshots'].items()},'native_clients_opened':0},ensure_ascii=False))


if __name__=='__main__':main()
