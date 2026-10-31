# -*- coding: utf-8 -*-
"""W9-A：桌面纠偏的行为测试。

只测几何与回退，不加载任何 OCR 模型：
1) 1°/2° 倾斜纠正后残差 ≤0.3°；
2) 正常页面不被误纠偏；
3) 估角失败/空白页走回退，不抛异常、不改变输入；
4) 旋转必须 expand=True 且白色填充（不裁剪、不切表格边框）。
"""
from __future__ import annotations
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from src.data_loader.ocr_deskew import (
    APPLY_TOLERANCE_DEG,
    estimate_skew,
    preprocess_for_structure_ocr,
    rotate_bgr,
)

ROOT=Path(__file__).resolve().parents[1]
RESIDUAL_TOLERANCE_DEG=0.3


def synthetic_page(width=800,height=600,rows=18):
    image=Image.new('RGB',(width,height),'white')
    draw=ImageDraw.Draw(image)
    rng=np.random.default_rng(20261031)
    for row in range(rows):
        y=30+row*30
        x=40
        while x<width-60:
            w=int(rng.integers(18,46))
            if x+w>width-60:break
            draw.rectangle([x,y,x+w,y+11],fill=(10,10,10))
            x+=w+int(rng.integers(9,20))
    return image


def to_bgr(pil):
    return np.asarray(pil)[:,:,::-1].copy()


class DeskewEstimationTests(unittest.TestCase):
    def test_one_and_two_degrees_are_corrected_to_zero_residual(self):
        base=synthetic_page()
        for tilt in (1.0,2.0,-1.5):
            with self.subTest(tilt=tilt):
                tilted=base.rotate(tilt,expand=True,fillcolor=(255,255,255))
                audit=estimate_skew(to_bgr(tilted))
                self.assertIsNotNone(audit['angle'],audit)
                self.assertLessEqual(abs(audit['angle']-(-tilt)),0.2,audit)
                corrected=rotate_bgr(to_bgr(tilted),audit['angle'])
                again=estimate_skew(corrected)
                residual=abs(again['angle']) if again['angle'] is not None else 0.0
                self.assertLessEqual(residual,RESIDUAL_TOLERANCE_DEG,again)

    def test_normal_page_is_not_rotated(self):
        audit=estimate_skew(to_bgr(synthetic_page()))
        self.assertIsNone(audit['angle'])
        self.assertEqual(audit['reason'],'within_tolerance')

    def test_blank_page_falls_back(self):
        blank=np.full((400,300,3),255,dtype=np.uint8)
        audit=estimate_skew(blank)
        self.assertIsNone(audit['angle'])
        self.assertEqual(audit['reason'],'too_little_text')

    def test_estimate_failure_falls_back_without_raising(self):
        import src.data_loader.ocr_deskew as deskew
        original=deskew._projection_peak
        def broken(*_args,**_kwargs):
            raise RuntimeError('boom')
        deskew._projection_peak=broken
        try:
            image=to_bgr(synthetic_page())
            rotated,audit=deskew.preprocess_for_structure_ocr(image)
        finally:
            deskew._projection_peak=original
        self.assertFalse(audit['applied'])
        self.assertTrue(audit['reason'].startswith('failed:'))
        self.assertTrue(np.array_equal(rotated,image))

    def test_preprocess_returns_original_when_nothing_to_do(self):
        image=to_bgr(synthetic_page())
        rotated,audit=preprocess_for_structure_ocr(image)
        self.assertFalse(audit['applied'])
        self.assertTrue(np.array_equal(rotated,image))

    def test_rotation_expands_canvas_with_white_fill(self):
        image=to_bgr(synthetic_page())
        rotated=rotate_bgr(image,2.0)
        self.assertGreaterEqual(rotated.shape[0],image.shape[0])
        self.assertGreaterEqual(rotated.shape[1],image.shape[1])
        corners=[rotated[0,0],rotated[0,-1],rotated[-1,0],rotated[-1,-1]]
        for pixel in corners:
            self.assertGreaterEqual(int(pixel[0]),240)
            self.assertGreaterEqual(int(pixel[1]),240)
            self.assertGreaterEqual(int(pixel[2]),240)

    def test_estimated_angle_never_exceeds_limit(self):
        for tilt in (0.4,3.0):
            with self.subTest(tilt=tilt):
                tilted=synthetic_page().rotate(tilt,expand=True,fillcolor=(255,255,255))
                audit=estimate_skew(to_bgr(tilted))
                if audit['angle'] is not None:
                    self.assertLessEqual(abs(audit['angle']),5.0)
                    self.assertGreaterEqual(abs(audit['angle']),APPLY_TOLERANCE_DEG)


class DeskewWorkerHookTests(unittest.TestCase):
    def test_worker_hook_records_audit_and_applies_correction(self):
        from src.data_loader import ocr_worker
        (ROOT/'.runtime/tests').mkdir(parents=True,exist_ok=True)
        tilted=synthetic_page(width=800,height=600).rotate(1.0,expand=True,fillcolor=(255,255,255))
        with tempfile.TemporaryDirectory(prefix='w9_deskew_',dir=ROOT/'.runtime/tests') as folder:
            path=Path(folder)/'page.png'
            tilted.save(path)
            class FakePipe:
                def __init__(self):self.image=None
                def predict(self,image,**_kwargs):
                    self.image=image;return []
            pipe=FakePipe()
            payload=ocr_worker.predict('structure',pipe,str(path))
        audits=[item for item in payload['layout_audit'] if item.get('stage')=='deskew']
        self.assertEqual(len(audits),1)
        self.assertTrue(audits[0]['applied'])
        self.assertAlmostEqual(audits[0]['angle'],-1.0,delta=0.2)
        self.assertTrue(any('纠偏' in warning for warning in payload['warnings']))
        self.assertNotEqual(pipe.image.shape[:2],tilted.size[::-1])

    def test_worker_hook_on_normal_page_leaves_no_warning(self):
        from src.data_loader import ocr_worker
        (ROOT/'.runtime/tests').mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='w9_deskew_',dir=ROOT/'.runtime/tests') as folder:
            path=Path(folder)/'page.png'
            synthetic_page().save(path)
            class FakePipe:
                def predict(self,image,**_kwargs):return []
            payload=ocr_worker.predict('structure',FakePipe(),str(path))
        audits=[item for item in payload['layout_audit'] if item.get('stage')=='deskew']
        self.assertEqual(len(audits),1)
        self.assertFalse(audits[0]['applied'])
        self.assertFalse(any('纠偏' in warning for warning in payload.get('warnings',[])))


if __name__=='__main__':
    unittest.main()
