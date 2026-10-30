"""Table capability readiness is distinct from base model/process readiness."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import tempfile,threading,time,unittest
from src.data_loader.ocr_runtime import ROOT,TABLE_MODEL_NAMES,OcrRuntime,OcrSettings,OcrPreparing,OcrUnavailable
from src.data_loader.ocr_tables import StructuralEngine


class W8TableLoadingTests(unittest.TestCase):
    def setUp(self):
        folder=ROOT/'.runtime/tests';folder.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(prefix='w8-table-',dir=folder);self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        for name in TABLE_MODEL_NAMES:
            directory=self.folder/name;directory.mkdir()
            for filename in ('inference.yml','inference.json','inference.pdiparams'):(directory/filename).write_bytes(b'presence fixture, never native model input')

    def engine(self,*,table=False,factory=None):
        inner=SimpleNamespace(create_pipeline=Mock(return_value=object()),use_table_recognition=False,
            layout_det_model=SimpleNamespace(predict=Mock(return_value=[{'boxes':[{'label':'table' if table else 'text'}]}])))
        base=SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=inner),
            _merged_paddlex_config={'SubPipelines':{'TableRecognition':{'original':'config'}}},
            predict=Mock(return_value=[{'parsing_res_list':[]}]),close=Mock())
        engine=StructuralEngine(base,self.folder,table_factory=factory)
        def cleanup():
            engine.close()
            if engine._thread is not None:engine._thread.join(3)
        self.addCleanup(cleanup);return engine

    def test_constructing_base_wrapper_does_not_load_table_models(self):
        engine=self.engine();engine.inner.create_pipeline.assert_not_called()
        self.assertEqual(engine.table_state,'not_started')

    def test_text_page_uses_base_without_constructing_models_on_request(self):
        engine=self.engine();list(engine.predict('fixture-array'))
        engine.inner.create_pipeline.assert_not_called()
        self.assertFalse(engine.base.predict.call_args.kwargs['use_table_recognition'])

    def test_table_page_during_prewarm_returns_pending_without_flat_or_empty_success(self):
        engine=self.engine(table=True)
        with self.assertRaisesRegex(OcrPreparing,'预热'):list(engine.predict('fixture-array'))
        engine.base.predict.assert_not_called();engine.inner.create_pipeline.assert_not_called()

    def test_background_load_attaches_original_table_pipeline_once(self):
        pipeline=object();factory=Mock(return_value=pipeline);engine=self.engine(table=True,factory=factory);messages=[]
        engine.start_table_warmup(messages.append);engine._thread.join(3)
        engine.start_table_warmup(messages.append)
        self.assertEqual(engine.table_state,'ready');factory.assert_called_once()
        self.assertIs(engine.inner.table_recognition_pipeline,pipeline)
        self.assertTrue(engine.inner.use_table_recognition)
        list(engine.predict('fixture-array'))
        self.assertTrue(engine.base.predict.call_args.kwargs['use_table_recognition'])
        self.assertEqual([m['type'] for m in messages],['table_preparing','table_ready'])
        self.assertGreaterEqual(engine.table_init_seconds,0)

    def test_missing_table_assets_are_failed_and_never_claimed_ready(self):
        engine=self.engine(table=True);(self.folder/TABLE_MODEL_NAMES[0]/'inference.yml').unlink()
        messages=[];engine.start_table_warmup(messages.append);engine._thread.join(3)
        self.assertEqual(engine.table_state,'failed')
        self.assertEqual(messages[-1]['type'],'table_error')
        with self.assertRaises(OcrUnavailable):list(engine.predict('fixture-array'))
        engine.base.predict.assert_not_called()

    def test_failed_factory_is_not_automatically_retried(self):
        factory=Mock(side_effect=RuntimeError('injected'));engine=self.engine(table=True,factory=factory)
        engine.start_table_warmup(lambda _:None);engine._thread.join(3);engine.start_table_warmup(lambda _:None)
        self.assertEqual(engine.table_state,'failed');factory.assert_called_once()

    def test_pending_primary_never_calls_rapid_fallback(self):
        def factory(name,settings):
            return SimpleNamespace(state='ready',reason='fixture',init_seconds=1,call=Mock(),stop=Mock(),start=Mock())
        runtime=OcrRuntime(OcrSettings(enabled=True),worker_factory=factory);runtime._started=True
        runtime.workers['structure'].call.side_effect=OcrPreparing('表格预热中')
        with self.assertRaises(OcrPreparing):runtime.recognize(self.folder/'unused.png')
        runtime.workers['rapid'].call.assert_not_called()

    def test_status_reports_partial_readiness_and_each_real_time_without_clamping(self):
        def factory(name,settings):return SimpleNamespace(state='ready',reason='fixture',init_seconds=3.25,start=Mock(),stop=Mock())
        runtime=OcrRuntime(OcrSettings(enabled=True),worker_factory=factory);runtime._started=True
        worker=runtime.workers['structure'];worker.table_state='preparing';worker.table_init_seconds=None
        worker.ready_elapsed_seconds=3.6;worker.full_ready_elapsed_seconds=None
        self.assertEqual(runtime.status()['state'],'text_ready')
        worker.table_state='ready';worker.table_init_seconds=8.5;worker.full_ready_elapsed_seconds=12.3
        state=runtime.status();self.assertEqual(state['state'],'ready')
        self.assertEqual(state['init_seconds']['structure'],3.25);self.assertEqual(state['init_seconds']['table'],8.5)
        self.assertEqual(state['process_start_to_full_ready_seconds'],12.3)

    def test_api_shape_mismatch_is_rejected_before_fake_readiness(self):
        with self.assertRaises(ValueError):StructuralEngine(SimpleNamespace(paddlex_pipeline=object()),self.folder)


if __name__=='__main__':unittest.main()
