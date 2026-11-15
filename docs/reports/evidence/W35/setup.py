"""Freeze W35 inputs without modifying any old corpus, source or receipt."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w33_runner as util

BASE=Path(__file__).resolve().parent

def main():
    if (BASE/'start.json').exists():
        raise ValueError('W35 already initialized')
    protected=util.read(ROOT/'docs/reports/evidence/W33/final_validation/boundaries.json')['protected_after']
    actual={name:util.digest(ROOT/name) for name in protected}
    if actual!=protected:
        raise ValueError('W33 protected_after drift before W35')
    frozen={}
    folders=['src','tests','.runtime/w29/narrow-20261111-r5','.runtime/w34',
             'data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main',
             *('docs/reports/evidence/W'+str(n) for n in range(28,35))]
    for folder in folders:
        for p in sorted((ROOT/folder).rglob('*')):
            if p.is_file():
                frozen[p.relative_to(ROOT).as_posix()]=util.digest(p)
    for p in (ROOT/'scripts').glob('*.py'):
        frozen[p.relative_to(ROOT).as_posix()]=util.digest(p)
    for p in (ROOT/'data/processed').glob('ccl*'):
        if p.is_file():
            frozen[p.relative_to(ROOT).as_posix()]=util.digest(p)
    for name in ('README.md','docs/runtime.md','.env','requirements.txt','.gitattributes',
                 'docs/reports/W31_report.md','docs/reports/W32_report.md','docs/reports/W33_report.md','docs/reports/W34_report.md'):
        p=ROOT/name
        if p.is_file():
            frozen[name]=util.digest(p)
    code=(ROOT/'docs/reports/evidence/W34/runner.py').read_text(encoding='utf-8')
    (BASE/'runner.py').write_text(code.replace('W34','W35').replace('w34','w35'),encoding='utf-8',newline='\n')
    (BASE/'.gitattributes').write_text('** -text -whitespace\n',encoding='utf-8',newline='\n')
    guard=BASE/'network_bootstrap'
    guard.mkdir()
    original=ROOT/'docs/reports/evidence/W34/network_bootstrap/sitecustomize.py'
    (guard/'sitecustomize.py').write_text(original.read_text(encoding='utf-8').replace('W34','W35').replace('w34','w35'),encoding='utf-8',newline='\n')
    util.save(BASE/'start.json',{'head':util.git('rev-parse','HEAD'),'branch':util.git('branch','--show-current'),
        'status':util.git('-c','core.quotePath=false','status','--short').splitlines(),
        'instruction_sha256':util.digest(ROOT/'docs/plans/毕设-W35-Codex-开工指令-2026-11-15.md'),
        'protected_baseline':'W33/final_validation/boundaries.json#protected_after',
        'protected':protected,'frozen':frozen,'frozen_folders':folders,
        'data_readme_before_sha256':util.digest(ROOT/'data/README.md'),
        'data_readme_is_protected':'data/README.md' in protected,
        'memory':util.available_memory(),'nohup':util.find_nohup(),'python':sys.version,
        'external_requests':0,'provider_response_calls':0,'actual_model':None,'human_reviewed':0})
    print(json.dumps({'protected':len(protected),'frozen':len(frozen),'memory':util.available_memory(),
                      'data_readme_is_protected':'data/README.md' in protected,'nohup':util.find_nohup()},ensure_ascii=False))

if __name__=='__main__':
    main()
