"""Verify the replacement lock and append-only telemetry with a live reader."""
from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34c_io import append_event,read_latest_event

BASE = Path(__file__).resolve().parent


def main():
    directory = BASE/'journal-probe'
    directory.mkdir()
    snapshot = directory/'snapshot.json'
    gate.atomic_json(snapshot,{'generation':1})
    reproduced = False
    with snapshot.open('rb'):
        try:
            gate.atomic_json(snapshot,{'generation':2})
        except PermissionError:
            reproduced = True
    journal = directory/'events.jsonl'
    append_event(journal,{'generation':1})
    with journal.open('rb'):
        append_event(journal,{'generation':2})
        assert read_latest_event(journal)=={'generation':2}
    with journal.open('ab') as stream:
        stream.write(b'{"incomplete":')
    assert read_latest_event(journal)=={'generation':2}
    assert reproduced
    result = {'old_atomic_replace_lock_reproduced':reproduced,'append_with_live_reader_passed':True,
              'partial_final_line_ignored':True,'permissions_or_system_config_changed':False,
              'ranking_or_query_changed':False,'external_requests':0}
    gate.atomic_json(BASE/'journal_probe.json',result)
    print(json.dumps(result))


if __name__=='__main__':
    main()
