"""Native/replayed OCR evidence. Text-layer PDF renders are not real scans."""
from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,importlib.metadata as md,json,os,re,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
PDF=ROOT/'data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf'

def flat(text):return re.sub(r'\s+','',text or '')

def anchors(cells):
    used=set();result={}
    for cell in cells:
        row=cell['row'];col=0
        while (row,col) in used:col+=1
        rs,cs=cell['rowspan'],cell['colspan']
        result[(row,col)]=(rs,cs,flat(cell['text']))
        used.update((r,c) for r in range(row,row+rs) for c in range(col,col+cs))
    return result

def compare_amount(tables):
    import fitz
    document=fitz.open(PDF);table=document[0].find_tables().tables[0];grid=table.extract()
    boxes=[b for b in table.cells if b];xs=sorted({round(b[i],1) for b in boxes for i in (0,2)});ys=sorted({round(b[i],1) for b in boxes for i in (1,3)})
    reference={}
    for x0,y0,x1,y1 in boxes:
        row,col=ys.index(round(y0,1)),xs.index(round(x0,1))
        reference[(row,col)]=(ys.index(round(y1,1))-row,xs.index(round(x1,1))-col,flat(grid[row][col]))
    model=anchors(tables[0]['cells']);shape_hits=sum(model.get(k,())[:2]==v[:2] for k,v in reference.items())
    differences=[{'row':k[0],'col':k[1],'reference':v[2],'model':model.get(k,(0,0,''))[2]} for k,v in reference.items() if model.get(k,(0,0,''))[2]!=v[2]]
    # Preserve Yuki's 19 token probes, with their algorithmic provenance explicit.
    text=''.join(flat(c) for row in grid for c in row if c);parts=[p for p in re.split(r'[:：]',text) if p];joined=''.join(parts)
    tokens=list(dict.fromkeys(parts+[joined[i:i+3] for i in range(0,max(0,len(joined)-3),2)]));tokens=[t for t in tokens if len(t)>=2]
    model_text=''.join(v[2] for v in model.values());hits=sum(t in model_text for t in tokens)
    result={'reference_source':'original PDF vector layer, PyMuPDF geometry; not newly human-annotated gold',
        'logical_rows':table.row_count,'logical_columns':table.col_count,'reference_anchors':len(reference),
        'model_anchors':len(model),'span_position_matches':shape_hits,'span_position_total':len(reference),
        'span_position_match_ratio':shape_hits/len(reference),'text_differences':differences,
        'yuki_token_probe_hits':hits,'yuki_token_probe_total':len(tokens),'yuki_token_probes':tokens}
    document.close();return result

