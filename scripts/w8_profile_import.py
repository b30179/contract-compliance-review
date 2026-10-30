"""Reproduce native SDK import profiling without loading/downloading a model."""
from pathlib import Path
import argparse,json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    output=a.output.resolve();log=output.with_suffix('.stderr.txt')
    if not output.is_relative_to(ROOT/'docs/reports/evidence/W8') or output.exists() or log.exists():p.error('New W8 evidence required')
    code="""import os,sys,socket,time,json
from pathlib import Path
root=Path.cwd();sys.path.insert(0,str(root/'.runtime/ocr-extras'))
os.environ.update(PADDLE_PDX_EAGER_INIT='False',PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',HF_HUB_OFFLINE='1',HF_HOME=str(root/'.runtime/ocr-workers/huggingface'),PADDLE_PDX_CACHE_HOME=str(root/'.runtime/ocr-workers/cache'))
def deny(*args,**kwargs):raise OSError('offline profile')
socket.socket.connect=deny;socket.create_connection=deny
start=time.perf_counter()
from paddleocr import PPStructureV3
print(json.dumps({'import_s':time.perf_counter()-start,'class':PPStructureV3.__name__}))
"""
    command=[sys.executable,'-B','-X','importtime','-c',code]
    r=subprocess.run(command,cwd=ROOT,capture_output=True);rows=[]
    for line in r.stderr.decode('utf-8',errors='replace').splitlines():
        if not line.startswith('import time:'):continue
        parts=line.split('|')
        try:rows.append({'self_us':int(parts[0].split(':')[1]),'cumulative_us':int(parts[1]),'module':parts[2].strip()})
        except (ValueError,IndexError):continue
    value={'command':command,'stdout':r.stdout.decode('utf-8',errors='replace'),'exit_code':r.returncode,
        'largest_self':sorted(rows,key=lambda x:x['self_us'],reverse=True)[:20],
        'largest_cumulative':sorted(rows,key=lambda x:x['cumulative_us'],reverse=True)[:20]}
    output.parent.mkdir(parents=True,exist_ok=True);log.write_bytes(r.stderr)
    output.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    print(value['stdout']);return r.returncode

if __name__=='__main__':raise SystemExit(main())
