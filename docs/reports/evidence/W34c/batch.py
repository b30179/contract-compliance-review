"""Fresh r5/w34 x v1/v2 measurements with bounded background slots."""
from pathlib import Path
import json
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w33_runner as resources

BASE = Path(__file__).resolve().parent


def main():
    if (BASE/'batch_plan.json').exists():
        raise ValueError('fresh batch required')
    names = ('src/rag/domain_tier.py', 'src/rag/ranking.py', 'scripts/w34c_bench.py',
             'scripts/w34c_audit.py', 'scripts/w34b_aliases.py', 'scripts/w34b_metrics.py')
    frozen = {name:gate.digest(ROOT/name) for name in names}
    slots = 3 if resources.available_memory()['available_bytes'] >= 5_000_000_000 else 2
    tasks = []

    def add(corpus, version, dataset, mode):
        label = f'{corpus}/{version}/{dataset}/{mode}'
        out, job = BASE/'runs'/label, BASE/'jobs'/label
        args = ['scripts/w34c_bench.py', '--corpus', corpus, '--dataset', dataset, '--mode', mode,
                '--domain-priority', 'on', '--domain-version', 'domain-tier-'+version, '--out', str(out),
                '--extra-aliases', str(ROOT/'docs/reports/evidence/W34b/alias_map_w34b.json')]
        if version == 'v2' and mode != 'lexical':
            args += ['--audit']
        tasks.append({'label':label, 'arguments':args, 'receipt':(out/'checks.json').relative_to(ROOT).as_posix(),
                      'job':job.relative_to(ROOT).as_posix()})

    for mode in ('prior_law', 'prior', 'lexical'):
        for corpus, version in (('r5', 'v1'), ('w34', 'v1'), ('w34', 'v2'), ('r5', 'v2')):
            for split in ('test', 'dev'):
                add(corpus, version, split, mode)
    for mode in ('prior_law', 'prior', 'lexical'):
        for corpus, version in (('r5', 'v1'), ('w34', 'v1'), ('w34', 'v2'), ('r5', 'v2')):
            if (corpus, version, mode) == ('w34', 'v2', 'prior_law'):
                continue  # Complete prototype retained verbatim.
            add(corpus, version, 'internal', mode)
    gate.atomic_json(BASE/'batch_plan.json', {'max_parallel_jobs':slots, 'source_sha256':frozen, 'tasks':tasks,
        'prototype_receipt':'docs/reports/evidence/W34c/prototype/internal/checks.json',
        'network_access':False, 'policy_tuning_after_results':False})
    active, complete, waiting = [], [], list(tasks)
    error, began = None, time.perf_counter()
    while active or waiting:
        if any(gate.digest(ROOT/name) != sha for name, sha in frozen.items()):
            error, waiting = 'source drift during measurement', []
        while not error and waiting and len(active)<slots and resources.available_memory()['available_bytes']>=1_800_000_000:
            task = waiting.pop(0)
            launched = subprocess.run([sys.executable, '-B', str(BASE/'runner.py'), '--out', str(ROOT/task['job']),
                                      'launch', '--', *task['arguments']], cwd=ROOT, capture_output=True,
                                      text=True, encoding='utf-8')
            if launched.returncode:
                error, waiting = 'launcher failure: '+launched.stderr, []
                break
            active.append(task)
            print(json.dumps({'started':task['label'], 'launch':json.loads(launched.stdout)}), flush=True)
        for task in list(active):
            path = ROOT/task['job']/'command.json'
            if not path.exists():
                continue
            execution = gate.json_file(path)
            item = {**task, 'execution_accepted':execution['accepted'], 'exit_code':execution['exit_code'],
                    'seconds':execution['seconds']}
            if execution['accepted']:
                result = gate.json_file(ROOT/task['receipt'])
                item['receipt_sha256'] = gate.digest(ROOT/task['receipt'])
                if result['dataset_name'] != 'internal':
                    item.update(coverage=result['coverage'], recall=result['recall'])
            else:
                error, waiting = 'measurement failure: '+task['label'], []
            complete.append(item)
            active.remove(task)
            print(json.dumps({'finished':task['label'], 'accepted':execution['accepted'], 'completed':len(complete)}), flush=True)
        gate.atomic_json(BASE/'batch_status.json', {'completed':complete, 'active':[t['label'] for t in active],
            'waiting':[t['label'] for t in waiting], 'source_sha256':frozen, 'max_parallel_jobs':slots,
            'error':error, 'elapsed_seconds':round(time.perf_counter()-began, 3),
            'all_completed':len(complete)==len(tasks) and all(r['execution_accepted'] for r in complete),
            'network_access':False})
        if active or waiting:
            time.sleep(5)
    return 0 if not error and len(complete)==len(tasks) else 1


if __name__ == '__main__':
    raise SystemExit(main())
