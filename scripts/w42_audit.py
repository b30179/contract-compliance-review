"""Audit the complete original protection membership without hashing local artifacts."""
from __future__ import annotations
import ast
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_protection import digest,tree,partition,evaluate
BASE=ROOT/'docs/reports/evidence/W42'
APPENDIX='docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md'


def git(*args):
    return subprocess.check_output(['git','-c','core.quotePath=false','-c','core.autocrlf=false',*args],cwd=ROOT).decode('utf-8').strip()


def allowed(name):
    return (name in {'README.md',APPENDIX,'docs/reports/W42_report.md'}
        or name.startswith(('docs/reports/evidence/W42/','docs/plans/w42/'))
        or re.fullmatch(r'(scripts/w42_|tests/test_w42_)[^/]+\.py',name) is not None)


def source_contracts():
    rows=[]
    for name in ('src/rag/index.py','src/services/index_worker.py','src/services/review.py'):
        parsed=ast.parse((ROOT/name).read_text('utf-8'))
        for node in ast.walk(parsed):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='build_index':
                value=next((v for v in node.keywords if v.arg=='max_documents'),None)
                rows.append({'path':name,'call_line':node.lineno,'explicit_argument_line':value.lineno if value else None,
                    'max_documents':value.value.value if value and isinstance(value.value,ast.Constant) else None})
            if isinstance(node,ast.FunctionDef) and node.name=='build_index':
                limit=next(v for a,v in zip(node.args.kwonlyargs,node.args.kw_defaults) if a.arg=='max_documents')
                default={'path':name,'line':limit.lineno,'max_documents':limit.value}
    return {'default':default,'explicit_call_sites':sorted(rows,key=lambda r:(r['path'],r['call_line']))}


def main():
    start=json.loads((BASE/'start.json').read_text('utf-8'))
    tracked,local=partition(ROOT,start['original_members'])
    result=evaluate(ROOT,start['original_members'],start['tracked_expected_approved_W41'],start['local_before'])
    result['tracking_partition_unchanged']=tracked==start['tracked_members'] and local==start['local_members']
    result['original_archived_literal']=deepcopy(start['original_archived_literal'])
    result['historical_W41_policy']=deepcopy(start['historical_W41_policy'])
    result['inherited_authorized_modified']=deepcopy(start['inherited_authorized_modified'])
    result['authorized_modified_this_round']=[]
    result['historical_literal_recomputed']=False
    result['historical_literal_note']='W41原字面与238/239未通过原样保留；不再读取76份本地产物内容来重算旧SHA。即使沿用旧字面，两个已批准源码例外仍不等于W34c原始字节，原判定依然为红。'
    old=json.loads((ROOT/'docs/reports/evidence/W41/boundaries.json').read_text('utf-8'))
    result['original_archived_literal_unchanged']=result['original_archived_literal']==old['original_archived_literal']
    result['W41_local_drift_history']=deepcopy(old['unresolved_protected_differences'])
    frozen={}
    for name,row in start['frozen_files'].items():
        sha=digest(ROOT/name);blob=git('hash-object','--no-filters','--',name)
        frozen[name]={'expected_sha256':row['sha256'],'observed_sha256':sha,'expected_git_blob':row['git_blob'],
            'observed_git_blob':blob,'raw_sha_match':sha==row['sha256'],'git_blob_match':blob==row['git_blob']}
    result['frozen_files']=frozen
    result['frozen_trees']={}
    for name,before in start['frozen_trees'].items():
        after=tree(ROOT/name)
        result['frozen_trees'][name]={'expected':before['sha256'],'observed':after['sha256'],'file_count':after['file_count'],
            'match':after['sha256']==before['sha256'] and after['file_count']==before['file_count']}
    result['frozen_all_match']=all(r['raw_sha_match'] and r['git_blob_match'] for r in frozen.values()) and all(r['match'] for r in result['frozen_trees'].values())
    actual_sources={p.relative_to(ROOT).as_posix():digest(p) for p in (ROOT/'src').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    result['source_changes']=[n for n in sorted(set(actual_sources)|set(start['source_files'])) if actual_sources.get(n)!=start['source_files'].get(n)]
    result['readonly_report_changes']=[n for n,v in start['readonly_reports'].items() if digest(ROOT/n)!=v]
    result['task_unchanged']=digest(ROOT/'docs/plans/毕设-W42-Codex-开工指令-2026-11-17.md')==start['task_sha256']
    status=git('status','--short').splitlines()
    prior=[x[3:] for x in start['status'] if x.startswith('?? ') and not allowed(x[3:])]
    changed=set(filter(None,git('diff','--name-only',start['head']).splitlines()))|{x[3:] for x in status if x.startswith('?? ')}
    preserved=sorted(n for n in changed if any(n==p or n.startswith(p.rstrip('/')+'/') for p in prior))
    head=git('rev-parse','HEAD');committed=set(filter(None,git('diff','--name-only',start['head'],'HEAD').splitlines()))
    working=set(filter(None,git('diff','--name-only','HEAD').splitlines()))
    independent=sorted(n for n in committed if n not in working and not allowed(n))
    owned=sorted(changed-set(preserved)-set(independent))
    result.update(baseline_head=start['head'],validation_head=head,branch=git('branch','--show-current'),
        raw_changed_paths=sorted(changed),owned_paths=owned,preserved_preexisting_untracked=preserved,
        original_user_untracked_count=len(prior),all_preexisting_user_paths_present=all((ROOT/n).exists() for n in prior),
        independent_committed_changes=independent,unauthorized_paths=[n for n in owned if not allowed(n)],
        forbidden_additions=[n for n in owned if n.startswith(('src/','data/','.runtime/','.github/'))],
        source_contracts=source_contracts(),refs_before=start['refs_before'],refs_after=git('show-ref','--head'))
    result['refs_unchanged_during_validation']=result['refs_after']==result['refs_before']
    result['approved_G3_policy_passed']=bool(result['tracked_byte_gate_passed'] and result['tracking_partition_unchanged']
        and result['original_archived_literal_unchanged'] and result['frozen_all_match']
        and not result['source_changes'] and not result['readonly_report_changes'] and result['task_unchanged']
        and not result['unresolved_local_artifact_differences'])
    # Preserve failed observations rather than silently updating any baseline.
    (BASE/'boundaries.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:result[k] for k in ('tracked_protected_count','unchanged_match_count','local_artifacts_count',
        'local_artifacts_total_bytes','unresolved_local_artifact_differences','approved_G3_policy_passed','frozen_all_match',
        'unauthorized_paths','forbidden_additions','preserved_preexisting_untracked','refs_unchanged_during_validation')},ensure_ascii=False))
    return 0 if result['frozen_all_match'] and result['approved_G3_policy_passed'] and not result['unauthorized_paths'] else 1


if __name__=='__main__':raise SystemExit(main())
