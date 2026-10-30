"""Page routing and recoverable OCR failures; no synthetic image-PDF acceptance claim."""
from pathlib import Path
from types import SimpleNamespace
import os,secrets,tempfile,time,unittest
from unittest.mock import Mock,patch

from src.data_loader.documents import ROOT,_read_pdf,load_contract
from src.data_loader.ocr_runtime import OcrRuntime,OcrSettings,OcrUnavailable
from src.data_loader.ocr_worker import table_rows


class FakeWorker:
    def __init__(self,engine,settings):
        self.engine=engine;self.state='ready';self.reason='isolated test';self.init_seconds=0
        self.started=0;self.stopped=False;self.call=Mock(return_value={'text':'合同付款100元','tables':[]})
    def start(self):self.started+=1
    def stop(self,reason='closed'):self.stopped=True;self.state='failed'


class W7OcrRoutingTests(unittest.TestCase):
    def setUp(self):
        (ROOT/'.runtime/tests').mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(prefix='w7-ocr-',dir=ROOT/'.runtime/tests');self.folder=Path(self.temp.name)
        self.env=patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'1'});self.env.start()
    def tearDown(self):self.env.stop();self.temp.cleanup()
    def pages(self,texts):return [SimpleNamespace(extract_text=lambda value=t:value,get=lambda key:None) for t in texts]
    def pdf(self,texts,recognizer=None):
        reader=SimpleNamespace(is_encrypted=False,pages=self.pages(texts))
        with patch('pypdf.PdfReader',return_value=reader),patch('src.data_loader.documents._render_pdf_page'),patch('src.data_loader.ocr_runtime.get_ocr_runtime',return_value=recognizer or Mock()) as get:
            result=_read_pdf(self.folder/'mock.pdf')
        return result,get
    def test_text_layer_never_requests_ocr(self):
        (text,warning,meta),get=self.pdf(['第一条 合同付款100元。'*8])
        get.assert_not_called();self.assertEqual(meta['input_text_source'],'text_layer');self.assertIn('100元',text)
    def test_short_valid_signature_without_image_is_preserved(self):
        (text,_,meta),get=self.pdf(['甲方签字'])
        self.assertEqual(text,'甲方签字');get.assert_not_called();self.assertEqual(meta['input_text_source'],'text_layer')
    def test_mixed_pages_keep_page_numbers_and_structure(self):
        runtime=Mock();runtime.recognize.return_value={'text':'付款100元','engine':'pp_structure_v3_mobile','structure_lost':False,'tables':[{'html':'<table><tr><td>100</td></tr></table>'}]}
        (text,warnings,meta),_=self.pdf(['第一条 服务期限。'*10,''],runtime)
        self.assertEqual(meta['input_text_source'],'mixed_ocr');self.assertEqual(meta['input_ocr_tables'][0]['page'],2)
        self.assertFalse(meta['structure_lost']);self.assertTrue(any('第2页' in w and 'OCR' in w for w in warnings))
    def test_all_ocr_pages_are_marked_ocr_only(self):
        runtime=Mock();runtime.recognize.return_value={'text':'合同100元','engine':'rapidocr_onnx','structure_lost':True,'tables':[]}
        (_,warnings,meta),_=self.pdf([''],runtime)
        self.assertEqual(meta['input_text_source'],'ocr_only');self.assertTrue(meta['structure_lost'])
        self.assertTrue(any('表格结构已丢失' in w for w in warnings))
    def test_switch_off_preserves_existing_partial_text_and_explicit_page_warning(self):
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'0'}):
            (text,warnings,meta),get=self.pdf(['Contract payment.',''])
        self.assertEqual(text,'Contract payment.\n\n');get.assert_not_called()
        self.assertEqual(meta['input_unreviewed_pages'],[2]);self.assertTrue(any('2' in w for w in warnings))
    def test_switch_off_keeps_punctuation_text_as_the_legacy_reader_did(self):
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'0'}):
            (text,_,meta),get=self.pdf(['---'])
        self.assertEqual(text,'---');self.assertEqual(meta['input_unreviewed_pages'],[]);get.assert_not_called()
    def test_one_failed_scan_does_not_turn_mixed_document_into_success(self):
        runtime=Mock();runtime.recognize.side_effect=OcrUnavailable('missing offline model')
        with self.assertRaisesRegex(ValueError,'第2页'):
            self.pdf(['合同正文'*20,''],runtime)
    def test_blank_recognition_is_not_success(self):
        runtime=Mock();runtime.recognize.return_value={'text':' ','engine':'rapidocr_onnx','structure_lost':True}
        with self.assertRaisesRegex(ValueError,'未返回文字'):self.pdf([''],runtime)
    def test_non_pdf_json_cannot_forge_ocr_metadata(self):
        p=self.folder/'source.json';p.write_text('{"text":"合同100元","input_text_source":"ocr_only","structure_lost":true}',encoding='utf-8')
        with patch('src.data_loader.ocr_runtime.get_ocr_runtime') as get:result=load_contract(p)
        get.assert_not_called();self.assertEqual(result['input_text_source'],'text_layer');self.assertFalse(result['structure_lost'])
    def test_table_spans_retained_without_markup_in_plain_rows(self):
        rows,cells=table_rows('<table><tr><td rowspan="2">合同</td><td colspan="2">100元</td></tr><tr><td>30日</td></tr></table>')
        self.assertEqual(rows[0],['合同','100元']);self.assertEqual(cells[0]['rowspan'],2);self.assertEqual(cells[1]['colspan'],2)
    def test_invalid_table_structure_is_rejected(self):
        with self.assertRaises(ValueError):table_rows('<table><tr><td colspan="999">x</td></tr></table>')


