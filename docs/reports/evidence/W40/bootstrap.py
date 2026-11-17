"""Snapshot immutable W40 inputs before any tests or native index access."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]
BASE = Path(__file__).resolve().parent
FOLDERS = tuple('docs/reports/evidence/'+name for name in ('W32','W33','W34c','W35','W36','W37'))
FROZEN_FILES = ('scripts/w32_direction_bench.py','src/services/direction.py','scripts/w32_direction_cache.py',
    'scripts/w37_direction_human_eval.py','tests/test_w37_direction_human_eval.py','src/rag/domain_tier.py')


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for data in iter(lambda:stream.read(1024*1024),b''):h.update(data)
    return h.hexdigest()


def tree(path):
    files={p.relative_to(path).as_posix():digest(p) for p in path.rglob('*') if p.is_file()}
    h=sha256()
    for name,value in sorted(files.items()):h.update(name.encode('utf-8')+b'\n'+value.encode('ascii')+b'\n')
    return {'sha256':h.hexdigest(),'file_count':len(files),'files':files}


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def main():
    if (BASE/'start.json').exists():raise ValueError('do not replace an initial snapshot')
    def git(*args):return subprocess.check_output(['git','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()
    reference=json.loads((ROOT/'docs/reports/evidence/W34c/boundaries.json').read_text(encoding='utf-8'))['protected_after']
    inherited=json.loads((ROOT/'docs/reports/evidence/W37/baseline_resolution.json').read_text(encoding='utf-8'))['inherited_exception']
    expected={**reference,inherited['path']:inherited['approved_W36_sha256']}
    actual={name:digest(ROOT/name) for name in expected}
    external=Path(tempfile.mkdtemp(prefix='codex-w40-'))
    frozen={name:tree(ROOT/name) for name in FOLDERS}
    nested='docs/reports/evidence/W32/cache_replay'
    frozen[nested]=tree(ROOT/nested)
    sources={p.relative_to(ROOT).as_posix():digest(p) for p in (ROOT/'src').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    row={'recorded_utc':datetime.now(timezone.utc).isoformat(),'head':git('rev-parse','HEAD'),
        'branch':git('branch','--show-current'),'status':git('status','--short').splitlines(),
        'protected_W34c':reference,'protected_expected_inherited_W36':expected,'protected_at_start':actual,
        'preexisting_protected_drift':[{'path':name,'expected':expected[name],'observed':value} for name,value in actual.items() if value!=expected[name]],
        'frozen_files':{name:digest(ROOT/name) for name in FROZEN_FILES},'frozen_trees':frozen,'source_files':sources,
        'external_validation_root':str(external),'tests_started_before_snapshot':False,
        'README':{'sha256':digest(ROOT/'README.md'),'bytes':(ROOT/'README.md').stat().st_size},
        'appendix_exists':(ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md').exists(),
        'network_access':False,'external_requests':0,'provider_response_calls':0,'actual_model':None}
    save(BASE/'start.json',row)
    save(external/'origin.json',{'root':str(ROOT),'evidence':str(BASE),'baseline_head':row['head']})
    print(json.dumps({'head':row['head'],'protected_count':len(actual),'preexisting_protected_drift':row['preexisting_protected_drift'],
        'frozen_trees':{name:{k:v for k,v in value.items() if k!='files'} for name,value in frozen.items()},
        'external_validation_root':str(external),'tests_started_before_snapshot':False},ensure_ascii=False))


if __name__=='__main__':main()
