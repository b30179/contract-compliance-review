"""Explicitly injected engines/protocol faults; not native OCR quality evidence."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import json,subprocess,sys,tempfile,threading,time,unittest

from src.data_loader.ocr_runtime import ROOT,MODEL_NAMES,OcrSettings,OcrRuntime,OcrUnavailable,_Worker


FAKE_PADDLE='''import os,time
from types import SimpleNamespace
class Inner:
    def __init__(self):
        self.layout_det_model=SimpleNamespace(predict=lambda image:[{'boxes':[{'label':'table'}]}])
        self.use_table_recognition=False
    def create_pipeline(self,config):
        print('fixture background native stdout noise',flush=True)
        time.sleep(.05)
        if config.get('fail'):raise RuntimeError('injected table failure')
        return object()
class PPStructureV3:
    def __init__(self,**kwargs):
        assert kwargs['use_table_recognition'] is False
        assert os.environ['PADDLE_PDX_EAGER_INIT']=='False'
        print('fixture base native stdout noise',flush=True)
        self.paddlex_pipeline=SimpleNamespace(_pipeline=Inner())
        self._merged_paddlex_config={'SubPipelines':{'TableRecognition':{'fail':FAIL_TABLE}}}
    def predict(self,image,**kwargs):return []
    def close(self):pass
'''


class W8AdversarialTests(unittest.TestCase):
    def setUp(self):
        folder=ROOT/'.runtime/tests';folder.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(prefix='w8-e-',dir=folder);self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)

    def protocol(self,code,timeout=3):
        worker=_Worker('structure',OcrSettings(enabled=True,startup_timeout=timeout));worker._process_start=time.monotonic()
        worker.process=subprocess.Popen([sys.executable,'-B','-u','-c',code],cwd=ROOT/'.runtime',
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8')
        threading.Thread(target=worker._listen,daemon=True).start();self.addCleanup(worker.stop)
        return worker

    def test_incompatible_sdk_is_rejected_before_native_model_construction(self):
        from src.data_loader.ocr_worker import make_engine
        with patch('src.data_loader.ocr_tables.metadata.version',return_value='0.0.0'):
            with self.assertRaisesRegex(ValueError,'内部适配版本不匹配'):
                make_engine('structure',{'model_root':str(self.folder),'cpu_threads':8})

    def test_identical_legal_text_at_disjoint_locations_is_not_globally_deduplicated(self):
        from src.data_loader.ocr_layout import backfill_parts
        blocks=[SimpleNamespace(label='text',content='开户银行：',bbox=[0,0,100,10])]
        overall={'rec_texts':['开户银行：','开户银行：'],'rec_scores':[.99,.98],
                 'rec_boxes':[[0,20,100,30],[0,40,100,50]]}
        parts,audit,_=backfill_parts(blocks,['开户银行：'],overall)
        self.assertEqual(parts,['开户银行：']*3)
        self.assertEqual([a['index'] for a in audit['accepted']],[0,1])

    def injected_runtime(self,*,fail_table=False,empty_rapid=False):
        for name in MODEL_NAMES:
            d=self.folder/name;d.mkdir()
            for filename in ('inference.yml','inference.json','inference.pdiparams'):(d/filename).write_bytes(b'presence fixture; no native weights')
        (self.folder/'paddleocr.py').write_text(FAKE_PADDLE.replace('FAIL_TABLE',str(fail_table)),encoding='utf-8')
        result='[]' if empty_rapid else "[[[], 'injected Rapid text', .99]]"
        (self.folder/'rapidocr_onnxruntime.py').write_text(
            'class RapidOCR:\n    def __init__(self,**kwargs):pass\n    def __call__(self,image):return '+result+',None\n',encoding='utf-8')
        runtime=OcrRuntime(OcrSettings(enabled=True,model_root=str(self.folder),extra_libs=str(self.folder),startup_timeout=10))
        def cleanup():
            # These injected engines are idle now. EOF lets Windows release the
            # fixture cwd naturally; the separate timeout test still forces kill.
            for worker in runtime.workers.values():
                if worker.process is not None and worker.process.poll() is None:
                    worker.process.stdin.close()
            for worker in runtime.workers.values():
                if worker.process is not None:
                    try:worker.process.wait(timeout=3)
                    except subprocess.TimeoutExpired:pass
            runtime.close()
        self.addCleanup(cleanup);runtime.start()
        for w in runtime.workers.values():self.assertTrue(w.started.wait(10))
        self.assertTrue(runtime.workers['structure'].table_done.wait(10))
        from PIL import Image
        image=self.folder/'protocol-pixels.png';Image.new('RGB',(2,2),'white').save(image)
        return runtime,image

    def test_eof_during_table_prewarm_resolves_state_instead_of_staying_preparing(self):
        worker=self.protocol("import json;print(json.dumps({'type':'ready','table_state':'preparing','init_seconds':.01}),flush=True)")
        worker.process.wait(timeout=5)
        until=time.monotonic()+2
        while worker.state!='failed' and time.monotonic()<until:time.sleep(.01)
        self.assertEqual(worker.state,'failed')
        self.assertTrue(worker.table_done.is_set())
        self.assertEqual(worker.table_state,'failed')

    def test_hanging_base_startup_process_is_terminated_within_base_budget(self):
        # W9 F-2 replaces the old table-timeout-kills-ready-base contract.
        # Preserve the original resource bound for a base that never becomes ready.
        worker=self.protocol("import time;time.sleep(30)",timeout=.3)
        threading.Thread(target=worker._startup_deadline,daemon=True).start()
        self.assertTrue(worker.started.wait(5));worker.process.wait(timeout=5)
        self.assertIn('OCR后台加载超时',worker.reason);self.assertIsNotNone(worker.process.poll())

    def test_background_native_stdout_does_not_corrupt_real_worker_protocol(self):
        runtime,_=self.injected_runtime()
        worker=runtime.workers['structure'];state=runtime.status()
        self.assertEqual(state['state'],'ready');self.assertEqual(worker.table_state,'ready')
        self.assertGreaterEqual(worker.table_init_seconds,0)
        self.assertGreaterEqual(worker.full_ready_elapsed_seconds,worker.ready_elapsed_seconds)
        self.assertIn(b'fixture background native stdout noise',Path(worker._log.name).read_bytes())

    def test_injected_table_failure_performs_only_explicitly_tagged_fallback(self):
        runtime,image=self.injected_runtime(fail_table=True)
        self.assertEqual(runtime.status()['state'],'table_unavailable')
        value=runtime.recognize(image)
        self.assertTrue(value['structure_lost']);self.assertEqual(value['engine'],'rapidocr_onnx')
        self.assertEqual(value['text'],'injected Rapid text');self.assertEqual(value['tables'],[])

    def test_injected_table_failure_plus_empty_fallback_cannot_return_success(self):
        runtime,image=self.injected_runtime(fail_table=True,empty_rapid=True)
        with self.assertRaises(OcrUnavailable):runtime.recognize(image)

    def test_rapid_path_never_uses_signature_or_layout_backfill(self):
        from PIL import Image
        from src.data_loader.ocr_worker import predict
        image=self.folder/'rapid-fixture.png';Image.new('RGB',(2,2),'white').save(image)
        fake=Mock(return_value=([[[], '出卖人（章）： 买受人（章）：',.99]],None))
        with patch('src.data_loader.ocr_worker.structure_result',side_effect=AssertionError('must not enter structure composition')):
            value=predict('rapid',fake,image)
        self.assertEqual(value['text'],'出卖人（章）： 买受人（章）：');self.assertFalse(value['layout_reconstructed'])
        self.assertNotIn('layout_audit',value)

    def test_missing_overall_warning_reaches_actual_upload_and_report_callbacks(self):
        from src.data_loader.ocr_worker import structure_result
        import tests.test_w4_readiness_ui as fixture
        from src.ui.workspace import build_workspace,PAGE_PATHS
        value=structure_result([{'parsing_res_list':[SimpleNamespace(label='text',content='已有正文',bbox=[0,0,100,10])]}])
        self.assertEqual(value['layout_audit'][0]['status'],'unavailable')
        facade=fixture.FixtureFacade();result=fixture.fixture_result();result['rule_result']['input_warnings']=value['warnings']
        facade.result=result;facade.upload=lambda *args,**kwargs:result
        pages=build_workspace(facade);request=SimpleNamespace(query_params={})
        callback=lambda key,name:next(v.fn for v in pages[PAGE_PATHS[key]].fns.values() if v.fn.__name__==name)
        self.assertIn('查漏未执行',callback('upload','submit_upload')('fixture.pdf','rule_based','',request)[0])
        self.assertIn('查漏未执行',callback('report','load_report')(request)[0])

    def test_diagnostic_snapshot_never_visits_image_pixels(self):
        from scripts.w8_ocr_benchmark import freeze
        class Pixels:
            def tolist(self):raise AssertionError('image pixels must not be serialized')
        saved=freeze([{'parsing_res_list':[],'layout_det_res':{'boxes':[],'input_img':Pixels()}}])
        self.assertEqual(saved[0]['layout_det_res'],{'boxes':[]})
        self.assertLess(len(json.dumps(saved)),1000)

    def test_legacy_benchmark_stops_waiting_when_primary_permanently_failed(self):
        from scripts.w7_ocr_benchmark import initialization_finished
        self.assertTrue(initialization_finished({'primary':'failed','fallback':'ready','table':{'state':'not_started'}}))
        self.assertFalse(initialization_finished({'primary':'ready','fallback':'ready','table':{'state':'preparing'}}))
        self.assertTrue(initialization_finished({'primary':'ready','fallback':'ready','table':{'state':'ready'}}))


if __name__=='__main__':unittest.main()
