"""Independent output/schema/blank-human-field and unchanged-source audit for W32."""
from __future__ import annotations
import argparse
import ast
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.services.direction import ITEM_SCHEMA,FIELDS,JUDGMENT_WORDS,canonical,digest
from src.agents.compliance_checker import evaluate_rules
from src.agents.obligation_candidates import extract_obligation_candidates
from scripts import w12_risk_clause_bench as v2
from jsonschema import Draft202012Validator


def read(path):return json.loads(path.read_text('utf-8'))


def file_sha(path):
    h=sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):h.update(part)
    return h.hexdigest()


def segments(path,names):
    raw=path.read_bytes();lines=raw.splitlines(keepends=True);tree=ast.parse(raw.decode('utf-8'))
    found={}
    for node in tree.body:
        label=node.name if isinstance(node,ast.FunctionDef) else next((t.id for t in node.targets if isinstance(t,ast.Name)),None) if isinstance(node,ast.Assign) else None
        if label in names:found[label]=digest(b''.join(lines[node.lineno-1:node.end_lineno]))
    if set(found)!=set(names):raise ValueError('protected segment missing')
    return found


BASELINE_POLICY='W32-current-rules-correction-20261113'


def current_baseline_checks(v2_current,v5_current):
    """Exact owner-approved current counts; archived zero counts stay in receipts."""
    return {'v2_A_4_of_8':v2_current['A']=={'detected':4,'total':8},
        'v2_B_1_of_5':v2_current['B']=={'detected':1,'total':5},
        'v2_recall_0_3846':v2_current['recall_all']==0.3846,
        'v3_2_of_5':v5_current['exempt_sections']==5 and v5_current['current_hit_exempt_sections']==2,
        'v3_control_2_of_112':v5_current['control_sections']==112 and v5_current['current_hit_control_sections']==2,
        'v3_exempt_blocks_34':v5_current['exempt_blocks']==34}


