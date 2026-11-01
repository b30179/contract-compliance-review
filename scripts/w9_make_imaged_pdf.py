"""Build an image-only PDF from the repository sample and verify the real API path."""
from pathlib import Path
import argparse,hashlib,json,os,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.w9_common import PDF,validation_service,await_ocr,write_json

def build_imaged_pdf(source,target):
    import fitz
    from pypdf import PdfReader
    from src.data_loader.documents import _render_pdf_page
    if target.exists():raise ValueError('New image-PDF target required')
    pages=[];output=fitz.open()
    with fitz.open(source) as original, tempfile.TemporaryDirectory(prefix='imaged-',dir=ROOT/'.runtime/w9') as temp:
        for number,page in enumerate(original,1):
            image=Path(temp)/(str(number)+'.png');_render_pdf_page(source,number,image)
            new=output.new_page(width=page.rect.width,height=page.rect.height)
            new.insert_image(new.rect,stream=image.read_bytes())
            pages.append({'page':number,'rendered_sha256':hashlib.sha256(image.read_bytes()).hexdigest()})
        output.save(target,deflate=True);output.close()
    reader=PdfReader(target)
    with fitz.open(target) as checked:
        for row,page in zip(pages,reader.pages):
            row.update(text_characters=len((page.extract_text() or '').strip()),
                mupdf_text_characters=len(checked[row['page']-1].get_text().strip()),
                image_count=len(checked[row['page']-1].get_images(full=True)))
    if not pages or not all(r['text_characters']==r['mupdf_text_characters']==0 and r['image_count']>=1 for r in pages):
        raise RuntimeError('Generated PDF failed image-only self-check')
    return {'source':str(source.relative_to(ROOT)),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'path':str(target.relative_to(ROOT)),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
        'bytes':target.stat().st_size,'page_count':len(pages),'pages':pages,'image_only':True,
        'sample_origin':'synthetic image-only PDF made by rendering an existing vector PDF, not an authentic scan'}

