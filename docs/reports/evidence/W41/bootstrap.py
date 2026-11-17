"""Record W41's original bytes before regression, preflight or evidence slimming."""
from datetime import datetime,timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).resolve().parent


def git(*args):return subprocess.check_output(['git','-c','core.autocrlf=false','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()


def main():
    if (BASE/'start.json').exists():raise ValueError('initial W41 snapshot must not be replaced')
    spec=importlib.util.spec_from_file_location('w40_initial',ROOT/'docs/reports/evidence/W40/bootstrap.py')
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    old=json.loads((ROOT/'docs/reports/evidence/W40/start.json').read_text('utf-8'))
    protected={n:helper.digest(ROOT/n) for n in old['protected_W34c']}
    frozen={n:helper.tree(ROOT/n) for n in old['frozen_trees']}
    corpus_files=('docs/reports/evidence/W40/corpus_alignment.json','docs/reports/evidence/W40/corpus/inventory.json','docs/reports/evidence/W40/corpus/final/inventory.json')
    noncorpus={p.relative_to(ROOT).as_posix():helper.digest(p) for p in (ROOT/'docs/reports/evidence/W40').rglob('*') if p.is_file() and not p.relative_to(ROOT).as_posix().startswith('docs/reports/evidence/W40/corpus')}
    external=Path(tempfile.mkdtemp(prefix='codex-w41-'))
    row={'recorded_utc':datetime.now(timezone.utc).isoformat(),'head':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),
        'status':git('status','--short').splitlines(),'external_root':str(external),'tests_started_before_snapshot':False,
        'protected_W34c':old['protected_W34c'],'protected_expected_inherited_W36':old['protected_expected_inherited_W36'],
        'protected_at_start':protected,'frozen_files':{n:helper.digest(ROOT/n) for n in old['frozen_files']},'frozen_trees':frozen,
        'source_files':{p.relative_to(ROOT).as_posix():helper.digest(p) for p in (ROOT/'src').rglob('*') if p.is_file() and '__pycache__' not in p.parts},
        'W40_noncorpus_files':noncorpus,'corpus_files_before':{n:{'bytes':(ROOT/n).stat().st_size,'sha256':helper.digest(ROOT/n)} for n in corpus_files},
        'readonly_docs':{n:helper.digest(ROOT/n) for n in ('README.md','docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md','docs/plans/毕设-W41-Codex-开工指令-2026-11-17.md')},
        'count_objects_before_human':git('count-objects','-vH'),'count_objects_before_numeric':git('count-objects','-v'),
        'original_env_read':False,'external_requests':0,'provider_response_calls':0,'actual_model':None}
    for p in (BASE/'start.json',external/'origin.json'):
        p.write_text(json.dumps(row if p.parent==BASE else {'original_root':str(ROOT),'evidence':str(BASE),'head':row['head']},ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'head':row['head'],'protected_count':len(protected),'external_root':str(external),
        'inherited_reference_differences':[n for n,v in protected.items() if v!=row['protected_expected_inherited_W36'][n]],
        'count_objects_before':row['count_objects_before_human']},ensure_ascii=False))


if __name__=='__main__':main()
