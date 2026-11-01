"""Local validation helpers; never use the production index or private scripts."""
from pathlib import Path
from datetime import date
import json,shutil,sys,time

ROOT=Path(__file__).resolve().parents[1]
PDF=ROOT/'data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf'

def validation_service():
    from src.services.review import ReviewService
    root=ROOT/'.runtime/w9/f-service';laws=root/'data/processed/laws.jsonl'
    laws.parent.mkdir(parents=True,exist_ok=True)
    if not laws.exists():shutil.copyfile(ROOT/'data/processed/laws.jsonl',laws)
    service=ReviewService(root=root);service.index_path=root/'indexes/w9-ef'
    state=service.prepare_index()
    if state['status']!='ready':raise RuntimeError('Isolated law preparation failed: '+state['message'])
    return service

def rules_for_text(text,service,identifier):
    state={'mode':'rule_based','text':text,'contract_id':identifier,'title':'合成退化图验证输入',
        'type':'其他','review_date':service.readiness()['as_of'],'laws_path':str(service.laws_path),
        'rag_index_path':str(service.index_path),'events':[],'errors':[],'timings':[],'top_k':3,
        'source':{'dataset':'synthetic-benchmark','path':str(PDF.relative_to(ROOT))}}
    from src.agents.supervisor import build_graph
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
