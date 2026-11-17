"""One bounded local repack; preserve refs and every historical evidence blob."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).resolve().parent


def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,env={**os.environ,'GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0'})
def text(*args):return git(*args).decode('utf-8').strip()
def pack_files():return {p.name:p.stat().st_size for p in (ROOT/'.git/objects/pack').iterdir() if p.is_file()}


def main():
    output=BASE/'pack_measurement.json'
    if output.exists():raise ValueError('do not replace a pack measurement')
    if not (BASE/'evidence_slimming.json').exists():raise ValueError('slim references before repack')
    start=json.loads((BASE/'start.json').read_text('utf-8'))
    before={'human':text('count-objects','-vH'),'numeric':text('count-objects','-v'),'files':pack_files()}
    refs=text('show-ref','--head');head=text('rev-parse','HEAD')
    command=['git','-c','pack.threads=1','-c','pack.windowMemory=64m','-c','pack.deltaCacheSize=16m',
        'repack','-a','-d','-f','--window=250','--depth=50']
    began=time.perf_counter()
    with (BASE/'repack.stdout.txt').open('xb') as stream:
        result=subprocess.run(command,cwd=ROOT,env={**os.environ,'GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0'},stdout=stream,stderr=subprocess.STDOUT)
    after={'human':text('count-objects','-vH'),'numeric':text('count-objects','-v'),'files':pack_files()}
    unchanged_refs=refs==text('show-ref','--head') and head==text('rev-parse','HEAD')
    with (BASE/'fsck.stdout.txt').open('xb') as stream:
        fsck=subprocess.run(['git','fsck','--connectivity-only','--no-dangling'],cwd=ROOT,
            env={**os.environ,'GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0'},stdout=stream,stderr=subprocess.STDOUT)
    historical={}
    for name,value in start['corpus_files_before'].items():
        actual=sha256(git('show',start['head']+':'+name)).hexdigest()
        historical[name]={'expected_initial_sha256':value['sha256'],'after_repack_historical_blob_sha256':actual,'match':actual==value['sha256']}
    row={'command':command,'exit_code':result.returncode,'seconds':round(time.perf_counter()-began,3),
        'before':before,'after':after,'refs_unchanged':unchanged_refs,'head_unchanged':head==text('rev-parse','HEAD'),
        'head':head,'fsck_exit_code':fsck.returncode,'historical_corpus_blobs':historical,
        'history_rewritten':False,'refs_removed':False,'unreachable_pruning_requested':False,
        'object_window_memory':'64m','delta_cache':'16m','threads':1,'target_size_pack_mib_approx':60,
        'note':'Replacing tracked files does not remove reachable old blobs. Standard repack recomputes delta storage without changing object contents or commit IDs.',
        'external_requests':0,'provider_response_calls':0,'actual_model':None}
    output.write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'exit_code':result.returncode,'seconds':row['seconds'],'before':before['human'],'after':after['human'],
        'refs_unchanged':unchanged_refs,'fsck_exit_code':fsck.returncode,'historical_blobs_match':all(x['match'] for x in historical.values())},ensure_ascii=False))
    if result.returncode or fsck.returncode or not unchanged_refs or not all(x['match'] for x in historical.values()):raise ValueError('local repack validation failed; retain original logs')


if __name__=='__main__':main()
