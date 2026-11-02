"""Local validation helpers; never use the production index or private scripts."""
from pathlib import Path
from datetime import date
import json,shutil,sys,time

ROOT=Path(__file__).resolve().parents[1]
PDF=ROOT/'data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf'

def validation_service():
    from scripts.w10_validation import copied_validation_service
    return copied_validation_service()


def rules_for_text(text,service,identifier):
    state={'mode':'rule_based','text':text,'contract_id':identifier,'title':'合成退化图验证输入',
        'type':'其他','review_date':service.readiness()['as_of'],'laws_path':str(service.laws_path),
        'rag_index_path':str(service.index_path),'events':[],'errors':[],'timings':[],'top_k':3,
        'source':{'dataset':'synthetic-benchmark','path':str(PDF.relative_to(ROOT))}}
    from src.agents.supervisor import build_graph
    from src.rag.index import prepared_snapshot
    with prepared_snapshot(service._index_manifest,service.laws_path,service.index_path):
        return build_graph('rule_based').invoke(state)

def await_ocr(runtime):
    start=time.monotonic();runtime.start()
    limit=runtime.settings.startup_timeout+getattr(runtime.settings,'table_startup_timeout',0)+5
    while time.monotonic()-start<limit:
        state=runtime.status()
        if state['state'] in ('ready','degraded','unavailable','table_unavailable'):return state
        time.sleep(.1)
    return runtime.status()

def write_json(path,value):
    encoded=json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')
    if len(encoded)>2_000_000:raise ValueError('Evidence JSON exceeds 2 MB; pixel dumps forbidden')
    with path.open('xb') as stream:stream.write(encoded)
