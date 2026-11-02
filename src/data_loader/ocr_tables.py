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
        self._ocr_shared=False;self.table_degraded_reason=None
        self._ocr_share_audit=None
        self._table_cancelled=threading.Event()

    def cancel_table_warmup(self,reason):
        self._table_cancelled.set()
        with self._lock:
            self.table_state='failed';self.table_reason=reason
            self.inner.use_table_recognition=False

    def _share_general_ocr(self,pipeline):
        """Let the table sub-pipeline reuse the layout OCR sub-pipeline.

        PaddleX 3.6.1 writes use_ocr_model=False inside the TableRecognition
        block, so the table pipeline owns no general_ocr_pipeline and its
        wired cell-split path raises AttributeError on text_rec_model. The
        parent layout pipeline already built a working OCR sub-pipeline, so
        sharing it replaces the upstream rebuild that would fetch server
        models we do not have offline.

        create_pipeline() hands back a parallel wrapper whose __getattr__ only
        forwards reads, so the attribute also has to be written onto the real
        inner pipeline instances (single device: _pipeline; multi device:
        every executor pipeline), otherwise the table branch still sees None.
        """
        parent=getattr(self.inner,'general_ocr_pipeline',None)
        audit={'stage':'ocr_component_share','parent_available':parent is not None,
               'available':False,'targets':[],'device_compatibility':'not_verified'}
        self._ocr_share_audit=audit
        if parent is None:
            audit['reason']='parent_ocr_unavailable'
            return False
        targets=[]
        def add(label,target):
            if target is None or any(target is item[1] for item in targets):return
            targets.append((label,target))
        inner=getattr(pipeline,'_pipeline',None)
        if inner is not pipeline:add('_pipeline',inner)
        executor=getattr(pipeline,'_executor',None)
        devices=getattr(executor,'pipelines',None)
        if devices is not None:
            for index,target in enumerate(devices):
                if target is not pipeline:add(f'_executor.pipelines[{index}]',target)
        if not targets:add('pipeline',pipeline)
        required={id(target) for _,target in targets}
        if not any(target is pipeline for _,target in targets):
            targets.append(('wrapper_compatibility',pipeline))
        for label,target in targets:
            record={'stage':'ocr_component_share_target','target':label,
                    'required':id(target) in required,'available':False}
            try:
                previous=getattr(target,'general_ocr_pipeline',None)
                if previous is None:
                    target.general_ocr_pipeline=parent
                record['available']=getattr(target,'general_ocr_pipeline',None) is not None
                record['status']='injected' if previous is None and record['available'] else 'already_available' if record['available'] else 'unavailable'
            except Exception as error:
                record.update(status='unavailable',error_type=type(error).__name__)
            audit['targets'].append(record)
        audit['available']=all(item['available'] for item in audit['targets'] if item['required'])
        if not audit['available']:audit['reason']='execution_target_ocr_unavailable'
        return audit['available']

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
                    if self._table_cancelled.is_set() or self._closed:
                        close=getattr(pipeline,'close',None)
                        if callable(close):close()
                        return
                    self._ocr_shared=self._share_general_ocr(pipeline)
                    if self._ocr_share_audit.get('reason')=='execution_target_ocr_unavailable':
                        raise OcrUnavailable('实际执行目标OCR组件未完整就绪，未挂入部分可用的表格流水线')
                    with self._lock:
                        if self._closed or self._table_cancelled.is_set():return
                        self.inner.table_recognition_pipeline=pipeline
                        self.inner.use_table_recognition=True
                        self.table_state='ready';self.table_reason='全部表格模型已就绪'
                        self.table_init_seconds=time.monotonic()-started
                    notify({'type':'table_ready','message':self.table_reason,'init_seconds':self.table_init_seconds})
                except Exception as error:
                    with self._lock:
                        if self._table_cancelled.is_set() or self._closed:return
                        self.table_state='failed';self.table_reason='表格模型加载失败（'+type(error).__name__+'），未宣称表格可用'
                        if (self._ocr_share_audit or {}).get('reason')=='execution_target_ocr_unavailable':
                            failed=[r['target'] for r in self._ocr_share_audit['targets'] if r['required'] and not r['available']]
                            self.table_reason+='；OCR组件注入失败目标：'+','.join(failed)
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
        self.table_degraded_reason=None
        with self._lock:
            kwargs['use_table_recognition']=self.table_state=='ready'
            try:
                result=list(self.base.predict(image,**kwargs))
            except AttributeError as error:
                # Graceful degradation: the table branch lost its OCR
                # component (upstream leaves general_ocr_pipeline None).
                # Re-run the page without table recognition so the layout
                # pipeline keeps plain text for the table region instead of
                # failing the whole page, and report the reason upstream.
                detail='共享父级OCR组件后仍失败' if self._ocr_shared else '未获得可用OCR组件'
                self.table_degraded_reason='表格识别子流水线缺少OCR组件（'+type(error).__name__+'，'+detail+'）；本页表格结构降级为纯文本'
                degraded=dict(kwargs);degraded['use_table_recognition']=False
                result=list(self.base.predict(image,**degraded))
        yield from result

    def close(self):
        self._table_cancelled.set()
        with self._lock:self._closed=True
        self.base.close()
