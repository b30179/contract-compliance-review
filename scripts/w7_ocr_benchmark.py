"""Offline synthetic-degradation OCR benchmark; never claims real-scan coverage."""
from pathlib import Path
import argparse,difflib,hashlib,importlib.metadata as md,io,json,os,re,sys,tempfile,time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.data_loader.ocr_runtime import OcrRuntime,OcrSettings
from src.data_loader.documents import _render_pdf_page,load_contract


def edit_distance(a,b):
    previous=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(previous[j]+1,row[-1]+1,previous[j-1]+(x!=y)))
        previous=row
    return previous[-1]


def cer_metrics(reference,hypothesis):
    alnum=lambda s:re.sub(r'[^\u4e00-\u9fff0-9A-Za-z]','',s)
    ref,hyp=alnum(reference),alnum(hypothesis)
    match=sum(b.size for b in difflib.SequenceMatcher(None,ref,hyp).get_matching_blocks())
    a,b=re.sub(r'\s+','',reference),re.sub(r'\s+','',hypothesis)
    return {'cer':100*edit_distance(a,b)/len(a) if a else None,
            'alnum_cer':100*edit_distance(ref,hyp)/len(ref) if ref else None,
            'yuki_compat_error_percent':100*(1-match/len(ref)) if ref else None,
            'reference_chars':len(a),'hypothesis_chars':len(b)}


def initialization_finished(state):
    table_state=(state.get('table') or {}).get('state','ready')
    table_finished=state['primary']=='failed' or table_state in ('ready','failed','stopped')
    return state['primary'] in ('ready','failed') and state['fallback'] in ('ready','failed') and table_finished


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pages',default='1,20');p.add_argument('--profiles',default='normal,moderate,strong')
    p.add_argument('--output',type=Path,default=ROOT/'docs/reports/evidence/W7/ocr_benchmark.json')
    p.add_argument('--input',type=Path,default=ROOT/'data/reviews/0d4c635d-14ea-4a53-af56-3e784b86e728/input.pdf')
    a=p.parse_args();target=a.output.resolve()
    if not target.is_relative_to(ROOT/'docs/reports/evidence/W7') or target.exists():p.error('New W7 evidence output required')
    profiles={'normal':(200,0,100),'moderate':(150,.4,80),'strong':(120,.7,65)}
    selected=a.profiles.split(',')
    if any(x not in profiles for x in selected):p.error('Unknown profile')
    pages=[int(n) for n in a.pages.split(',')]
    from pypdf import PdfReader
    from PIL import Image,ImageFilter
    source=PdfReader(a.input)
    if any(n<1 or n>len(source.pages) for n in pages):p.error('Invalid page')
    started=time.monotonic();layer=load_contract(a.input);layer_s=time.monotonic()-started
    settings=OcrSettings(enabled=True,extra_libs=str(ROOT/'.runtime/ocr-extras'))
    runtime=OcrRuntime(settings);start=time.monotonic();runtime.start()
    while time.monotonic()-start<settings.startup_timeout+5:
        state=runtime.status()
        if initialization_finished(state):break
        time.sleep(.2)
    startup=runtime.status()
    result={'sample_origin':'existing text-layer PDFs rendered and synthetically degraded; no real scans',
            'source':str(a.input.relative_to(ROOT)),'input_sha256':hashlib.sha256(a.input.read_bytes()).hexdigest(),
            'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'text_layer':{'seconds':layer_s,'pages':len(source.pages),'per_page_seconds':layer_s/len(source.pages),
                          'input_text_source':layer['input_text_source'],'ocr_pages':sum(x['source']=='ocr' for x in layer['input_ocr_pages'])},
            'startup':startup,'startup_wait_seconds':time.monotonic()-start,'cpu_threads':settings.cpu_threads,
            'profiles':{k:profiles[k] for k in selected},'cer_unit':'percent',
            'cer_definition':'Levenshtein including punctuation, only whitespace omitted; text layer is comparison reference, not human gold',
            'compat_definition':'Yuki reference matching omission metric; not standard CER; retained for comparison',
            'packages':{n:md.version(n) for n in ('paddleocr','paddlex','paddlepaddle','rapidocr-onnxruntime','pypdf','pypdfium2','Pillow')},'samples':[]}
    folder=ROOT/'.runtime/ocr-benchmark';folder.mkdir(parents=True,exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix='run-',dir=folder) as temporary:
            work=Path(temporary)
            inputs=[(a.input,n,profile) for n in pages for profile in selected]
            table=ROOT/'data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf'
            inputs.append((table,1,'normal'))
            for index,(pdf,number,profile) in enumerate(inputs):
                image=work/f'{index}.png';_render_pdf_page(pdf,number,image)
                dpi,blur,quality=profiles[profile]
                with Image.open(image) as im:
                    im=im.convert('RGB')
                    if dpi!=200:im=im.resize((round(im.width*dpi/200),round(im.height*dpi/200)),Image.Resampling.LANCZOS)
                    if blur:im=im.filter(ImageFilter.GaussianBlur(blur))
                    if quality<100:
                        memory=io.BytesIO();im.save(memory,format='JPEG',quality=quality);memory.seek(0);im=Image.open(memory).convert('RGB')
                    im.save(image)
                reference=PdfReader(pdf).pages[number-1].extract_text() or ''
                for engine in ('structure','rapid'):
                    row={'source':str(pdf.relative_to(ROOT)),'page':number,'profile':profile,'engine':engine,
                         'render_sha256':hashlib.sha256(image.read_bytes()).hexdigest()}
                    start=time.monotonic()
                    try:
                        value=(runtime.recognize(image) if engine=='structure' else runtime.workers['rapid'].call(image,settings.page_timeout))
                        row.update(seconds=time.monotonic()-start,**cer_metrics(reference,value['text']),
                                   chars=len(value['text']),table_count=len(value.get('tables') or []),
                                   structure_lost=value.get('structure_lost',engine=='rapid'),actual_engine=value.get('engine',engine),
                                   fallback_reason=value.get('fallback_reason'),
                                   status='success',tables=value.get('tables') or [],text_sha256=hashlib.sha256(value['text'].encode()).hexdigest())
                    except Exception as error:row.update(status='failed',seconds=time.monotonic()-start,error_type=type(error).__name__,message=str(error))
                    result['samples'].append(row)
                    print(json.dumps({k:row.get(k) for k in ('page','profile','engine','actual_engine','status','seconds','yuki_compat_error_percent','table_count')},ensure_ascii=True),flush=True)
    finally:
        runtime.close();result['finished_seconds']=time.monotonic()-started
        result['primary_real_success_count']=sum(r['status']=='success' and r.get('actual_engine')=='pp_structure_v3_mobile' for r in result['samples'])
        result['failed_count']=sum(r['status']!='success' for r in result['samples'])
        target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['primary_real_success_count']==len(inputs) and result['failed_count']==0 else 1

if __name__=='__main__':raise SystemExit(main())
