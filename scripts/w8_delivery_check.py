"""W8 bounded delivery audit: exact manifests, no index-root traversal or secrets."""
from pathlib import Path
import argparse,ast,hashlib,json,re,socket,subprocess,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def git(*args):
    return subprocess.check_output(['git','-c','core.bigFileThreshold=16m',
        '-c','core.quotepath=false',*args],cwd=ROOT)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--staged',action='store_true')
    parser.add_argument('--final',action='store_true')
    args=parser.parse_args();output=args.output.resolve()
    if output.exists() or not output.is_relative_to(ROOT/'docs/reports/evidence/W8'):
        parser.error('New W8 evidence path required')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    results=[]
    def check(name,ok,detail):
        results.append({'name':name,'pass':bool(ok),'detail':detail})
    protected=json.loads((ROOT/'.runtime/w7-c1/protected.json').read_text(encoding='utf-8'))
    missing=[];changed=[];checked=0;excluded=[]
    for rel,expected in protected['files'].items():
        # W4 was moved out before W8. Do not restore it from the older W7 manifest.
        if rel=='docs/W4-问题清单-2026-10-28.md':continue
        if any(rel==p or rel.startswith(p+'/') for p in protected['excluded_indexes']):
            excluded.append(rel);continue
        if re.search(r'credential|secret|password|session-cookie|(^|/)\.env',rel,re.I):
            raise RuntimeError('Unexpected credential path in frozen-file manifest; not opened')
        path=ROOT/rel
        if not path.is_file():missing.append(rel);continue
        raw=path.read_bytes();checked+=1
        if len(raw)!=expected['bytes'] or hashlib.sha256(raw).hexdigest()!=expected['sha256']:
            changed.append(rel)
    check('frozen_manifest',not missing and not changed and not excluded,
        {'files_checked':checked,'missing':missing,'changed':changed,'forbidden_paths_opened':0})
    check('w4_already_absent_not_restored',not (ROOT/'docs/W4-问题清单-2026-10-28.md').exists()
        and not git('ls-files','docs/W4-问题清单-2026-10-28.md').strip(),'Entry state: absent, as revised task confirms')
    before=git('ls-tree','-r','--name-only','cb104bd','tests').decode('utf-8').splitlines()
    test_changes=[];test_names=[]
    for rel in before:
        raw=(ROOT/rel).read_bytes().replace(b'\r\n',b'\n')
        old=git('show','cb104bd:'+rel).replace(b'\r\n',b'\n')
        if raw!=old:test_changes.append(rel)
        if rel.endswith('.py'):
            test_names.extend(n.name for n in ast.walk(ast.parse(old.decode('utf-8-sig')))
                if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'))
    check('all_baseline_test_files_unchanged',not test_changes,
        {'files':len(before),'ast_test_definitions':len(test_names),'changed':test_changes,
         'actual_baseline_passed':418,'actual_baseline_subtests':222})
    frozen=('src/ui','src/agents','src/llm','requirements.txt','requirements-ocr.txt',
        'docs/design/components/styles.css','settings.json')
    diff=git('diff','--name-only','cb104bd','--',*frozen).decode('utf-8').splitlines()
    check('ui_main_chain_dependencies_configuration_unchanged',not diff,{'changed':diff,
        'styles_sha256':hashlib.sha256((ROOT/'docs/design/components/styles.css').read_bytes()).hexdigest()})
    old=git('show','cb104bd:docs/reports/W5_ocr_dependency.md')
    current=(ROOT/'docs/reports/W5_ocr_dependency.md').read_bytes()
    prefix=lambda raw:raw[:raw.index('## 8.'.encode())]
    check('w5_sections_1_to_7_byte_identical',prefix(old)==prefix(current),
        hashlib.sha256(prefix(current)).hexdigest())
    changed_names=git('diff','--name-only','cb104bd').decode('utf-8').splitlines()
    forbidden=[p for p in changed_names if p.startswith('data/') or re.search(r'(^|/)(settings\.json|\.env)|credential|secret|session-cookie',p,re.I)]
    check('no_original_data_or_credential_paths_changed',not forbidden,{'changed':forbidden})
    paths=sorted((ROOT/'docs/reports/evidence/W8').rglob('*'))
    sizes=[(str(p.relative_to(ROOT)).replace('\\','/'),p.stat().st_size) for p in paths if p.is_file()]
    large=[v for v in sizes if v[1]>5*1024*1024]
    large_json=[v for v in sizes if v[0].endswith('.json') and v[1]>2_000_000]
    check('evidence_size_limits',not large and not large_json,{'all_files':len(sizes),
        'maximum_bytes':max((v[1] for v in sizes),default=0),'over_5MiB':large,'json_over_2MB':large_json})
    report=(ROOT/'docs/reports/W8_round1_report.md').read_text(encoding='utf-8')
    unresolved=[]
    for target in re.findall(r'\]\(([^)]+)\)',report):
        link=(ROOT/'docs/reports'/target.split('#')[0])
        if '://' not in target and not target.startswith('#') and link.resolve()!=output and not link.exists():
            unresolved.append(target)
    check('final_report_links_and_no_placeholder',not unresolved and 'E阶段尚未执行' not in report
        and all(f'commit {n}' in report for n in range(1,7)),{'broken_links':unresolved})
    ui=json.loads((ROOT/'docs/reports/evidence/W8/table-wrap/final/measure.json').read_text(encoding='utf-8'))
    inventory=json.loads((ROOT/'docs/reports/evidence/W8/obligation_inventory.json').read_text(encoding='utf-8'))
    check('ui_readonly_data_scope_honestly_reported',ui['all_pass'] and ui['db_before_equals_after']
        and not ui['credential_files_read'] and not ui['blocked_write_verbs']
        and inventory['total_obligations']==0 and '空态' in report and '0条' in report,
        {'nine_pages_http200':sum(r['http_status']==200 for r in ui['pages']),
         'table_row_heights':ui['table_regression'],'real_obligations':inventory['total_obligations'],
         'real_obligation_rows_acceptance':'UNVERIFIED: no such rows exist; placeholders are not business records'})
    with socket.socket() as probe:port_closed=probe.connect_ex(('127.0.0.1',ui['port']))!=0
    check('own_ui_probe_port_closed',port_closed,ui['port'])
    log=git('log','--reverse','--format=%h %s','cb104bd..HEAD').decode('utf-8').splitlines()
    check('local_main_branch',git('branch','--show-current').strip()==b'main','No push or history rewrite')
    phases=[next((p for p in ('C1','A','B','C','D','E') if f'W8 {p} ' in line),'?') for line in log]
    check('ordered_local_commits',phases==(['C1','A','B','C','D','E'] if args.final else ['C1','A','B','C','D']),log)
    if args.staged:
        staged=git('diff','--cached','--name-only').decode('utf-8').splitlines()
        mismatches=[];literal_secret_paths=[]
        for rel in staged:
            raw=git('show',':'+rel)
            if rel.startswith('docs/reports/evidence/W8/') and raw!=(ROOT/rel).read_bytes():mismatches.append(rel)
            if rel.endswith(('.py','.md','.json','.txt')) and re.search(rb'sk-(?:api-)?[A-Za-z0-9_-]{24,}|Bearer [A-Za-z0-9_-]{24,}',raw):
                literal_secret_paths.append(rel)
        check('staged_evidence_bytes_and_no_literal_secrets',bool(staged) and not mismatches and not literal_secret_paths,
            {'files':len(staged),'evidence_byte_mismatches':mismatches,'literal_secret_paths':literal_secret_paths})
    final=json.loads((ROOT/'docs/reports/evidence/W8/tests/e-final-release.json').read_text(encoding='utf-8'))
    check('full_final_regression',final['exit_code']==0 and any('457 passed, 222 subtests passed' in s for s in final['summary']),final)
    summary=json.loads((ROOT/'docs/reports/evidence/W8/e_summary.json').read_text(encoding='utf-8'))
    check('current_task_AB_gates_and_honest_partial_acceptance',all(summary['A_B_current_gate_results'].values())
        and not summary['all_requirements_accepted'] and any(r['status']=='FAIL' for r in summary['final_native_script_results']),
        {'AB':summary['A_B_current_gate_results'],'all_requirements_accepted':summary['all_requirements_accepted']})
    payload={'checks':results,'all_delivery_checks_pass':all(r['pass'] for r in results),
        'requirements_not_fully_accepted':['09 page real obligation records: unavailable (database count zero)',
            '75s base-ready bound not met during concurrent UI/index cold workload',
            '33s prediction bound failed on final prescribed three-run minimum (36s); earlier minimum30.797s passed',
            'historical oversized A blob remains; no history rewrite within W8'],
        'historical_A_blob_bytes':int(git('cat-file','-s','d723506:docs/reports/evidence/W8/a_native.json')),
        'forbidden_indexes_neither_listed_nor_opened':True,'credential_files_read':False}
    output.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'evidence':str(output.relative_to(ROOT)),'all_delivery_checks_pass':payload['all_delivery_checks_pass'],
        'failed':[r['name'] for r in results if not r['pass']]},ensure_ascii=True))
    return 0 if payload['all_delivery_checks_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
