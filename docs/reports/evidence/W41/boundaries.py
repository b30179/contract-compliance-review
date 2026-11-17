"""W41 owner-authorized exceptions; archived raw G3 failures are never erased."""
import ast
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).resolve().parent
SOURCES={'src/rag/index.py','src/services/review.py','src/services/index_worker.py'}


def git(*args):return subprocess.check_output(['git','-c','core.quotePath=false','-c','core.autocrlf=false',*args],cwd=ROOT).decode('utf-8').strip()
def allowed(name):
    return (name in SOURCES|{'docs/reports/W41_report.md','docs/reports/evidence/W40/corpus_alignment.json'}
        or name.startswith(('docs/reports/evidence/W41/','docs/reports/evidence/W40/corpus/'))
        or re.fullmatch(r'(scripts/w40_|tests/test_w40_)[^/]+\.py',name) is not None)


class NormalizeRequestedChanges(ast.NodeTransformer):
    def visit_FunctionDef(self,node):
        self.generic_visit(node)
        if node.name=='build_index':
            for i,arg in enumerate(node.args.kwonlyargs):
                if arg.arg=='max_documents':
                    assert node.args.kw_defaults[i].value==25000
                    node.args.kw_defaults[i]=ast.Constant(value=20000)
        return node
    def visit_Call(self,node):
        self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='build_index':
            node.keywords=[k for k in node.keywords if not (k.arg=='max_documents' and isinstance(k.value,ast.Constant) and k.value.value==25000)]
        return node


