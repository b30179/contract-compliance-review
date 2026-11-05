"""Evidence for/refutations of D02 claims, not a false certification of the guard."""
import pytest
from src.data_loader.ocr_table_order import body_covered_by_geometry
from scripts.w11_d02_proof import TOKEN,count,witnesses
@pytest.mark.parametrize('source_count,output_count',[(a,b) for a in range(1,5) for b in range(1,5)])
def test_independent_coverage_does_not_consume_repeated_occurrences(source_count,output_count):
    body='\n'.join([TOKEN]*source_count);geometry='\n'.join([TOKEN]*output_count)
    accepted=body_covered_by_geometry(body,geometry)
    assert accepted is True
    assert count(body)==source_count and count(geometry)==output_count
    assert (count(body)==count(geometry)) is (source_count==output_count)

def test_same_text_has_two_distinct_region_interpretations():
    text=TOKEN+'\n'+TOKEN
    one_region=[text];two_regions=[TOKEN,TOKEN]
    assert body_covered_by_geometry(text,text)
    assert max(map(count,one_region))==2
    assert max(map(count,two_regions))==1
    assert sum(map(count,one_region))==sum(map(count,two_regions))==2

def test_global_subsequence_can_stitch_across_distinct_regions():
    regions=['开户','银行'];text='\n'.join(regions)
    assert body_covered_by_geometry('开户银行',text)
    assert all('开户银行' not in r for r in regions)

def test_character_order_is_weaker_than_literal_occurrence():
    geometry='付甲款乙100元'
    assert body_covered_by_geometry(TOKEN,geometry)
    assert count(geometry)==0

def test_short_segment_is_not_a_certified_coverage_occurrence():
    assert body_covered_by_geometry('甲','乙乙')
    assert '甲' not in '乙乙'

@pytest.mark.parametrize('body,text,accepted',[(TOKEN,TOKEN,True),(TOKEN,'纳税10元',False),(TOKEN,'',False)])
def test_positive_and_negative_coverage_controls(body,text,accepted):
    assert body_covered_by_geometry(body,text) is accepted

def test_witness_data_does_not_mislabel_success_as_proof():
    data={x['id']:x for x in witnesses()}
    assert data['lost_repeat']['guard_accepted'] and not data['lost_repeat']['global_literal_count_conserved']
    assert data['added_repeat']['guard_accepted'] and not data['added_repeat']['all_proposed_regions_at_most_once']
    assert data['legal_two_regions']['all_proposed_regions_at_most_once']
