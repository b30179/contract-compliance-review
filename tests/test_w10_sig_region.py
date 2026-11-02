"""W10 B: same field across regions is legitimate; within-region excess fails."""
import unittest
from types import SimpleNamespace
from src.data_loader.ocr_signature import signature_region_counts
from src.data_loader.ocr_worker import structure_result

FIELD='营业执照号码'
def result(left=FIELD,right=FIELD,applied=True):
    return {'text':FIELD*20,'layout_audit':[{'stage':'layout_backfill','page':1,'table_order':[
        {'stage':'table_order','mode':'geometry','applied':applied,'table_index':1,'party_regions':[
            {'stage':'signature_region','party_index':0,'party':'出卖人','bbox':[0,0,100,200],
             'text':left,'basis':'detected_geometry_party_group'},
            {'stage':'signature_region','party_index':1,'party':'买受人','bbox':[200,0,300,200],
             'text':right,'basis':'detected_geometry_party_group'}]}]}]}

class SignatureRegionTests(unittest.TestCase):
    def test_same_field_in_two_distinct_regions_is_one_per_party(self):
        value=signature_region_counts(result(),(FIELD,))
        self.assertEqual(value['sig_field_duplicates'][FIELD],2)
        self.assertEqual([r['counts'][FIELD] for r in value['signature_regions']],[1,1])
        self.assertTrue(value['signature_regions_valid'])

    def test_three_occurrences_in_one_region_are_reported_not_deduplicated(self):
        value=signature_region_counts(result(FIELD*3),(FIELD,))
        self.assertEqual(value['sig_field_duplicates'][FIELD],4)
        self.assertFalse(value['signature_regions_valid'])
        self.assertTrue(any(v.get('count')==3 and v['reason']=='extra' for v in value['signature_region_violations']))

    def test_same_words_outside_signature_regions_do_not_change_counts(self):
        value=result();value['text']+=FIELD*10
        counted=signature_region_counts(value,(FIELD,))
        self.assertEqual(counted['sig_field_duplicates'][FIELD],2)

    def test_unapplied_or_missing_geometry_never_uses_page_text(self):
        counted=signature_region_counts(result(applied=False),(FIELD,))
        self.assertEqual(counted['sig_field_duplicates'][FIELD],0)
        self.assertFalse(counted['signature_regions_valid'])

    def test_duplicate_region_identity_cannot_appear_as_two_valid_parties(self):
        value=result();items=value['layout_audit'][0]['table_order'][0]['party_regions']
        items[1]=dict(items[0])
        counted=signature_region_counts(value,(FIELD,))
        self.assertFalse(counted['signature_regions_valid'])
        self.assertTrue(any(v['reason']=='duplicate_region_record' for v in counted['signature_region_violations']))

    def test_worker_publishes_actual_geometry_and_preserves_table_four_keys(self):
        from tests.test_w9_table_order import DEGRADED_HTML,TABLE_BBOX,make_overall
        block=SimpleNamespace(label='table',content=DEGRADED_HTML,bbox=TABLE_BBOX)
        value=structure_result([{'parsing_res_list':[block],'overall_ocr_res':make_overall()}])
        counted=signature_region_counts(value,(FIELD,))
        self.assertTrue(counted['signature_regions_valid'])
        self.assertEqual(sorted(value['tables'][0]),['cells','html','rows','verified'])
        self.assertEqual(counted['signature_regions'][0]['bbox'],[10.0,10.0,200.0,190.0])
