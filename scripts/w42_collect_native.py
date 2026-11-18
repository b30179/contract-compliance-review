"""Preserve a complete success/failure receipt beside untracked native outputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run-name',required=True);args=parser.parse_args()
    work=(ROOT/'.runtime/w42/native'/args.run_name).resolve()
    if not work.is_relative_to(ROOT/'.runtime/w42/native'):parser.error('W42 runtime scope required')
    if (work/'receipt.json').exists():parser.error('do not replace a native receipt')
    command=json.loads((work/'command.json').read_text('utf-8'))
    partial=json.loads((work/'native_result.json').read_text('utf-8')) if (work/'native_result.json').is_file() else {}
    last={};started={};events=0
    if (work/'progress.jsonl').is_file():
        for line in (work/'progress.jsonl').read_text('utf-8').splitlines():
            try:
                last=json.loads(line);events+=1
                if last.get('phase')=='build_start':started=last
            except json.JSONDecodeError:pass
    peaks=[p['peak_working_set_bytes'] for p in command['process_lifetime_peaks']]
    if partial.get('peak_memory',{}).get('supported'):peaks.append(partial['peak_memory']['peak_working_set_bytes'])
    exit_code=command['exit_code'];native_violation=(exit_code & 0xFFFFFFFF)==0xC0000005
    counters=partial.get('counters',last)
    argv=command['command']
    def argument(name):return argv[argv.index(name)+1] if name in argv else None
    stdout=(work/'stdout.log').read_text('utf-8',errors='replace')
    result={'completed':partial.get('completed',False),'dataset':partial.get('dataset',argument('--dataset')),'as_of':partial.get('as_of',argument('--as-of')),
        'eligible_count':partial.get('eligible_count',started.get('eligible_count')),
        'indexed_count':partial.get('indexed_count'),'build_seconds':partial.get('build_seconds'),
        'build_seconds_until_exit':partial.get('build_seconds',max(0,last.get('worker_elapsed_seconds',0)-started.get('worker_elapsed_seconds',0)) if started else None),
        'wall_seconds':command['seconds'],'peak_working_set_bytes':max(peaks) if peaks else None,
        'memory_method':command['memory_method']+'; includes worker self OS lifetime peak on normal exit',
        'native_client_calls':counters.get('native_client_calls'),'seed_function_calls':counters.get('seed_function_calls'),
        'seed_snapshot_copies':counters.get('seed_snapshot_copies'),'actual_batch_size':partial.get('batch_size',counters.get('max_actual_upsert_batch')),
        'max_actual_upsert_batch':counters.get('max_actual_upsert_batch'),'confirmed_rows_before_exit':counters.get('rows_confirmed'),
        'last_phase':partial.get('last_phase',last.get('phase')),'last_started_batch_rows':counters.get('last_started_batch_rows'),
        'exit_code':exit_code,'exit_code_u32':exit_code & 0xFFFFFFFF,'access_violation_0xC0000005':native_violation,
        'chromadb_rust_bindings_crash_reproduced':native_violation,
        'chromadb_rust_bindings_pyd_mentioned_in_stdout':'chromadb_rust_bindings.pyd' in stdout,
        'memory_stop':command['memory_stop'],'progress_events':events,
        'build_mode':partial.get('build_mode'),'reopened_persisted_count':partial.get('reopened_persisted_count'),
        'external_requests':command['external_requests'],'provider_response_calls':command['provider_response_calls'],'actual_model':None,
        'raw_files':{p.name:{'bytes':p.stat().st_size,'sha256':digest(p)} for p in work.iterdir() if p.is_file()},
        'commit_policy':'raw native/log/resource outputs stay in .runtime and are not committed'}
    result['accepted']=bool(result['completed'] and exit_code==0 and not result['memory_stop'] and result['peak_working_set_bytes']<=1_300_000_000)
    (work/'receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:result[k] for k in ('dataset','accepted','eligible_count','build_seconds','wall_seconds','peak_working_set_bytes','native_client_calls','seed_function_calls','actual_batch_size','max_actual_upsert_batch','exit_code','access_violation_0xC0000005')},ensure_ascii=False))


if __name__=='__main__':main()
