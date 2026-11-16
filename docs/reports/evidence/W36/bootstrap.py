"""Prepare offline W36 verification and snapshot the current approved baseline."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def prepare():
    for name in ('runner.py',):
        target = BASE/name
        if target.exists():
            raise ValueError('already prepared')
        code = (ROOT/'docs/reports/evidence/W34c'/name).read_text(encoding='utf-8')
        target.write_text(code.replace('W34c','W36').replace('w34c','w36'),encoding='utf-8',newline='\n')
    guard = BASE/'network_bootstrap'
    guard.mkdir()
    code = (ROOT/'docs/reports/evidence/W34c/network_bootstrap/sitecustomize.py').read_text(encoding='utf-8')
    (guard/'sitecustomize.py').write_text(code.replace('W34c','W36').replace('w34c','w36'),encoding='utf-8',newline='\n')
    (BASE/'.gitattributes').write_text('** -text -whitespace\n',encoding='utf-8',newline='\n')
    print('W36 detached runner and network guard prepared; earlier files read only')


def snapshot():
    if (BASE/'start.json').exists():
        raise ValueError('start snapshot already exists')
    protected = gate.json_file(ROOT/'docs/reports/evidence/W34c/boundaries.json')['protected_after']
    observed = {name:gate.digest(ROOT/name) for name in protected}
    if observed!=protected or len(protected)!=240:
        raise ValueError('W34c protected baseline drift')
    folders = ['src','tests','.runtime/w29/narrow-20261111-r5','.runtime/w34',
               'data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main',
               *('docs/reports/evidence/W'+str(n) for n in range(28,36)),
               'docs/reports/evidence/W34b','docs/reports/evidence/W34c']
    frozen = {p.relative_to(ROOT).as_posix():gate.digest(p) for folder in folders
              for p in sorted((ROOT/folder).rglob('*')) if p.is_file()}
    for path in (ROOT/'scripts').glob('*.py'):
        frozen[path.relative_to(ROOT).as_posix()] = gate.digest(path)
    for name in ('README.md','docs/runtime.md','requirements.txt','.env','.gitattributes',
                 'docs/plans/毕设-W36-Codex-开工指令-2026-11-15.md'):
        if (ROOT/name).is_file():
            frozen[name] = gate.digest(ROOT/name)
    from src.agents.compliance_checker import RULES,RISK_SCALE
    def git(*args):
        return subprocess.check_output(['git','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()
    row = {'head':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),
           'status':git('status','--short').splitlines(),'protected_source':'docs/reports/evidence/W34c/boundaries.json::protected_after',
           'protected':protected,'frozen':frozen,'frozen_folders':folders,
           'domain_tier_sha256':gate.digest(ROOT/'src/rag/domain_tier.py'),
           'rules':[{key:rule[key] for key in ('rule_id','pattern','weight','risk_level')} for rule in RULES],
           'risk_scale':RISK_SCALE,'python':sys.version,'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(BASE/'start.json',row)
    print(json.dumps({'head':row['head'],'protected':len(protected),'frozen_files':len(frozen),
                      'rules':len(RULES),'domain_tier_sha256':row['domain_tier_sha256']},ensure_ascii=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','snapshot'))
    args = parser.parse_args()
    prepare() if args.action=='prepare' else snapshot()