def plain(value):
    if hasattr(value,'tolist'):return value.tolist()
    if isinstance(value,dict):return {str(k):plain(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [plain(v) for v in value]
    if hasattr(value,'item'):return value.item()
    return value

def freeze(pages):
    values=[]
    for page in pages:
        ocr=page.get('overall_ocr_res')
        values.append({'blocks':[{'label':b.label,'content':b.content,'bbox':plain(getattr(b,'bbox',None))} for b in page.get('parsing_res_list') or []],
            'overall_ocr_res':None if ocr is None else {k:plain(ocr.get(k)) for k in ('rec_texts','rec_scores','rec_polys','rec_boxes')},
            'layout_det_res':{'boxes':plain((page.get('layout_det_res') or {}).get('boxes',[]))}})
    return values

def thaw(raw):
    return [{'parsing_res_list':[SimpleNamespace(**b) for b in p['blocks']],
             'overall_ocr_res':p.get('overall_ocr_res'),'layout_det_res':p.get('layout_det_res')} for p in raw]

def legacy_body(pages,signature=False):
    from src.data_loader.ocr_worker import table_rows,table_body
    parts=[]
    for page in pages:
        for block in page['parsing_res_list']:
            if block.label=='table':
                rows,cells=table_rows(block.content)
                parts.append(table_body(rows,cells) if signature else '\n'.join('\t'.join(r) for r in rows))
            elif block.content.strip():parts.append(block.content)
    return '\n\n'.join(parts)

def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=('a','b','c','e'),required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--replay',type=Path);p.add_argument('--threads',type=int,default=8);a=p.parse_args()
    target=a.output.resolve()
    if not target.is_relative_to(ROOT/'docs/reports/evidence/W8') or target.exists():p.error('New W8 output required')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    from src.data_loader.ocr_worker import make_engine,structure_result
    from src.data_loader.documents import _render_pdf_page
    from scripts.w7_ocr_benchmark import cer_metrics
    from pypdf import PdfReader
    reference=PdfReader(PDF).pages[0].extract_text() or ''
    result={'phase':a.phase,'source':str(PDF.relative_to(ROOT)),'input_sha256':hashlib.sha256(PDF.read_bytes()).hexdigest(),
        'sample_origin':'existing text-layer PDF rendered at 200dpi; not a real scan','cpu_threads':a.threads,
        'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'packages':{n:md.version(n) for n in ('paddleocr','paddlex','paddlepaddle','pypdf','pypdfium2','Pillow','pymupdf')}}
    if a.replay:
        snapshot=json.loads(a.replay.read_text(encoding='utf-8'))
        if snapshot['input_sha256']!=result['input_sha256']:raise ValueError('Snapshot source changed')
        result.update(execution='replay of recorded real model output; no new inference',replay_sha256=hashlib.sha256(a.replay.read_bytes()).hexdigest(),snapshot=snapshot['snapshot'])
    else:
        os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',HF_HUB_OFFLINE='1',PADDLE_PDX_CACHE_HOME=str(ROOT/'.runtime/ocr-workers/cache'))
        config={'model_root':str(ROOT/'.runtime/ocr-models'),'extra_libs':str(ROOT/'.runtime/ocr-extras'),'cpu_threads':a.threads}
        folder=ROOT/'.runtime/w8';folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='benchmark-',dir=folder) as temporary:
            image=Path(temporary)/'page.png';_render_pdf_page(PDF,1,image)
            from PIL import Image
            import numpy as np
            with Image.open(image) as im:array=np.asarray(im.convert('RGB'))[:,:,::-1].copy()
            before=time.perf_counter();engine=make_engine('structure',config)
            result.update(execution='real offline native inference',model_init_s=time.perf_counter()-before,render_sha256=hashlib.sha256(image.read_bytes()).hexdigest())
            if hasattr(engine,'start_table_warmup'):
                result['base_model_init_s']=result['model_init_s'];messages=[]
                engine.start_table_warmup(messages.append);engine._thread.join(180)
                if engine.table_state!='ready':engine.close();raise RuntimeError('表格模型未就绪，未开始基准预测')
                result.update(model_init_s=time.perf_counter()-before,table_init_s=engine.table_init_seconds,initialization_events=messages)
            print(json.dumps({'stage':'native_initialized','seconds':result['model_init_s']},ensure_ascii=True),flush=True)
            before=time.perf_counter();pages=list(engine.predict(array,use_table_orientation_classify=False,markdown_ignore_labels=[]))
            result.update(predict_s=time.perf_counter()-before,snapshot=freeze(pages))
            engine.close()
    pages=thaw(result['snapshot']);current=structure_result(pages)
    before=legacy_body(pages);after_a=legacy_body(pages,signature=True)
    result.update(standard_cer_definition='punctuation-preserving Levenshtein; whitespace only omitted',
        before=cer_metrics(reference,before),after_a=cer_metrics(reference,after_a),current=cer_metrics(reference,current['text']),
        before_text=before,after_a_text=after_a,current_text=current['text'],tables=current['tables'],
        layout_audit=current.get('layout_audit'),warnings=current.get('warnings',[]),amount_comparison=compare_amount(current['tables']))
    from collections import Counter
    tokens=('出卖人（章）：','买受人（章）：','营业执照号码：','开户银行：','账号：','税号：','邮政编码：')
    result['signature_token_counts']={t:{'reference':flat(reference).count(t),'current':flat(current['text']).count(t)} for t in tokens}
    result['A_character_multiset_unchanged']=Counter(flat(before))==Counter(flat(after_a))
    result['has_missing_heading']='买受人违约责任' in flat(current['text'])
    def counts4(text):
        text=flat(text);return Counter(text[i:i+4] for i in range(len(text)-3))
    old_counts,new_counts,ref_counts=counts4(after_a),counts4(current['text']),counts4(reference)
    result['unexpected_new_repeated_4grams']={g:n for g,n in new_counts.items() if n>=2 and n>max(old_counts[g],ref_counts[g])}
    target.parent.mkdir(parents=True,exist_ok=True)
    encoded=json.dumps(result,ensure_ascii=False,indent=2)
    if len(encoded.encode('utf-8'))>2_000_000:raise ValueError('Diagnostic snapshot unexpectedly large; image arrays must not be serialized')
    target.write_text(encoded,encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('execution','before','after_a','current','amount_comparison','has_missing_heading')},ensure_ascii=True))
    return 0

if __name__=='__main__':raise SystemExit(main())
