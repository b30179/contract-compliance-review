"""Record W8 pytest commands and their complete output, without overwriting logs."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--label',required=True);p.add_argument('tests',nargs='*');a=p.parse_args()
    if not a.label.replace('-','').isalnum():p.error('Invalid label')
    folder=ROOT/'docs/reports/evidence/W8/tests';folder.mkdir(parents=True,exist_ok=True)
    log=folder/(a.label+'.txt');meta=log.with_suffix('.json')
    if log.exists() or meta.exists():p.error('New output required')
    cmd=[sys.executable,'-B','-m','pytest',*a.tests,'-q','--tb=short'];start=time.perf_counter()
    env=dict(os.environ,NO_PROXY='*',no_proxy='*',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
    r=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
    output=r.stdout+r.stderr;log.write_text(output,encoding='utf-8')
    value={'command':cmd,'exit_code':r.returncode,'elapsed_s':time.perf_counter()-start,'summary':output.splitlines()[-8:]}
    meta.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(value,ensure_ascii=True));return r.returncode

if __name__=='__main__':raise SystemExit(main())
