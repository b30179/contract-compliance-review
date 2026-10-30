"""Focused W7 invariants; never enumerates a protected index directory."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
BASE='50e838d'


def git(*args):
    return subprocess.check_output(['git','-c','core.quotepath=false',*args],cwd=ROOT).decode('utf-8')


def test_names(source):
    return sorted(node.name for node in ast.walk(ast.parse(source))
                  if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);args=parser.parse_args()
    if not re.fullmatch('[a-zA-Z0-9-]+',args.label):parser.error('Invalid label')
    target=ROOT/'docs/reports/evidence/W7'/('static-'+args.label+'.json')
    if target.exists():parser.error('Evidence exists; no overwrite')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    checks=[]
    def check(name,ok,**details):checks.append({'name':name,'pass':bool(ok),**details})
    manifest=json.loads((ROOT/'.runtime/w7-c1/protected.json').read_text(encoding='utf-8'))['files']
    changed=[]
    for relative,expected in manifest.items():
        path=(ROOT/relative).resolve()
        if not path.is_relative_to(ROOT):raise ValueError('Protected manifest outside checkout')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected['sha256']:changed.append(relative)
    check('protected_file_hashes',not changed,count=len(manifest),changed_or_missing=changed)
    for relative in ('src/ui/app.py','tests/test_w3_app.py','docs/reports/W3_report.md',
                     'docs/reports/W5_gold_standard_candidates.csv'):
        check('frozen '+relative,git('hash-object','--',relative).strip()==git('rev-parse',BASE+':'+relative).strip())
    original_tests=git('ls-tree','-r','--name-only',BASE,'tests').splitlines()
    missing=[]
    for relative in original_tests:
        if not Path(relative).name.startswith('test_') or not relative.endswith('.py'):continue
        path=ROOT/relative
        if not path.is_file() or test_names(path.read_text(encoding='utf-8'))!=test_names(git('show',BASE+':'+relative)):missing.append(relative)
    check('all_original_test_names_retained',not missing,changed=missing)
    old_doc=git('show',BASE+':tests/test_documents.py')
    check('only_authorized_old_test_assertion_change',
          (ROOT/'tests/test_documents.py').read_text(encoding='utf-8')==old_doc.replace('W2 不做 OCR','OCR 兜底'))
    ui=(ROOT/'src/ui/workspace.py').read_text(encoding='utf-8')
    def dashboard(source):
        return ast.dump(next(node for node in ast.walk(ast.parse(source))
            if isinstance(node,ast.FunctionDef) and node.name=='load_dashboard'),include_attributes=False)
    check('load_dashboard_callback_unchanged',dashboard(ui)==dashboard(git('show',BASE+':src/ui/workspace.py')))
    check('two_other_grid_rows_retained',ui.count('gr.Row(elem_classes="od-grid-2")')==2)
    css=(ROOT/'docs/design/components/styles.css').read_text(encoding='utf-8')
    old_css=git('show',BASE+':docs/design/components/styles.css')
    root=lambda value:re.search(r':root\s*\{[^}]+\}',value).group()
    check('root_design_tokens_unchanged',root(css)==root(old_css),sha256=hashlib.sha256(root(css).encode()).hexdigest())
    old_cells=next(line for line in old_css.splitlines() if line.startswith('.data-table th, .data-table td {'))
    check('exact_two_authorized_css_edits',css==old_css.replace(
        '.data-table { width: 100%;', '.data-table { width: 100%; min-width: 640px;').replace(
        old_cells,old_cells.replace('overflow-wrap: anywhere;','overflow-wrap: break-word; word-break: normal;')))
    requirement=(ROOT/'requirements.txt').read_text(encoding='utf-8')
    check('paddle_is_optional',not any(line.lower().startswith(('paddle','pymupdf')) for line in requirement.splitlines())
        and 'paddlepaddle==3.2.0' in (ROOT/'requirements-ocr.txt').read_text(encoding='utf-8'))
    historical=git('show',BASE+':docs/reports/W5_ocr_dependency.md')
    current=(ROOT/'docs/reports/W5_ocr_dependency.md').read_text(encoding='utf-8')
    check('W5_ocr_history_only_appended',current.startswith(historical) and '## 8.' in current[len(historical):])
    untracked='docs/W4-问题清单-2026-10-28.md'
    check('W4_checklist_still_untracked',untracked in git('ls-files','--others','--exclude-standard').splitlines())
    paths=git('diff','--name-only',BASE).splitlines()
    blocked=('data/indexes/','data/raw/','data/processed/','data/splits/','data/reviews/')
    check('no_immutable_data_git_changes',not any(p.startswith(blocked) for p in paths))
    secret_pattern=re.compile(r'\bsk-(?:api-)?[A-Za-z0-9_-]{16,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')
    check('no_literal_key_in_W7_diff',not secret_pattern.search(git('diff',BASE)))
    check('C2_report_exists',(ROOT/'docs/reports/W7_round1_report.md').is_file())
    value={'baseline':BASE,'checks':checks,'passed':sum(c['pass'] for c in checks),
        'total':len(checks),'all_pass':all(c['pass'] for c in checks),
        'protected_indexes_traversed':False,'external_static_not_run':'w7_reverify.py lines836-842 enumerate laws-chroma'}
    target.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(value,ensure_ascii=True));return 0 if value['all_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
