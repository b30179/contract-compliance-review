"""Bind W40's allowed artifacts to raw working bytes and Git staged blobs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).resolve().parent
REPORT=ROOT/'docs/reports/W40_report.md'
APPENDIX=ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md'


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def git(*args):return subprocess.check_output(['git','-c','core.autocrlf=false','-c','core.quotePath=false',*args],cwd=ROOT)
def save(name,value):(BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def paths():
    primary=[ROOT/'README.md',REPORT,APPENDIX,ROOT/'docs/plans/毕设-W15-Codex-开工指令-2026-11-07.md']
    primary += [ROOT/n for n in ('src/api/account.py','src/ui/app.py','src/ui/workspace.py','src/rag/index.py')]
    primary+=list((ROOT/'scripts').glob('w40_*.py'))+list((ROOT/'tests').glob('test_w40_*.py'))
    return sorted(set(primary+[p for p in BASE.rglob('*') if p.is_file() and p.name!='final_manifest.json']))


def prepare():
    start=json.loads((BASE/'start.json').read_text('utf-8'));failures=[]
    for document in (ROOT/'README.md',APPENDIX,REPORT):
        text=document.read_text('utf-8')
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)',text):
            if re.match(r'https?://|#|/',target):continue
            if not (document.parent/target.split('#',1)[0]).exists():failures.append({'file':document.relative_to(ROOT).as_posix(),'target':target})
    original=git('show',start['head']+':README.md').decode('utf-8')
    skeleton=re.findall(r'^#{1,2} .+$',original,re.M)==re.findall(r'^#{1,2} .+$',(ROOT/'README.md').read_text('utf-8'),re.M)
    counts={'appendix':len(re.findall(r'^## ',APPENDIX.read_text('utf-8'),re.M)),'report':len(re.findall(r'^## ',REPORT.read_text('utf-8'),re.M))}
    assert not failures and skeleton and counts=={'appendix':8,'report':12}
    binding=json.loads((BASE/'validation_source_binding.json').read_text('utf-8'))
    assert binding['four_changed_sources_byte_exact'] and all(binding[n]['all_python_AST_equal'] for n in ('before','after'))
    # Never inspect .env. Supervised child environments were scrubbed and copied
    # projects do not include it. Scan only the explicitly delivered text files.
    hits=[];pattern=re.compile(r'\bsk-[A-Za-z0-9_-]{18,}|root/[0-9]+')
    for path in paths():
        if path.suffix=='.png':continue
        if pattern.search(path.read_text('utf-8',errors='replace')):hits.append(path.relative_to(ROOT).as_posix())
    assert not hits,'sensitive pattern found; only paths may be reported: '+repr(hits)
    save('doc_validation.json',{'broken_links':failures,'README_heading_skeleton_retained':skeleton,'section_counts':counts,
        'bytes':{p.relative_to(ROOT).as_posix():p.stat().st_size for p in (ROOT/'README.md',APPENDIX,REPORT)},
        'secret_pattern_hits':hits,'actual_env_values_read':False,'four_changed_sources_byte_exact':True,
        'note':'Existing archived source CRLF differences are disclosed separately; original frozen bytes are never normalized.'})
    entries={p.relative_to(ROOT).as_posix():{'bytes':p.stat().st_size,'sha256':digest(p),'line':None if p.suffix=='.png' else 1} for p in paths()}
    manifest={'baseline_head':start['head'],'hash_method':'raw file bytes, SHA-256; no newline conversion',
        'self_excluded':'docs/reports/evidence/W40/final_manifest.json','files':entries,'file_count':len(entries),
        'total_bytes':sum(v['bytes'] for v in entries.values())}
    save('final_manifest.json',manifest)
    print(json.dumps({'files':manifest['file_count'],'bytes':manifest['total_bytes'],'broken_links':failures,'secret_pattern_hits':hits,'heading_skeleton_retained':skeleton}))


def staged(write):
    manifest=json.loads((BASE/'final_manifest.json').read_text('utf-8'));expected=set(manifest['files'])|{'docs/reports/evidence/W40/final_manifest.json'}
    actual=set(filter(None,git('diff','--cached','--name-only','-z').decode('utf-8').split('\0')))
    assert actual==expected,{'missing':sorted(expected-actual),'unexpected':sorted(actual-expected)}
    errors=[]
    for name in sorted(expected):
        raw=git('show',':'+name);working=(ROOT/name).read_bytes()
        if raw!=working:errors.append({'path':name,'reason':'staged bytes differ from working bytes'})
        if name in manifest['files'] and sha256(raw).hexdigest()!=manifest['files'][name]['sha256']:
            errors.append({'path':name,'reason':'staged bytes differ from manifest SHA'})
    assert not errors,errors
    check=subprocess.run(['git','-c','core.autocrlf=false','diff','--cached','--check'],cwd=ROOT,capture_output=True)
    if check.returncode:
        (BASE/'staged_whitespace_failure.txt').write_bytes(check.stdout+check.stderr)
        raise ValueError('staged whitespace check failed; see W40/staged_whitespace_failure.txt')
    row={'staged_files_checked':len(expected),'all_staged_blobs_equal_working_bytes':True,'all_manifest_hashes_match':True,
        'unexpected_staged_paths':sorted(actual-expected),'errors':errors,'git_diff_cached_check_exit_code':0,
        'scope':'exact staged paths, including preserved raw stdout and PNG bytes; no user-owned untracked inputs',
        'phase':'initial staged check; this receipt is subsequently added, manifest regenerated, and --no-write check repeated'}
    if write:save('staged_verification.json',row)
    print(json.dumps(row,ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['prepare','staged']);parser.add_argument('--no-write',action='store_true');args=parser.parse_args()
    prepare() if args.action=='prepare' else staged(not args.no_write)


if __name__=='__main__':main()
