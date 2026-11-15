"""Verify the new unit suite cannot read any local raw/processed dataset."""
from pathlib import Path
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
denied=[]

def audit(event,args):
    if event!='open' or not args or isinstance(args[0],int):
        return
    try:
        path=Path(os.fsdecode(args[0])).resolve()
    except (TypeError,ValueError):
        return
    if any(path.is_relative_to(ROOT/part) for part in ('data/raw','data/processed')):
        denied.append(path.relative_to(ROOT).as_posix())
        raise AssertionError('W35 unit tests must not read local datasets')

def main():
    sys.addaudithook(audit)
    import pytest
    code=pytest.main(['-q','tests/test_w35_ccl_bench.py'])
    out=Path(__file__).resolve().parent/'no_data_unit.json'
    out.write_text(json.dumps({'pytest_exit_code':int(code),'local_dataset_read_attempts':len(denied),
        'denied_paths':denied,'accepted':int(code)==0 and not denied,
        'guarded_roots':['data/raw','data/processed']},ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    return int(code)

if __name__=='__main__':
    raise SystemExit(main())
