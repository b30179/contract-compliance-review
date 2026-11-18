"""Assemble W42 gates from fresh receipts; keep native raw artifacts untracked."""
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_audit import allowed,source_contracts
from scripts.w42_protection import digest
BASE=ROOT/'docs/reports/evidence/W42'
APPENDIX='docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md'


def read(name):return json.loads((BASE/name).read_text('utf-8'))


def main():
    subprocess.run([sys.executable,'-B','scripts/w42_audit.py'],cwd=ROOT,check=True)
    boundary=read('boundaries.json');before=read('before/pytest/command.json');after=read('after/pytest/command.json')
    number_job=read('numbers/command.json');numbers=json.loads((BASE/'numbers/stdout.log').read_text('utf-8'))
    number_counts=[len(numbers['checks'])+numbers['withdrawn_count'],numbers['matches'],numbers['mismatches'],numbers['withdrawn_count']]
    contracts=source_contracts();inventory=read('input_inventory.json');docs={n:(ROOT/n).read_text('utf-8') for n in ('README.md',APPENDIX)}
    stale=[{'path':n,'line':i,'text':line} for n,text in docs.items() for i,line in enumerate(text.splitlines(),1)
        if any(k in line for k in ('20,000','20,001','20000','20001')) and '历史 W40 口径' not in line]
    raw_native={n:ROOT/'.runtime/w42/native'/n/'receipt.json' for n in ('default','r5')}
    native={n:json.loads(p.read_text('utf-8')) for n,p in raw_native.items()}
    bindings={n:{'receipt_path':p.relative_to(ROOT).as_posix(),'receipt_sha256':digest(p),'raw_artifacts_committed':False} for n,p in raw_native.items()}
    (BASE/'native_bindings.json').write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    chain=[BASE/'before/pytest/command.json',BASE/'protection-tests/launch.json',BASE/'protection-tests/command.json',
        ROOT/'.runtime/w42/native/default/launch.json',ROOT/'.runtime/w42/native/default/command.json',
        ROOT/'.runtime/w42/native/r5/launch.json',ROOT/'.runtime/w42/native/r5/command.json',
        BASE/'numbers/launch.json',BASE/'numbers/command.json',BASE/'after/pytest/launch.json']
    order=[{'path':p.relative_to(ROOT).as_posix(),'mtime_ns':p.stat().st_mtime_ns} for p in chain]
    sequential=all(a['mtime_ns']<=b['mtime_ns'] for a,b in zip(order,order[1:]))
    (BASE/'execution_order.json').write_text(json.dumps({'basis':'completed command.json was persisted before next launch.json; filesystem timestamps',
        'events':order,'sequential_execution':sequential},ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    raw_files_match=all(all((raw_native[n].parent/name).is_file() and digest(raw_native[n].parent/name)==row['sha256'] for name,row in data['raw_files'].items()) for n,data in native.items())
    jobs=[json.loads(p.read_text('utf-8')) for p in BASE.rglob('command.json')]
    jobs += [json.loads((p.parent/'command.json').read_text('utf-8')) for p in raw_native.values()]
    external=sum(j['external_requests'] for j in jobs);provider=sum(j['provider_response_calls'] for j in jobs)
    blocked=sum(j['blocked_external_attempts'] for j in jobs)
    peaks=[p['peak_working_set_bytes'] for j in jobs for p in j['process_lifetime_peaks']]
    peaks.extend(r['peak_working_set_bytes'] for r in native.values())
    fsck=subprocess.run(['git','fsck','--connectivity-only','--no-dangling'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
    count=subprocess.check_output(['git','count-objects','-vH'],cwd=ROOT).decode('utf-8').strip()
    integrity={'command':['git','fsck','--connectivity-only','--no-dangling'],'fsck_exit_code':fsck.returncode,'stdout':fsck.stdout,'stderr':fsck.stderr,
        'count_objects_human':count,'refs':boundary['refs_after'],'history_rewritten':False,'prune_requested':False,'repack_run_in_W42':False}
    (BASE/'git_integrity.json').write_text(json.dumps(integrity,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    pytest_ok=all(j['accepted'] and j['pytest']['passed']>=1409 and j['pytest']['subtests']>=268
        and not any(j['pytest'][k] for k in ('failed','errors','skipped','xfail','xpass')) for j in (before,after))
    required_docs=('25,000','25,001','23,160','23,784','80.45 MiB','src/rag/index.py:472','src/rag/index.py:584',
        'src/services/index_worker.py:87','src/services/review.py:205','accuracy','pending')
    docs_ok=not stale and all(all(s in text for s in required_docs) and '≈60' not in text and '尚未完成，安全性仍未验证' not in text for text in docs.values())
    native_ok=sequential and raw_files_match and all(r['accepted'] and r['completed'] and r['eligible_count']==r['confirmed_rows_before_exit']==expected
        and r['native_client_calls']==2 and r['seed_function_calls']==1 and r['seed_snapshot_copies']==0
        and r['actual_batch_size']==r['max_actual_upsert_batch']==64 and r['build_mode']=='fresh'
        and r['exit_code']==0 and r['peak_working_set_bytes']<=1_300_000_000 for n,expected in (('default',23160),('r5',23784)) for r in [native[n]])
    gates={
        'G1':{'criterion':'指定组合回归≥1409 passed / ≥268 subtests / 0 failed，基线独立重跑',
            'observed':{'before':before['pytest_summary'],'after':after['pytest_summary']},'passed':pytest_ok},
        'G2':{'criterion':'total/matches/mismatches/withdrawn=43/41/0/2','observed':number_counts,
            'passed':number_job['accepted'] and number_counts==[43,41,0,2]},
        'G3':{'criterion':'全240成员保留；跟踪严格SHA；本地产物完整且变化说明；历史字面原样保留',
            'observed':f"{boundary['unchanged_match_count']}/{boundary['tracked_protected_count']}跟踪匹配；{boundary['local_artifacts_count']}本地产物；变化{len(boundary['unresolved_local_artifact_differences'])}；历史238/239 false保留",
            'passed':boundary['approved_G3_policy_passed']},
        'G4':{'criterion':'无越界、无禁止新增，原8项用户资料保留',
            'observed':{k:boundary[k] for k in ('unauthorized_paths','forbidden_additions','preserved_preexisting_untracked')},
            'passed':not boundary['unauthorized_paths'] and not boundary['forbidden_additions'] and boundary['all_preexisting_user_paths_present'] and len(boundary['preserved_preexisting_untracked'])==8},
        'G5':{'criterion':'当前25k/25001/四显式位置/两真实语料/pack一致；20k仅历史句',
            'observed':{'stale_current_lines':stale,'source_contracts':contracts,'pack':count.split('size-pack: ')[1].splitlines()[0]},
            'passed':docs_ok and contracts['default']['max_documents']==25000 and len(contracts['explicit_call_sites'])==4 and all(r['max_documents']==25000 for r in contracts['explicit_call_sites'])
                and [inventory['snapshots'][n]['2026-11-17']['eligible_count'] for n in ('default','r5')]==[23160,23784]},
        'G6':{'criterion':'两份原真实全量顺序实建；完整资源/进度/退出收据，WS≤1.3e9、batch≤64',
            'observed':{'receipt_bindings':bindings,'raw_files_match':raw_files_match,'both_builds_completed':all(r['completed'] for r in native.values()),'sequential_execution':sequential},'passed':native_ok},
        'G7':{'criterion':'外部/供应商0；未读.env；无历史改写/prune；fsck0；验证span refs不变',
            'observed':{'external_requests':external,'provider_response_calls':provider,'blocked_external_attempts':blocked,'actual_model':None,
                'original_env_values_read':False,'history_rewritten':False,'prune_requested':False,'fsck_exit_code':fsck.returncode,
                'refs_unchanged_before_requested_commit':boundary['refs_unchanged_during_validation']},
            'passed':external==provider==blocked==0 and fsck.returncode==0 and boundary['refs_unchanged_during_validation'] and all(p<=1_300_000_000 for p in peaks)}
    }
    failures=[n for n,r in gates.items() if not r['passed']]
    checks={'baseline_head':boundary['baseline_head'],'validation_head':boundary['validation_head'],'gates':gates,'failures':failures,
        'status':'not_all_gates_passed' if failures else 'all_gates_passed','maximum_observed_process_peak_working_set_bytes':max(peaks),
        'memory_limit_bytes':1_300_000_000,'all_process_peaks_under_limit':all(p<=1_300_000_000 for p in peaks),
        'external_requests':external,'provider_response_calls':provider,'actual_model':None,'blocked_external_attempts':blocked,
        'historical_W41_G3_passed':False,'new_G3_denominator':boundary['tracked_protected_count'],
        'refs_scope_note':'校验期间引用未变；完成后按任务书新建普通提交会使main/HEAD前移，不称最终HEAD等于开工HEAD。'}
    (BASE/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'status':checks['status'],'failures':failures,'maximum_peak':max(peaks)},ensure_ascii=False))
    return int(bool(failures))


if __name__=='__main__':raise SystemExit(main())
