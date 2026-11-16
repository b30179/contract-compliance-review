"""Read only the task-nominated public statute texts, without evaluation answers."""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from src.rag.index import eligible_law

BASE = Path(__file__).resolve().parent
LAWS = ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
INTERPRETATION = '最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二）'
NOMINATED = [('中华人民共和国保险法','第十七条'),
             *[('中华人民共和国民法典',number) for number in ('第四百九十六条','第五百零六条','第五百四十三条','第五百六十三条','第五百八十五条','第一千二百六十条')],
             *[(INTERPRETATION,number) for number in ('第九条','第十条','第十一条','第十三条')],
             *[('侵害消费者权益行为处罚办法',number) for number in ('第十二条','第十五条')]]


def main():
    forbidden = []
    def audit(event,args):
        if event!='open' or not isinstance(args[0],(str,bytes,Path)):
            return
        name = str(args[0]).replace('\\','/')
        if any(part in name for part in ('w12_risk_clause_bench','/gold.json','/independent_20261112/','/CCL-DRR/')):
            forbidden.append(name)
            raise RuntimeError('mapping source reader must not read evaluation inputs')
    sys.addaudithook(audit)
    aliases,alias_info = gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    normalized,_,_,summary = gate.load_corpus(LAWS,aliases,[])
    wanted = {gate.legal_key(title,number,aliases):(title,number) for title,number in NOMINATED}
    matches = {key:[] for key in wanted}
    for line,row in gate.jsonl(LAWS):
        ref = row['law_ref'][0]
        key = gate.legal_key(ref['law_title'],ref['article_number'],aliases)
        if key in matches and eligible_law(row,gate.AS_OF)[0]:
            matches[key].append((line,row))
    records = []
    for key,(title,number) in wanted.items():
        candidates = sorted(matches[key],key=lambda item:(item[1]['law_ref'][0]['law_title']!=title,item[1]['record_id']))
        if not candidates:
            raise ValueError('task-nominated statute absent from narrow corpus: '+title+number)
        line,row = candidates[0]
        text = row['text'].strip()
        end = re.search('[。！？!?]',text)
        head = text[:end.end()] if end else text
        records.append({'requested_law_title':title,'requested_article_number':number,
            'law_title':row['law_ref'][0]['law_title'],'article_number':row['law_ref'][0]['article_number'],
            'record_id':row['record_id'],'line':line,'text':row['text'],'article_head':head,
            'head_offset':row['text'].index(head),'body_sha256':gate.text_digest(row['text']),
            'in_corpus':key in normalized,'corpus_key':key,'source':row['source'],'law_metadata':row.get('law_metadata',{}),
            'selection':'eligible records; exact nominated title first; record_id ascending, no evaluation inputs'})
    result = {'source':LAWS.relative_to(ROOT).as_posix(),'laws_sha256':gate.digest(LAWS),
              'alias_source':alias_info,'corpus':summary,'records':records,
              'evaluation_input_reads':len(forbidden),'evaluation_inputs_attempted':forbidden,
              'selection_origin':'W36 instruction §2.2 public statute list, not W12/gold/independent/CCL answers',
              'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(BASE/'statute_texts.json',result)
    for row in records:
        print(row['law_title'],row['article_number'],'record_id='+row['record_id'])
        print(row['text'])
        print('source:',json.dumps(row['source'],ensure_ascii=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
