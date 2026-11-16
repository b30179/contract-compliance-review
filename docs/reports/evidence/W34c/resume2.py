"""Resume after lost processes, without fabricating their exit receipts."""
from datetime import datetime,timezone
from pathlib import Path
import ctypes
from ctypes import wintypes as W
import importlib.util
import json
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w33_runner as resources
from scripts.w34c_io import append_event,read_snapshot,read_latest_event

BASE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('w34c_first_resume',BASE/'resume.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)


def absent(pid):
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes = [W.DWORD,W.BOOL,W.DWORD]
    kernel.OpenProcess.restype = W.HANDLE
    handle = kernel.OpenProcess(0x1000,False,pid)
    if handle:
        kernel.CloseHandle.argtypes = [W.HANDLE]
        kernel.CloseHandle(handle)
        raise ValueError('previous process still exists; do not duplicate: '+str(pid))
    error = ctypes.get_last_error()
    if error != 87:
        raise OSError(error,'cannot prove previous process absent')
    return {'pid':pid,'process_absent':True,'OpenProcess_error':error}


def main():
    if (BASE/'resume2_plan.json').exists() or (BASE/'completion_status.json').exists():
        raise ValueError('fresh recovery directory required')
    first_plan = read_snapshot(BASE/'resume_plan.json')
    original = read_snapshot(BASE/'batch_plan.json')
    last = read_latest_event(BASE/'resume_status_events.jsonl')
    for name,sha in first_plan['source_sha256'].items():
        if gate.digest(ROOT/name)!=sha:
            raise ValueError('source drift: '+name)
    done = {row['label']:row for row in last['completed']}
    taskmap = {row['label']:row for row in original['tasks']}
    taskmap.update({row['label']:row for row in first_plan['tasks']})
    complete,waiting,interrupted = [],[],[]
    overrides = read_snapshot(BASE/'run_overrides.json')
    gate.atomic_json(BASE/'run_overrides_before_interrupt.json',overrides)
    for logical in original['tasks']:
        label = logical['label']
        task = done.get(label,taskmap[label])
        job = ROOT/task['job']
        command_path = job/'command.json'
        if command_path.exists() and read_snapshot(command_path)['accepted']:
            previous.validate_result(task)
            complete.append({**task,'execution_accepted':True,'receipt_sha256':gate.digest(ROOT/task['receipt'])})
            continue
        if job.exists():
            running = read_snapshot(job/'running.json')
            proof = absent(running['pid'])
            interrupted.append({'label':label,'job':task['job'],'receipt_missing':not command_path.exists(),
                                'exit_code':None,'reason':'process absent, no final receipt',**proof})
            out,new_job = BASE/'runs-retry2'/label,BASE/'jobs-retry2'/label
            args = list(task['arguments'])
            args[args.index('--out')+1] = str(out)
            task = {**task,'arguments':args,'job':new_job.relative_to(ROOT).as_posix(),
                    'receipt':(out/'checks.json').relative_to(ROOT).as_posix(),'attempt':task.get('attempt',1)+1}
            overrides[label] = out.relative_to(ROOT).as_posix()
        waiting.append(task)
    for name in ('resume-job','after/pytest-io'):
        running = read_snapshot(BASE/name/'running.json')
        interrupted.append({'label':name,'job':(BASE/name).relative_to(ROOT).as_posix(),
                            'receipt_missing':True,'exit_code':None,
                            'reason':'process absent, no final receipt',**absent(running['pid'])})
    gate.atomic_json(BASE/'interruption.json',{'observed_at_utc':datetime.now(timezone.utc).isoformat(),
        'jobs':interrupted,'no_exit_codes_invented':True,'source_sha256_unchanged':True,
        'cause':'observed after tool-session reset; process absence verified, termination cause not independently established',
        'peak_resources_for_interrupted_jobs':None})
    gate.atomic_json(BASE/'run_overrides.json',overrides)
    gate.atomic_json(BASE/'resume2_plan.json',{'tasks':waiting,'inherited_successes':complete,
        'source_sha256':first_plan['source_sha256'],'max_parallel_jobs':original['max_parallel_jobs'],
        'interruptions':interrupted,'scoring_changes':False,'progress_publication_changes':False})
    active,error,began = [],None,time.perf_counter()
    old_marker = None
    failures = list(last['attempt_failures_retained'])
    while active or waiting:
        if any(gate.digest(ROOT/name)!=sha for name,sha in first_plan['source_sha256'].items()):
            error,waiting = 'source drift during recovery',[]
        while not error and waiting and len(active)<original['max_parallel_jobs'] and resources.available_memory()['available_bytes']>=1_800_000_000:
            task = waiting.pop(0)
            launched = subprocess.run([sys.executable,'-B',str(BASE/'runner.py'),'--out',str(ROOT/task['job']),
                                      'launch','--',*task['arguments']],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
            if launched.returncode:
                error,waiting = launched.stderr,[]
                break
            active.append(task)
            print(json.dumps({'started':task['label'],'attempt':task.get('attempt',1)}),flush=True)
        for task in list(active):
            path = ROOT/task['job']/'command.json'
            if not path.exists():
                continue
            execution = read_snapshot(path)
            if execution['accepted']:
                previous.validate_result(task)
                complete.append({**task,'execution_accepted':True,'receipt_sha256':gate.digest(ROOT/task['receipt'])})
            else:
                error,waiting = 'recovery measurement failure: '+task['label'],[]
                failures.append({'label':task['label'],'job':task['job'],'exit_code':execution['exit_code']})
            active.remove(task)
            print(json.dumps({'finished':task['label'],'accepted':execution['accepted'],'completed':len(complete)}),flush=True)
        state = {'completed':complete,'active':[row['label'] for row in active],'waiting':[row['label'] for row in waiting],
                 'source_sha256':first_plan['source_sha256'],'max_parallel_jobs':original['max_parallel_jobs'],
                 'error':error,'all_completed':len(complete)==len(original['tasks']) and error is None,
                 'elapsed_seconds':round(last['elapsed_seconds']+time.perf_counter()-began,3),
                 'elapsed_scope':'lower bound: prior recorded execution intervals plus this recovery; excludes pause and uncaptured interrupted tail',
                 'attempt_failures_retained':failures,'interruptions_retained':interrupted,
                 'only_progress_publication_changed':True,'scoring_changes_during_recovery':False,'network_access':False}
        marker = (len(complete),tuple(state['active']),len(waiting),error)
        if marker != old_marker:
            append_event(BASE/'resume2_status_events.jsonl',state)
            old_marker = marker
        if active or waiting:
            time.sleep(5)
    gate.atomic_json(BASE/'completion_status.json',state)
    return 0 if state['all_completed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
