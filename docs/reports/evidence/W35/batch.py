"""Two-slot, fully logged CCL measurements; immutable benchmark source."""
from pathlib import Path
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE=Path(__file__).resolve().parent
BENCH=ROOT/'scripts/w35_ccl_bench.py'

def main():
    if (BASE/'batch_plan.json').exists():
        raise ValueError('batch already exists; never overwrite completed measurements')
    frozen=gate.digest(BENCH)
    tasks=[]
    for corpus,laws in (('r5',ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'),
                        ('w34',ROOT/'.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl')):
        for split in ('test','dev'):
            for mode in ('lexical','prior','prior_law'):
                label=corpus+'/'+split+'/'+mode
                out=BASE/'benchmarks'/label/'checks.json'
                job=BASE/'benchmark_jobs'/label
                args=['scripts/w35_ccl_bench.py','--split',split,'--mode',mode,'--limit','0',
                      '--laws',str(laws),'--index-root',str(laws.parents[2]/'indexes'),'--out',str(out)]
                tasks.append({'label':label,'corpus':corpus,'split':split,'mode':mode,'arguments':args,
                              'receipt':out.relative_to(ROOT).as_posix(),'job':job.relative_to(ROOT).as_posix()})
    gate.atomic_json(BASE/'batch_plan.json',{'max_parallel_jobs':2,'source_sha256':frozen,'tasks':tasks,
        'purpose':'Reproduce r5 reference mouth and separately measure W34; no admission or parameter tuning.',
        'network_access':False})
    active,complete,waiting=[],[],list(tasks)
    error=None
    began=time.perf_counter()
    while active or waiting:
        if gate.digest(BENCH)!=frozen:
            error='benchmark source changed during batch'
            waiting=[]
        while not error and waiting and len(active)<2:
            task=waiting.pop(0)
            command=[sys.executable,'-B',str(BASE/'runner.py'),'--out',str(ROOT/task['job']),
                     'launch','--',*task['arguments']]
            launched=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
            if launched.returncode:
                error='launcher failed: '+launched.stderr
                waiting=[]
                break
            active.append(task)
            print(json.dumps({'started':task['label'],'launcher':json.loads(launched.stdout)},ensure_ascii=False),flush=True)
        for task in list(active):
            receipt=ROOT/task['job']/'command.json'
            if not receipt.exists():
                continue
            execution=gate.json_file(receipt)
            item={**task,'execution_accepted':execution['accepted'],'exit_code':execution['exit_code'],
                  'seconds':execution['seconds']}
            if execution['accepted']:
                result=gate.json_file(ROOT/task['receipt'])
                item.update(receipt_sha256=gate.digest(ROOT/task['receipt']),
                            coverage=result['coverage'],recall=result['recall'],status=result['status'])
            else:
                error='measurement did not complete: '+task['label']
                waiting=[]
            complete.append(item)
            active.remove(task)
            print(json.dumps({'finished':task['label'],'accepted':execution['accepted'],
                              'completed_jobs':len(complete)},ensure_ascii=False),flush=True)
        gate.atomic_json(BASE/'batch_status.json',{'source_sha256':frozen,'completed':complete,
            'active':[t['label'] for t in active],'waiting':[t['label'] for t in waiting],
            'error':error,'elapsed_seconds':round(time.perf_counter()-began,3),
            'all_completed':len(complete)==len(tasks) and all(r['execution_accepted'] for r in complete),
            'network_access':False})
        if active or waiting:
            time.sleep(5)
    return 0 if not error and len(complete)==len(tasks) else 1

if __name__=='__main__':
    raise SystemExit(main())
