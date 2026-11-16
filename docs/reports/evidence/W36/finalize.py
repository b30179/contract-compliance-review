"""Validate W36 without changing protected inputs or reclassifying retrieval hits."""
from difflib import SequenceMatcher
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent
REPORT = ROOT/'docs/reports/W36_report.md'
MUTABLE = {'src/services/review.py','src/agents/report_generator.py'}


def read(name):
    return gate.json_file(BASE/name)


def git(*args):
    return subprocess.check_output(['git','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()


def allowed(name):
    return (name in MUTABLE | {'src/agents/rule_statute_basis.py','docs/reports/W36_report.md'}
            or name.startswith('docs/reports/evidence/W36/')
            or name.startswith('tests/test_w36_') and name.endswith('.py'))


def additive(name,start):
    old = subprocess.check_output(['git','show',start['head']+':'+name],cwd=ROOT).decode('utf-8').splitlines()
    new = (ROOT/name).read_text(encoding='utf-8').splitlines()
    operations = SequenceMatcher(None,old,new,autojunk=False).get_opcodes()
    return {'added_lines':sum(b2-b1 for tag,a1,a2,b1,b2 in operations if tag=='insert'),
            'removed_or_replaced_operations':sum(tag not in ('equal','insert') for tag,*_ in operations),
            'additive_only':all(tag in ('equal','insert') for tag,*_ in operations)}


def boundaries():
    start = read('start.json')
    protected = start['protected']
    after = {name:gate.digest(ROOT/name) for name in protected}
    changed = [name for name in protected if protected[name]!=after[name]]
    existing = [name for name,sha in start['frozen'].items()
                if not (ROOT/name).is_file() or gate.digest(ROOT/name)!=sha]
    initial = [row[3:] for row in start['status'] if row.startswith('?? ')]
    unauthorized = [name for name in git('diff','--name-only',start['head']).splitlines() if not allowed(name)]
    unauthorized += [name for name in git('ls-files','--others','--exclude-standard').splitlines()
                     if not allowed(name) and not any(name==old or old.endswith('/') and name.startswith(old) for old in initial)]
    additions = [p.relative_to(ROOT).as_posix() for folder in start['frozen_folders']
                 for p in (ROOT/folder).rglob('*') if p.is_file() and p.relative_to(ROOT).as_posix() not in start['frozen']]
    bad_additions = [name for name in additions if not allowed(name)]
    diffs = {name:additive(name,start) for name in MUTABLE}
    domain = gate.digest(ROOT/'src/rag/domain_tier.py')
    authorized = [{'path':name,'before':protected[name],'after':after[name],
        'owner_approved_exception':'docs/plans/毕设-W36-Codex-开工指令-2026-11-15.md §0.7: only new statute rendering and required call'}
        for name in changed if name=='src/agents/report_generator.py']
    row = {'protected_source':start['protected_source'],'protected_count':len(protected),
        'protected_before':protected,'protected_after':after,'protected_unchanged':len(protected)-len(changed),
        'authorized_modified':authorized,'frozen_existing_files':len(start['frozen']),'frozen_changed':existing,
        'unauthorized_paths':unauthorized,'forbidden_additions':bad_additions,'additive_source_diffs':diffs,
        'domain_tier_before':start['domain_tier_sha256'],'domain_tier_after':domain,
        'domain_tier_unchanged':domain==start['domain_tier_sha256'],
        'passed':set(changed)=={'src/agents/report_generator.py'} and set(existing)<=MUTABLE
                 and not unauthorized and not bad_additions and all(v['additive_only'] for v in diffs.values())
                 and domain==start['domain_tier_sha256']}
    gate.atomic_json(BASE/'boundaries.json',row)
    return row


def ranking():
    before,after = read('before/ranking/checks.json'),read('after/ranking/checks.json')
    result = {}
    for dataset in ('gold','independent'):
        old,new = read('before/ranking/'+dataset+'.json'),read('after/ranking/'+dataset+'.json')
        result[dataset] = {'before':before[dataset],'after':after[dataset],
            'coverage_identical':before[dataset]['coverage']==after[dataset]['coverage'],
            'recall_identical':before[dataset]['recall']==after[dataset]['recall'],
            'frozen_gate_exit_code':after[dataset]['frozen_gate_exit_code'],
            'candidate_id_order_identical':len(old['cases'])==len(new['cases']) and all(
                a['id']==b['id'] and all([r['record_id'] for r in a[field]]==[r['record_id'] for r in b[field]]
                                         for field in ('returned','production_returned'))
                for a,b in zip(old['cases'],new['cases']))}
    result['input_sources_identical'] = before['sources']==after['sources']
    result['laws_sha256_identical'] = before['laws_sha256']==after['laws_sha256']
    result['evaluation_frozen_sha256'] = {name:{'before':before[name],'after':after[name],'unchanged':before[name]==after[name]}
                                        for name in ('gold_sha256','independent_freeze_sha256')}
    result['passed'] = all(result[d][flag] for d in ('gold','independent')
        for flag in ('coverage_identical','recall_identical','candidate_id_order_identical'))
    result['passed'] = result['passed'] and result['input_sources_identical'] and result['laws_sha256_identical']
    gate.atomic_json(BASE/'ranking_equality.json',result)
    return result


def rules():
    from src.agents.compliance_checker import RULES,RISK_SCALE
    start = read('start.json')
    current = [{key:rule[key] for key in ('rule_id','pattern','weight','risk_level')} for rule in RULES]
    row = {'before':start['rules'],'after':current,'rules_identical':current==start['rules'],
        'risk_scale_identical':RISK_SCALE==start['risk_scale'],
        'checker_before_sha256':start['protected']['src/agents/compliance_checker.py'],
        'checker_after_sha256':gate.digest(ROOT/'src/agents/compliance_checker.py'),
        'pattern_sha256':{rule['rule_id']:gate.text_digest(rule['pattern']) for rule in RULES}}
    row['passed'] = row['rules_identical'] and row['risk_scale_identical'] and row['checker_before_sha256']==row['checker_after_sha256']
    gate.atomic_json(BASE/'rules_semantics.json',row)
    return row


def resources():
    peaks,commands = [],[]
    for path in sorted(BASE.rglob('command.json')):
        row = gate.json_file(path)
        commands.append({'path':path.relative_to(ROOT).as_posix(),'accepted':row['accepted'],
                         'exit_code':row['exit_code'],'seconds':row['seconds'],'blocked_external_attempts':row['blocked_external_attempts']})
        peaks.extend({**peak,'source':path.relative_to(ROOT).as_posix()} for peak in row['process_lifetime_peaks'])
    largest = max(peaks,key=lambda row:row['peak_working_set_bytes'])
    row = {'peak':largest,'commands':commands,'passed':largest['peak_working_set_bytes']<=1_300_000_000,
        'method':'Windows OS lifetime peaks per supervised process, sampled descendants; peaks are not summed',
        'blocked_external_attempts':sum(r['blocked_external_attempts'] for r in commands),
        'new_index_builds':0,'formal_writes':0,'external_requests':0,'provider_response_calls':0,'actual_model':None}
    gate.atomic_json(BASE/'resources.json',row)
    return row


def numbers(phase):
    row = read(phase+'/numbers/stdout.log')
    return {'total':row['matches']+row['mismatches']+row['withdrawn_count'],'matches':row['matches'],
            'mismatches':row['mismatches'],'withdrawn':row['withdrawn_count']}


def main():
    before,after = read('before/pytest/command.json'),read('after/pytest/command.json')
    rank,bounds,semantic,memory = ranking(),boundaries(),rules(),resources()
    lower = before['pytest']['passed']+before['pytest']['failed']
    checks = {'baseline_head':read('start.json')['head'],'pre_archive_head':git('rev-parse','HEAD'),
        'pytest_before':before['pytest'],'pytest_after':after['pytest'],
        'pytest_before_summary':before['pytest_summary'],'pytest_after_summary':after['pytest_summary'],
        'baseline_collected_main_tests':lower,'pytest_baseline_first_attempt_passed':before['accepted'],
        'baseline_existing_lock_recheck':read('before/lock-recheck/command.json')['pytest'],
        'number_gate_before':numbers('before'),'number_gate_after':numbers('after'),
        'ranking_equality':rank['passed'],'protected_passed':bounds['passed'],'rules_semantics_passed':semantic['passed'],
        'map_checks_passed':read('map_checks.json')['passed'],'example_checks_passed':read('example_checks.json')['passed'],
        'decision_audit_passed':read('decision_audit.json')['passed'],
        'runtime_evaluation_input_reads':read('decision_audit.json')['evaluation_input_reads'],
        'map_sha256_unchanged':gate.digest(BASE/'rule_basis_map.json')==read('map_freeze.json')['map_sha256'],
        'w12_rule_hits_unchanged':read('w12_all_before.json')['rule_sample_hit_counts']==read('rule_basis_attach.json')['rule_sample_hit_counts'],
        'w12_candidates_unchanged':read('rule_basis_attach.json')['all_candidates_unchanged'],
        'pytest_passed':after['accepted'] and after['pytest']['passed']>=max(1225,lower) and after['pytest']['subtests']>=268
                        and not any(after['pytest'][field] for field in ('failed','errors','skipped','xfail','xpass')),
        'memory_passed':memory['passed'],'external_requests':0,'provider_response_calls':0,'actual_model':None,
        'blocked_external_attempts':memory['blocked_external_attempts'],'push_performed':False,'next_round_started':False}
    checks['number_gate_passed'] = checks['number_gate_after']=={'total':43,'matches':41,'mismatches':0,'withdrawn':2}
    checks['ranking_floors_passed'] = all(rank[name]['after']['recall']['hit_at_3']>=hit and rank[name]['after']['recall']['mrr']>=mrr
        for name,hit,mrr in (('gold',22,.4157608695652173),('independent',62,.8868686868686869)))
    checks['passed'] = all(checks[key] for key in ('ranking_equality','protected_passed','rules_semantics_passed','map_checks_passed',
        'example_checks_passed','decision_audit_passed','map_sha256_unchanged','w12_rule_hits_unchanged','w12_candidates_unchanged',
        'pytest_passed','memory_passed','number_gate_passed','ranking_floors_passed')) and not checks['blocked_external_attempts']
    gate.atomic_json(BASE/'checks.json',checks)
    from write_report import write_report
    write_report(checks,bounds,memory)
    print(json.dumps({'passed':checks['passed'],'pytest':checks['pytest_after'],'ranking_equal':rank['passed'],
                      'protected':bounds['passed'],'rules':semantic['passed'],'map':checks['map_checks_passed']},ensure_ascii=False))
    return 0 if checks['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
