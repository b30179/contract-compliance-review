"""Private JSON-line OCR worker; models and native calls never load in the web process."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]


def table_rows(html):
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(html,'html.parser')
    tables=soup.find_all('table')
    if len(tables)!=1:raise ValueError('OCR表格结构无效')
    rows=[];cells=[]
    for n,tr in enumerate(tables[0].find_all('tr')):
        if n>=200:raise ValueError('OCR表格过大')
        values=[]
        for td in tr.find_all(['td','th'],recursive=False):
            text=td.get_text(' ',strip=True)
            row_span=int(td.get('rowspan',1));col_span=int(td.get('colspan',1))
            if not 1<=row_span<=200 or not 1<=col_span<=50:raise ValueError('OCR表格合并范围无效')
            values.append(text);cells.append({'row':n,'text':text,'rowspan':row_span,'colspan':col_span})
        rows.append(values)
    if not rows or not cells:raise ValueError('OCR表格为空')
    return rows,cells


def table_body(rows,cells):
    """Change signature reading order only; preserve every cell and its spans."""
    row_major='\n'.join('\t'.join(row) for row in rows)
    occupied=set();anchors=[];width=0
    for cell in cells:
        row=cell['row'];col=0
        while (row,col) in occupied:col+=1
        end=col+cell['colspan'];width=max(width,end)
        for rr in range(row,row+cell['rowspan']):
            for cc in range(col,end):occupied.add((rr,cc))
        anchors.append((row,col,end,cell['text']))
    if width not in (2,4) or len(rows)<2:return row_major
    middle=width//2
    if any(col<middle<end for _,col,end,_ in anchors):return row_major
    head=[a for a in anchors if a[0]==0]
    if len(head)!=2 or head[0][1:3]!=(0,middle) or head[1][1:3]!=(middle,width):return row_major
    first=[re.sub(r'[\s：:（）()章签字盖章]+','',text) for row,_,_,text in anchors if row==0]
    pairs=(('出卖人','买受人'),('卖方','买方'),('甲方','乙方'),('出租人','承租人'),('委托人','受托人'))
    if tuple(first) not in pairs:return row_major
    sides=[[a for a in anchors if (a[1]<middle)==left] for left in (True,False)]
    signature_fields=('章','签字','代表人','住所','营业执照','开户银行','税号','邮政编码','电话','传真')
    if any(sum(field in ''.join(a[3] for a in side[1:]) for field in signature_fields)<2 for side in sides):return row_major
    paragraphs=[]
    for side in sides:
        lines=[]
        for row in range(len(rows)):
            values=[text for rr,_,_,text in side if rr==row]
            lines.extend(re.sub(r'(?<=[：:])\s*(?=法定代表人[：:])','\n',value) for value in values if value)
        paragraphs.append('\n'.join(lines))
    return '\n\n'.join(paragraphs)


def structure_result(result):
    from .ocr_layout import backfill_parts
    from .ocr_table_order import body_covered_by_geometry,geometry_table_body
    parts=[];tables=[];audits=[];warnings=[];degraded=[]
    for number,page in enumerate(result,1):
        blocks=list(page.get('parsing_res_list') or []);rendered=[]
        order_audits=[];order_warnings=[];page_degraded=[]
        for block in blocks:
            label=getattr(block,'label','');content=str(getattr(block,'content','') or '')
            if label=='table':
                try:
                    rows,cells=table_rows(content)
                except ValueError as error:
                    # 表格结构不可解析：就地降级为纯文本，整页继续出结果
                    from bs4 import BeautifulSoup
                    plain=BeautifulSoup(content,'html.parser').get_text(' ',strip=True)
                    page_degraded.append({'stage':'table_parse','reason':str(error),'text_length':len(plain)})
                    rendered.append(plain)
                    continue
                tables.append({'html':content,'rows':rows,'cells':cells,'verified':False})
                body=table_body(rows,cells)
                ordered,order_audit=geometry_table_body(rows,cells,page.get('overall_ocr_res'),getattr(block,'bbox',None))
                order_audit['table_index']=len(tables)-1
                if ordered is not None:
                    if body_covered_by_geometry(body,ordered):
                        body=ordered
                        order_audits.append(order_audit)
                        order_warnings.append('表格阅读顺序按检测几何重建（以检测框的行/列位置还原阅读顺序）。')
                    else:
                        order_audits.append({**order_audit,'applied':False,'reason':'body_not_covered'})
                rendered.append(body)
            else:rendered.append(content)
        recovered,audit,page_warnings=backfill_parts(blocks,rendered,page.get('overall_ocr_res'))
        parts.extend(recovered)
        entry={'page':number,'stage':'layout_backfill',**audit}
        if order_audits:entry['table_order']=order_audits
        if page_degraded:entry['table_degraded']=page_degraded
        audits.append(entry)
        warnings.extend(order_warnings);warnings.extend(page_warnings)
        if page_degraded:
            warnings.append('第%d页有%d个表格结构无法解析，已降级为纯文本正文保留，表格关系需人工核对。'%(number,len(page_degraded)))
            for item in page_degraded:degraded.append({**item,'page':number})
    payload={'text':'\n\n'.join(parts),'tables':tables,'layout_reconstructed':True,'layout_audit':audits,'warnings':warnings}
    if degraded:
        payload['structure_lost']=True
        payload['table_degraded']=degraded
        payload['fallback_reason']='；'.join(dict.fromkeys(item['reason'] for item in degraded))
    return payload


def make_engine(engine,config):
    if config.get('extra_libs'):sys.path.insert(0,config['extra_libs'])
    if engine!='rapid':
        from .ocr_tables import validate_sdk
        validate_sdk()
    # Stronger than skipping model-source checks: this worker cannot open sockets.
    def denied(*_a,**_kw):raise OSError('OCR offline worker denies network')
    socket.socket.connect=denied;socket.create_connection=denied
    if engine=='rapid':
        from rapidocr_onnxruntime import RapidOCR
        return RapidOCR(intra_op_num_threads=min(config['cpu_threads'],2),inter_op_num_threads=1)
    from .ocr_runtime import MODEL_NAMES,BASE_MODEL_NAMES
    directory=Path(config['model_root']).resolve()
    for name in BASE_MODEL_NAMES:
        if not all((directory/name/f).is_file() for f in ('inference.yml','inference.json','inference.pdiparams')):
            raise ValueError('结构模型未完整预置：'+name)
    # Paddle's Windows C++ file loader cannot open Unicode absolute paths.
    # Change only this private worker's cwd; native model paths stay ASCII and
    # still refer to the verified project-local files. No junction/subst/cache copy.
    os.chdir(directory)
    os.environ['PADDLE_PDX_EAGER_INIT']='False'
    from paddleocr import PPStructureV3
    paths=dict(zip(('layout_detection','text_detection','text_recognition','table_classification',
                    'wired_table_structure_recognition','wireless_table_structure_recognition',
                    'wired_table_cells_detection','wireless_table_cells_detection'),MODEL_NAMES))
    options={key+'_model_dir':name for key,name in paths.items()}
    base=PPStructureV3(**options,device='cpu',cpu_threads=config['cpu_threads'],
        text_detection_model_name='PP-OCRv5_mobile_det',text_recognition_model_name='PP-OCRv5_mobile_rec',
        use_table_recognition=False,use_region_detection=False,use_formula_recognition=False,
        use_chart_recognition=False,use_seal_recognition=False,use_doc_orientation_classify=False,
        use_doc_unwarping=False,use_textline_orientation=False,markdown_ignore_labels=[])
    from .ocr_tables import StructuralEngine
    return StructuralEngine(base,directory)


def predict(engine,pipe,path):
    path=Path(path).resolve()
    if not path.is_relative_to(ROOT/'.runtime') or not path.is_file():raise ValueError('OCR只接受本项目受控临时图像')
    from PIL import Image
    import numpy as np
    with Image.open(path) as im:
        if im.width*im.height>8_000_000:raise ValueError('OCR单页图像超过像素上限')
        image=np.asarray(im.convert('RGB'))[:,:,::-1].copy()
    if engine=='rapid':
        result,_=pipe(image)
        return {'text':'\n'.join(r[1] for r in result or []),'tables':[],'layout_reconstructed':False}
    from .ocr_deskew import preprocess_for_structure_ocr
    image,deskew_audit=preprocess_for_structure_ocr(image)
    result=list(pipe.predict(image,use_table_orientation_classify=False,markdown_ignore_labels=[]))
    payload=structure_result(result)
    payload.setdefault('layout_audit',[]).append({'page':0,'stage':'deskew',**deskew_audit})
    share_audit=getattr(pipe,'_ocr_share_audit',None)
    if share_audit:
        payload.setdefault('layout_audit',[]).append(dict(share_audit))
    reason=getattr(pipe,'table_degraded_reason',None)
    if reason:
        payload['structure_lost']=True
        payload['fallback_reason']=reason
        payload.setdefault('warnings',[]).append(reason)
        payload.setdefault('layout_audit',[]).append({'page':0,'stage':'table_pipeline','degraded':True,'reason':reason})
    if deskew_audit.get('applied'):
        payload.setdefault('warnings',[]).append(
            '桌面纠偏已应用：估计角 %.2f°（旋转不裁剪、白色填充，未切表格边框）。'%float(deskew_audit['angle']))
    return payload


def main():
    from .ocr_runtime import OcrPreparing
    protocol=sys.stdout;sys.stdout=sys.stderr;protocol_lock=threading.Lock()
    def send(value):
        with protocol_lock:
            protocol.write(json.dumps(value,ensure_ascii=True)+'\n');protocol.flush()
    parser=argparse.ArgumentParser();parser.add_argument('--engine',choices=('structure','rapid'),required=True)
    args=parser.parse_args();config=json.loads(sys.stdin.readline());start=time.monotonic()
    try:
        pipe=make_engine(args.engine,config)
    except Exception as error:
        import traceback
        traceback.print_exc(file=sys.stderr)
        send({'type':'startup_error','message':'OCR初始化失败（'+type(error).__name__+'）；请核对可选依赖和完整离线模型。'})
        return 1
    send({'type':'ready','init_seconds':time.monotonic()-start,'table_state':getattr(pipe,'table_state','not_applicable')})
    if args.engine=='structure':pipe.start_table_warmup(send)
    for line in sys.stdin:
        request=json.loads(line)
        if request.get('type')=='cancel_table_warmup':
            pipe.cancel_table_warmup(request['reason']);continue
        response={'type':'result','id':request['id']}
        try:
            response['value']=predict(args.engine,pipe,request['path'])
        except OcrPreparing as error:response.update(error=str(error),error_code='preparing')
        except Exception as error:response['error']='OCR识别失败（'+type(error).__name__+'），本页尚未核验。'
        send(response)
    return 0

if __name__=='__main__':raise SystemExit(main())
