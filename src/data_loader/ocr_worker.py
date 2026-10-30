"""Private JSON-line OCR worker; models and native calls never load in the web process."""
from __future__ import annotations
import argparse
import contextlib
import json
import os
from pathlib import Path
import socket
import sys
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


def make_engine(engine,config):
    if config.get('extra_libs'):sys.path.insert(0,config['extra_libs'])
    # Stronger than skipping model-source checks: this worker cannot open sockets.
    def denied(*_a,**_kw):raise OSError('OCR offline worker denies network')
    socket.socket.connect=denied;socket.create_connection=denied
    if engine=='rapid':
        from rapidocr_onnxruntime import RapidOCR
        return RapidOCR(intra_op_num_threads=min(config['cpu_threads'],2),inter_op_num_threads=1)
    from .ocr_runtime import MODEL_NAMES
    directory=Path(config['model_root']).resolve()
    for name in MODEL_NAMES:
        if not all((directory/name/f).is_file() for f in ('inference.yml','inference.json','inference.pdiparams')):
            raise ValueError('结构模型未完整预置：'+name)
    # Paddle's Windows C++ file loader cannot open Unicode absolute paths.
    # Change only this private worker's cwd; native model paths stay ASCII and
    # still refer to the verified project-local files. No junction/subst/cache copy.
    os.chdir(directory)
    from paddleocr import PPStructureV3
    paths=dict(zip(('layout_detection','text_detection','text_recognition','table_classification',
                    'wired_table_structure_recognition','wireless_table_structure_recognition',
                    'wired_table_cells_detection','wireless_table_cells_detection'),MODEL_NAMES))
    options={key+'_model_dir':name for key,name in paths.items()}
    return PPStructureV3(**options,device='cpu',cpu_threads=config['cpu_threads'],
        text_detection_model_name='PP-OCRv5_mobile_det',text_recognition_model_name='PP-OCRv5_mobile_rec',
        use_table_recognition=True,use_region_detection=False,use_formula_recognition=False,
        use_chart_recognition=False,use_seal_recognition=False,use_doc_orientation_classify=False,
        use_doc_unwarping=False,use_textline_orientation=False,markdown_ignore_labels=[])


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
    result=list(pipe.predict(image,use_table_orientation_classify=False,markdown_ignore_labels=[]))
    parts=[];tables=[]
    for page in result:
        for block in page.get('parsing_res_list') or []:
            label=getattr(block,'label','');content=str(getattr(block,'content','') or '')
            if label=='table':
                rows,cells=table_rows(content)
                tables.append({'html':content,'rows':rows,'cells':cells,'verified':False})
                parts.append('\n'.join('\t'.join(row) for row in rows))
            elif content.strip():parts.append(content)
    return {'text':'\n\n'.join(parts),'tables':tables,'layout_reconstructed':True}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--engine',choices=('structure','rapid'),required=True)
    args=parser.parse_args();config=json.loads(sys.stdin.readline());start=time.monotonic()
    try:
        with contextlib.redirect_stdout(sys.stderr):pipe=make_engine(args.engine,config)
    except Exception as error:
        import traceback
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({'type':'startup_error','message':'OCR初始化失败（'+type(error).__name__+'）；请核对可选依赖和完整离线模型。'},ensure_ascii=True),flush=True)
        return 1
    print(json.dumps({'type':'ready','init_seconds':time.monotonic()-start}),flush=True)
    for line in sys.stdin:
        request=json.loads(line);response={'type':'result','id':request['id']}
        try:
            with contextlib.redirect_stdout(sys.stderr):response['value']=predict(args.engine,pipe,request['path'])
        except Exception as error:response['error']='OCR识别失败（'+type(error).__name__+'），本页尚未核验。'
        print(json.dumps(response,ensure_ascii=True),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
