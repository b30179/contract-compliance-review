"""Read append-only live status without opening replacement-based telemetry."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts.w34c_io import read_latest_event,read_snapshot

BASE = Path(__file__).resolve().parent


def main():
    complete = BASE/'completion_status.json'
    live = BASE/'resume2_status_events.jsonl'
    if not live.exists():
        live = BASE/'resume_status_events.jsonl'
    state = read_snapshot(complete) if complete.exists() else read_latest_event(live)
    print(json.dumps({'completed':len(state['completed']),'active':state['active'],
                      'waiting':len(state['waiting']),'error':state['error'],
                      'all_completed':state['all_completed']},ensure_ascii=False))
    overrides = read_snapshot(BASE/'run_overrides.json')
    for label in state['active']:
        output = ROOT/overrides.get(label,(BASE/'runs'/label).relative_to(ROOT).as_posix())
        path = output/'progress_events.jsonl'
        try:
            progress = read_latest_event(path)
        except (FileNotFoundError,ValueError):
            progress = 'initializing; no complete progress event yet'
        print(label,json.dumps(progress,ensure_ascii=False))
    path = BASE/'after/pytest-io-retry1/command.json'
    if path.exists():
        row = read_snapshot(path)
        print('pytest_io',json.dumps({key:row[key] for key in ('accepted','pytest','pytest_summary','memory_stop')},ensure_ascii=False))
    else:
        print('pytest_io running')


if __name__=='__main__':
    main()
