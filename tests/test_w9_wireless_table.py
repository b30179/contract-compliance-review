# -*- coding: utf-8 -*-
"""W9-D：表格识别缺 OCR 组件时的优雅降级证据测试。

不加载任何 OCR 模型，只验证四件事：
1) 表格 HTML 不可解析时整页不失败，正文保留纯文本，降级原因写进 warnings 与 layout_audit；
2) 表格结构可解析时行为不变（tables 四键齐全，不置 structure_lost）；
3) 表格子流水线缺 general_ocr_pipeline 时引擎就地降级：关掉表格识别重跑整页，
   进程不退出，且降级原因可被 worker 读出并上报；
4) 父级 OCR 子流水线可被共享给表格子流水线（优先注入路径）。
"""
from __future__ import annotations
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.data_loader.ocr_tables import StructuralEngine
from src.data_loader.ocr_worker import predict as worker_predict
from src.data_loader.ocr_worker import structure_result

ROOT=Path(__file__).resolve().parents[1]


class Block:
    """最小布局块替身：只提供 worker 用到的三个属性。"""

    def __init__(self, label, content, bbox=None):
        self.label=label;self.content=content;self.bbox=bbox


def page_with(blocks, overall=None):
    return {'parsing_res_list':blocks,'overall_ocr_res':overall}


class TableDegradationTests(unittest.TestCase):
    def test_unparsable_table_degrades_to_plain_text(self):
        plain='甲方 乙方 100元 200元'
        payload=structure_result([page_with([Block('table',plain)])])
        self.assertTrue(payload.get('structure_lost'))
        self.assertIn(plain,payload['text'])
        self.assertEqual(payload['tables'],[])
        self.assertTrue(payload['table_degraded'])
        self.assertTrue(any('降级' in item for item in payload['warnings']))
        self.assertTrue(payload['layout_audit'][0].get('table_degraded'))

    def test_parsable_table_keeps_four_keys_and_no_degrade_flag(self):
        html='<table><tr><td>甲</td><td>乙</td></tr><tr><td>1</td><td>2</td></tr></table>'
        payload=structure_result([page_with([Block('table',html)])])
        self.assertNotIn('structure_lost',payload)
        self.assertEqual(len(payload['tables']),1)
        self.assertEqual(sorted(payload['tables'][0]),['cells','html','rows','verified'])
        self.assertFalse(payload['tables'][0]['verified'])
        self.assertFalse(any('降级' in item for item in payload['warnings']))


class FakeInner:
    def __init__(self, parent_ocr=None):
        self.layout_det_model=SimpleNamespace(predict=lambda image:[])
        self.general_ocr_pipeline=parent_ocr
        self.use_table_recognition=False

    def create_pipeline(self, config):
        return SimpleNamespace(general_ocr_pipeline=None)


class FakeBase:
    """表格识别开启时抛 AttributeError，关掉后正常出结果。"""

    def __init__(self, inner):
        self.paddlex_pipeline=SimpleNamespace(_pipeline=inner)
        self._merged_paddlex_config={'SubPipelines':{'TableRecognition':{'use_ocr_model':False}}}
        self.calls=[]

    def predict(self, image, **kwargs):
        self.calls.append(dict(kwargs))
        if kwargs.get('use_table_recognition'):
            raise AttributeError("'NoneType' object has no attribute 'text_rec_model'")
        return [{'parsing_res_list':[],'overall_ocr_res':None}]

    def close(self):
        pass


class TableEngineDegradationTests(unittest.TestCase):
    def _engine(self, parent_ocr=None):
        inner=FakeInner(parent_ocr)
        base=FakeBase(inner)
        engine=StructuralEngine(base,ROOT/'.runtime'/'ocr-models')
        engine.table_state='ready'
        return engine,base

    def test_parent_ocr_pipeline_is_shared_with_table_pipeline(self):
        parent=object()
        engine,_=self._engine(parent)
        pipeline=SimpleNamespace(general_ocr_pipeline=None)
        self.assertTrue(engine._share_general_ocr(pipeline))
        self.assertIs(pipeline.general_ocr_pipeline,parent)

    def test_injection_reaches_inner_pipeline_of_parallel_wrapper(self):
        # create_pipeline() 返回并行包装器：写入只落在包装器上时，真正执行的内层
        # 实例仍然读不到 general_ocr_pipeline，表格分支照样抛 AttributeError。
        parent=object()
        engine,_=self._engine(parent)
        inner=SimpleNamespace(general_ocr_pipeline=None)
        device=SimpleNamespace(general_ocr_pipeline=None)
        wrapper=SimpleNamespace(general_ocr_pipeline=None,
            _pipeline=inner,
            _executor=SimpleNamespace(pipelines=[device]))
        self.assertTrue(engine._share_general_ocr(wrapper))
        self.assertIs(inner.general_ocr_pipeline,parent)
        self.assertIs(device.general_ocr_pipeline,parent)
        self.assertIs(wrapper.general_ocr_pipeline,parent)

    def test_injection_without_parent_pipeline_is_reported_false(self):
        engine,_=self._engine(None)
        pipeline=SimpleNamespace(general_ocr_pipeline=None)
        self.assertFalse(engine._share_general_ocr(pipeline))
        self.assertIsNone(pipeline.general_ocr_pipeline)

    def test_predict_degrades_to_plain_text_without_exiting(self):
        engine,base=self._engine(None)
        engine._ocr_shared=False
        pages=list(engine.predict(object()))
        self.assertEqual(len(pages),1)
        self.assertTrue(base.calls[0]['use_table_recognition'])
        self.assertFalse(base.calls[1]['use_table_recognition'])
        self.assertIn('AttributeError',engine.table_degraded_reason)
        self.assertIn('降级',engine.table_degraded_reason)

    def test_shared_ocr_still_failing_degrades_instead_of_raising(self):
        engine,base=self._engine(object())
        engine._ocr_shared=True
        pages=list(engine.predict(object()))
        self.assertEqual(len(pages),1)
        self.assertIn('共享父级OCR组件后仍失败',engine.table_degraded_reason)


class WorkerVisibilityTests(unittest.TestCase):
    def test_worker_reports_table_pipeline_degradation(self):
        from PIL import Image, ImageDraw
        os.makedirs(str(ROOT/'.runtime'/'tests'),exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(ROOT/'.runtime'/'tests')) as folder:
            path=Path(folder)/'page.png'
            image=Image.new('RGB',(240,180),'white')
            draw=ImageDraw.Draw(image)
            for index in range(6):
                draw.rectangle([20,20+index*24,200,30+index*24],fill=(10,10,10))
            image.save(path)
            reason='表格识别子流水线缺少OCR组件（AttributeError，未获得可用OCR组件）；本页表格结构降级为纯文本'
            pipe=SimpleNamespace(table_degraded_reason=reason,
                predict=lambda payload_image,**kwargs:[{'parsing_res_list':[],'overall_ocr_res':None}])
            payload=worker_predict('structure',pipe,path)
        self.assertTrue(payload.get('structure_lost'))
        self.assertTrue(any('降级' in item for item in payload['warnings']))
        self.assertIn('table_pipeline',[entry.get('stage') for entry in payload['layout_audit']])


if __name__=='__main__':
    raise SystemExit(unittest.main())
