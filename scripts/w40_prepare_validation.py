"""Export a verification copy; all writable test data stays outside the original tree."""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/reports/evidence/W40'


def digest(path):
    result=sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):result.update(chunk)
    return result.hexdigest()


def link_input(link,target):
    result=subprocess.run(['cmd','/d','/c','mklink','/J',str(link),str(target)],capture_output=True)
    if result.returncode:raise ValueError('cannot link read-only verification input')


def copy_raw_inputs(target):
    target.mkdir()
    for item in (ROOT/'data/raw').iterdir():
        if not item.is_dir():shutil.copy2(item,target/item.name)
        elif item.name=='chinese_contracts':
            destination=target/item.name;destination.mkdir()
            for child in item.iterdir():
                if not child.is_dir():shutil.copy2(child,destination/child.name)
                elif child.name in ('beijing-market-contracts','beijing-official-contracts'):
                    shutil.copytree(child,destination/child.name)
                else:link_input(destination/child.name,child)
        else:link_input(target/item.name,item)


def create_project(start,external,project,archive):
    selected=['src','tests','scripts','README.md','requirements.txt','pytest.ini','env.example','start.bat',
              'docs/reports','docs/design','docs/runtime.md','docs/data_schema.md','docs/ocr_runtime.md','data/README.md',
              'docs/plans/w34_s4_domain_rule_20261114.json']
    with archive.open('xb') as stream:
        subprocess.run(['git','archive','--format=tar',start['head'],*selected],cwd=ROOT,stdout=stream,check=True)
    project.mkdir()
    with tarfile.open(archive) as stream:
        for member in stream:
            target=(project/member.name).resolve()
            if not target.is_relative_to(project) or member.issym() or member.islnk():
                raise ValueError('unexpected archive path or link')
            stream.extract(member,project,filter='data')
    # Git blobs may use CRLF while the original checkout used LF. Restore the
    # recorded source bytes in new exports; never normalize protected originals.
    for name,expected in start['source_files'].items():
        path=project/name;payload=path.read_bytes();lf=payload.replace(b'\r\n',b'\n')
        choices=(payload,lf,lf.replace(b'\n',b'\r\n'))
        restored=next((x for x in choices if sha256(x).hexdigest()==expected),None)
        if restored is None:raise ValueError('cannot bind exported source bytes to initial snapshot: '+name)
        if restored!=payload:path.write_bytes(restored)
    data=project/'data'
    (data/'reviews').mkdir(exist_ok=True)
    shutil.copytree(ROOT/'data/processed',data/'processed',ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(ROOT/'data/indexes/laws-chroma',data/'indexes/laws-chroma')
    for name in ('eval','scanned'):
        source=ROOT/'data'/name
        if source.exists():shutil.copytree(source,data/name)
    copy_raw_inputs(data/'raw')
    link_input(project/'.venv',ROOT/'.venv')
    runtime=project/'.runtime';runtime.mkdir()
    for name in ('ocr-models','ocr-extras'):
        source=ROOT/'.runtime'/name
        if source.exists():shutil.copytree(source,runtime/name,ignore=shutil.ignore_patterns('__pycache__'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--profile',choices=['baseline','current'],default='baseline')
    parser.add_argument('--project',type=Path,help='new external project directory, outside the original repository')
    parser.add_argument('--receipt',type=Path,help='new JSON receipt below W40')
    parser.add_argument('--evidence-root',type=Path,default=BASE,help='W40 or W41 evidence containing the initial start.json')
    args=parser.parse_args()
    evidence=args.evidence_root.resolve()
    if evidence not in {BASE,ROOT/'docs/reports/evidence/W41'}:parser.error('W40 or W41 evidence root required')
    start=json.loads((evidence/'start.json').read_text(encoding='utf-8'))
    external=Path(start.get('external_validation_root') or start['external_root']).resolve()
    project=args.project.resolve() if args.project else external/'project'
    receipt=args.receipt.resolve() if args.receipt else evidence/'validation_copy.json'
    if project.is_relative_to(ROOT) or ROOT.is_relative_to(project):parser.error('external project must be outside the original repository')
    if not receipt.is_relative_to(evidence) or receipt==evidence/'start.json':parser.error('new receipt under the selected evidence root required')
    if args.receipt and receipt.exists():parser.error('receipt already exists; choose a new path')
    project.parent.mkdir(parents=True,exist_ok=True)
    archive=project.parent/(project.name+'-source.tar') if args.project else external/'baseline.tar'
    if project.exists():
        if not args.resume or not archive.is_file():raise ValueError('explicit resume of the task-owned copy required')
        if not (project/'.runtime').is_dir() or not (project/'.venv').is_dir():raise ValueError('incomplete verification copy')
    else:create_project(start,external,project,archive)
    if args.profile=='current':
        shutil.copytree(ROOT/'src',project/'src',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        for name in ('src/ui/app.py','src/ui/workspace.py','src/api/account.py','src/rag/index.py','README.md'):
            shutil.copy2(ROOT/name,project/name)
        for folder,pattern in (('scripts','w40_*.py'),('tests','test_w40_*.py')):
            for path in (ROOT/folder).glob(pattern):shutil.copy2(path,project/folder/path.name)
        if (ROOT/'docs/appendix').is_dir():shutil.copytree(ROOT/'docs/appendix',project/'docs/appendix',dirs_exist_ok=True)
        if evidence.name=='W41':
            for name in ('docs/reports/evidence/W41/preflight_after.json',
                    'docs/reports/evidence/W40/corpus_alignment.json','docs/reports/evidence/W40/corpus/final/inventory.json'):
                if (ROOT/name).is_file():
                    (project/name).parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(ROOT/name,project/name)
    r5_source=ROOT/'.runtime/w29/narrow-20261111-r5'
    r5_target=project/'.runtime/w29/narrow-20261111-r5'
    for name in ('data/processed','indexes'):
        if not (r5_target/name).exists():shutil.copytree(r5_source/name,r5_target/name)
    data=project/'data'
    # Original raw material and dependencies are inputs only. The network/audit
    # bootstrap rejects writes through these links; native indexes are real copies.
    rewritten=[]
    manifests=list((data/'indexes/laws-chroma').glob('snapshot-*/manifest.json'))+list((r5_target/'indexes').glob('snapshot-*/manifest.json'))
    for manifest in manifests:
        row=json.loads(manifest.read_text(encoding='utf-8'))
        row['index_directory']=str(manifest.parent.resolve())
        # Modern fingerprints exclude path aliases. For legacy snapshots retain
        # the original laws_path and fingerprint so they cannot be silently
        # reinterpreted as new snapshots. Their native index directories are copies.
        if row.get('fingerprint_version')=='eligible-records-v2':
            row['laws_path']=str(((r5_target/'data/processed/laws.jsonl') if manifest.is_relative_to(r5_target) else data/'processed/laws.jsonl').resolve())
        manifest.write_text(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8',newline='\n')
        rewritten.append(manifest.relative_to(project).as_posix())
    # Git is used only for read-only provenance by existing verifiers. No new
    # repository, branch or worktree is created.
    (project/'.git').write_text('gitdir: '+str(ROOT/'.git')+'\n',encoding='utf-8',newline='\n')
    result={'project':str(project),'profile':args.profile,'baseline_head':start['head'],'archive_sha256':digest(archive),
        'writable_native_indexes':'physical copies under external project only','relocated_manifests':rewritten,
        'original_data_modified':False,'original_runtime_modified':False,'external_requests':0,'provider_response_calls':0}
    receipt.parent.mkdir(parents=True,exist_ok=True)
    receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