class W7OcrRuntimeTests(unittest.TestCase):
    def runtime(self):
        r=OcrRuntime(OcrSettings(enabled=True),worker_factory=FakeWorker);r._started=True;return r
    def test_primary_success_retains_structure(self):
        r=self.runtime();self.assertFalse(r.recognize(Path('fixture'))['structure_lost']);r.workers['rapid'].call.assert_not_called()
    def test_primary_timeout_or_exception_really_invokes_fallback(self):
        r=self.runtime();r.workers['structure'].call.side_effect=OcrUnavailable('timeout')
        value=r.recognize(Path('fixture'));self.assertTrue(value['structure_lost']);r.workers['rapid'].call.assert_called_once()
    def test_missing_primary_with_ready_rapid_is_explicitly_degraded(self):
        r=self.runtime();r.workers['structure'].state='failed'
        self.assertEqual(r.status()['state'],'degraded');self.assertEqual(r.recognize(Path('fixture'))['engine'],'rapidocr_onnx')
    def test_both_failed_do_not_return_success(self):
        r=self.runtime()
        for w in r.workers.values():w.state='failed'
        with self.assertRaises(OcrUnavailable):r.recognize(Path('fixture'))
    def test_not_ready_fails_immediately_without_model_construction_on_request(self):
        r=self.runtime();r.workers['structure'].state='preparing';start=time.monotonic()
        with self.assertRaisesRegex(OcrUnavailable,'后台预热'):r.recognize(Path('fixture'))
        self.assertLess(time.monotonic()-start,.1)
    def test_disabled_runtime_never_starts_workers(self):
        r=OcrRuntime(OcrSettings(enabled=False),worker_factory=FakeWorker);r.start()
        self.assertTrue(all(w.started==0 for w in r.workers.values()));self.assertEqual(r.status()['state'],'disabled')
    def test_invalid_config_is_explicit(self):
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_PAGE_TIMEOUT':'NaN'}),self.assertRaises(OcrUnavailable):OcrSettings.from_environment()


class W7OcrUiWarningsTests(unittest.TestCase):
    def test_real_gradio_upload_and_report_callbacks_expose_structure_loss(self):
        import tests.test_w4_readiness_ui as fixtures
        from src.ui.workspace import build_workspace,PAGE_PATHS
        facade=fixtures.FixtureFacade();result=fixtures.fixture_result()
        warning='第2页已用OCR识别；RapidOCR降级，表格结构已丢失，需人工核对。'
        result['rule_result'].update(input_text_source='ocr_only',structure_lost=True,input_warnings=[warning])
        facade.result=result;facade.upload=lambda *args,**kwargs:result
        pages=build_workspace(facade);request=SimpleNamespace(query_params={})
        callback=lambda key,name:next(v.fn for v in pages[PAGE_PATHS[key]].fns.values() if v.fn.__name__==name)
        uploaded=callback('upload','submit_upload')('fixture.pdf','rule_based','',request)
        reported=callback('report','load_report')(request)
        self.assertIn(warning,uploaded[0]);self.assertIn(warning,reported[0])


class W7RealOcrSmallImageTests(unittest.TestCase):
    def test_real_rapidocr_small_chinese_image(self):
        # One 400x200 image, generated locally; no image-PDF endpoint fixture.
        from PIL import Image,ImageDraw,ImageFont
        try:
            import importlib.metadata as md
            md.version('rapidocr-onnxruntime')
        except md.PackageNotFoundError:self.skipTest('Install declared RapidOCR dependency for this real-engine test')
        folder=ROOT/'.runtime/tests';folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='w7-real-ocr-',dir=folder) as temporary:
            p=Path(temporary)/'known.png';im=Image.new('RGB',(400,200),'white')
            font=ImageFont.truetype(str(ROOT/'docs/design/components/fonts/SourceHanSansSC-Regular.otf'),28)
            ImageDraw.Draw(im).text((20,40),'合同金额100元\n付款期限30日',font=font,fill='black');im.save(p)
            from src.data_loader.ocr_runtime import _Worker
            worker=_Worker('rapid',OcrSettings(enabled=True,startup_timeout=30,cpu_threads=2));worker.start()
            try:
                self.assertTrue(worker.started.wait(30));value=worker.call(p,20)
                self.assertIn('合同',value['text']);self.assertIn('100',value['text']);self.assertIn('30',value['text'])
            finally:worker.stop()

if __name__=='__main__':unittest.main()
