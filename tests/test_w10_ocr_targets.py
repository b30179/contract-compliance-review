"""W10 C/D04: actual executors, not wrapper writes, define OCR availability."""
from pathlib import Path
from types import SimpleNamespace
import tempfile,unittest
from src.data_loader.ocr_runtime import ROOT,TABLE_MODEL_NAMES
from src.data_loader.ocr_tables import StructuralEngine

class ReadOnlyMissing:
    @property
    def general_ocr_pipeline(self):return None

class BrokenRead:
    @property
    def general_ocr_pipeline(self):raise RuntimeError('fixture getter fails')

class ExecutionTargetTests(unittest.TestCase):
    def engine(self):
        inner=SimpleNamespace(general_ocr_pipeline=object(),create_pipeline=lambda _:None,
            layout_det_model=SimpleNamespace(predict=lambda _:[]))
        base=SimpleNamespace(paddlex_pipeline=SimpleNamespace(_pipeline=inner),
            _merged_paddlex_config={'SubPipelines':{'TableRecognition':{}}},close=lambda:None)
        return StructuralEngine(base,ROOT),inner.general_ocr_pipeline

    def test_one_readonly_executor_cannot_be_hidden_by_successful_wrapper(self):
        engine,parent=self.engine();good=SimpleNamespace(general_ocr_pipeline=None)
        wrapper=SimpleNamespace(_executor=SimpleNamespace(pipelines=[ReadOnlyMissing(),good]))
        self.assertFalse(engine._share_general_ocr(wrapper))
        self.assertIs(good.general_ocr_pipeline,parent)
        required=[r for r in engine._ocr_share_audit['targets'] if r['required']]
        self.assertEqual([r['available'] for r in required],[False,True])
        self.assertEqual(required[0]['error_type'],'AttributeError')

    def test_two_writable_executors_are_verified_individually(self):
        engine,parent=self.engine();devices=[SimpleNamespace(general_ocr_pipeline=None) for _ in range(2)]
        wrapper=SimpleNamespace(_executor=SimpleNamespace(pipelines=devices))
        self.assertTrue(engine._share_general_ocr(wrapper))
        self.assertTrue(all(d.general_ocr_pipeline is parent for d in devices))
        self.assertEqual(sum(r['required'] for r in engine._ocr_share_audit['targets']),2)

    def test_getter_exception_is_recorded_for_the_failing_target(self):
        engine,_=self.engine();wrapper=SimpleNamespace(_executor=SimpleNamespace(pipelines=[BrokenRead()]))
        self.assertFalse(engine._share_general_ocr(wrapper))
        failed=engine._ocr_share_audit['targets'][0]
        self.assertEqual(failed['error_type'],'RuntimeError');self.assertFalse(failed['available'])

    def test_existing_device_ocr_is_preserved_without_claiming_device_compatibility(self):
        engine,_=self.engine();existing=object();device=SimpleNamespace(general_ocr_pipeline=existing)
        self.assertTrue(engine._share_general_ocr(SimpleNamespace(_executor=SimpleNamespace(pipelines=[device]))))
        self.assertIs(device.general_ocr_pipeline,existing)
        self.assertEqual(engine._ocr_share_audit['device_compatibility'],'not_verified')

    def test_aliases_of_one_executor_are_verified_once(self):
        engine,_=self.engine();device=SimpleNamespace(general_ocr_pipeline=None)
        wrapper=SimpleNamespace(_pipeline=device,_executor=SimpleNamespace(pipelines=[device,device]))
        self.assertTrue(engine._share_general_ocr(wrapper))
        self.assertEqual(sum(r['required'] for r in engine._ocr_share_audit['targets']),1)

    def test_partial_injection_warmup_fails_instead_of_attaching(self):
        engine,_=self.engine()
        parent=ROOT/'.runtime/tests';parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='w10-share-',dir=parent) as folder:
            engine.model_root=Path(folder)
            for name in TABLE_MODEL_NAMES:
                d=engine.model_root/name;d.mkdir()
                for f in ('inference.yml','inference.json','inference.pdiparams'): (d/f).write_bytes(b'presence fixture only')
            engine._factory=lambda:SimpleNamespace(_executor=SimpleNamespace(pipelines=[ReadOnlyMissing()]))
            messages=[];engine.start_table_warmup(messages.append);engine._thread.join(3)
            self.assertEqual(engine.table_state,'failed')
            self.assertFalse(hasattr(engine.inner,'table_recognition_pipeline'))
            self.assertIn('_executor.pipelines[0]',engine.table_reason)
            self.assertEqual(messages[-1]['type'],'table_error')
