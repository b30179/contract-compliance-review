"""Resume missing matrix cells; preserve every failed attempt and original receipt."""
from pathlib import Path
import json
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w33_runner as resources
from scripts.w34c_io import append_event,read_snapshot

BASE = Path(__file__).resolve().parent


def validate_result(task):
    row = read_snapshot(ROOT/task['receipt'])
    arguments = task['arguments']
    for flag,field in (('--corpus','corpus'),('--mode','mode'),('--dataset','dataset_name'),
                       ('--domain-version','requested_domain_version')):
        if row[field] != arguments[arguments.index(flag)+1]:
            raise ValueError('matrix cell identity mismatch: '+task['label'])
    return row


def main():
    if not (BASE/'batch-job/command.json').exists():
        raise ValueError('wait for the original active jobs to finish')
    if (BASE/'resume_plan.json').exists():
        raise ValueError('fresh resume required')
    if not read_snapshot(BASE/'journal_probe.json')['append_with_live_reader_passed']:
        raise ValueError('journal I/O probe must pass')
    old_plan,old_status = read_snapshot(BASE/'batch_plan.json'),read_snapshot(BASE/'batch_status.json')
    before = (BASE/'failed_sources/w34c_bench_before_io.py.txt').read_text(encoding='utf-8')
    current = (ROOT/'scripts/w34c_bench.py').read_text(encoding='utf-8')
    publication_only = before.replace('from scripts.w34c_audit import Collector\n',
                                     'from scripts.w34c_audit import Collector\nfrom scripts.w34c_io import append_event\n')
    publication_only = publication_only.replace("gate.atomic_json(args.out / 'progress.json', row)",
                                               "append_event(args.out / 'progress_events.jsonl', row)")
    if publication_only != current:
        raise ValueError('resume must change progress I/O only')
    old_sources = old_plan['source_sha256']
    for name,sha in old_sources.items():
        if name != 'scripts/w34c_bench.py' and gate.digest(ROOT/name)!=sha:
            raise ValueError('scoring source drift: '+name)
    frozen = {name:gate.digest(ROOT/name) for name in old_sources}
    frozen['scripts/w34c_io.py'] = gate.digest(ROOT/'scripts/w34c_io.py')
    complete,waiting,failures,overrides = [],[],[],{}
    for original in old_plan['tasks']:
        path = ROOT/original['job']/'command.json'
        execution = read_snapshot(path) if path.exists() else None
        if execution and execution['accepted'] and (ROOT/original['receipt']).exists():
            validate_result(original)
            complete.append({**original,'execution_accepted':True,'attempt':1,
                             'receipt_sha256':gate.digest(ROOT/original['receipt'])})
            continue
        task = dict(original)
        if execution or (ROOT/original['receipt']).parent.exists():
            label = original['label']
            out,job = BASE/'runs-retry1'/label,BASE/'jobs-retry1'/label
            arguments = list(task['arguments'])
            arguments[arguments.index('--out')+1] = str(out)
            task.update(arguments=arguments,receipt=(out/'checks.json').relative_to(ROOT).as_posix(),
                        job=job.relative_to(ROOT).as_posix(),attempt=2)
            overrides[label] = out.relative_to(ROOT).as_posix()
            failures.append({'label':label,'original_job':original['job'],
                             'exit_code':execution['exit_code'] if execution else None,
                             'original_output':str((ROOT/original['receipt']).parent.relative_to(ROOT))})
        else:
            task['attempt'] = 1
        waiting.append(task)
    gate.atomic_json(BASE/'run_overrides.json',overrides)
    gate.atomic_json(BASE/'resume_plan.json',{'tasks':waiting,'inherited_successes':complete,'failures':failures,
        'original_plan_sha256':gate.digest(BASE/'batch_plan.json'),'source_sha256':frozen,
        'only_progress_publication_changed':True,'old_source_sha256':old_sources,
        'ranking_sources_unchanged':True,'max_parallel_jobs':old_plan['max_parallel_jobs']})
    active,error,began = [],None,time.perf_counter()
    previous = None
    while active or waiting:
        if any(gate.digest(ROOT/name)!=sha for name,sha in frozen.items()):
            error,waiting = 'source drift during resume',[]
        while not error and waiting and len(active)<old_plan['max_parallel_jobs'] and resources.available_memory()['available_bytes']>=1_800_000_000:
            task = waiting.pop(0)
            launched = subprocess.run([sys.executable,'-B',str(BASE/'runner.py'),'--out',str(ROOT/task['job']),
                                      'launch','--',*task['arguments']],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
            if launched.returncode:
                error,waiting = launched.stderr,[]
                break
            active.append(task)
            print(json.dumps({'started':task['label'],'attempt':task['attempt']}),flush=True)
        for task in list(active):
            path = ROOT/task['job']/'command.json'
            if not path.exists():
                continue
            execution = read_snapshot(path)
            if execution['accepted']:
                validate_result(task)
                complete.append({**task,'execution_accepted':True,'receipt_sha256':gate.digest(ROOT/task['receipt'])})
            else:
                error,waiting = 'resume measurement failure: '+task['label'],[]
                failures.append({'label':task['label'],'job':task['job'],'exit_code':execution['exit_code']})
            active.remove(task)
            print(json.dumps({'finished':task['label'],'accepted':execution['accepted'],'completed':len(complete)}),flush=True)
        state = {'completed':complete,'active':[t['label'] for t in active],'waiting':[t['label'] for t in waiting],
                 'source_sha256':frozen,'max_parallel_jobs':old_plan['max_parallel_jobs'],'error':error,
                 'elapsed_seconds':round(old_status['elapsed_seconds']+time.perf_counter()-began,3),
                 'elapsed_scope':'sum of original and resume execution intervals, excluding the pause between them',
                 'all_completed':len(complete)==len(old_plan['tasks']) and error is None,
                 'attempt_failures_retained':failures,'only_progress_publication_changed':True,'network_access':False}
        marker = (len(complete),tuple(state['active']),len(waiting),error)
        if marker != previous:
            append_event(BASE/'resume_status_events.jsonl',state)
            previous = marker
        if active or waiting:
            time.sleep(5)
    gate.atomic_json(BASE/'completion_status.json',state)
    return 0 if state['all_completed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