def verify_product(source,image_pdf,out):
    from src.data_loader.ocr_runtime import get_ocr_runtime
    from src.persistence.database import Database
    from src.auth.security import migrate_auth_v2
    from src.api.workspace import create_workspace_app
    from fastapi.testclient import TestClient
    os.environ.update(CONTRACT_REVIEW_OCR_ENABLED='1',CONTRACT_REVIEW_OCR_STARTUP_TIMEOUT='300',
        CONTRACT_REVIEW_OCR_TABLE_STARTUP_TIMEOUT='120',CONTRACT_REVIEW_LLM_ENABLED='0',
        CONTRACT_REVIEW_LLM_APPROVED='0',CONTRACT_REVIEW_SMTP_ENABLED='0',NO_PROXY='*',no_proxy='*')
    service=validation_service();runtime=get_ocr_runtime()
    database=Database.for_sqlite_fixture(service.root/'imageonly-e2e.sqlite');database.migrate();migrate_auth_v2(database)
    app=create_workspace_app(service,database=database,with_ui=False,prepare=False)
    app.state.reminders.start=app.state.reminders.status
    result={'entry':'POST /api/review -> ReviewService.review_bytes -> load_contract -> real rules',
        'database':'new isolated SQLite fixture; no production DB writes','llm_enabled':False,
        'cold_definition':'fresh OCR child processes; OS caches not cleared','startup_budget_base':300,
        'startup_budget_table':120,'initial_status':runtime.status()}
    started=time.monotonic();calls=[];original_recognize=runtime.recognize
    def counted(*args,**kwargs):calls.append(time.monotonic());return original_recognize(*args,**kwargs)
    runtime.recognize=counted
    try:
        with TestClient(app) as client:
            before=time.perf_counter()
            cold=client.post('/api/review',files={'file':('image.pdf',image_pdf.read_bytes(),'application/pdf')},data={'mode':'rule_based'})
            result['first_cold_upload']={'http_status':cold.status_code,'seconds':time.perf_counter()-before,
                'retry_after':cold.headers.get('Retry-After'),'body':cold.json()}
            result['ready_status']=await_ocr(runtime);result['cold_to_full_ready_seconds']=time.monotonic()-started
            before=time.perf_counter()
            response=client.post('/api/review',files={'file':('image.pdf',image_pdf.read_bytes(),'application/pdf')},data={'mode':'rule_based'})
            image_seconds=time.perf_counter()-before;image_value=response.json()
            calls_before_text=len(calls);before=time.perf_counter()
            text=client.post('/api/review',files={'file':('vector.pdf',source.read_bytes(),'application/pdf')},data={'mode':'rule_based'})
            text_seconds=time.perf_counter()-before;text_value=text.json()
            result.update(image_http_status=response.status_code,image_end_to_end_seconds=image_seconds,
                vector_http_status=text.status_code,vector_end_to_end_seconds=text_seconds,
                text_layer_triggered_ocr=len(calls)!=calls_before_text)
            write_json(out/'image_review.json',image_value);write_json(out/'vector_review.json',text_value)
            image_rules=image_value.get('rule_result',{});vector_rules=text_value.get('rule_result',{})
            image_findings=image_rules.get('compliance_result',{}).get('findings',[])
            vector_findings=vector_rules.get('compliance_result',{}).get('findings',[])
            image_types={r.get('clause_type','') for r in image_findings};vector_types={r.get('clause_type','') for r in vector_findings}
            critical=vector_types-{'其他','未确定','一般条款'}
            result.update(image_pages=image_rules.get('input_ocr_pages',[]),image_tables=len(image_rules.get('input_ocr_tables',[])),
                image_warnings=image_rules.get('input_warnings',[]),image_conclusions=len(image_findings),
                vector_conclusions=len(vector_findings),image_clause_types=sorted(image_types),vector_clause_types=sorted(vector_types),
                missing_critical_types=sorted(critical-image_types),
                conclusion_details={'image':[{'clause_index':r.get('clause_index'),'type':r.get('clause_type'),'risk':r.get('risk_level'),'excerpt':r.get('text','')[:70]} for r in image_findings],
                    'vector':[{'clause_index':r.get('clause_index'),'type':r.get('clause_type'),'risk':r.get('risk_level'),'excerpt':r.get('text','')[:70]} for r in vector_findings]})
            pages=result['image_pages'];cold_body=cold.json().get('detail',{})
            result['gates']={'F1_cold_upload_readable_and_not_500':cold.status_code==503 and cold_body.get('code')=='ocr_preparing' and bool(cold.headers.get('Retry-After')),
                'F3_real_structure_no_loss':response.status_code==200 and bool(pages) and all(p.get('engine')=='pp_structure_v3_mobile' and not p.get('structure_lost') for p in pages) and result['image_tables']>=1,
                'F4_reason_field_present':bool(pages) and all('fallback_reason' in p for p in pages),
                'warnings_disclose_ocr':any('OCR' in w and '文字层' in w for w in result['image_warnings']),
                'real_rule_conclusions':len(image_findings)>0 and image_rules.get('compliance_result',{}).get('status')=='success',
                'warm_pdf_le90':image_seconds<=90,'comparison_allows_vector_more':0<len(image_findings)<=len(vector_findings),
                'key_clause_types_covered':not (critical-image_types),'vector_bypasses_ocr':not result['text_layer_triggered_ocr']}
    finally:
        runtime.recognize=original_recognize;runtime.close();database.dispose();service.stop_preparation()
        result['workers_stopped']=all(w.process is None or w.process.poll() is not None for w in runtime.workers.values())
        write_json(out/'product_e2e.json',result)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True)
    parser.add_argument('--source',type=Path,default=PDF);parser.add_argument('--verify-e2e',action='store_true');args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Safe new label required')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    from src.runtime import configure_runtime
    configure_runtime()
    source=args.source.resolve()
    if not source.is_relative_to(ROOT/'data/raw') or not source.is_file():parser.error('Existing repository raw PDF required')
    out=ROOT/'docs/reports/evidence/W9'/args.label
    if out.exists():parser.error('New label required; no overwrite')
    (out/'imaged').mkdir(parents=True);(ROOT/'.runtime/w9').mkdir(parents=True,exist_ok=True)
    image_pdf=out/'imaged/contract-image-only.pdf';metadata=build_imaged_pdf(source,image_pdf)
    write_json(out/'imaged/metadata.json',metadata)
    if args.verify_e2e:
        result=verify_product(source,image_pdf,out)
        print(json.dumps({k:result.get(k) for k in ('first_cold_upload','ready_status','image_end_to_end_seconds','vector_end_to_end_seconds','image_conclusions','vector_conclusions','gates')},ensure_ascii=False))
        return 0 if all(result['gates'].values()) else 1
    print(json.dumps(metadata,ensure_ascii=False));return 0

if __name__=='__main__':raise SystemExit(main())
