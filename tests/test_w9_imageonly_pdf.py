"""Image-PDF product boundaries and independent budgets, without native-model waits."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import io,json,os,subprocess,sys,tempfile,threading,time,unittest

from src.data_loader.ocr_runtime import ROOT,TABLE_MODEL_NAMES,OcrSettings,OcrRuntime,OcrPreparing,OcrUnavailable,_Worker


class ImageOnlyPdfTests(unittest.TestCase):
    def setUp(self):
        root=ROOT/'.runtime/tests';root.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix='w9-f-',dir=root);self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        import fitz
        from PIL import Image
        buf=io.BytesIO();Image.new('RGB',(20,20),'white').save(buf,format='PNG')
        doc=fitz.open();page=doc.new_page(width=300,height=200);page.insert_image(page.rect,stream=buf.getvalue())
        self.pdf=self.folder/'image.pdf';doc.save(self.pdf);doc.close()
        self.text='第一条 交付标的物\n出卖人应按约交货。\n第二条 违约责任\n乙方不承担任何责任。'

    def read(self,value):
        from src.data_loader.documents import load_contract
        runtime=Mock();runtime.recognize.return_value=value
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'1'}),patch('src.data_loader.ocr_runtime.get_ocr_runtime',return_value=runtime):
            return load_contract(self.pdf)

    def value(self,**kwargs):
        return {'text':self.text,'engine':'pp_structure_v3_mobile','structure_lost':False,
            'tables':[{'html':'<table><tr><td>字段</td></tr></table>','rows':[['字段']],
                       'cells':[{'row':0,'text':'字段','rowspan':1,'colspan':1}],'verified':False}],**kwargs}

    def test_generator_self_check_has_no_text_layer_and_images_on_every_page(self):
        from scripts.w9_make_imaged_pdf import build_imaged_pdf
        (ROOT/'.runtime/w9').mkdir(parents=True,exist_ok=True)
        metadata=build_imaged_pdf(self.pdf,self.folder/'generated.pdf')
        self.assertTrue(metadata['image_only']);self.assertEqual(metadata['page_count'],1)
        self.assertTrue(all(p['text_characters']==0 and p['mupdf_text_characters']==0 and p['image_count']>=1 for p in metadata['pages']))

    def test_loader_primary_result_retains_tables_engine_and_no_text_warning(self):
        state=self.read(self.value())
        self.assertEqual(state['input_text_source'],'ocr_only');self.assertFalse(state['structure_lost'])
        self.assertEqual(state['input_ocr_pages'][0]['engine'],'pp_structure_v3_mobile')
        self.assertIn('fallback_reason',state['input_ocr_pages'][0]);self.assertIsNone(state['input_ocr_pages'][0]['fallback_reason'])
        self.assertGreaterEqual(len(state['input_ocr_tables']),1)
        self.assertTrue(any('文字层' in s and 'OCR' in s for s in state['input_warnings']))

    def test_mixed_pdf_page_ranges_preserve_exact_text_used_by_review(self):
        import fitz
        from src.ui.pdf_evidence import page_ranges

        with fitz.open() as document, fitz.open(self.pdf) as scan:
            first = document.new_page()
            first.insert_text((36, 58), 'Synthetic text-layer page; only for the page-offset test.')
            document.insert_pdf(scan)
            document.save(self.folder / 'mixed.pdf')
        self.pdf = self.folder / 'mixed.pdf'
        state = self.read(self.value())
        first, second = page_ranges(state)
        self.assertEqual([first['source'], second['source']], ['text_layer', 'ocr'])
        self.assertIn('Synthetic text-layer page', state['text'][:first['text_end_offset']])
        self.assertEqual(state['text'][first['text_end_offset']:second['text_start_offset']], '\n\n')
        self.assertEqual(state['text'][second['text_start_offset']:second['text_end_offset']], self.text)

    def test_failed_ocr_explicitly_marks_unreviewed_not_success(self):
        from src.data_loader.documents import load_contract
        runtime=Mock();runtime.recognize.side_effect=OcrUnavailable('injected unavailable')
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'1'}),patch('src.data_loader.ocr_runtime.get_ocr_runtime',return_value=runtime):
            with self.assertRaisesRegex(ValueError,'第1页图像未审查'):load_contract(self.pdf)

    def test_empty_ocr_text_cannot_be_success(self):
        with self.assertRaisesRegex(ValueError,'尚未审查'):self.read(self.value(text=''))

    def test_fallback_reason_engine_and_loss_are_all_preserved(self):
        state=self.read(self.value(engine='rapidocr_onnx',structure_lost=True,tables=[],fallback_reason='injected table failure'))
        self.assertEqual(state['input_ocr_pages'][0]['fallback_reason'],'injected table failure')
        self.assertTrue(state['structure_lost'])
        warning='\n'.join(state['input_warnings'])
        self.assertIn('rapidocr_onnx',warning);self.assertIn('injected table failure',warning)

    def test_cold_upload_returns_controlled_503_with_retry_header_and_queue_state(self):
        from src.persistence.database import Database
        from src.services.review import ReviewService
        from src.api.workspace import create_workspace_app
        from fastapi.testclient import TestClient
        service=ReviewService(root=self.folder);service._ready_or_raise=lambda:{'as_of':'2026-11-01'}
        app=create_workspace_app(service,database=Database(),with_ui=False,prepare=False)
        runtime=Mock();runtime.recognize.side_effect=OcrPreparing('基础OCR预热中',retry_after_seconds=7,phase='base')
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'1','CONTRACT_REVIEW_LLM_ENABLED':'0'}),patch('src.data_loader.ocr_runtime.get_ocr_runtime',return_value=runtime):
            with TestClient(app) as client:response=client.post('/api/review',files={'file':('image.pdf',self.pdf.read_bytes(),'application/pdf')})
        self.assertEqual(response.status_code,503);self.assertEqual(response.headers['Retry-After'],'7')
        detail=response.json()['detail'];self.assertEqual(detail['code'],'ocr_preparing')
        self.assertFalse(detail['review_completed']);self.assertEqual(detail['queue_state'],'warming_not_submitted')

    def test_ui_surfaces_preparation_message_instead_of_unhandled_exception(self):
        import gradio as gr
        from src.ui.workspace import _invoke
        from src.services.review import ReviewError
        facade=SimpleNamespace(upload=Mock(side_effect=ReviewError(503,'ocr_preparing','图像未审查，请在5秒后重试')))
        with self.assertRaisesRegex(gr.Error,'5秒后重试'):_invoke(facade,'upload',SimpleNamespace())

    def test_ocr_output_reaches_actual_clause_and_rule_checks(self):
        from src.agents.clause_extractor import clause_extractor
        from src.agents.compliance_checker import evaluate_rules
        state=self.read(self.value());state['mode']='rule_based'
        extraction=clause_extractor(state)['extraction_result']
        self.assertGreaterEqual(len(extraction['clauses']),1)
        # Actual deterministic rule predicates, not prefilled risk conclusions.
        self.assertTrue(any(evaluate_rules(clause['text']) for clause in extraction['clauses']))

    def test_independent_budget_configuration_rejects_invalid_values(self):
        for value in ('nan','0','601'):
            with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_TABLE_STARTUP_TIMEOUT':value}):
                with self.assertRaises(OcrUnavailable):OcrSettings.from_environment()
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_TABLE_STARTUP_TIMEOUT':'120'}):
            self.assertEqual(OcrSettings.from_environment().table_startup_timeout,120)

    def test_table_timeout_preserves_ready_base_and_does_not_call_stop(self):
        worker=_Worker('structure',OcrSettings(enabled=True,startup_timeout=.01,table_startup_timeout=.01))
        worker.state='ready';worker.table_state='preparing';worker._table_started=time.monotonic()-1
        with patch.object(worker,'stop',side_effect=AssertionError('ready base must not be killed')):worker._table_deadline()
        self.assertEqual(worker.state,'ready');self.assertEqual(worker.table_state,'failed')
        self.assertFalse(worker._closed)

    def test_stalled_table_subprocess_survives_timeout_and_ignores_late_ready(self):
        worker=_Worker('structure',OcrSettings(enabled=True,table_startup_timeout=.03))
        code="import json,time,sys;print(json.dumps({'type':'ready','table_state':'preparing'}),flush=True);time.sleep(.1);print(json.dumps({'type':'table_ready','init_seconds':.1}),flush=True);sys.stdin.read()"
        worker._process_start=time.monotonic();worker.process=subprocess.Popen([sys.executable,'-B','-u','-c',code],cwd=ROOT/'.runtime',
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8')
        self.addCleanup(worker.stop);threading.Thread(target=worker._listen,daemon=True).start()
        self.assertTrue(worker.table_done.wait(5));time.sleep(.15)
        self.assertIsNone(worker.process.poll());self.assertEqual(worker.state,'ready');self.assertEqual(worker.table_state,'failed')
        self.assertIsNone(worker.full_ready_elapsed_seconds)

    def test_late_table_factory_cannot_attach_after_cancellation(self):
        from src.data_loader.ocr_tables import StructuralEngine
        for name in TABLE_MODEL_NAMES:
            d=self.folder/name;d.mkdir()
            for f in ('inference.yml','inference.json','inference.pdiparams'):(d/f).write_bytes(b'fixture presence only')
        gate=threading.Event();pipeline=SimpleNamespace(close=Mock())
        def factory():gate.wait(2);return pipeline
        inner=SimpleNamespace(layout_det_model=SimpleNamespace(predict=lambda _:[]),create_pipeline=Mock(),use_table_recognition=False)
        base=SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=inner),_merged_paddlex_config={'SubPipelines':{'TableRecognition':{}}},close=Mock())
        engine=StructuralEngine(base,self.folder,table_factory=factory)
        engine.start_table_warmup(lambda _:None);engine.cancel_table_warmup('fixture table timeout');gate.set();engine._thread.join(3)
        self.assertEqual(engine.table_state,'failed');self.assertFalse(inner.use_table_recognition)
        self.assertFalse(hasattr(inner,'table_recognition_pipeline'));base.close.assert_not_called();engine.close()

    def test_timed_out_table_uses_only_explicit_tagged_rapid_fallback(self):
        def factory(name,settings):return SimpleNamespace(state='ready',reason='fixture',init_seconds=1,call=Mock(),stop=Mock(),start=Mock())
        runtime=OcrRuntime(OcrSettings(enabled=True),worker_factory=factory);runtime._started=True
        runtime.workers['structure'].call.side_effect=OcrUnavailable('table independent timeout')
        runtime.workers['rapid'].call.return_value={'text':'真实降级传输夹具','tables':[]}
        value=runtime.recognize(self.pdf)
        self.assertEqual(value['engine'],'rapidocr_onnx');self.assertTrue(value['structure_lost'])
        self.assertIn('independent timeout',value['fallback_reason'])

    def test_timeout_state_wins_over_inflight_stale_preparing_response(self):
        def factory(name,settings):return SimpleNamespace(state='ready',reason='fixture',init_seconds=1,call=Mock(),stop=Mock(),start=Mock())
        runtime=OcrRuntime(OcrSettings(enabled=True),worker_factory=factory);runtime._started=True
        primary=runtime.workers['structure'];primary.table_state='failed';primary.table_reason='table budget expired'
        primary.call.side_effect=OcrPreparing('stale prewarm response')
        runtime.workers['rapid'].call.return_value={'text':'fixture fallback','tables':[]}
        result=runtime.recognize(self.pdf)
        self.assertEqual(result['fallback_reason'],'table budget expired')
        self.assertTrue(result['structure_lost'])
