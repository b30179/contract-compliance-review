"""C2 failure injection and real process cancellation; not scan-PDF acceptance."""
from pathlib import Path
from types import SimpleNamespace
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from src.data_loader.documents import ROOT, _read_pdf
from src.data_loader.ocr_runtime import MODEL_NAMES, OcrRuntime, OcrSettings, OcrUnavailable, _Worker


class W7AdversarialTests(unittest.TestCase):
    def setUp(self):
        folder=ROOT/'.runtime/tests';folder.mkdir(parents=True,exist_ok=True)
        self.temporary=tempfile.TemporaryDirectory(prefix='w7-c2-',dir=folder)
        self.folder=Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def protocol_worker(self,code):
        worker=_Worker('structure',OcrSettings(enabled=True))
        worker.process=subprocess.Popen([sys.executable,'-B','-u','-c',code],cwd=ROOT/'.runtime',
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            text=True,encoding='utf-8')
        threading.Thread(target=worker._listen,daemon=True).start()
        self.assertTrue(worker.started.wait(5))
        self.assertEqual(worker.state,'ready')
        self.addCleanup(worker.stop)
        return worker

    def runtime(self):
        def factory(engine,settings):
            return SimpleNamespace(state='not_started',reason='test fixture',init_seconds=None,
                call=Mock(return_value={'text':'合同100元','tables':[]}),stop=Mock(),start=Mock())
        return OcrRuntime(OcrSettings(enabled=True),worker_factory=factory)

    def test_relative_image_path_survives_different_worker_cwd(self):
        path=self.folder/'input.txt';path.write_text('path verification',encoding='utf-8')
        worker=self.protocol_worker('''import json,sys
from pathlib import Path
print(json.dumps({'type':'ready'}),flush=True)
for line in sys.stdin:
    request=json.loads(line);p=Path(request['path'])
    response={'type':'result','id':request['id']}
    if p.is_file():response['value']={'text':p.read_text(encoding='utf-8')}
    else:response['error']='image resolved against worker cwd'
    print(json.dumps(response),flush=True)
''')
        self.assertEqual(worker.call(path.relative_to(ROOT),2)['text'],'path verification')

    def test_enabled_but_unstarted_does_not_claim_background_prewarm(self):
        runtime=self.runtime();status=runtime.status()
        self.assertEqual(status['state'],'not_started')
        self.assertIn('尚未启动',status['message'])
        self.assertFalse(runtime._started)

    def read_short_page(self,resources,contents=None):
        page=SimpleNamespace(extract_text=lambda:'扫描文件标题',
            get=lambda key:resources if key=='/Resources' else None,get_contents=lambda:contents)
        reader=SimpleNamespace(is_encrypted=False,pages=[page])
        runtime=Mock();runtime.recognize.return_value={'text':'扫描文件标题\n付款100元',
            'engine':'pp_structure_v3_mobile','structure_lost':False,'tables':[]}
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'1'}), \
                patch('pypdf.PdfReader',return_value=reader), \
                patch('src.data_loader.documents._render_pdf_page'), \
                patch('src.data_loader.ocr_runtime.get_ocr_runtime',return_value=runtime):
            result=_read_pdf(self.folder/'routing-fixture.pdf')
        return result,runtime

    def test_short_text_over_nested_form_image_requests_ocr(self):
        from pypdf.generic import DictionaryObject,NameObject
        def dictionary(**values):return DictionaryObject({NameObject('/'+k):v for k,v in values.items()})
        image=dictionary(Subtype=NameObject('/Image'))
        form=dictionary(Subtype=NameObject('/Form'),Resources=dictionary(XObject=dictionary(Im=image)))
        (_,_,metadata),runtime=self.read_short_page(dictionary(XObject=dictionary(Fm=form)))
        runtime.recognize.assert_called_once()
        self.assertEqual(metadata['input_text_source'],'mixed_ocr')
        self.assertEqual(metadata['input_ocr_pages'][0]['source'],'ocr')

    def test_short_text_over_inline_image_requests_ocr(self):
        from pypdf.generic import ContentStream,DecodedStreamObject
        stream=DecodedStreamObject();stream.set_data(b'BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\xff\xff\nEI\n')
        content=ContentStream(stream,None)
        (_,_,metadata),runtime=self.read_short_page(None,content)
        runtime.recognize.assert_called_once()
        self.assertEqual(metadata['input_text_source'],'mixed_ocr')

    def test_cyclic_form_without_image_preserves_short_text(self):
        from pypdf.generic import DictionaryObject,NameObject
        form=DictionaryObject({NameObject('/Subtype'):NameObject('/Form')})
        resources=DictionaryObject({NameObject('/XObject'):DictionaryObject({NameObject('/Fm'):form})})
        form[NameObject('/Resources')]=resources
        (_,_,metadata),runtime=self.read_short_page(resources)
        runtime.recognize.assert_not_called()
        self.assertEqual(metadata['input_text_source'],'text_layer')

    def test_expired_page_budget_never_dispatches_a_model(self):
        runtime=self.runtime();runtime._started=True
        for worker in runtime.workers.values():worker.state='ready'
        for expired in (0,-1,float('nan')):
            with self.subTest(timeout=expired),self.assertRaises(OcrUnavailable):
                runtime.recognize(self.folder/'unused.png',timeout=expired)
        for worker in runtime.workers.values():worker.call.assert_not_called()

    def test_actual_stalled_process_is_terminated_on_timeout(self):
        worker=self.protocol_worker("import json,time;print(json.dumps({'type':'ready'}),flush=True);time.sleep(30)")
        start=time.monotonic()
        with self.assertRaisesRegex(OcrUnavailable,'进程已终止'):
            worker.call(self.folder/'unused.png',.1)
        self.assertIsNotNone(worker.process.poll())
        self.assertLess(time.monotonic()-start,3)
        self.assertEqual(worker.state,'failed')
        with self.assertRaises(OcrUnavailable):worker.call(self.folder/'unused.png',.1)

    def startup_failure(self,engine,extra='',model_root=None):
        worker=_Worker(engine,OcrSettings(enabled=True,startup_timeout=10,
            model_root=str(model_root or ROOT/'.runtime/ocr-models'),extra_libs=str(extra)))
        self.addCleanup(worker.stop);worker.start()
        self.assertTrue(worker.started.wait(10))
        self.assertEqual(worker.state,'failed')
        with self.assertRaises(OcrUnavailable):worker.call(self.folder/'unused.png',1)
        worker.process.wait(timeout=5)
        return worker

    def test_missing_model_is_a_real_worker_startup_failure(self):
        self.startup_failure('structure',model_root=self.folder/'missing-models')

    def test_injected_missing_dependency_is_a_real_worker_startup_failure(self):
        # Shadow only this private child's import, without changing installed packages.
        (self.folder/'paddleocr.py').write_text("raise ImportError('C2 injected missing dependency')\n",encoding='utf-8')
        models=self.folder/'model-presence-fixture'
        for name in MODEL_NAMES:
            directory=models/name;directory.mkdir(parents=True)
            for filename in ('inference.yml','inference.json','inference.pdiparams'):
                (directory/filename).write_bytes(b'presence fixture; import must fail before loading')
        worker=self.startup_failure('structure',extra=self.folder,model_root=models)
        self.assertIn('ImportError',worker.reason)

    def test_worker_rejects_network_even_with_injected_engine(self):
        (self.folder/'rapidocr_onnxruntime.py').write_text(
            "import socket\nclass RapidOCR:\n    def __init__(self,**kwargs):socket.create_connection(('127.0.0.1',9))\n",
            encoding='utf-8')
        worker=self.startup_failure('rapid',extra=self.folder)
        self.assertIn('OSError',worker.reason)

    def test_empty_primary_protocol_response_uses_real_fallback_call(self):
        worker=self.protocol_worker('''import json,sys
print(json.dumps({'type':'ready'}),flush=True)
for line in sys.stdin:
    request=json.loads(line)
    print(json.dumps({'type':'result','id':request['id'],'value':{'text':' '}}),flush=True)
''')
        runtime=self.runtime();runtime._started=True
        runtime.workers['structure']=worker;runtime.workers['rapid'].state='ready'
        value=runtime.recognize(self.folder/'unused.png',timeout=2)
        self.assertTrue(value['structure_lost'])
        self.assertEqual(value['engine'],'rapidocr_onnx')
        runtime.workers['rapid'].call.assert_called_once()


if __name__=='__main__':unittest.main()
