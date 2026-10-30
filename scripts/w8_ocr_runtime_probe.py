"""Real child-process readiness and table inference, with both cold and warm timings."""
from pathlib import Path
import argparse,hashlib,importlib.metadata as md,json,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--threads',type=int,default=8);a=p.parse_args()
    output=a.output.resolve()
    if output.exists() or not output.is_relative_to(ROOT/'docs/reports/evidence/W8'):p.error('New W8 output required')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    from scripts.w8_ocr_benchmark import PDF,compare_amount,flat
    from scripts.w7_ocr_benchmark import cer_metrics
    from src.data_loader.documents import _render_pdf_page
    from src.data_loader.ocr_runtime import OcrRuntime,OcrSettings,OcrPreparing
    from pypdf import PdfReader
    reference=PdfReader(PDF).pages[0].extract_text() or ''
    result={'source':str(PDF.relative_to(ROOT)),'input_sha256':hashlib.sha256(PDF.read_bytes()).hexdigest(),
        'sample_origin':'existing text-layer PDF rendered at 200dpi, not a real scan','execution':'real native child process; no mocked inference',
        'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'threads':a.threads,
        'packages':{n:md.version(n) for n in ('paddleocr','paddlex','paddlepaddle','pypdfium2','pypdf','pymupdf')},'predictions':[]}
    settings=OcrSettings(enabled=True,cpu_threads=a.threads);runtime=OcrRuntime(settings)
    original=runtime.workers['rapid'].call;rapid_calls=[]
    def rapid(*args,**kwargs):rapid_calls.append(time.monotonic());return original(*args,**kwargs)
    runtime.workers['rapid'].call=rapid
    folder=ROOT/'.runtime/w8';folder.mkdir(parents=True,exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix='runtime-probe-',dir=folder) as temporary:
            image=Path(temporary)/'page.png';_render_pdf_page(PDF,1,image)
            result['render_sha256']=hashlib.sha256(image.read_bytes()).hexdigest()
            start=time.monotonic();runtime.start()
            while time.monotonic()-start<settings.startup_timeout+5 and runtime.workers['structure'].state not in ('ready','failed'):time.sleep(.02)
            result['at_base_ready']=runtime.status()
            result['runtime_start_to_base_ready_seconds']=time.monotonic()-start
            result['parent_model_modules_loaded']=[n for n in ('paddle','paddleocr','paddlex') if n in sys.modules]
            if runtime.workers['structure'].state=='ready':
                before=time.monotonic()
                try:
                    value=runtime.recognize(image)
                    result['early_table_request']={'state':'success','engine':value['engine'],'structure_lost':value['structure_lost'],'seconds':time.monotonic()-before}
                except OcrPreparing as error:result['early_table_request']={'state':'explicitly_preparing','message':str(error),'seconds':time.monotonic()-before}
                except Exception as error:result['early_table_request']={'state':'failed','error_type':type(error).__name__,'message':str(error),'seconds':time.monotonic()-before}
                result['rapid_calls_during_early_request']=len(rapid_calls)
                while time.monotonic()-start<settings.startup_timeout+5:
                    state=runtime.status()
                    if state['primary']=='failed' or (state.get('table') or {}).get('state') in ('ready','failed','stopped'):break
                    time.sleep(.05)
            result['at_full_ready']=runtime.status();result['runtime_start_to_full_ready_seconds']=time.monotonic()-start
            if result['at_full_ready']['state']=='ready':
                for label in ('first_after_full_ready','second_warm'):
                    before=time.monotonic()
                    try:
                        value=runtime.recognize(image);elapsed=time.monotonic()-before
                        row={'label':label,'status':'success','seconds':elapsed,'actual_engine':value['engine'],
                             'structure_lost':value['structure_lost'],'metrics':cer_metrics(reference,value['text']),
                             'amount_comparison':compare_amount(value['tables']),'result':value}
                        row['has_missing_heading']='买受人违约责任' in flat(value['text'])
                        result['predictions'].append(row)
                    except Exception as error:result['predictions'].append({'label':label,'status':'failed','seconds':time.monotonic()-before,'error_type':type(error).__name__,'message':str(error)})
    finally:
        logs={k:str(w._log.name) if w._log is not None else None for k,w in runtime.workers.items()}
        runtime.close();result['private_worker_stderr_logs']=logs;result['workers_stopped']=all(w.process is None or w.process.poll() is not None for w in runtime.workers.values())
        base_seconds=(result.get('at_base_ready') or {}).get('process_start_to_base_ready_seconds')
        full_seconds=(result.get('at_full_ready') or {}).get('process_start_to_full_ready_seconds')
        successful=[r for r in result['predictions'] if r['status']=='success']
        result['gate_policy']={'source':'revised W8 task: base75/full180/page33 seconds',
            'prediction_scope':'first successful request after full readiness; Yuki three-run minimum measured separately'}
        result['gates']={'base_process_ready_le75':base_seconds is not None and base_seconds<=75,
            'full_process_ready_le180':full_seconds is not None and full_seconds<=180,
            'table_prediction_first_le33':bool(successful) and successful[0]['seconds']<=33,
            'both_predictions_primary_with_two_tables':len(successful)==2 and all(r['actual_engine']=='pp_structure_v3_mobile' and not r['structure_lost'] and len(r['result']['tables'])==2 for r in successful),
            'amount_spans_tokens_unchanged':len(successful)==2 and all(r['amount_comparison']['span_position_matches']==74 and r['amount_comparison']['yuki_token_probe_hits']==19 for r in successful),
            'no_early_rapid_substitution':result.get('rapid_calls_during_early_request')==0,
            'no_parent_model_imports':not result.get('parent_model_modules_loaded')}
        encoded=json.dumps(result,ensure_ascii=False,indent=2)
        if len(encoded.encode())>2_000_000:raise ValueError('Unexpectedly large diagnostic result')
        output.parent.mkdir(parents=True,exist_ok=True);output.write_text(encoded,encoding='utf-8')
    print(json.dumps({'base_ready':base_seconds,'full_ready':full_seconds,'gates':result['gates'],
        'predictions':[{k:r.get(k) for k in ('label','status','seconds','actual_engine','metrics')} for r in result['predictions']],
        'early_table_request':result.get('early_table_request'),'full_state':result.get('at_full_ready')},ensure_ascii=True))
    return 0 if result['gates']['both_predictions_primary_with_two_tables'] and result['gates']['amount_spans_tokens_unchanged'] else 1

if __name__=='__main__':raise SystemExit(main())
