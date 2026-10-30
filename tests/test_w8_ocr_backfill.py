"""Recover distinct real boxes, preserving legal repetitions and original order."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import json,os,tempfile,unittest
from src.data_loader.ocr_layout import backfill_parts
from src.data_loader.ocr_worker import structure_result

ROOT=Path(__file__).resolve().parents[1]

def block(text,box,label='text'):return SimpleNamespace(content=text,bbox=box,label=label)
def overall(items):
    return {'rec_texts':[i[0] for i in items],'rec_scores':[i[2] for i in items],
            'rec_boxes':[i[1] for i in items]}


class W8BackfillTests(unittest.TestCase):
    def recover(self,blocks,items):return backfill_parts(blocks,[b.content for b in blocks],overall(items))

    def test_distinct_buyer_heading_is_not_rejected_by_generic_four_character_overlap(self):
        blocks=[block('出卖人违约责任：',[0,0,100,10]),block('第十六条 争议解决',[0,40,100,50])]
        parts,audit,_=self.recover(blocks,[('买受人违约责任：',[0,20,100,30],.992)])
        self.assertEqual(parts,['出卖人违约责任：','买受人违约责任：','第十六条 争议解决'])
        self.assertEqual(audit['accepted'][0]['placement'],'between_adjacent_blocks')

    def test_split_already_covered_label_is_not_reinjected(self):
        blocks=[block('合同',[0,0,15,10]),block('编号：',[15,0,40,10])]
        parts,audit,_=self.recover(blocks,[('合同编号：',[0,0,40,10],.99)])
        self.assertEqual(parts,['合同','编号：']);self.assertFalse(audit['accepted'])

    def test_four_character_overlap_is_rejected_for_the_same_geometry(self):
        blocks=[block('合同编号：123',[0,0,40,10])]
        _,audit,_=self.recover(blocks,[('合同编号：',[30,0,70,10],.99)])
        self.assertEqual(audit['decisions'][0]['reason'],'covered_characters_same_region')

    def test_table_text_never_enters_backfill(self):
        blocks=[block('<table>营业执照号码</table>',[0,0,200,100],'table')]
        _,audit,_=self.recover(blocks,[('营业执照号码',[20,20,90,40],.99)])
        self.assertFalse(audit['accepted']);self.assertEqual(audit['decisions'][0]['reason'],'inside_table')

    def test_existing_legitimate_repetitions_are_untouched(self):
        blocks=[block('开户银行：',[0,0,100,10]),block('开户银行：',[0,40,100,50])]
        parts,_,_=self.recover(blocks,[('开户银行：',[0,0,100,10],.99)])
        self.assertEqual(parts,['开户银行：','开户银行：'])

    def test_duplicate_uncovered_candidates_are_inserted_once(self):
        blocks=[block('前文',[0,0,100,10]),block('后文',[0,50,100,60])]
        parts,audit,_=self.recover(blocks,[('买受人违约责任：',[0,20,100,30],.99),('买受人违约责任：',[1,20,101,30],.98)])
        self.assertEqual(parts.count('买受人违约责任：'),1);self.assertEqual(len(audit['accepted']),1)

    def test_original_multi_column_block_order_is_never_globally_sorted(self):
        blocks=[block('原序第一',[0,50,100,60]),block('原序第二',[0,0,100,10])]
        parts,_,_=self.recover(blocks,[('独立漏检标题',[0,20,100,30],.99)])
        self.assertLess(parts.index('原序第一'),parts.index('原序第二'))

    def test_missing_global_ocr_is_observable_without_fabricated_content(self):
        b=block('已有正文',[0,0,100,10]);parts,audit,warnings=backfill_parts([b],[b.content],None)
        self.assertEqual(parts,['已有正文']);self.assertEqual(audit['status'],'unavailable')
        self.assertIn('查漏未执行',warnings[0])

    def test_mismatched_arrays_are_not_silently_zipped(self):
        b=block('已有正文',[0,0,100,10]);parts,audit,warnings=backfill_parts([b],[b.content],{'rec_texts':['新文字'],'rec_scores':[],'rec_boxes':[]})
        self.assertEqual(parts,['已有正文']);self.assertEqual(audit['status'],'unavailable');self.assertTrue(warnings)

    def test_punctuation_noise_and_low_confidence_are_not_blindly_added(self):
        blocks=[block('正文',[0,0,100,10])]
        parts,audit,warnings=self.recover(blocks,[('。.',[0,20,20,30],.99),('可疑新文字',[0,40,100,50],.2)])
        self.assertEqual(parts,['正文']);self.assertEqual(audit['unresolved_count'],1);self.assertTrue(warnings)

    def test_non_probability_scores_are_rejected_with_visible_diagnostics(self):
        for score in (float('nan'),-1,1.2):
            parts,audit,warnings=self.recover([block('正文',[0,0,100,10])],[('独立漏检文字',[0,20,100,30],score)])
            self.assertEqual(parts,['正文']);self.assertEqual(audit['status'],'partial');self.assertTrue(warnings)

    def test_real_native_snapshot_combines_columns_and_backfill_without_duplicate_fields(self):
        from scripts.w8_ocr_benchmark import thaw
        raw=json.loads((ROOT/'docs/reports/evidence/W8/a_native.json').read_text(encoding='utf-8'))
        current=structure_result(thaw(raw['snapshot']))
        self.assertEqual(current['text'].count('买受人违约责任'),1)
        self.assertEqual(current['text'].count('营业执照号码'),2)
        self.assertEqual(current['text'].count('开户银行'),2)
        self.assertEqual(current['tables'],raw['tables'])
        self.assertEqual(len(current['layout_audit'][0]['accepted']),1)

    def test_loader_carries_incomplete_backfill_warning_into_input_metadata(self):
        from src.data_loader.documents import _read_pdf
        reader=SimpleNamespace(is_encrypted=False,pages=[SimpleNamespace(extract_text=lambda:'',get=lambda key:None)])
        runtime=Mock();runtime.recognize.return_value={'text':'已有识别正文','tables':[],'engine':'pp_structure_v3_mobile',
            'structure_lost':False,'warnings':['全页OCR查漏未执行，需人工核对。'],'layout_audit':[{'status':'unavailable'}]}
        with patch.dict(os.environ,{'CONTRACT_REVIEW_OCR_ENABLED':'1'}),patch('pypdf.PdfReader',return_value=reader),patch('src.data_loader.documents._render_pdf_page'),patch('src.data_loader.ocr_runtime.get_ocr_runtime',return_value=runtime):
            _,warnings,metadata=_read_pdf(ROOT/'.runtime/routing-fixture.pdf')
        self.assertTrue(any('第1页' in w and '查漏未执行' in w for w in warnings))
        self.assertEqual(metadata['input_ocr_pages'][0]['layout_audit'][0]['status'],'unavailable')


if __name__=='__main__':unittest.main()
