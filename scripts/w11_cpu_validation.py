"""CPU-only concurrency evidence; no production index, build, GPU or network work."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
INPUT = ROOT / 'data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt'
INPUT_SHA256 = '3befa47cac94e6cdafa7000e5b028e301b92a84cefff6a079b83ba1f8a4fe548'
THREAD_ENV = ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
              'NUMEXPR_NUM_THREADS', 'RAYON_NUM_THREADS', 'TOKIO_WORKER_THREADS')


class MemoryCounters(ct.Structure):
    _fields_ = [('cb', wt.DWORD), ('PageFaultCount', wt.DWORD)] + [
        (name, ct.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
        'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
        'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]


class ThreadEntry(ct.Structure):
    _fields_ = [('dwSize', wt.DWORD), ('cntUsage', wt.DWORD), ('th32ThreadID', wt.DWORD),
                ('th32OwnerProcessID', wt.DWORD), ('tpBasePri', wt.LONG),
                ('tpDeltaPri', wt.LONG), ('dwFlags', wt.DWORD)]


def own_resources() -> dict:
    """Query only this PID; sampled thread count is not an enforced limit."""
    if os.name != 'nt':
        raise RuntimeError('This evidence sampler requires Windows Win32 APIs')
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    psapi = ct.WinDLL('psapi', use_last_error=True)
    kernel.GetCurrentProcess.restype = wt.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ct.POINTER(MemoryCounters), wt.DWORD]
    psapi.GetProcessMemoryInfo.restype = wt.BOOL
    counters = MemoryCounters(); counters.cb = ct.sizeof(counters)
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ct.byref(counters), counters.cb):
        raise ct.WinError(ct.get_last_error())
    kernel.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
    for method in ('Thread32First', 'Thread32Next'):
        function = getattr(kernel, method)
        function.argtypes = [wt.HANDLE, ct.POINTER(ThreadEntry)]; function.restype = wt.BOOL
    kernel.CloseHandle.argtypes = [wt.HANDLE]; kernel.CloseHandle.restype = wt.BOOL
    handle = kernel.CreateToolhelp32Snapshot(0x4, 0)  # TH32CS_SNAPTHREAD
    if handle == wt.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    threads = 0; entry = ThreadEntry(); entry.dwSize = ct.sizeof(entry)
    try:
        found = kernel.Thread32First(handle, ct.byref(entry))
        if not found:
            raise ct.WinError(ct.get_last_error())
        while found:
            threads += entry.th32OwnerProcessID == os.getpid()
            entry.dwSize = ct.sizeof(entry)
            found = kernel.Thread32Next(handle, ct.byref(entry))
        if ct.get_last_error() != 18:  # ERROR_NO_MORE_FILES
            raise ct.WinError(ct.get_last_error())
    finally:
        kernel.CloseHandle(handle)
    return {'pid': os.getpid(), 'working_set_bytes': counters.WorkingSetSize,
            'os_lifetime_peak_working_set_bytes': counters.PeakWorkingSetSize,
            'private_commit_bytes': counters.PrivateUsage, 'threads': threads}


def summarize_samples(samples: list[dict]) -> list[dict]:
    result = []
    for phase in dict.fromkeys(row['phase'] for row in samples):
        rows = [row for row in samples if row['phase'] == phase]
        result.append({'phase': phase, 'samples': len(rows),
                       'first_seconds': rows[0]['seconds'], 'last_seconds': rows[-1]['seconds'],
                       **{key + '_max': max(row[key] for row in rows) for key in
                          ('working_set_bytes', 'os_lifetime_peak_working_set_bytes',
                           'private_commit_bytes', 'threads')}})
    return result


def sanitize_environment():
    # Remove inherited application secrets without reading or printing their values.
    for key in list(os.environ):
        if key.startswith('CONTRACT_REVIEW_') or any(word in key for word in
                ('API_KEY', 'ACCESS_TOKEN', 'AUTH_TOKEN', 'SMTP_PASSWORD')):
            os.environ.pop(key, None)
    os.environ.update(CONTRACT_REVIEW_LLM_ENABLED='0', CONTRACT_REVIEW_SMTP_ENABLED='0',
                      HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', CUDA_VISIBLE_DEVICES='',
                      ANONYMIZED_TELEMETRY='False')
    os.environ.update({key: '1' for key in THREAD_ENV})


def write_json(path, payload):
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def experiment_checks(result):
    groups = {row['label']: row for row in result['groups']}
    shared = groups.get('single_service_clients_4', {})
    isolated_ok = all(
        groups.get(f'isolated_N{n}_round{repeat}', {}).get('accepted') == n
        for n in (1, 2, 4) for repeat in (1, 2))
    rejected = [r for r in result['runs'] if not r['accepted']]
    return {'single_service_one_accepted_three_busy': shared.get('accepted') == 1 and
            len(rejected) == 3 and all((r['status_code'], r['code']) == (429, 'review_busy') for r in rejected),
            'all_isolated_requests_accepted': isolated_ok,
            'all_accepted_consistent': result['summary']['accepted'] == result['summary']['identical_accepted'],
            'no_state_errors': result['summary']['accepted_with_state_errors'] == 0,
            'no_llm_requests': result['summary']['accepted_with_llm_requests'] == 0,
            'stepwise_replay_identical': result['stepwise_replay_identical'],
            'sampler_ok': not result['sampler_errors'] and bool(result['resource_summary']),
            'original_validation_snapshot_unchanged': result['validation_snapshot'].get('source_unchanged', False),
            'new_validation_copy_removed': result['validation_snapshot'].get('new_copy_removed', False)}


def run(out: Path) -> dict:
    sanitize_environment()  # Must precede all numerical/graph imports.
    started = time.monotonic(); phase = 'imports_and_snapshot_copy'
    samples = []; sampler_errors = []; stop = threading.Event()

    def sample():
        while not stop.is_set():
            try:
                samples.append(dict(seconds=round(time.monotonic() - started, 6),
                                    phase=phase, **own_resources()))
            except Exception as error:
                sampler_errors.append(type(error).__name__ + ': ' + str(error)); return
            stop.wait(0.1)

    monitor = threading.Thread(target=sample, name='w11-own-pid-sampler', daemon=True)
    monitor.start(); service = None
    result = {'mode': 'CPU rule_based; no GPU execution', 'multi_gpu_verified': False,
              'input_path': INPUT.relative_to(ROOT).as_posix(), 'input_sha256': INPUT_SHA256,
              'sample_interval_seconds': 0.1, 'thread_environment': {k: os.environ[k] for k in THREAD_ENV},
              'limits': {'single_service_inflight': 1, 'experiment_max_client_tasks': 4,
                         'memory_hard_cap_enforced': False, 'process_thread_hard_cap_enforced': False,
                         'gpu_execution_tested': False}, 'runs': [], 'groups': []}
    try:
        from scripts.w10_validation import copied_validation_service
        from src.services.review import ReviewService, ReviewError
        from src.agents.replay import WATCHED_KEYS, compare_states, stable_payload, snapshot, replay_review
        from src.rag.index import prepared_snapshot

        data = INPUT.read_bytes()
        if hashlib.sha256(data).hexdigest() != INPUT_SHA256:
            raise RuntimeError('Public input changed; refusing to replace the evidence contract')
        service = copied_validation_service()
        result['validation_snapshot'] = service.validation_snapshot
        result['comparison_keys'] = list(WATCHED_KEYS)
        result['comparison_policy'] = 'Existing compare_states default keys and volatile/timing normalization; not full JSON byte equality'
        phase = 'baseline_review'
        baseline = service.review_bytes(data, 'w11-public-contract.txt', mode='rule_based')
        baseline_rule = baseline['rule_result']
        write_json(out / 'baseline_rule.json', baseline_rule)
        result['baseline'] = {'snapshot': snapshot(baseline_rule),
                              'llm_attempted_calls': baseline['llm_result'].get('attempted_calls'),
                              'elapsed_seconds': baseline['elapsed_seconds']}

        def compare(review):
            rows = compare_states(baseline_rule, review['rule_result'])
            for row in rows:
                for side, value in (('stored', baseline_rule), ('replayed', review['rule_result'])):
                    encoded = json.dumps(stable_payload(row['key'], value.get(row['key'])),
                                         ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
                    row[side + '_sha256'] = hashlib.sha256(encoded).hexdigest()
            return rows

        def task(instance, barrier, identifier):
            barrier.wait(timeout=60); tick = time.monotonic()
            try:
                review = instance.review_bytes(data, 'w11-public-contract.txt', mode='rule_based')
                rows = compare(review)
                return {'id': identifier, 'accepted': True, 'comparison': rows,
                        'identical': all(row['equal'] for row in rows),
                        'snapshot': snapshot(review['rule_result']),
                        'llm_attempted_calls': review['llm_result'].get('attempted_calls'),
                        'elapsed_seconds': round(time.monotonic() - tick, 6)}
            except ReviewError as error:
                return {'id': identifier, 'accepted': False, 'status_code': error.status_code,
                        'code': error.code, 'elapsed_seconds': round(time.monotonic() - tick, 6)}

        def group(instances, label):
            nonlocal phase
            phase = label; barrier = threading.Barrier(len(instances)); tick = time.monotonic()
            print('START ' + label, flush=True)
            with ThreadPoolExecutor(max_workers=len(instances), thread_name_prefix='w11-client') as pool:
                futures = [pool.submit(task, instance, barrier, label + ':' + str(i))
                           for i, instance in enumerate(instances)]
                rows = [future.result() for future in futures]
            result['runs'].extend(rows)
            stats = {'label': label, 'requested': len(rows), 'accepted': sum(row['accepted'] for row in rows),
                     'rejected': sum(not row['accepted'] for row in rows),
                     'identical_accepted': sum(row.get('identical', False) for row in rows),
                     'wall_seconds': round(time.monotonic() - tick, 6)}
            result['groups'].append(stats); print(json.dumps(stats), flush=True)

        group([service] * 4, 'single_service_clients_4')

        def isolated(i):
            instance = ReviewService(root=service.root / ('isolated-' + str(i)))
            instance.laws_path = service.laws_path; instance.index_path = service.index_path
            instance._index_manifest = dict(service._index_manifest)
            instance._source_stamp = service._source_stamp; instance._state = dict(service._state)
            def forbidden(*args, **kwargs):
                raise RuntimeError('W11 forbids all index preparation/builds')
            instance.prepare_index = forbidden; instance.start_preparation = forbidden
            return instance

        instances = [isolated(i) for i in range(4)]
        for n in (1, 2, 4):
            for repeat in (1, 2):
                group(instances[:n], f'isolated_N{n}_round{repeat}')

        phase = 'stepwise_replay'
        review_path = service.storage / baseline['review_id'] / 'result.json'
        with prepared_snapshot(service._index_manifest, service.laws_path, service.index_path):
            replay = replay_review(review_path)
        write_json(out / 'stepwise_replay.json', replay)
        result['stepwise_replay_identical'] = replay['identical']
        successes = [r for r in result['runs'] if r['accepted']]
        result['summary'] = {'attempts_excluding_baseline_and_replay': len(result['runs']),
                             'accepted': len(successes), 'rejected': len(result['runs']) - len(successes),
                             'identical_accepted': sum(r['identical'] for r in successes),
                             'accepted_with_state_errors': sum(bool(r['snapshot']['errors']) for r in successes),
                             'accepted_with_llm_requests': sum(r['llm_attempted_calls'] != 0 for r in successes)}
    finally:
        phase = 'cleanup_and_source_integrity'
        try:
            if service is not None:
                service.stop_preparation()
        finally:
            stop.set(); monitor.join(timeout=5)
            result.update(resource_summary=summarize_samples(samples), sampler_errors=sampler_errors,
                          wall_seconds=round(time.monotonic() - started, 6))
            write_json(out / 'resource_samples.json', samples)
            write_json(out / 'cpu_validation.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Safe new evidence label required')
    out = ROOT / 'docs/reports/evidence/W9' / args.label
    out.mkdir(exist_ok=False)
    result = run(out)
    checks = experiment_checks(result); write_json(out / 'checks.json', checks)
    print(json.dumps({k: v for k, v in result.items() if k not in ('runs',)}, ensure_ascii=False, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
