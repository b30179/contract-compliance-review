"""Reproducible synthetic-degradation bench, not real-scan accuracy."""
from pathlib import Path
import argparse,hashlib,importlib.metadata as md,io,json,re,subprocess,sys,tempfile,time,traceback
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.w9_common import PDF,validation_service,rules_for_text,await_ocr,write_json
from scripts.w7_ocr_benchmark import cer_metrics,edit_distance
from src.data_loader.ocr_signature import SIGNATURE_FIELDS,signature_region_counts

VARIANTS=('clean200','gray','jpeg30','noise05','noise10','rot1','rot2','rot2_dskx',
          'rot2_dsk','phone','phone_dsk','persp','persp_phone','shadow')
CER_LIMITS={'clean200':4.5,'gray':4.5,'jpeg30':8,'noise05':6,'noise10':8,'rot1':8,
            'rot2':12,'rot2_dskx':8,'rot2_dsk':8,'phone':12,'phone_dsk':8,'shadow':8}
FIELDS=SIGNATURE_FIELDS
SEED=20261101

def measure(reference,hypothesis):
    result=cer_metrics(reference,hypothesis)
    a,b=re.sub(r'\s+','',reference),re.sub(r'\s+','',hypothesis)
    ratio=edit_distance(''.join(sorted(a)),''.join(sorted(b)))/len(a) if a else None
    result.update(order_free_cer=ratio,order_free_cer_percent=100*ratio if ratio is not None else None,
                  order_loss=result['cer']-100*ratio if ratio is not None else None)
    # Minimal Levenshtein operation counts, with deterministic substitution ties.
    prev=[(j,0,j,0) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        row=[(i,0,0,i)]
        for j,y in enumerate(b,1):
            if x==y:diag=prev[j-1]
            else:
                c,s,ins,d=prev[j-1];diag=(c+1,s+1,ins,d)
            c,s,ins,d=row[-1];insert=(c+1,s,ins+1,d)
            c,s,ins,d=prev[j];delete=(c+1,s,ins,d+1)
            row.append(min((diag,insert,delete),key=lambda z:z[0]))
        prev=row
    total,subs,ins,deletes=prev[-1]
    result['edit_ops']={'total':total,'substitutions':subs,'insertions':ins,'deletions':deletes}
    return result

def jpeg(image,quality):
    from PIL import Image
    buf=io.BytesIO();image.save(buf,format='JPEG',quality=quality)
    with Image.open(io.BytesIO(buf.getvalue())) as decoded:return decoded.convert('RGB').copy()

def noise(image,sigma,seed):
    import numpy as np
    from PIL import Image
    values=np.asarray(image,dtype=np.float32)
    values+=np.random.default_rng(seed).normal(0,sigma,values.shape)
    return Image.fromarray(np.clip(values,0,255).astype(np.uint8))

def phone(image):
    from PIL import Image
    image=image.convert('L').convert('RGB').rotate(1.5,expand=True,fillcolor='white')
    image=image.resize((1200,round(image.height*1200/image.width)),Image.Resampling.LANCZOS)
    return noise(jpeg(image,40),8,SEED+8)

def perspective(image):
    from PIL import Image
    import numpy as np
    w,h=image.size
    destination=((.085*w,0),(.915*w,0),(w,h),(0,h));source=((0,0),(w,0),(w,h),(0,h))
    matrix=[];right=[]
    for (x,y),(u,v) in zip(destination,source):
        matrix.extend(((x,y,1,0,0,0,-u*x,-u*y),(0,0,0,x,y,1,-v*x,-v*y)));right.extend((u,v))
    coefficients=np.linalg.solve(np.asarray(matrix),np.asarray(right))
    return image.transform(image.size,Image.Transform.PERSPECTIVE,coefficients,
        resample=Image.Resampling.BICUBIC,fillcolor='white')

def make_variant(clean,name):
    from PIL import Image
    import numpy as np
    note={'seed':SEED,'synthetic':True,'operations':[],
        'processing_function':'make_variant','processing_functions':[],
        'injected_angle_degrees':None,'estimated_angle_degrees':None}
    image=clean.copy()
    if name=='gray':image=image.convert('L');note['operations']=['single-channel grayscale L; PNG retains L mode']
    elif name=='jpeg30':image=jpeg(image,30);note['operations']=['JPEG Q30']
    elif name in ('noise05','noise10'):
        sigma=5 if name=='noise05' else 10;image=noise(image,sigma,SEED+sigma);note['operations']=[f'Gaussian sigma={sigma} RGB']
    elif name.startswith('rot'):
        angle=1 if name=='rot1' else 2.7 if name=='rot2_dsk' else 2
        image=image.rotate(angle,expand=True,fillcolor='white')
        note['injected_angle_degrees']=angle
        note['operations']=[f'PIL rotate +{angle} expand=True white']
        if name=='rot2_dskx':
            from src.data_loader.ocr_deskew import estimate_skew
            audit=estimate_skew(np.asarray(image)[:,:,::-1])
            note['estimated_angle_degrees']=audit.get('angle')
            note['known_inverse_degrees']=-2
            image=image.rotate(-2,expand=True,fillcolor='white')
            note['operations'].append('known inverse -2 expand=True white (uncropped control)')
        elif name=='rot2_dsk':
            from src.data_loader.ocr_deskew import preprocess_for_structure_ocr
            array,audit=preprocess_for_structure_ocr(np.asarray(image)[:,:,::-1])
            image=Image.fromarray(array[:,:,::-1])
            note['estimated_angle_degrees']=audit.get('angle')
            note['precorrection']=audit
            note['operations'].append('estimated inverse of injected +2.7 before worker; not the +2 known-angle pair')
    elif name in ('phone','phone_dsk'):
        image=phone(image);note['operations']=['gray','rotate +1.5 expand=True white','width1200 LANCZOS','JPEG Q40','Gaussian sigma8 RGB']
        if name=='phone_dsk':
            image=image.rotate(-1.5,expand=True,fillcolor='white');note['operations'].append('known inverse -1.5 after degradation, expand=True white')
    elif name in ('persp','persp_phone'):
        image=perspective(image);note['operations']=['top-edge keystone 8.5%, BICUBIC, white']
        if name=='persp_phone':image=phone(image);note['operations'].append('phone protocol after perspective')
    elif name=='shadow':
        a=np.asarray(image,dtype=np.float32);yy,xx=np.mgrid[0:image.height,0:image.width]
        gradient=1-.2*(xx/image.width)
        band=np.exp(-((xx/image.width-.45*yy/image.height-.2)/.12)**2)
        factor=np.clip(gradient-.3*band,.55,1)
        image=Image.fromarray(np.clip(a*factor[:,:,None],0,255).astype(np.uint8));note['operations']=['linear lighting + diagonal Gaussian shadow; minimum gain0.55']
    elif name!='clean200':raise ValueError('Unknown variant')
    functions={
        'clean200':['PIL.Image.Image.copy'],'gray':['PIL.Image.Image.convert'],
        'jpeg30':['jpeg'],'noise05':['noise'],'noise10':['noise'],
        'rot1':['PIL.Image.Image.rotate'],'rot2':['PIL.Image.Image.rotate'],
        'rot2_dskx':['PIL.Image.Image.rotate','estimate_skew'],
        'rot2_dsk':['PIL.Image.Image.rotate','preprocess_for_structure_ocr'],
        'phone':['phone'],'phone_dsk':['phone','PIL.Image.Image.rotate'],
        'persp':['perspective'],'persp_phone':['perspective','phone'],
        'shadow':['make_variant']}
    note['processing_functions']=functions[name]
    return image,note

def verdicts(row):
    if row.get('status')!='success':return {'no_crash':False,'has_conclusions':False}
    result={'no_crash':True,'has_conclusions':row['conclusion_status']=='success' and row['conclusion_count']>0,
        'tables_ge2':row['table_count']>=2,'structure_preserved':not row['structure_lost'],
        'signature_fields_equal2':all(n==2 for n in row['sig_field_duplicates'].values()),
        'signature_regions_valid':row.get('signature_regions_valid') is True,
        'heading_present_raw':row['heading_present'],'page_le90':row['seconds']<=90}
    if row['variant'] in CER_LIMITS:result['raw_CER_limit']=row['cer']<=CER_LIMITS[row['variant']]
    return result

def protocol_checks(rows,names):
    by_name={r['variant']:r for r in rows}
    hashes={r.get('image_sha256') for r in rows if r.get('image_sha256')}
    pair=('rot2_dsk','rot2_dskx')
    return {
        'gray_single_channel':by_name.get('gray',{}).get('image_mode')=='L' if 'gray' in names else True,
        'rotation_controls_distinct':bool(by_name.get(pair[0],{}).get('image_sha256')) and
            by_name[pair[0]]['image_sha256']!=by_name.get(pair[1],{}).get('image_sha256')
            if all(n in names for n in pair) else True,
        'full14_at_least13_unique':len(hashes)>=13 if set(names)==set(VARIANTS) else True}

def source_metadata():
    tracked=subprocess.check_output(['git','ls-files','-z','--','src','scripts','tests','requirements.txt'],cwd=ROOT).decode('utf-8').split('\0')
    files={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in tracked if name and (name.endswith('.py') or name=='requirements.txt')}
    dirty=subprocess.run(['git','diff','--quiet','HEAD','--','src','scripts','tests','requirements.txt'],cwd=ROOT).returncode!=0
    untracked=subprocess.check_output(['git','ls-files','--others','--exclude-standard','-z','--','src','scripts','tests'],cwd=ROOT).decode('utf-8')
    return {'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip(),
        'source_worktree_changed':dirty or bool(untracked),'source_files_sha256':files}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variants',default=','.join(VARIANTS));parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();names=args.variants.split(',');out=args.out.resolve()
    if len(set(names))!=len(names) or any(n not in VARIANTS for n in names):parser.error('Unique known variants required')
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W9'):parser.error('New W9 output path required')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    from src.runtime import configure_runtime
    configure_runtime()
    from src.data_loader.ocr_runtime import OcrRuntime,OcrSettings
    from src.data_loader.documents import _render_pdf_page
    from pypdf import PdfReader
    from PIL import Image
    reference=PdfReader(PDF).pages[0].extract_text() or ''
    out.parent.mkdir(parents=True,exist_ok=True)
    service=validation_service()
    runtime=OcrRuntime(OcrSettings(enabled=True,startup_timeout=300));start=time.monotonic()
    payload={**source_metadata(),'sample_origin':'synthetic degradation of existing text-layer PDF; not real scans',
        'input_path':str(PDF.relative_to(ROOT)),'input_sha256':hashlib.sha256(PDF.read_bytes()).hexdigest(),
        'reference':'pypdf vector layer; whitespace omitted and punctuation retained',
        'order_free_unit':'ratio; order_free_cer_percent additionally reports percent; order_loss in percentage points',
        'heading_flag_definition':'heading_present=true means the literal target heading is present; normalized_heading_present additionally ignores whitespace',
        'protocol_version':'W10-v2-20261103',
        'protocol_note':'gray is PNG mode L; rot2_dsk injects +2.7 then estimates the inverse, while rot2_dskx injects +2 and uses its known inverse. Different inputs are not a paired correction-quality comparison.',
        'packages':{n:md.version(n) for n in ('paddleocr','paddlex','paddlepaddle','Pillow','numpy','pypdf')},
        'startup_budget_base_seconds':300,'validation_snapshot':service.validation_snapshot,'variants':[]}
    try:
        payload['startup']=await_ocr(runtime);payload['wall_to_ready_seconds']=time.monotonic()-start
        with tempfile.TemporaryDirectory(prefix='bench-',dir=ROOT/'.runtime/w9') as temporary:
            render=Path(temporary)/'clean.png';_render_pdf_page(PDF,1,render)
            with Image.open(render) as im:clean=im.convert('RGB').copy()
            payload['render_sha256']=hashlib.sha256(render.read_bytes()).hexdigest()
            for name in names:
                row={'variant':name,'status':'crash'};began=time.perf_counter()
                try:
                    image,note=make_variant(clean,name);image_path=Path(temporary)/(name+'.png');image.save(image_path)
                    row.update(note=note,image_sha256=hashlib.sha256(image_path.read_bytes()).hexdigest(),
                        image_mode=image.mode,processing_function=note['processing_function'],
                        processing_functions=note['processing_functions'],
                        injected_angle_degrees=note['injected_angle_degrees'],
                        estimated_angle_degrees=note['estimated_angle_degrees'])
                    predict_start=time.perf_counter();value=runtime.recognize(image_path)
                    row['seconds']=time.perf_counter()-predict_start
                    row.update(measure(reference,value['text']))
                    rule_start=time.perf_counter();review=rules_for_text(value['text'],service,'synthetic-'+name)
                    findings=review.get('compliance_result',{}).get('findings',[])
                    row.update(status='success',text=value['text'],table_count=len(value.get('tables') or []),
                        structure_lost=value['structure_lost'],engine=value['engine'],
                        fallback_reason=value.get('fallback_reason'),warnings=value.get('warnings',[]),
                        heading_present='买受人违约责任' in value['text'],
                        normalized_heading_present='买受人违约责任' in re.sub(r'\s+','',value['text']),
                        deskew=next((r for r in value.get('layout_audit',[]) if r.get('stage')=='deskew'),{}),
                        layout_audit=value.get('layout_audit',[]),conclusion_count=len(findings),
                        conclusion_status=review.get('compliance_result',{}).get('status'),
                        conclusion_clause_types=sorted({r.get('clause_type','') for r in findings}),
                        rule_seconds=time.perf_counter()-rule_start)
                    row.update(signature_region_counts(value))
                    if name=='rot2':
                        import numpy as np
                        from src.data_loader.ocr_deskew import preprocess_for_structure_ocr
                        corrected,_=preprocess_for_structure_ocr(np.asarray(image)[:,:,::-1])
                        after=Image.fromarray(corrected[:,:,::-1])
                        image.crop((0,round(image.height*.09),image.width,round(image.height*.35))).save(out.parent/'rot2_before_table.png')
                        after.crop((0,round(after.height*.09),after.width,round(after.height*.35))).save(out.parent/'rot2_after_table.png')
                except Exception as exc:
                    row.update(error_type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc(limit=6)[-2500:])
                row['total_variant_seconds']=time.perf_counter()-began;row['gates']=verdicts(row)
                payload['variants'].append(row)
                with (out.parent/'variants.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')
                print(json.dumps({k:row.get(k) for k in ('variant','status','cer','seconds','table_count','heading_present','normalized_heading_present')},ensure_ascii=False),flush=True)
    finally:
        runtime.close();service.stop_preparation()
        payload['workers_stopped']=all(w.process is None or w.process.poll() is not None for w in runtime.workers.values())
        payload['protocol_checks']=protocol_checks(payload['variants'],names)
        payload['unique_image_count']=len({r.get('image_sha256') for r in payload['variants'] if r.get('image_sha256')})
        write_json(out,payload)
    return 0 if len(payload['variants'])==len(names) and all(all(r['gates'].values()) for r in payload['variants']) and all(payload['protocol_checks'].values()) else 1

if __name__=='__main__':raise SystemExit(main())
