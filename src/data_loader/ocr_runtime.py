"""Opt-in, offline OCR workers. Importing this module never imports a model."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[2]
MODEL_NAMES=('PP-DocLayout_plus-L','PP-OCRv5_mobile_det','PP-OCRv5_mobile_rec',
             'PP-LCNet_x1_0_table_cls','SLANeXt_wired','SLANet_plus',
             'RT-DETR-L_wired_table_cell_det','RT-DETR-L_wireless_table_cell_det')
BASE_MODEL_NAMES=MODEL_NAMES[:3]
TABLE_MODEL_NAMES=MODEL_NAMES[3:]
MODEL_FILES = ("inference.yml", "inference.json", "inference.pdiparams")


def missing_ocr_models(root, names=MODEL_NAMES) -> list[str]:
    directory = Path(root)
    return [name for name in names if not all((directory / name / filename).is_file() for filename in MODEL_FILES)]


class OcrUnavailable(RuntimeError):
    pass


class OcrPreparing(OcrUnavailable):
    """Explicit pending capability; never substitute Rapid just to appear ready."""
    def __init__(self,message,*,retry_after_seconds=5,phase='table'):
        self.retry_after_seconds=max(1,int(retry_after_seconds));self.phase=phase
        self.queue_state='warming_not_submitted'
        super().__init__(message+f'；尚未进入审查队列，请在{self.retry_after_seconds}秒后重试（重试间隔不是就绪保证）。')


@dataclass(frozen=True)
class OcrSettings:
    enabled: bool=False
    model_root: str=str(ROOT/'.runtime/ocr-models')
    extra_libs: str=str(ROOT/'.runtime/ocr-extras')
    page_timeout: float=120
    startup_timeout: float=180
    cpu_threads: int=8
    table_startup_timeout: float=120

    @classmethod
    def from_environment(cls):
        try:
            timeout=float(os.environ.get('CONTRACT_REVIEW_OCR_PAGE_TIMEOUT','120'))
            startup=float(os.environ.get('CONTRACT_REVIEW_OCR_STARTUP_TIMEOUT','180'))
            table=float(os.environ.get('CONTRACT_REVIEW_OCR_TABLE_STARTUP_TIMEOUT','120'))
            threads=int(os.environ.get('CONTRACT_REVIEW_OCR_CPU_THREADS','8'))
            if not 1<=timeout<=120 or not 1<=startup<=300 or not 1<=table<=600 or not 1<=threads<=8:raise ValueError()
        except (ValueError,TypeError):
            raise OcrUnavailable('OCR时间/线程配置无效；未加载模型。') from None
        return cls(os.environ.get('CONTRACT_REVIEW_OCR_ENABLED')=='1',
                   os.environ.get('CONTRACT_REVIEW_OCR_MODEL_ROOT',str(ROOT/'.runtime/ocr-models')),
                   os.environ.get('CONTRACT_REVIEW_OCR_EXTRA_LIBS',str(ROOT/'.runtime/ocr-extras')),timeout,startup,threads,table)


class _Worker:
    def __init__(self,engine,settings):
        self.engine,self.settings=engine,settings
        self.state='not_started';self.reason='尚未预热';self.init_seconds=None
        self.process=None;self.responses=queue.Queue();self.started=threading.Event()
        self._log=None;self._closed=False
        self._lifecycle_lock=threading.Lock()
        self.table_state='not_started' if engine=='structure' else 'not_applicable'
        self.table_reason='尚未加载';self.table_init_seconds=None
        self.ready_elapsed_seconds=None;self.full_ready_elapsed_seconds=None
        self._process_start=None;self.table_done=threading.Event()
        self._table_started=None;self._table_expired=threading.Event();self._stdin_lock=threading.Lock()

    def start(self):
        with self._lifecycle_lock:
            if self._closed:return
            self._start()

    def _start(self):
        self.state='preparing';self.reason='模型在独立进程预热中'
        folder=ROOT/'.runtime/ocr-workers';folder.mkdir(parents=True,exist_ok=True)
        self._log=(folder/(self.engine+'-'+str(uuid4())+'.stderr.txt')).open('wb')
        env={k:v for k,v in os.environ.items() if not any(s in k.upper() for s in ('API_KEY','JWT_SECRET','PASSWORD','DATABASE_URL','SMTP','PROXY'))}
        env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',NO_PROXY='*',OMP_NUM_THREADS='1',
                   OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',HF_HUB_OFFLINE='1',PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',
                   PADDLE_PDX_EAGER_INIT='False',
                   PADDLE_PDX_CACHE_HOME=str(folder/'cache'),HF_HOME=str(folder/'huggingface'),XDG_CACHE_HOME=str(folder/'cache'))
        flags=(subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name=='nt' else 0
        try:
            self._process_start=time.monotonic()
            self.process=subprocess.Popen([sys.executable,'-B','-m','src.data_loader.ocr_worker','--engine',self.engine],
                cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self._log,
                text=True,encoding='utf-8',creationflags=flags)
            self.process.stdin.write(json.dumps({'model_root':self.settings.model_root,'extra_libs':self.settings.extra_libs,
                                               'cpu_threads':self.settings.cpu_threads})+'\n');self.process.stdin.flush()
            threading.Thread(target=self._listen,daemon=True).start()
            threading.Thread(target=self._startup_deadline,daemon=True).start()
        except Exception:
            self.state='failed';self.reason='OCR工作进程启动失败';self.started.set()

    def _listen(self):
        try:
            for line in self.process.stdout:
                try:message=json.loads(line)
                except (ValueError,TypeError):continue
                if self._closed:break
                if message.get('type')=='ready':
                    self.reason='基础OCR离线工作进程就绪；表格状态另列';self.init_seconds=message.get('init_seconds')
                    self.ready_elapsed_seconds=time.monotonic()-self._process_start if self._process_start is not None else None
                    self.table_state=message.get('table_state','ready' if self.engine=='structure' else 'not_applicable')
                    self.state='ready';self.started.set()
                    if self.table_state in ('ready','not_applicable'):self.table_done.set()
                    else:
                        self._table_started=time.monotonic()
                        threading.Thread(target=self._table_deadline,daemon=True).start()
                elif message.get('type') in ('table_preparing','table_ready','table_error'):
                    with self._lifecycle_lock:
                        if self._closed or self._table_expired.is_set():continue
                        next_state={'table_preparing':'preparing','table_ready':'ready','table_error':'failed'}[message['type']]
                        self.table_reason=message.get('message','')
                        self.table_init_seconds=message.get('init_seconds')
                        if next_state=='ready':self.full_ready_elapsed_seconds=time.monotonic()-self._process_start
                        self.table_state=next_state
                        if self.table_state in ('ready','failed'):self.table_done.set()
                elif message.get('type')=='startup_error':
                    self.state='failed';self.reason=message.get('message','OCR初始化失败');self.started.set()
                elif message.get('type')=='result':self.responses.put(message)
        finally:
            if not self._closed and self.state!='failed':self.state='failed';self.reason='OCR工作进程已退出'
            if not self._closed and self.engine=='structure' and self.table_state in ('not_started','preparing'):
                self.table_state='failed';self.table_reason=self.reason
            self.table_done.set()
            self.started.set()

    def _startup_deadline(self):
        if not self.started.wait(self.settings.startup_timeout):self.stop('OCR后台加载超时，未自动重试')

    def _table_deadline(self):
        began=self._table_started if self._table_started is not None else time.monotonic()
        left=max(0,self.settings.table_startup_timeout-(time.monotonic()-began))
        if not self.table_done.wait(left):
            with self._lifecycle_lock:
                if self._closed or self.table_done.is_set():return
                self._table_expired.set();self.table_state='failed'
                self.table_reason='表格模型独立预热预算耗尽；基础OCR仍可用，未终止进程'
                self.table_done.set()
                if self.process is not None:
                    try:self._send({'type':'cancel_table_warmup','reason':self.table_reason})
                    except (OSError,ValueError):pass

    def _send(self,message):
        with self._stdin_lock:
            self.process.stdin.write(json.dumps(message)+'\n');self.process.stdin.flush()

    def stop(self,reason='OCR工作进程已停止'):
        with self._lifecycle_lock:self._stop(reason)

    def _stop(self,reason):
        self._closed=True;self.state='failed';self.reason=reason;self.started.set()
        if self.engine=='structure':self.table_state='stopped';self.table_reason=reason
        self.table_done.set()
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)
        if self._log is not None:self._log.close()

    def call(self,path,timeout):
        if self.state!='ready':raise OcrUnavailable(self.reason)
        request_id=str(uuid4());start=time.monotonic()
        try:
            self._send({'id':request_id,'path':str(Path(path).resolve())})
        except (OSError,ValueError):
            self.stop('OCR工作进程通信失败');raise OcrUnavailable(self.reason) from None
        while True:
            left=timeout-(time.monotonic()-start)
            if left<=0:
                self.stop('OCR单页识别超时，工作进程已终止');raise OcrUnavailable(self.reason)
            try:message=self.responses.get(timeout=min(left,.2))
            except queue.Empty:
                if self.state!='ready':raise OcrUnavailable(self.reason)
                continue
            if message.get('id')!=request_id:continue
            if message.get('error_code')=='preparing':raise OcrPreparing(message.get('error','表格正在预热，请稍后重试'))
            if message.get('error'):raise OcrUnavailable(message['error'])
            value=message.get('value')
            if not isinstance(value,dict) or not isinstance(value.get('text'),str) or not value['text'].strip():raise OcrUnavailable('OCR未返回可用文字')
            return value


class OcrRuntime:
    def __init__(self,settings,worker_factory=_Worker):
        self.settings=settings;self.workers={k:worker_factory(k,settings) for k in ('structure','rapid')}
        self._started=False;self._start_lock=threading.Lock();self._recognize_lock=threading.Lock()
        self._closed=threading.Event()

    def start(self):
        if not self.settings.enabled:return
        with self._start_lock:
            if self._started:return
            self._started=True
        # No model imports, process construction or waiting on the HTTP thread.
        def launch():
            for worker in self.workers.values():
                if self._closed.is_set():break
                worker.start()
        threading.Thread(target=launch,name='ocr-background-prewarm',daemon=True).start()

    def close(self):
        self._closed.set()
        for worker in self.workers.values():worker.stop()

    def status(self):
        if not self.settings.enabled:return {'state':'disabled','message':'OCR兜底未启用；无文字层页会明确提示未审查。','primary':'not_started','fallback':'not_started'}
        a,b=self.workers['structure'],self.workers['rapid']
        state=('not_started' if not self._started and not self._closed.is_set() else
               'ready' if a.state=='ready' else 'degraded' if a.state=='failed' and b.state=='ready' else
               'unavailable' if a.state==b.state=='failed' else 'preparing')
        table_state=getattr(a,'table_state','ready')
        if state=='ready' and table_state in ('not_started','preparing'):state='text_ready'
        if state=='ready' and table_state=='failed':state='table_unavailable'
        message={'ready':'结构OCR已就绪；模型重建的版面和表格需人工核对。',
                 'not_started':'OCR已配置启用但尚未启动后台预热；请启动服务后等待就绪。',
                 'text_ready':'基础文字结构OCR已就绪；表格模型尚在后台预热，含表格页面请等待完整就绪后重试。',
                 'table_unavailable':'基础文字结构OCR可用，但表格模型加载失败；表格请求将明确失败或标注Rapid降级。',
                 'degraded':'结构OCR不可用，RapidOCR可降级；未做版面还原，表格结构会丢失。',
                 'unavailable':'OCR主路与降级均不可用，不能将未识别图像当作已审查正文。',
                 'preparing':'OCR正在后台预热，首次扫描请等待状态就绪后重试；文字层PDF仍直接读取。'}[state]
        return {'state':state,'message':message,'primary':a.state,'fallback':b.state,
                'primary_reason':a.reason,'fallback_reason':b.reason,
                'table':{'state':table_state,'reason':getattr(a,'table_reason',None),
                         'init_seconds':getattr(a,'table_init_seconds',None)},
                'init_seconds':{**{k:w.init_seconds for k,w in self.workers.items()},'table':getattr(a,'table_init_seconds',None)},
                'init_seconds_basis':'structure=基础模型初始化含导入；table=表格后台阶段；完整进程就绪耗时另列，未完成为null',
                'process_start_to_base_ready_seconds':getattr(a,'ready_elapsed_seconds',None),
                'process_start_to_full_ready_seconds':getattr(a,'full_ready_elapsed_seconds',None),
                'startup_budgets':{'base_seconds':self.settings.startup_timeout,
                    'table_seconds':self.settings.table_startup_timeout,
                    'base_remaining_budget_seconds':max(0,math.ceil(self.settings.startup_timeout-(time.monotonic()-a._process_start)))
                        if a.state=='preparing' and getattr(a,'_process_start',None) is not None else None,
                    'table_remaining_budget_seconds':max(0,math.ceil(self.settings.table_startup_timeout-(time.monotonic()-a._table_started)))
                        if table_state=='preparing' and getattr(a,'_table_started',None) is not None else None,
                    'meaning':'remaining allowed initialization time, not predicted readiness'},
                'queue_state':'warming_not_submitted' if state in ('preparing','text_ready') else 'not_queued'}

    def recognize(self,path,timeout=None):
        if not self.settings.enabled:raise OcrUnavailable('OCR兜底未启用')
        try:
            budget=float(self.settings.page_timeout if timeout is None else timeout)
            if not math.isfinite(budget) or budget<=0:raise ValueError()
        except (ValueError,TypeError):
            raise OcrUnavailable('OCR单页总预算已耗尽或无效，未派发识别任务') from None
        if not self._started:
            self.start();raise OcrPreparing('OCR正在后台预热',phase='base')
        if not self._recognize_lock.acquire(blocking=False):raise OcrUnavailable('另一页正在OCR识别，请稍后重试')
        try:
            deadline=time.monotonic()+min(budget,self.settings.page_timeout)
            primary=self.workers['structure'];fallback=self.workers['rapid']
            reason=primary.reason
            if primary.state in ('not_started','preparing'):raise OcrPreparing('OCR正在后台预热',phase='base')
            if primary.state=='ready':
                try:
                    value=primary.call(path,max(.1,(deadline-time.monotonic())*.8))
                    if time.monotonic()>=deadline:raise OcrUnavailable('OCR单页总预算已耗尽')
                    return {**value,'engine':'pp_structure_v3_mobile','structure_lost':bool(value.get('structure_lost'))}
                except OcrPreparing:
                    if getattr(primary,'table_state',None)!='failed':raise
                    reason=getattr(primary,'table_reason','表格模型已失败，不能继续标为预热')
                except OcrUnavailable as error:reason=str(error)
            if fallback.state!='ready':raise OcrUnavailable('结构OCR失败且RapidOCR未就绪；'+reason)
            left=deadline-time.monotonic()
            if left<=0:raise OcrUnavailable('OCR单页总预算已耗尽')
            value=fallback.call(path,left)
            if time.monotonic()>=deadline:raise OcrUnavailable('OCR单页总预算已耗尽')
            return {**value,'engine':'rapidocr_onnx','structure_lost':True,'fallback_reason':reason}
        finally:self._recognize_lock.release()


_runtime=None
_runtime_lock=threading.Lock()
def get_ocr_runtime():
    global _runtime
    settings=OcrSettings.from_environment()
    with _runtime_lock:
        if _runtime is None or _runtime.settings!=settings or _runtime._closed.is_set():
            if _runtime is not None:_runtime.close()
            _runtime=OcrRuntime(settings)
        return _runtime


def ocr_status():
    try:return get_ocr_runtime().status()
    except OcrUnavailable as error:return {'state':'unavailable','message':str(error)}
