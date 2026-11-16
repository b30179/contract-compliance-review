"""Independently recompute map identities and quotations from the frozen corpus."""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent
FIELDS = {'law_title','article_number','law_ref_raw','article_head','in_corpus','corpus_key','basis_kind','note'}


def main():
    mapping = gate.json_file(BASE/'rule_basis_map.json')
    freeze = gate.json_file(BASE/'map_freeze.json')
    aliases,_ = gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    laws = ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    normalized,_,_,corpus = gate.load_corpus(laws,aliases,[])
    originals = {row['record_id']:row for _,row in gate.jsonl(laws)}
    sources = gate.json_file(BASE/'rule_basis_sources.json')['records']
    by_rule_key = {(row['rule_id'],row['corpus_key'][0],tuple(row['corpus_key'][1])):row for row in sources}
    checks = []
    for entry in mapping['entries']:
        for item in entry['statutes']:
            key = gate.legal_key(item['law_title'],item['article_number'],aliases)
            source = by_rule_key[(entry['rule_id'],key[0],key[1])]
            original = originals[source['record_id']]
            text = original['text'].strip()
            end = re.search('[。！？!?]',text)
            head = text[:end.end()] if end else text
            present = key in normalized
            checks.append({'rule_id':entry['rule_id'],'law_title':item['law_title'],
                'article_number':item['article_number'],'corpus_key':key if present else None,'in_corpus':present,
                'schema_exact':set(item)==FIELDS,
                'identity_matches':item['corpus_key']==json.loads(json.dumps(key)) if present else item['corpus_key'] is None,
                'availability_matches':type(item['in_corpus']) is bool and item['in_corpus']==present,
                'head_exact_first_sentence':item['article_head']==head,
                'body_sha256_matches':gate.text_digest(original['text'])==source['body_sha256'],
                'note_without_generated_verdict':not any(word in item['note'] for word in ('违法','无效','应承担','风险等级','不予支持')),
                'record_id':source['record_id'],'source_url':original['source'].get('upstream_url')})
    flags = ('schema_exact','identity_matches','availability_matches','head_exact_first_sentence',
             'body_sha256_matches','note_without_generated_verdict')
    row = {'checks':checks,'rule_count':len(mapping['entries']),'statute_entries':len(checks),
           'unique_legal_keys':len({(r['corpus_key'][0],tuple(r['corpus_key'][1])) for r in checks if r['corpus_key']}),
           'missing':[r for r in checks if not r['in_corpus']],
           'map_frozen':gate.digest(BASE/'rule_basis_map.json')==freeze['map_sha256'],'corpus':corpus,
           'passed':all(r[f] for r in checks for f in flags) and gate.digest(BASE/'rule_basis_map.json')==freeze['map_sha256'],
           'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(BASE/'map_checks.json',row)
    print(json.dumps({k:v for k,v in row.items() if k!='checks'},ensure_ascii=False))
    return 0 if row['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
