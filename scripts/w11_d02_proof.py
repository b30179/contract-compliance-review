"""D02 proof witnesses. Passing witness tests do not certify multiplicity conservation."""
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.data_loader.ocr_table_order import body_covered_by_geometry
TOKEN='付款100元'
def normalized(s):return ''.join(s.split())
def count(s,token=TOKEN):return normalized(s).count(normalized(token))
def witnesses():
    examples=[('literal_positive',TOKEN,TOKEN,[TOKEN]),('missing_negative',TOKEN,'纳税10元',['纳税10元']),('lost_repeat',TOKEN+'\n'+TOKEN,TOKEN,[TOKEN]),('added_repeat',TOKEN,TOKEN+'\n'+TOKEN,[TOKEN+'\n'+TOKEN]),('legal_two_regions',TOKEN+'\n'+TOKEN,TOKEN+'\n'+TOKEN,[TOKEN,TOKEN]),('cross_region_stitch','开户银行','开户\n银行',['开户','银行']),('noncontiguous_subsequence',TOKEN,'付甲款乙100元',['付甲款乙100元']),('short_segment_skipped','甲','乙乙',['乙乙'])]
    rows=[]
    for name,body,text,regions in examples:
        token='开户银行' if name=='cross_region_stitch' else '甲' if name=='short_segment_skipped' else TOKEN
        before=count(body,token);after=count(text,token);per=[count(r,token) for r in regions]
        rows.append({'id':name,'body':body,'geometry':text,'token':token,'proposed_output_regions':regions,'guard_accepted':body_covered_by_geometry(body,text),'body_literal_count':before,'geometry_literal_count':after,'region_literal_counts':per,'global_literal_count_conserved':before==after,'all_proposed_regions_at_most_once':all(n<=1 for n in per),'fixture_kind':'synthetic mathematical counterexample, not corpus data'})
    return rows

def exhaustive_family(max_copies=4):
    rows=[]
    for source_count in range(1,max_copies+1):
        for output_count in range(1,max_copies+1):
            body='\n'.join([TOKEN]*source_count);out='\n'.join([TOKEN]*output_count)
            rows.append({'source_count':source_count,'output_count':output_count,'guard_accepted':body_covered_by_geometry(body,out),'count_conserved':source_count==output_count})
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--label',required=True);a=p.parse_args()
    if not a.label.replace('_','').replace('-','').isalnum():p.error('Safe new label required')
    out=ROOT/'docs/reports/evidence/W9'/a.label
    if out.exists():p.error('New label required')
    rows=witnesses();family=exhaustive_family();counter=[r for r in family if r['guard_accepted'] and not r['count_conserved']]
    data={'conclusion':'已给反例','refuted_claim':'guard(body, geometry) implies region-wise multiplicity conservation or at-most-once for every possible region partition','guard_scope':'whitespace-normalized, length>=2 per-segment character-subsequence coverage only; no occurrence consumption or region identities','product_file':'src/data_loader/ocr_table_order.py','product_sha256':hashlib.sha256((ROOT/'src/data_loader/ocr_table_order.py').read_bytes()).hexdigest(),'examples':rows,'bounded_family':family,'bounded_family_size':len(family),'bounded_count_counterexamples':len(counter),'proof_prerequisites':['Reliable disjoint region identity and occurrence segmentation','Unique input occurrence IDs; merged detection boxes must not double-count one occurrence','Content- and region-preserving bijection between retained source occurrences and output occurrences','Source per-region count<=1 is additionally necessary if the goal is output at-most-once'],'not_claimed':['No general conservation proof for current guard','No change to production deduplication policy','No implication that every accepted geometry is wrong']}
    out.mkdir();(out/'counterexamples.json').write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'conclusion':data['conclusion'],'family_size':len(family),'count_counterexamples':len(counter),'product_sha256':data['product_sha256']},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
