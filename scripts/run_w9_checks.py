"""Run W9 regression/bench/product-PDF checks; preserve complete raw output."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1]

def summarize_bench(path):
    value=json.loads(path.read_text(encoding='utf-8'))
    rows=value.get('variants',[])
    return {'variants':len(rows),'unique_images':value.get('unique_image_count'),
        'heading_present_all':bool(rows) and all(r.get('heading_present') is True for r in rows),
        'protocol_checks':value.get('protocol_checks',{})}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--label',required=True)
    p.add_argument('--stage',choices=('all','pytest','bench','f','f-tests','w8'),default='all');args=p.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():p.error('Safe label required')
    out=ROOT/'docs/reports/evidence/W9'/args.label
    if out.exists():p.error('New label required; raw evidence is never overwritten')
    out.mkdir(parents=True)
    env=dict(os.environ,NO_PROXY='*',no_proxy='*',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1',
        CONTRACT_REVIEW_LLM_ENABLED='0',CONTRACT_REVIEW_LLM_APPROVED='0',CONTRACT_REVIEW_SMTP_ENABLED='0')
    commands={
        'pytest':['-m','pytest','-q','--tb=short'],
        'bench':['scripts/w9_degraded_bench.py','--out',str(out/'degraded_scan.json')],
        'f-tests':['-m','pytest','tests/test_w9_imageonly_pdf.py','-q','--tb=short'],
        'f':['scripts/w9_make_imaged_pdf.py','--label',args.label+'-product','--verify-e2e'],
        'w8':['-m','pytest','tests/test_w8_ocr_order.py','tests/test_w8_ocr_backfill.py','tests/test_w8_ocr_loading.py','-q','--tb=short']}
    chosen={'all':tuple(commands),'pytest':('pytest',),'bench':('bench',),'f':('f-tests','f'),'f-tests':('f-tests',),'w8':('w8',)}[args.stage]
    records=[]
    for name in chosen:
        command=[sys.executable,'-B',*commands[name]];started=time.perf_counter()
        try:
            done=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=2400)
            raw=done.stdout+done.stderr;code=done.returncode
        except subprocess.TimeoutExpired as exc:
            raw=str(exc)+'\n';code=124
        (out/(name+'.txt')).write_text(raw,encoding='utf-8',newline='\n')
        row={'check':name,'command':command,'exit_code':code,'elapsed_seconds':time.perf_counter()-started,'tail':raw.splitlines()[-10:]}
        if name=='bench' and (out/'degraded_scan.json').is_file():
            row['bench_summary']=summarize_bench(out/'degraded_scan.json')
        records.append(row);(out/'checks.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
        print(json.dumps(row,ensure_ascii=False),flush=True)
    return 0 if all(r['exit_code']==0 for r in records) else 1

if __name__=='__main__':raise SystemExit(main())
