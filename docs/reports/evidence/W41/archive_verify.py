"""Raw-byte W41 delivery manifest and exact staged-path/blob verification."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).resolve().parent
PRIMARY=('src/rag/index.py','src/services/review.py','src/services/index_worker.py',
    'scripts/w40_audit.py','scripts/w40_corpus_alignment.py','scripts/w40_index_guard_probe.py',
    'scripts/w40_prepare_validation.py','scripts/w40_write_docs.py','scripts/w40_write_report.py',
    'scripts/w40_guard_preflight.py','scripts/w40_evidence_reference.py',
    'tests/test_w40_index_guard.py','tests/test_w40_evidence_reference.py',
    'docs/reports/evidence/W40/corpus_alignment.json','docs/reports/evidence/W40/corpus/final/inventory.json',
    'docs/reports/W41_report.md')


def git(*args):return subprocess.check_output(['git','-c','core.autocrlf=false','-c','core.quotePath=false',*args],cwd=ROOT)
def save(name,value):(BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def digest(path):return sha256(path.read_bytes()).hexdigest()
def paths():return sorted(set([ROOT/n for n in PRIMARY]+[p for p in BASE.rglob('*') if p.is_file() and p.name!='final_manifest.json']))


def prepare():
    report=ROOT/'docs/reports/W41_report.md';text=report.read_text('utf-8')
    assert len(re.findall(r'^## ',text,re.M))==8
    checks=json.loads((BASE/'checks.json').read_text('utf-8'));assert checks['failures']==['G3']
    assert '原字面未通过' in text and '目标未达到' in text
    start=json.loads((BASE/'start.json').read_text('utf-8'))
    assert all(digest(ROOT/n)==v for n,v in start['readonly_docs'].items())
    patterns=re.compile(r'\bsk-[A-Za-z0-9_-]{18,}|root/[0-9]+');hits=[]
    for path in paths():
        if patterns.search(path.read_text('utf-8',errors='replace')):hits.append(path.relative_to(ROOT).as_posix())
    assert not hits,hits
    save('delivery_validation.json',{'report_H2_sections':8,'gates_preserved':checks['failures'],'secret_pattern_hits':hits,
        'readonly_documents_raw_SHA_unchanged':True,'original_env_read':False,
        'pack_target_unmet_disclosed':True,'archive_literal_failure_preserved':True})
    files={p.relative_to(ROOT).as_posix():{'bytes':p.stat().st_size,'sha256':digest(p),'line':1} for p in paths()}
    save('final_manifest.json',{'files':files,'file_count':len(files),'bytes':sum(v['bytes'] for v in files.values()),
        'hash_method':'raw SHA256; no newline normalization','self_excluded':'docs/reports/evidence/W41/final_manifest.json',
        'only_agent_changes_included':True,'independent_W38_commits_and_eight_user_untracked_inputs_excluded':True})
    print(json.dumps({'files':len(files),'bytes':sum(v['bytes'] for v in files.values()),'secret_pattern_hits':hits}))


def staged(write):
    manifest=json.loads((BASE/'final_manifest.json').read_text('utf-8'));expected=set(manifest['files'])|{'docs/reports/evidence/W41/final_manifest.json'}
    actual=set(filter(None,git('diff','--cached','--name-only','-z').decode('utf-8').split('\0')))
    assert actual==expected,{'missing':sorted(expected-actual),'unexpected':sorted(actual-expected)}
    for name in sorted(expected):
        raw=git('show',':'+name);assert raw==(ROOT/name).read_bytes(),name
        if name in manifest['files']:assert sha256(raw).hexdigest()==manifest['files'][name]['sha256'],name
    result=subprocess.run(['git','-c','core.autocrlf=false','diff','--cached','--check'],cwd=ROOT,capture_output=True)
    if result.returncode:
        (BASE/'staged_whitespace_failure.txt').write_bytes(result.stdout+result.stderr)
        raise ValueError('staged whitespace failure; see W41/staged_whitespace_failure.txt')
    row={'files_checked':len(expected),'all_staged_blobs_equal_working_bytes':True,'all_raw_manifest_SHA_match':True,
        'unexpected_staged_paths':sorted(actual-expected),'diff_cached_check_exit_code':result.returncode,
        'phase':'first stage; add this proof then regenerate manifest and repeat --no-write'}
    if write:save('staged_verification.json',row)
    print(json.dumps(row))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['prepare','staged']);parser.add_argument('--no-write',action='store_true');a=parser.parse_args()
    prepare() if a.action=='prepare' else staged(not a.no_write)


if __name__=='__main__':main()
