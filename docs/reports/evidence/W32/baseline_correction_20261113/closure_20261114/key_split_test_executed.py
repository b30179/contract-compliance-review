from pathlib import Path
import copy
import json
import sys

root = Path.cwd()
sys.path.insert(0, str(root))
from scripts.w32_audit_direction import current_baseline_checks, historical_zero_checks

base = root / 'docs/reports/evidence/W32'
corr = base / 'baseline_correction_20261113'
out = corr / 'closure_20261114'
read = lambda p: json.loads(p.read_text(encoding='utf-8'))
current_v2 = read(corr/'current/v2_rerun.json')['current_rules']
current_v5 = read(corr/'current/v5_rerun.json')['summary']
arch_v2 = read(corr/'archived/v2_rerun.json')
arch_v5 = read(corr/'archived/v5_rerun.json')
orig_v2 = read(root/'docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json')
orig_v5 = read(root/'docs/reports/evidence/W12/policy_terms_20261106/policy_terms_eval_v5.json')

def evaluate(cur2, cur5, a2, a5):
    return {'current_baseline_passed':all(current_baseline_checks(cur2,cur5).values()),
            'historical_zero_reproduced':all(historical_zero_checks(a2,a5,orig_v2,orig_v5).values())}

cases = []
nominal = evaluate(current_v2,current_v5,arch_v2,arch_v5)
assert nominal == {'current_baseline_passed':True,'historical_zero_reproduced':True}
cases.append({'case':'unchanged_real_reruns','actual':nominal,'passed':True,'fixture_kind':'existing_recorded_evidence'})
changes = [('current_A_count','cur2',('A','detected'),0),
           ('current_B_count','cur2',('B','detected'),0),
           ('current_recall','cur2',('recall_all',),0.0),
           ('current_A_denominator','cur2',('A','total'),9),
           ('current_B_denominator','cur2',('B','total'),6),
           ('current_exempt_hits','cur5',('current_hit_exempt_sections',),0),
           ('current_control_hits','cur5',('current_hit_control_sections',),0),
           ('current_exempt_denominator','cur5',('exempt_sections',),6),
           ('current_control_denominator','cur5',('control_sections',),113),
           ('current_blocks_denominator','cur5',('exempt_blocks',),33),
           ('archived_A_count','a2',('current_rules','A','detected'),1),
           ('archived_B_count','a2',('current_rules','B','detected'),1),
           ('archived_recall','a2',('current_rules','recall_all'),0.3846),
           ('archived_exempt_hits','a5',('summary','current_hit_exempt_sections'),2),
           ('archived_control_hits','a5',('summary','current_hit_control_sections'),2),
           ('archived_blocks_denominator','a5',('summary','exempt_blocks'),33),
           ('archived_full_v2_metadata','a2',('built_at',),'synthetic-mismatch'),
           ('archived_full_v5_document','a5',('documents',0,'file'),'synthetic-mismatch.pdf')]
for name, group, keys, value in changes:
    data = dict(zip(('cur2','cur5','a2','a5'),copy.deepcopy((current_v2,current_v5,arch_v2,arch_v5))))
    target = data[group]
    for key in keys[:-1]:target=target[key]
    target[keys[-1]]=value
    actual = evaluate(data['cur2'],data['cur5'],data['a2'],data['a5'])
    expected = {'current_baseline_passed':not group.startswith('cur'),
                'historical_zero_reproduced':group.startswith('cur')}
    assert actual == expected, name
    cases.append({'case':name,'actual':actual,'expected':expected,'passed':True,'fixture_kind':'in_memory_negative_input'})
result = {'cases':cases,'passed':len(cases),'failed':0,'source_files_modified':False,
          'provider_response_calls':0,'external_requests':0}
(out/'key_split_cases.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'passed':len(cases),'failed':0,'independent_keys_verified':True}))
