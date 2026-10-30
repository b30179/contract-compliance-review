"""Shared base pipeline with separately observable background table initialization."""
from __future__ import annotations
from pathlib import Path
from importlib import metadata
import threading,time
from .ocr_runtime import OcrPreparing,OcrUnavailable,TABLE_MODEL_NAMES


def validate_sdk():
    """The internal pipeline adapter is verified only against these exact SDKs."""
    for name,version in (('paddleocr','3.6.0'),('paddlex','3.6.1'),('paddlepaddle','3.2.0')):
        if metadata.version(name)!=version:
            raise ValueError('结构OCR内部适配版本不匹配：'+name+'；未宣称就绪')


class StructuralEngine:
    def __init__(self,base,model_root,*,table_factory=None):
        self.base=base;self.model_root=Path(model_root)
        self.inner=getattr(base.paddlex_pipeline,'_pipeline',None)
        if self.inner is None or not callable(getattr(self.inner,'create_pipeline',None)) or not hasattr(self.inner,'layout_det_model'):
            raise ValueError('PaddleX内部流水线接口不匹配；未宣称结构主路就绪')
        self.table_config=base._merged_paddlex_config.get('SubPipelines',{}).get('TableRecognition')
        if not isinstance(self.table_config,dict):raise ValueError('缺少原始表格子流水线配置')
        self._factory=table_factory or (lambda:self.inner.create_pipeline(self.table_config))
        self.table_state='not_started';self.table_reason='表格尚未开始预热';self.table_init_seconds=None
        self._lock=threading.RLock();self._start_lock=threading.Lock();self._thread=None;self._closed=False

    def start_table_warmup(self,notify):
        with self._start_lock:
            if self._thread is not None or self._closed:return
            self.table_state='preparing';self.table_reason='五个表格模型正在后台预热'
            notify({'type':'table_preparing','message':self.table_reason})
            def load():
                started=time.monotonic()
                try:
                    for name in TABLE_MODEL_NAMES:
                        if not all((self.model_root/name/f).is_file() for f in ('inference.yml','inference.json','inference.pdiparams')):
                            raise ValueError('表格模型未完整预置')
                    pipeline=self._factory()
                    with self._lock:
                        if self._closed:return
                        self.inner.table_recognition_pipeline=pipeline
                        self.inner.use_table_recognition=True
                        self.table_state='ready';self.table_reason='全部表格模型已就绪'
                        self.table_init_seconds=time.monotonic()-started
                    notify({'type':'table_ready','message':self.table_reason,'init_seconds':self.table_init_seconds})
                except Exception as error:
                    with self._lock:
                        self.table_state='failed';self.table_reason='表格模型加载失败（'+type(error).__name__+'），未宣称表格可用'
                        self.table_init_seconds=time.monotonic()-started
                    notify({'type':'table_error','message':self.table_reason,'init_seconds':self.table_init_seconds})
            self._thread=threading.Thread(target=load,name='table-model-prewarm',daemon=True);self._thread.start()

    def predict(self,image,**kwargs):
        if self._closed:raise OcrUnavailable('结构OCR工作进程已停止')
        if self.table_state!='ready':
            detections=list(self.inner.layout_det_model.predict(image))
            contains_table=any(box.get('label')=='table' for result in detections for box in result.get('boxes') or [])
            if contains_table and self.table_state!='ready':
                if self.table_state=='failed':raise OcrUnavailable('表格模型加载失败，本页未获完整表格识别')
                raise OcrPreparing('表格模型正在后台预热，请稍后重试；未返回拍平或空正文')
        with self._lock:
            kwargs['use_table_recognition']=self.table_state=='ready'
            result=list(self.base.predict(image,**kwargs))
        yield from result

    def close(self):
        with self._lock:self._closed=True
        self.base.close()
