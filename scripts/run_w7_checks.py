"""Capture W7 verification commands and actual output, without overwriting evidence."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument('--label',required=True);p.add_argument('tests',nargs='*');a=p.parse_args()
    if not a.label.replace('-','').isalnum():p.error('Invalid label')
    out=ROOT/'docs/reports/evidence/W7/tests';out.mkdir(parents=True,exist_ok=True)
    log=out/(a.label+'.txt');meta=log.with_suffix('.json')
    if log.exists() or meta.exists():p.error('Evidence already exists')
    command=[sys.executable,'-B','-m','pytest',*a.tests,'-q','--tb=short'];start=time.monotonic()
    env=dict(os.environ,NO_PROXY='*',no_proxy='*',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
    r=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
    output=r.stdout+r.stderr;log.write_text(output,encoding='utf-8')
    value={'command':command,'exit_code':r.returncode,'elapsed_seconds':time.monotonic()-start,'last_lines':output.splitlines()[-10:]}
    meta.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(value,ensure_ascii=True))
    return r.returncode
if __name__=='__main__':raise SystemExit(main())
