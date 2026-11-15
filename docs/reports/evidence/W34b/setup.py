"""W34b start snapshot. Old W34/W35 evidence remains strictly read-only."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w33_runner as util

BASE=Path(__file__).resolve().parent

def main():
    if (BASE/'start.json').exists():
        raise ValueError('W34b already initialized')
    protected=util.read(ROOT/'docs/reports/evidence/W33/final_validation/boundaries.json')['protected_after']
    actual={name:util.digest(ROOT/name) for name in protected}
    if actual!=protected:
        raise ValueError('W33 protected_after drift before W34b')
    frozen={}
    folders=['src','tests','.runtime/w29/narrow-20261111-r5','.runtime/w34',
        'data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main',
        *('docs/reports/evidence/W'+str(n) for n in range(28,36))]
    for folder in folders:
        for p in sorted((ROOT/folder).rglob('*')):
            if p.is_file():
                frozen[p.relative_to(ROOT).as_posix()]=util.digest(p)
    for p in (ROOT/'scripts').glob('*.py'):
        frozen[p.relative_to(ROOT).as_posix()]=util.digest(p)
    for name in ('README.md','data/README.md','docs/runtime.md','.env','requirements.txt','.gitattributes',
                 'docs/reports/W32_report.md','docs/reports/W33_report.md','docs/reports/W34_report.md','docs/reports/W35_report.md'):
        if (ROOT/name).is_file():
            frozen[name]=util.digest(ROOT/name)
    code=(ROOT/'docs/reports/evidence/W35/runner.py').read_text(encoding='utf-8')
    (BASE/'runner.py').write_text(code.replace('W35','W34b').replace('w35','w34b'),encoding='utf-8',newline='\n')
    (BASE/'.gitattributes').write_text('** -text -whitespace\n',encoding='utf-8',newline='\n')
    guard=BASE/'network_bootstrap';guard.mkdir()
    code=(ROOT/'docs/reports/evidence/W35/network_bootstrap/sitecustomize.py').read_text(encoding='utf-8')
    (guard/'sitecustomize.py').write_text(code.replace('W35','W34b').replace('w35','w34b'),encoding='utf-8',newline='\n')
    util.save(BASE/'start.json',{'head':util.git('rev-parse','HEAD'),'branch':util.git('branch','--show-current'),
        'status':util.git('-c','core.quotePath=false','status','--short').splitlines(),
        'instruction_sha256':util.digest(ROOT/'docs/plans/毕设-W34b-Codex-开工指令-2026-11-15.md'),
        'protected_baseline':'W33/final_validation/boundaries.json#protected_after',
        'protected':protected,'frozen':frozen,'frozen_folders':folders,
        'authorized_exception':'src/rag/ranking.py only; W34b task §0.7 and §10; additive hook only',
        'memory':util.available_memory(),'nohup':util.find_nohup(),'python':sys.version,
        'external_requests':0,'provider_response_calls':0,'actual_model':None,'human_reviewed':0})
    print(json.dumps({'protected':len(protected),'frozen':len(frozen),'memory':util.available_memory(),
        'nohup':util.find_nohup(),'ranking_before':protected['src/rag/ranking.py']},ensure_ascii=False))

if __name__=='__main__':
    main()
