"""Two bounded background slots, complete rows, no metric-driven policy tuning."""
from pathlib import Path
import json
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def main():
    if (BASE / 'batch_plan.json').exists():
        raise ValueError('fresh batch required')
    paths = [ROOT / 'scripts/w34b_bench.py', ROOT / 'scripts/w34b_aliases.py',
             ROOT / 'src/rag/ranking.py', ROOT / 'src/rag/domain_tier.py']
    frozen = {p.relative_to(ROOT).as_posix(): gate.digest(p) for p in paths}
    tasks = []

    def add(corpus, dataset, mode, enabled, label):
        out = BASE / label
        args = ['scripts/w34b_bench.py', '--corpus', corpus, '--dataset', dataset, '--mode', mode,
                '--domain-priority', 'on' if enabled else 'off', '--out', str(out)]
        # Explicitly selected overlay, never a changed evaluator default.
        if enabled or corpus == 'w34':
            args += ['--extra-aliases', str(BASE / 'alias_map_w34b.json')]
        tasks.append({'label': label, 'arguments': args, 'receipt': (out / 'checks.json').relative_to(ROOT).as_posix(),
                      'job': (BASE / 'jobs' / label).relative_to(ROOT).as_posix()})

    for mode in ('prior_law', 'prior', 'lexical'):
        for corpus in ('w34', 'r5'):
            for split in ('test', 'dev'):
                add(corpus, split, mode, True, f'after/{corpus}/{split}/{mode}')
    for mode in ('lexical', 'prior'):
        for corpus in ('r5', 'w34'):
            add(corpus, 'internal', mode, False, f'before_extra/{corpus}/{mode}')
    for mode in ('prior_law', 'prior', 'lexical'):
        for corpus in ('r5', 'w34'):
            if corpus == 'w34' and mode == 'prior_law':
                continue  # Full prototype result is retained verbatim, not rerun.
            add(corpus, 'internal', mode, True, f'after/{corpus}/internal/{mode}')
    gate.atomic_json(BASE / 'batch_plan.json', {'max_parallel_jobs': 2, 'source_sha256': frozen, 'tasks': tasks,
                     'prototype_receipt': 'docs/reports/evidence/W34b/prototype/internal/checks.json',
                     'network_access': False, 'policy_tuning_after_results': False})
    active, completed, waiting = [], [], list(tasks)
    error, began = None, time.perf_counter()
    while active or waiting:
        if any(gate.digest(ROOT / name) != sha for name, sha in frozen.items()):
            error, waiting = 'source changed during batch', []
        while not error and waiting and len(active) < 2:
            task = waiting.pop(0)
            command = [sys.executable, '-B', str(BASE / 'runner.py'), '--out', str(ROOT / task['job']),
                       'launch', '--', *task['arguments']]
            launched = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
            if launched.returncode:
                error, waiting = 'launcher failure: ' + launched.stderr, []
                break
            active.append(task)
            print(json.dumps({'started': task['label'], 'launch': json.loads(launched.stdout)}), flush=True)
        for task in list(active):
            path = ROOT / task['job'] / 'command.json'
            if not path.exists():
                continue
            execution = gate.json_file(path)
            item = {**task, 'execution_accepted': execution['accepted'], 'exit_code': execution['exit_code'],
                    'seconds': execution['seconds']}
            if execution['accepted']:
                result = gate.json_file(ROOT / task['receipt'])
                item.update(receipt_sha256=gate.digest(ROOT / task['receipt']))
                if result['dataset_name'] != 'internal':
                    item.update(coverage=result['coverage'], recall=result['recall'])
            else:
                error, waiting = 'measurement failure: ' + task['label'], []
            completed.append(item)
            active.remove(task)
            print(json.dumps({'finished': task['label'], 'accepted': execution['accepted'],
                              'completed_jobs': len(completed)}), flush=True)
        gate.atomic_json(BASE / 'batch_status.json', {'source_sha256': frozen, 'completed': completed,
                         'active': [t['label'] for t in active], 'waiting': [t['label'] for t in waiting],
                         'error': error, 'elapsed_seconds': round(time.perf_counter() - began, 3),
                         'all_completed': len(completed) == len(tasks) and all(r['execution_accepted'] for r in completed),
                         'network_access': False})
        if active or waiting:
            time.sleep(5)
    return 0 if not error and len(completed) == len(tasks) else 1


if __name__ == '__main__':
    raise SystemExit(main())
