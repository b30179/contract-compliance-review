from collections import Counter
from copy import deepcopy
import itertools
import pytest
from scripts.w12_d02_conditions import premises,transport,conserved
from src.data_loader.ocr_table_order import body_covered_by_geometry as _geometry_covers_body

@pytest.mark.parametrize('regions,repeats',tuple(itertools.product(range(1,4),range(1,4))))
def test_p1_to_p4_conserve_all_region_token_counts(regions,repeats):
    source=[dict(id=f'{r}-{t}-{n}',region=str(r),text=t) for r in range(regions) for t in ('甲','付款100元') for n in range(repeats)]
    mapping={str(r):f'out-{r}' for r in range(regions)};output=list(reversed(transport(source,mapping)))
    assert all(premises(source,output,mapping)[p] for p in ('P1','P2','P3','P4'))
    assert conserved(source,output,mapping)
    if repeats==1:assert max(Counter((x['region'],x['text']) for x in output).values())==1

def fixture():
    source=[dict(id=str(i),region=str(i),text='付款100元') for i in range(2)]
    mapping={'0':'a','1':'b'};return source,mapping,transport(source,mapping)

def test_p1_duplicate_or_ambiguous_occurrence_rejected():
    s,m,o=fixture();s[1]['id']=s[0]['id'];assert not premises(s,o,m)['P1']
    s,m,o=fixture();s[0]['region']=['0','1'];assert not premises(s,o,m)['P1']

def test_p2_merging_parties_destroys_per_region_uniqueness():
    s,_,_=fixture();m={'0':'a','1':'a'};o=transport(s,m)
    assert not premises(s,o,m)['P2'];assert Counter(x['text'] for x in o)['付款100元']==2

@pytest.mark.parametrize('action',['drop','duplicate'])
def test_p3_dropping_or_duplicating_breaks_conservation(action):
    s,m,o=fixture();o=o[:1] if action=='drop' else o+[dict(o[0])]
    assert not premises(s,o,m)['P3'];assert not conserved(s,o,m)
    assert _geometry_covers_body('付款100元\n付款100元','付款100元')

@pytest.mark.parametrize('body,geometry',[('付款100元','付甲款乙100元'),('甲','乙乙')])
def test_p4_subsequence_is_not_content_preservation(body,geometry):
    s=[dict(id='x',region='r',text=body)];o=[dict(source_id='x',region='r',text=geometry)]
    assert _geometry_covers_body(body,geometry);assert not premises(s,o,{'r':'r'})['P4']

def test_p4_cross_region_stitch_fails_coverage_and_preservation():
    s=[dict(id='a',region='a',text='开户'),dict(id='b',region='b',text='银行')]
    o=[dict(source_id='a',region='a',text='开户银行')];p=premises(s,o,{'a':'a','b':'b'})
    assert not p['P3'] and not p['P4'];assert _geometry_covers_body('开户银行','开户\n银行')

def test_p5_legal_source_repetition_conserves_but_is_not_at_most_once():
    s=[dict(id=str(i),region='r',text='付款100元') for i in range(2)];m={'r':'r'};o=transport(s,m)
    p=premises(s,o,m);assert all(p[k] for k in ('P1','P2','P3','P4'));assert not p['P5']
    assert conserved(s,o,m);assert len(o)==2
