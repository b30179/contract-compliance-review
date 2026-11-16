"""Create full examples and compare the added section with the actual old renderer."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
from types import ModuleType

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from src.agents.compliance_checker import RISK_SCALE,evaluate_rules
from src.agents.report_generator import report_generator,LAW_CURRENCY_NOTICE
from src.agents.rule_statute_basis import attach_statute_basis

BASE = Path(__file__).resolve().parent
TITLE = '## 规则对应依据法条（复核线索，非违法认定）'


def main():
    text = '每逾期一天，甲方按逾期金额的千分之三支付违约金。'
    example = {'text':text,'matched_rules':evaluate_rules(text),'candidates':[]}
    example['statute_basis'] = attach_statute_basis(example)
    gate.atomic_json(BASE/'finding_example.json',example)
    from scripts.w12_risk_clause_bench import A_SAMPLES,B_SAMPLES
    samples = {r['id']:r for r in [*A_SAMPLES,*B_SAMPLES]}
    attached = gate.json_file(BASE/'rule_basis_attach.json')
    gold = {r['id']:r for r in gate.json_file(BASE/'before/ranking/gold.json')['cases']}
    chosen = next((r for r in attached['samples'] if r['matched_rule_ids'] and gold[r['id']]['production_returned']),
                  next(r for r in attached['samples'] if r['matched_rule_ids']))
    sample,case = samples[chosen['id']],gold[chosen['id']]
    hits = evaluate_rules(sample['clause_quote'])
    finding = {'clause_index':0,'text':sample['clause_quote'],'start_offset':0,'end_offset':len(sample['clause_quote']),
               'matched_rules':hits,'risk_level':max(hits,key=lambda r:r['weight'])['risk_level'],
               'opinion':hits[0]['opinion'],'candidates':deepcopy(case['production_returned'])}
    finding['statute_basis'] = attach_statute_basis(finding)
    state = {'mode':'rule_based','title':sample['source_title'],'contract_id':sample['id'],'review_date':gate.AS_OF,
             'source':{'dataset':'W12 public validation excerpt','upstream_url':sample['url']},
             'extraction_result':{'status':'success','clauses':[{'text':sample['clause_quote']}]},
             'compliance_result':{'status':'success','findings':[finding],'risk_score':max(r['weight'] for r in hits),
                                  'risk_score_scale':RISK_SCALE,'rag':{'candidate_count':len(finding['candidates'])}}}
    original = deepcopy(state)
    start = gate.json_file(BASE/'start.json')
    old = subprocess.check_output(['git','show',start['head']+':src/agents/report_generator.py'],cwd=ROOT).decode('utf-8')
    module = ModuleType('src.agents._w36_before_renderer')
    module.__package__ = 'src.agents'
    exec(compile(old,'W36_start_report_generator.py','exec'),module.__dict__)
    before = module.report_generator(state)
    after = report_generator(state)
    old_markdown,new_markdown = before['report_result']['markdown'],after['report_result']['markdown']
    (BASE/'report_before.md').write_text(old_markdown,encoding='utf-8',newline='\n')
    (BASE/'report_example.md').write_text(new_markdown,encoding='utf-8',newline='\n')
    added = new_markdown[len(old_markdown):] if new_markdown.startswith(old_markdown) else ''
    generated = '\n'.join(line for line in added.splitlines()
                          if not line.startswith('>') and line not in (TITLE,LAW_CURRENCY_NOTICE))
    words = [word for word in ('违法','无效','应承担','风险等级','不予支持') if word in generated]
    row = {'finding_example_input_is_synthetic':True,'finding_example_retrieval_executed':False,
        'report_example_public_sample_id':sample['id'],'report_candidates_are_fresh_baseline_production_top3':True,
        'old_renderer_head':start['head'],'old_markdown_is_exact_prefix':new_markdown.startswith(old_markdown),
        'status_unchanged':before['report_result']['status']==after['report_result']['status'],
        'events_unchanged':before['events']==after['events'],'message_unchanged':before['report_result']['message']==after['report_result']['message'],
        'input_unchanged':state==original,'generated_conclusion_words_outside_quotes':words,
        'candidate_ids':[r['record_id'] for r in finding['candidates']],
        'statutes_not_inserted_into_candidates':state['compliance_result']['findings'][0]['candidates']==original['compliance_result']['findings'][0]['candidates'],
        'rule_section_present':TITLE in new_markdown,'currency_notice_retained':LAW_CURRENCY_NOTICE in added,
        'map_sha256':gate.digest(BASE/'rule_basis_map.json'),'external_requests':0,'provider_response_calls':0}
    row['passed'] = all(row[k] for k in ('old_markdown_is_exact_prefix','status_unchanged','events_unchanged','message_unchanged',
        'input_unchanged','statutes_not_inserted_into_candidates','rule_section_present','currency_notice_retained')) and not words
    gate.atomic_json(BASE/'example_checks.json',row)
    print(json.dumps(row,ensure_ascii=False))
    return 0 if row['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
