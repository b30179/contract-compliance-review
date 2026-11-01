"""E audit regressions; fake inputs verify failure handling, not scan accuracy."""
from types import SimpleNamespace
import unittest

class W9AdversarialTests(unittest.TestCase):
    def test_ndarray_geometry_is_supported_without_ambiguous_truth_value(self):
        import numpy as np
        from src.data_loader.ocr_table_order import table_det_items
        rows=table_det_items({'rec_texts':['甲方'],'rec_polys':np.array([[[0,0],[10,0],[10,10],[0,10]]])},np.array([0,0,100,100]))
        self.assertEqual(rows[0]['text'],'甲方')

    def test_bad_html_degradation_contains_only_visible_text_and_stage(self):
        from src.data_loader.ocr_worker import structure_result
        value=structure_result([{'parsing_res_list':[SimpleNamespace(label='table',
            content='<table><tr><td colspan="bad">原字段100元</td></tr></table>',bbox=[0,0,100,100])]}])
        self.assertEqual(value['text'],'原字段100元');self.assertTrue(value['structure_lost'])
        self.assertEqual(value['tables'],[])
        self.assertTrue(all('stage' in entry for entry in value['layout_audit']))
        self.assertEqual(value['table_degraded'][0]['stage'],'table_parse')

    def test_bad_empty_html_cannot_be_interpreted_as_contract_text(self):
        from src.data_loader.ocr_worker import structure_result
        value=structure_result([{'parsing_res_list':[SimpleNamespace(label='table',
            content='<table><tr><td colspan="bad"></td></tr></table>',bbox=[0,0,100,100])]}])
        self.assertEqual(value['text'],'');self.assertTrue(value['structure_lost'])

    def test_bench_measures_reference_preserving_punctuation(self):
        from scripts.w9_degraded_bench import measure
        value=measure('价款1.5%','价款15%')
        self.assertGreater(value['cer'],0)
        self.assertEqual(value['edit_ops']['total'],1)
