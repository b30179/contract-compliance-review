"""Capture W42 approved source bytes and local metadata before any tests/builds."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts.w42_protection import digest,tree,partition,observe_local
BASE=Path(__file__).resolve().parent


def git(*args):return subprocess.check_output(['git','-c','core.quotePath=false','-c','core.autocrlf=false',*args],cwd=ROOT).decode('utf-8').strip()


def main():
    if (BASE/'start.json').exists():raise ValueError('do not replace the initial W42 snapshot')
    old=json.loads((ROOT/'docs/reports/evidence/W41/boundaries.json').read_text('utf-8'))
    original=json.loads((ROOT/'docs/reports/evidence/W34c/boundaries.json').read_text('utf-8'))['protected_after']
    tracked,local=partition(ROOT,original)
    # Use the approved W41 after-values, including its two authorized changes.
    expected={n:old['protected_after'][n] for n in tracked}
    actual={n:digest(ROOT/n) for n in tracked}
    if expected!=actual:raise ValueError('tracked protected bytes differ before W42; stop instead of updating baseline')
    files=('src/services/direction.py','scripts/w32_direction_bench.py','scripts/w32_direction_cache.py',
        'scripts/w37_direction_human_eval.py','tests/test_w37_direction_human_eval.py','src/agents/report_generator.py',
        'scripts/w40_audit.py','scripts/w40_corpus_alignment.py','scripts/w40_index_guard_probe.py','scripts/w40_prepare_validation.py',
        'scripts/w40_write_docs.py','scripts/w40_write_report.py','tests/test_w40_index_guard.py',
        'docs/reports/evidence/W41/boundaries.py','docs/reports/evidence/W41/runner.py')
    folders=('W32','W33','W34c','W35','W36','W37','W40','W41')
    trees={f'docs/reports/evidence/{n}':tree(ROOT/'docs/reports/evidence'/n) for n in folders}
    trees['docs/reports/evidence/W32/cache_replay']=tree(ROOT/'docs/reports/evidence/W32/cache_replay')
    external=Path(tempfile.mkdtemp(prefix='codex-w42-'))
    row={'recorded_utc':datetime.now(timezone.utc).isoformat(),'client_date':'2026-11-18','head':git('rev-parse','HEAD'),
        'branch':git('branch','--show-current'),'status':git('status','--short').splitlines(),'external_root':str(external),
        'tests_started_before_snapshot':False,'original_members':sorted(original),'tracked_members':tracked,'local_members':local,
        'tracked_expected_approved_W41':expected,'tracked_at_start':actual,'local_before':{n:observe_local(ROOT,n) for n in local},
        'original_archived_literal':old['original_archived_literal'],'inherited_authorized_modified':old['authorized_modified'],
        'historical_W41_policy':{k:old[k] for k in ('protected_member_count','unchanged_match_count','unchanged_check_count','approved_G3_policy_passed')},
        'historical_W34c_reference':original,'frozen_files':{n:{'sha256':digest(ROOT/n),'git_blob':git('rev-parse','HEAD:'+n)} for n in files},
        'frozen_trees':trees,'source_files':{p.relative_to(ROOT).as_posix():digest(p) for p in (ROOT/'src').rglob('*') if p.is_file() and '__pycache__' not in p.parts},
        'readonly_reports':{p.relative_to(ROOT).as_posix():digest(p) for p in (ROOT/'docs/reports').glob('*.md')},
        'task_sha256':digest(ROOT/'docs/plans/毕设-W42-Codex-开工指令-2026-11-17.md'),
        'documents_before':{n:{'sha256':digest(ROOT/n),'bytes':(ROOT/n).stat().st_size} for n in ('README.md','docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md')},
        'refs_before':git('show-ref','--head'),'count_objects_before':git('count-objects','-vH'),
        'original_env_read':False,'external_requests':0,'provider_response_calls':0,'actual_model':None}
    (BASE/'start.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'head':row['head'],'tracked_protected':len(tracked),'local_artifacts':len(local),
        'local_bytes':sum(r['bytes'] or 0 for r in row['local_before'].values()),'external_root':str(external)},ensure_ascii=False))


if __name__=='__main__':main()
