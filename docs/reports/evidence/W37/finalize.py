"""Verify W37 measurements and immutable boundaries without touching old inputs."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w37_direction_human_eval as evaluator
from bootstrap import tree_digest

REFERENCES = {
    'scripts/w32_direction_bench.py':'f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248',
    'src/services/direction.py':'4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3',
    'scripts/w32_direction_cache.py':'4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463',
    'docs/reports/evidence/W32':'a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f',
    'docs/reports/evidence/W32/cache_replay':'77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433'}
LABEL_PREFIXES = {'direction_rater1.csv':'5d4642deccf519d6',
                  'direction_rater2.csv':'7744ed0116c41090','direction_spotcheck_from_labels.csv':'367ef9c54d589749'}


def read(name):
    return gate.json_file(BASE/name)


def save(name,value):
    gate.atomic_json(BASE/name,value)
    return value


def git(*args):
    return subprocess.check_output(['git','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()


def allowed(name):
    return (name in ('scripts/w37_direction_human_eval.py','tests/test_w37_direction_human_eval.py','docs/reports/W37_report.md')
            or name.startswith('docs/reports/evidence/W37/') and not name.startswith('docs/reports/evidence/W37/labels/'))


def boundaries(start):
    protected = {name:gate.digest(ROOT/name) for name in start['protected_at_start']}
    changed = [name for name,value in protected.items() if value!=start['protected_at_start'][name]]
    original_differences = [name for name,value in protected.items() if value!=start['protected_W34c'][name]]
    approval = read('baseline_resolution.json')
    exception = approval['inherited_exception']
    exception_valid = (original_differences==[exception['path']]
        and protected[exception['path']]==exception['approved_W36_sha256']
        and start['protected_W34c'][exception['path']]==exception['W34c_sha256'])
    missing = [name for name in start['frozen'] if not (ROOT/name).is_file()]
    drift = [name for name,value in start['frozen'].items() if (ROOT/name).is_file() and gate.digest(ROOT/name)!=value]
    current = {p.relative_to(ROOT).as_posix():gate.digest(p) for folder in start['frozen_folders']
               for p in (ROOT/folder).rglob('*') if p.is_file()}
    additions = [name for name in current if name not in start['frozen'] and not allowed(name)]
    evidence = {}
    for folder in [f'docs/reports/evidence/W{n}' for n in range(28,37)]+['docs/reports/evidence/W34b','docs/reports/evidence/W34c']:
        old = {k:v for k,v in start['frozen'].items() if k.startswith(folder+'/')}
        now = {k:v for k,v in current.items() if k.startswith(folder+'/')}
        evidence[folder] = {'files_before':len(old),'files_after':len(now),
            'added':sorted(now.keys()-old.keys()),'removed':sorted(old.keys()-now.keys()),
            'changed':sorted(k for k in old.keys() & now.keys() if old[k]!=now[k])}
    old_tracked = set(git('ls-tree','-r','--name-only',start['head']).splitlines())
    diff = git('diff','--name-only',start['head']).splitlines()
    existing_git_changes = [name for name in diff if name in old_tracked]
    original_untracked = [line[3:] for line in start['status'] if line.startswith('?? ')]
    unknown = git('ls-files','--others','--exclude-standard').splitlines()
    user_files = [name for name in unknown if not allowed(name) and any(
        name==prefix or prefix.endswith('/') and name.startswith(prefix) for prefix in original_untracked)]
    unauthorized = [name for name in diff+unknown if not allowed(name) and name not in user_files]
    domain = gate.digest(ROOT/'src/rag/domain_tier.py')
    label_index = {}
    for name in start['labels']:
        before = git('rev-parse',start['head']+':'+name)
        current_blob = git('ls-files','--stage','--',name).split()[1]
        label_index[name] = {'baseline_git_blob':before,'current_index_blob':current_blob,'unchanged':before==current_blob}
    result = {'protected_membership_source':approval['protected_membership_source'],'protected_count':len(protected),
        'protected_at_start':start['protected_at_start'],'protected_after':protected,
        'W37_protected_changed':changed,'unchanged_since_W37_start':len(protected)-len(changed),
        'original_W34c_differences':original_differences,'original_W34c_equal_count':len(protected)-len(original_differences),
        'inherited_approved_exception':exception,'inherited_exception_valid':exception_valid,
        'original_literal_G3_passed':not original_differences,'approved_inherited_G3_passed':not changed and exception_valid,
        'domain_tier_before':start['domain_tier_sha256'],'domain_tier_after':domain,
        'domain_tier_unchanged':domain==start['domain_tier_sha256'],
        'frozen_existing_files':len(start['frozen']),'frozen_missing':missing,'frozen_changed':drift,
        'forbidden_additions':additions,'existing_tracked_changes':existing_git_changes,'unauthorized_paths':sorted(set(unauthorized)),
        'preexisting_user_files_preserved_outside_delivery':user_files,'evidence_folders':evidence,'label_git_index':label_index}
    result['passed'] = (result['approved_inherited_G3_passed'] and result['domain_tier_unchanged'] and
        not any((missing,drift,additions,existing_git_changes,unauthorized)) and all(r['unchanged'] for r in label_index.values())
        and all(not any(r[k] for k in ('added','removed','changed')) for r in evidence.values()))
    return save('boundaries.json',result)


def hashes(start):
    output = {}
    for name,before in {**start['W32_scripts'],**start['W32_trees']}.items():
        value = tree_digest(ROOT/name) if (ROOT/name).is_dir() else gate.digest(ROOT/name)
        output[name] = {'before':before,'after':value,'reference':REFERENCES[name],
                        'unchanged':before==value,'matches_reference':value==REFERENCES[name]}
    for name,previous in start['labels'].items():
        value = gate.digest(ROOT/name)
        prefix = LABEL_PREFIXES[Path(name).name]
        output[name] = {'before':previous['sha256'],'after':value,'bytes':(ROOT/name).stat().st_size,
            'unchanged':previous['sha256']==value,'reference_prefix':prefix,'matches_reference_prefix':value.startswith(prefix)}
    return save('input_hashes.json',{'tree_algorithm':start['tree_algorithm'],'objects':output,
        'label_reference_limit':'Instruction provides truncated CSV prefixes only; full before/after hashes are independently measured.',
        'passed':all(r['unchanged'] and r.get('matches_reference',r.get('matches_reference_prefix')) for r in output.values())})


def reproducibility():
    result = {}
    for name in ('samples_with_human_baseline.json','label_join_report.json','ccl_approx_mapping.json','direction_human_eval.json'):
        a,b = (BASE/name).read_bytes(),(BASE/'reproduce'/name).read_bytes()
        semantic_a,semantic_b = json.loads(a),json.loads(b)
        excluded = ['seconds'] if name=='direction_human_eval.json' else []
        for field in excluded:
            semantic_a.pop(field)
            semantic_b.pop(field)
        result[name] = {'sha256':sha256(a).hexdigest(),'reproduce_sha256':sha256(b).hexdigest(),
            'byte_identical':a==b,'excluded_for_semantic_comparison':excluded,
            'canonical_sha256':sha256(evaluator.canonical(semantic_a)).hexdigest(),
            'reproduce_canonical_sha256':sha256(evaluator.canonical(semantic_b)).hexdigest(),
            'semantic_identical':semantic_a==semantic_b}
    return save('reproducibility.json',{'files':result,
        'passed':all(r['semantic_identical'] and (r['byte_identical'] or r['excluded_for_semantic_comparison']==['seconds']) for r in result.values())})


def resources():
    commands,peaks = [],[]
    for path in sorted(BASE.rglob('command.json')):
        row = gate.json_file(path)
        commands.append({'path':path.relative_to(ROOT).as_posix(),**{k:row[k] for k in
            ('exit_code','accepted','seconds','blocked_external_attempts','external_requests','provider_response_calls')}})
        peaks.extend({**peak,'source':path.relative_to(ROOT).as_posix()} for peak in row['process_lifetime_peaks'])
    largest = max(peaks,key=lambda row:row['peak_working_set_bytes'])
    result = {'peak':largest,'commands':commands,'commands_wall_seconds_sum':round(sum(r['seconds'] for r in commands),3),
        'collected_utc':datetime.now(timezone.utc).isoformat(),
        'method':'Windows OS lifetime peaks per supervised process and observed descendants, not summed across asynchronous peaks.',
        'limit_bytes':1_300_000_000,'blocked_external_attempts':sum(r['blocked_external_attempts'] for r in commands),
        'external_requests':sum(r['external_requests'] for r in commands),'provider_response_calls':sum(r['provider_response_calls'] for r in commands)}
    result['passed'] = largest['peak_working_set_bytes']<=result['limit_bytes'] and all(r['accepted'] for r in commands)
    return save('resources.json',result)


def differences(start):
    i = start['inventory']
    data = [(i['samples'],192),(i['paired_inputs'],192),(i['replay_items'],561),
        ([i['groups']['A_blocks'][k] for k in ('units','pairs')],[34,96]),
        ([i['groups']['A_sections'][k] for k in ('units','pairs')],[112,327]),
        ([i['groups'][g]['pairs'] for g in ('B','C','D')],[39,9,90]),
        (len(i['enums']['obligor']),13),(len(i['enums']['direction']),5),(len(i['enums']['condition']),3),
        ([i['label_group_counts'][g] for g in ('A_sections','A_blocks','B','C','D')],[12,12,10,3,10])]
    columns = len(next(r for p,r in start['labels'].items() if p.endswith('direction_spotcheck_from_labels.csv'))['columns'])
    return save('differences.json',{'D1_D10':{'D'+str(n):{'measured':a,'instruction':b,'same':a==b}
        for n,(a,b) in enumerate(data,1)},'supplemental_differences':[
        {'topic':'SPOTCHECK column count','instruction':21,'measured':columns},
        {'topic':'G3 literal W34c mismatch already approved in W36','measured':start['W34c_literal_differences'],
         'resolution':'User explicitly approved inheritance; see baseline_resolution.json'},
        {'topic':'Full CSV reference SHA','instruction':'truncated prefixes only, despite claiming full values',
         'resolution':'Print measured full hashes and compare bytes before/after plus supplied prefixes.'}]})


def main():
    start = read('start.json')
    versions = read('implementation_sources.json')
    final_sources = {name:gate.digest(ROOT/name) for name in versions['files']}
    if final_sources!=versions['files']:
        raise ValueError('final implementation changed after source snapshot')
    before,after = read('before/pytest/command.json'),read('after/pytest/command.json')
    numbers = {label:read(label+'/numbers/stdout.log') for label in ('before','after')}
    evaluation,join,ccl = read('direction_human_eval.json'),read('label_join_report.json'),read('ccl_approx_mapping.json')
    bounds,frozen,repro,memory = boundaries(start),hashes(start),reproducibility(),resources()
    diffs = differences(start)
    copied = read('samples_with_human_baseline.json')
    source = gate.json_file(evaluator.SAMPLES)
    no_human = all(all(row[role][f] is None for f in evaluator.FIELDS)
                   for row in join['rows'] for role in ('rater_1','rater_2','provided_adjudication','provided_target_human'))
    shapes = {}
    zero_metrics = True
    for scope,value in [('all',evaluation),*evaluation['groups'].items()]:
        shapes[scope] = {}
        for field,domain in evaluator.DOMAINS.items():
            r = value['fields'][field]
            matrix = r['confusion_matrix']
            valid = set(matrix)==set(domain) and all(set(row)==set(domain) for row in matrix.values())
            shapes[scope][field] = {'rows':len(matrix),'columns':sorted(set(len(row) for row in matrix.values())),
                'cells':sum(len(row) for row in matrix.values()),'count_sum':sum(sum(row.values()) for row in matrix.values()),
                'enum_complete':valid}
            zero_metrics &= (valid and r['judged_pairs']==0 and r['accuracy'] is None and r['accuracy_status']=='pending_human_labels'
                and r['coverage_rate']==0 and r['uncertain_rate']==1 and value['agreement_rate'][field] is None
                and value['agreement_denominators'][field]==0 and shapes[scope][field]['count_sum']==0)
    old_evidence = bounds['evidence_folders']
    rows_match = (join['label_rows']==join['unique_matches']==len(join['rows'])==47 and not join['unmatched']
                  and len({tuple(r['key']) for r in join['rows']})==47)
    counts = join['classification_counts']
    gates = {
        'G1':{'passed':after['accepted'] and after['pytest']['passed']>=max(1243,before['pytest']['passed'])
                and after['pytest']['subtests']>=268 and not any(after['pytest'][k] for k in ('failed','errors','skipped','xfail','xpass')),
              'before':before['pytest'],'after':after['pytest'],'before_summary':before['pytest_summary'],'after_summary':after['pytest_summary']},
        'G2':{'passed':all((r['matches'],r['mismatches'],r['withdrawn_count'])==(41,0,2) for r in numbers.values()),
              'before_after':{k:{f:r[f] for f in ('matches','mismatches','withdrawn_count')} for k,r in numbers.items()}},
        'G3':{'passed':bounds['approved_inherited_G3_passed'] and bounds['domain_tier_unchanged'],
              'count':bounds['protected_count'],'W37_changed':len(bounds['W37_protected_changed']),
              'original_W34c_equal':bounds['original_W34c_equal_count'],'inherited_W36':len(bounds['original_W34c_differences']),
              'original_literal_passed':bounds['original_literal_G3_passed'],'approval':'baseline_resolution.json','domain_unchanged':bounds['domain_tier_unchanged']},
        'G4':{'passed':frozen['passed'],'objects':len(frozen['objects']),'tree_algorithm':frozen['tree_algorithm']},
        'G5':{'passed':all(not any(r[k] for k in ('added','removed','changed')) for r in old_evidence.values()),
              **{k:sum(len(r[k]) for r in old_evidence.values()) for k in ('added','removed','changed')},'folders':len(old_evidence)},
        'G6':{'passed':not any(memory[k] for k in ('external_requests','provider_response_calls','blocked_external_attempts')),
              **{k:memory[k] for k in ('external_requests','provider_response_calls','blocked_external_attempts')}},
        'G7':{'passed':no_human and evaluation['human_reviewed']==0 and zero_metrics and copied==source
              and counts=={'pending_label':47,'needs_manual':0,'invalid':0,'adopted':0} and not join['invalid_values']
              and ccl['not_a_human_baseline'] and ccl['do_not_report_as_accuracy'] and not ccl['joined_to_W32_or_human_labels']
              and 'accuracy' not in ccl and evaluation['recorded_model_responses']==0,
              'human_reviewed':evaluation['human_reviewed'],'classifications':counts,'all_192_samples_unchanged':copied==source,
              'recorded_model_responses':evaluation['recorded_model_responses'],'confusion_shapes':shapes},
        'G8':{'passed':rows_match,'label_rows':join['label_rows'],'unique_matches':join['unique_matches'],'unmatched':join['unmatched']},
        'G9':{'passed':bounds['passed'],'frozen_existing_count':bounds['frozen_existing_files'],
              'frozen_changed':bounds['frozen_changed'],'unauthorized_paths':bounds['unauthorized_paths'],
              'forbidden_additions':bounds['forbidden_additions'],'existing_tracked_changes':bounds['existing_tracked_changes']}}
    checks = {'gates':gates,'implementation_sources':final_sources,'reproducibility_passed':repro['passed'],
        'resources_passed':memory['passed'],'D1_D10_all_match':all(r['same'] for r in diffs['D1_D10'].values()),
        'all_commands_accepted':all(r['accepted'] for r in memory['commands'])}
    checks['passed'] = all(r['passed'] for r in gates.values()) and all(checks[k] for k in
        ('reproducibility_passed','resources_passed','D1_D10_all_match','all_commands_accepted'))
    save('checks.json',checks)
    print(json.dumps({'passed':checks['passed'],'gates':{k:v['passed'] for k,v in gates.items()},
                      'pytest':after['pytest_summary'],'peak_bytes':memory['peak']['peak_working_set_bytes']}))
    return 0 if checks['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
