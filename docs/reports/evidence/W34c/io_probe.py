"""Reproduce the reader lock on a disposable snapshot and verify delete sharing."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34c_io import shared_reader,read_snapshot

BASE = Path(__file__).resolve().parent


def main():
    directory = BASE/'io-probe'
    directory.mkdir()
    target = directory/'snapshot.json'
    gate.atomic_json(target,{'generation':1})
    reproduced = False
    with target.open('rb'):
        try:
            gate.atomic_json(target,{'generation':2})
        except PermissionError:
            reproduced = True
    with shared_reader(target) as old_stream:
        before = json.load(old_stream)
        gate.atomic_json(target,{'generation':3})
        current = read_snapshot(target)
    assert reproduced, 'standard reader did not reproduce the Windows lock'
    assert before == {'generation':1} and current == {'generation':3}
    result = {'standard_reader_reproduced_WinError5':reproduced,
              'atomic_replace_while_shared_reader_open':True,'old_reader_keeps_old_generation':before,
              'new_reader_sees_new_generation':current,'changes_to_permissions_or_system_config':False,
              'path_scope':directory.relative_to(ROOT).as_posix(),'external_requests':0}
    gate.atomic_json(BASE/'io_probe.json',result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