def historical_zero_checks(v2_rerun,v5_rerun,original_v2,original_v5):
    """Reproduce archived zeros and require equality of every archived JSON field."""
    counts=v2_rerun['current_rules'];summary=v5_rerun['summary']
    return {'v2_A_0_of_8':counts['A']=={'detected':0,'total':8},
        'v2_B_0_of_5':counts['B']=={'detected':0,'total':5},
        'v2_recall_0':counts['recall_all']==0.0,
        'v3_0_of_5':summary['exempt_sections']==5 and summary['current_hit_exempt_sections']==0,
        'v3_control_0_of_112':summary['control_sections']==112 and summary['current_hit_control_sections']==0,
        'v3_exempt_blocks_34':summary['exempt_blocks']==34,
        'v2_all_fields_equal_original':v2_rerun==original_v2,
        'v5_all_fields_equal_original':v5_rerun==original_v5}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--rules-rerun',type=Path,default=ROOT/'docs/reports/evidence/W32/baseline_correction_20261113/current')
    a=p.parse_args(argv);out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W32'):p.error('new W32 audit path required')
    out.mkdir(parents=True);base=ROOT/'docs/reports/evidence/W32'
    baseline=read(a.baseline)
    protected={name:file_sha(ROOT/name) for name in baseline['protected']}
    if protected!=baseline['protected']:raise ValueError('protected source, ledger or old artifact changed')
    external={name:file_sha(Path(name)) for name in baseline['external_read_only']}
    if external!=baseline['external_read_only']:raise ValueError('external original changed')
    replay=read(base/'cache_replay/directions_pass1.json');again=(base/'cache_replay/directions_pass2.json').read_bytes()
    inputs=read(base/'retrieved_pairs/paired_inputs.json');before_location=read(base/'direction_20261113_r3/location_before.json')
    by_id={row['id']:row for row in inputs}
    validator=Draft202012Validator(ITEM_SCHEMA);errors=[];judgments=[];source_mismatches=[]
    for row in replay['cases']:
        source=by_id[row['id']];text=source['review']['rule_result']['text']
        if before_location[row['id']]!=extract_obligation_candidates(text):source_mismatches.append(row['id'])
        if source['rules_before']!=evaluate_rules(text):source_mismatches.append(row['id'])
        allowed={c['record_id'] for f in source['review']['rule_result']['compliance_result']['findings'] for c in f['candidates']}
        for item in row['items']:
            errors.extend(error.message for error in validator.iter_errors(item))
            if item['record_id'] not in allowed or item['clause_sha256']!=digest(text):source_mismatches.append(row['id'])
            if item['evidence'] and item['evidence'] not in text:source_mismatches.append(row['id'])
            if any(word in item[f] for f in FIELDS for word in JUDGMENT_WORDS):judgments.append(row['id'])
    csv_checks={}
    for name in ('direction_spotcheck.csv','direction_rater1.csv','direction_rater2.csv'):
        with (base/'cache_replay'/name).open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
        human_fields=[field for field in rows[0] if field.startswith(('human_','agree_','adjudicated_'))]
        csv_checks[name]={'rows':len(rows),'human_fields_empty':all(row[field]=='' for row in rows for field in human_fields),
                         'sha256':file_sha(base/'cache_replay'/name)}
    rules_rerun=a.rules_rerun.resolve()
    if not rules_rerun.is_relative_to(base):raise ValueError('W32 rules receipt required')
    if rules_rerun!=base/'direction_20261113_r3':
        if read(rules_rerun/'provenance.json')['source_sha256']!=protected['src/agents/compliance_checker.py']:
            raise ValueError('rerun rule source does not match protected source')
    actual_v2=read(rules_rerun/'v2_rerun.json')['current_rules']
    actual_v5=read(rules_rerun/'v5_rerun.json')['summary']
    baseline_lines=current_baseline_checks(actual_v2,actual_v5)
    original_v2=read(ROOT/'docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json')
    original_v5=read(ROOT/'docs/reports/evidence/W12/policy_terms_20261106/policy_terms_eval_v5.json')
    archived_root=base/'baseline_correction_20261113/archived'
    archived_v2_rerun=read(archived_root/'v2_rerun.json');archived_v5_rerun=read(archived_root/'v5_rerun.json')
    historical_checks=historical_zero_checks(archived_v2_rerun,archived_v5_rerun,original_v2,original_v5)
    archived_v2=archived_v2_rerun['current_rules'];archived_v5=archived_v5_rerun['summary']
    contrast={row['id']:[h['rule_id'] for h in evaluate_rules(row['text'])] for row in v2.CONTRAST}
    pins={row['id']:[h['rule_id'] for h in evaluate_rules(row['review']['rule_result']['text'])] for row in inputs if row['dataset']=='C'}
    segment_proof={name:{'source_file_sha256_before':baseline['protected'][name],'source_file_sha256_after':protected[name],
        'unchanged_segment_sha256':segments(ROOT/name,names)} for name,names in {
        'src/agents/compliance_checker.py':('RULES','RISK_SCALE','evaluate_rules'),
        'src/agents/obligation_candidates.py':('TRIGGERS','extract_obligation_candidates')}.items()}
    checks={'schema_100_percent':not errors,'generated_direction_judgments_zero':not judgments,
        'source_bindings_and_location_fields_equal':not source_mismatches,
        'two_replay_bytes_equal':(base/'cache_replay/directions_pass1.json').read_bytes()==again,
        'human_columns_blank':all(row['human_fields_empty'] and row['rows']<=20 for row in csv_checks.values()),
        'three_pins_current_zero':all(not hits for hits in pins.values()),
        'current_contrast_0_of_6':all(not hits for hits in contrast.values()),'protected_bytes_unchanged':True}
    faults=read(base/'faults/faults.json');checks['all_four_faults_fallback']=all(faults['passed'].values()) and faults['fallback_count']==faults['failed_calls']==4
    protection={'protected_files':len(protected),'protected_before':baseline['protected'],'protected_after':protected}
    with (out/'protected_files.json').open('xb') as stream:stream.write(canonical(protection))
    result={'as_of':'2026-11-01','interface_checks':checks,'interface_checks_passed':all(checks.values()),
        'baseline_policy':BASELINE_POLICY,'current_baseline_checks':baseline_lines,
        'current_baseline_passed':all(baseline_lines.values()),
        'historical_zero_checks':historical_checks,'historical_zero_reproduced':all(historical_checks.values()),
        'baseline_comparison':{'archived_20261106':{'source_revision':'82ddbcd','v2':archived_v2,'v5':archived_v5},
            'current':{'v2':actual_v2,'v5':actual_v5},'rules_rerun':rules_rerun.relative_to(ROOT).as_posix(),
            'baseline_key_meanings':{'current_baseline_passed':'exact owner-approved current counts',
                'historical_zero_reproduced':'archived 82ddbcd zeros and complete original JSON equality'}},
        'baseline_v2_current':actual_v2,'baseline_v5_current':actual_v5,'contrast_hits':contrast,'pins_hits':pins,
        'schema_items':sum(len(row['items']) for row in replay['cases']),'schema_errors':errors,'judgment_outputs':judgments,
        'guard_scope':'generated three-field values and model keys; exact source evidence/schema/negative inputs excluded per user clarification',
        'csv':csv_checks,'protected_files':len(protected),
        'protected_file_proof':{'path':(out/'protected_files.json').relative_to(ROOT).as_posix(),'sha256':file_sha(out/'protected_files.json')},
        'external_originals_unchanged':external,'source_segment_proof':segment_proof,
        'provider_response_calls':0,'external_requests':0,'original_ledger_resets':0,'formal_writes':0,
        'limits':{'actual_model':None,'human_accuracy':None,'human_reviewed':0,'model_direction_correctness':'pending',
                  'replay_scope':'empty real cache fallback; nonempty synthetic protocol cache separately identified',
                  'historical_zero_baseline_conflict':'resolved by owner-approved two-column current baseline; archival zeros retained; direction quality pending'}}
    if result['schema_items']!=561 or len(protected)!=240:raise ValueError('W32 fixed item or protected-file count changed')
    with (out/'checks.json').open('xb') as stream:stream.write(canonical(result))
    if not all(checks.values()):raise ValueError('direction interface audit failed')
    print(json.dumps({'interface_checks_passed':True,'current_baseline_passed':all(baseline_lines.values()),
        'historical_zero_reproduced':all(historical_checks.values()),'baseline_policy':BASELINE_POLICY,
        'schema_items':result['schema_items'],'protected_files':len(protected)},ensure_ascii=False))
    # Current counts and archived reproduction are independent required checks.
    return 0 if all(baseline_lines.values()) and all(historical_checks.values()) else 1
if __name__=='__main__':raise SystemExit(main())