def main():
    spec=importlib.util.spec_from_file_location('frozen_byte_helpers',ROOT/'docs/reports/evidence/W40/bootstrap.py');helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    start=json.loads((BASE/'start.json').read_text('utf-8'));old=json.loads((ROOT/'docs/reports/evidence/W40/start.json').read_text('utf-8'))
    reference=start['protected_W34c'];inherited=start['protected_expected_inherited_W36'];current={n:helper.digest(ROOT/n) for n in reference}
    index='src/rag/index.py';report='src/agents/report_generator.py'
    authorized={report:{'before_sha256':reference[report],'after_sha256':current[report],'approved_sha256':inherited[report],
        'authorization':'W36 approval inherited by W41 §3.1','modified_in_W41':current[report]!=start['protected_at_start'][report]},
        index:{'before_sha256':reference[index],'W41_start_sha256':start['protected_at_start'][index],'after_sha256':current[index],
        'authorization':'W41 §2 and §3.1; default 25,000 and explicit caller policy','modified_in_W41':current[index]!=start['protected_at_start'][index]}}
    unchanged={n:{'expected':inherited[n],'observed':v,'match':v==inherited[n]} for n,v in current.items() if n!=index}
    unresolved=[{'path':n,**r,'at_W41_start':start['protected_at_start'][n],'changed_in_W41':r['observed']!=start['protected_at_start'][n]} for n,r in unchanged.items() if not r['match']]
    raw=[{'path':n,'expected':reference[n],'observed':v} for n,v in current.items() if v!=reference[n]]
    frozen={n:{'expected':old['frozen_files'][n],'observed':helper.digest(ROOT/n)} for n in old['frozen_files']}
    for r in frozen.values():r['match']=r['expected']==r['observed']
    trees={n:helper.tree(ROOT/n) for n in start['frozen_trees']}
    tree_checks={n:{'expected':old['frozen_trees'][n]['sha256'],'observed':r['sha256'],'file_count':r['file_count'],
        'match':r['sha256']==old['frozen_trees'][n]['sha256']} for n,r in trees.items()}
    contracts=[];normalized={}
    for name in SOURCES:
        before=subprocess.check_output(['git','show',start['head']+':'+name],cwd=ROOT).decode('utf-8')
        after=(ROOT/name).read_text('utf-8');parsed=ast.parse(after)
        for call in ast.walk(parsed):
            if isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='build_index':
                limit=next((k for k in call.keywords if k.arg=='max_documents'),None)
                contracts.append({'path':name,'call_line':call.lineno,'explicit_argument_line':limit.lineno if limit else None,
                    'max_documents':limit.value.value if limit and isinstance(limit.value,ast.Constant) else None})
        normalized[name]=ast.dump(ast.parse(before),include_attributes=False)==ast.dump(NormalizeRequestedChanges().visit(parsed),include_attributes=False)
    all_sources={p.relative_to(ROOT).as_posix():helper.digest(p) for p in (ROOT/'src').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    source_changes=[n for n in set(start['source_files'])|set(all_sources) if start['source_files'].get(n)!=all_sources.get(n)]
    status=git('status','--short').splitlines();prior=[x[3:] for x in start['status'] if x.startswith('?? ') and not allowed(x[3:])]
    changed=set(filter(None,git('diff','--name-only',start['head']).splitlines()))|{x[3:] for x in status if x.startswith('?? ')}
    preserved=sorted(n for n in changed if any(n==p or n.startswith(p.rstrip('/')+'/') for p in prior))
    # Independent owner commits may advance HEAD while the external tests run.
    # Preserve their paths, retain the raw global delta, and exclude only paths
    # proven committed with no additional worktree/index change.
    head=git('rev-parse','HEAD');committed=set(filter(None,git('diff','--name-only',start['head'],'HEAD').splitlines()))
    working=set(filter(None,git('diff','--name-only','HEAD').splitlines()))
    external=sorted(n for n in committed if n not in working and not allowed(n))
    owned=sorted(changed-set(preserved)-set(external));unauthorized=sorted(n for n in owned if not allowed(n))
    forbidden=sorted(n for n in owned if n.startswith(('data/','.runtime/','src/agents/','src/version_diff/','.github/','docs/plans/')))
    noncorpus=[n for n,v in start['W40_noncorpus_files'].items() if not (ROOT/n).is_file() or helper.digest(ROOT/n)!=v]
    doc_checks={n:helper.digest(ROOT/n)==v for n,v in start['readonly_docs'].items()}
    unchanged_count=sum(r['match'] for r in unchanged.values())
    policy=unchanged_count==239 and len(authorized)==2 and current[report]==inherited[report] and all(normalized.values()) and all(r['match'] for r in frozen.values()) and all(r['match'] for r in tree_checks.values())
    row={'protected_members':sorted(reference),'protected_member_count':len(reference),'protected_members_unchanged':set(reference)==set(current),
        'protected_after':current,'authorized_modified':authorized,'inherited_authorized_modified':[report],
        'unchanged_checks':unchanged,'unchanged_check_count':len(unchanged),'unchanged_match_count':unchanged_count,
        'unchanged_denominator_note':'239 excludes newly approved index only; report_generator uses the inherited approved W36 hash, stays unchanged this round, and remains listed as an inherited exception.',
        'unresolved_protected_differences':unresolved,'original_archived_literal':{'statement':'原字面未通过','passed':not raw,'differences':raw},
        'approved_G3_policy_passed':policy,'frozen_files':frozen,'frozen_trees':tree_checks,
        'production_calls':sorted(contracts,key=lambda r:(r['path'],r['call_line'])),'only_requested_source_AST_changes':normalized,
        'source_changed':sorted(source_changes),'unauthorized_source_changes':sorted(set(source_changes)-SOURCES),
        'changed_paths':owned,'unauthorized_paths':unauthorized,'forbidden_additions':forbidden,
        'global_changed_paths':sorted(changed),'raw_global_outside_scope_paths':sorted(n for n in changed-set(preserved) if not allowed(n)),
        'independent_committed_changes':{'initial_head':start['head'],'observed_head':head,'paths':external,
            'commits':git('log','--format=%H %s',start['head']+'..HEAD').splitlines(),
            'worktree_matches_HEAD_for_excluded_paths':all(n not in working for n in external)},
        'preserved_preexisting_untracked':preserved,'W40_noncorpus_changed':noncorpus,'readonly_documents_match':doc_checks,
        'status_before_commit':status,'branch':git('branch','--show-current')}
    (BASE/'boundaries.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'approved_G3_policy_passed':policy,'unchanged_matches':unchanged_count,'unchanged_denominator':len(unchanged),
        'authorized_exceptions':len(authorized),'unresolved_paths':[r['path'] for r in unresolved],'original_archived_literal':'原字面未通过',
        'source_AST_scope':normalized,'unauthorized_paths':unauthorized,'forbidden_additions':forbidden},ensure_ascii=False))


if __name__=='__main__':main()
