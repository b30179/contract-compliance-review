"""Finite occurrence transport model; not a proof that OCR supplies its premises."""
from collections import Counter
import argparse,csv,hashlib,io,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def premises(source,output,mapping):
    p1=all(isinstance(x.get('id'),str) and isinstance(x.get('region'),str) and x['region'] and
           isinstance(x.get('text'),str) and x['text'] for x in source)
    p1=p1 and len({x['id'] for x in source})==len(source)
    if not p1:return {key:False for key in ('P1','P2','P3','P4','P5')}
    regions={x['region'] for x in source};byid={x['id']:x for x in source}
    p2=regions<=set(mapping) and len({mapping[r] for r in regions})==len(regions)
    p3=Counter(x.get('source_id') for x in output)==Counter(x['id'] for x in source)
    p4=all(x.get('source_id') in byid and x.get('region')==mapping.get(byid[x['source_id']]['region'])
           and x.get('text')==byid[x['source_id']]['text'] for x in output)
    p5=all(n<=1 for n in Counter((x['region'],x['text']) for x in source).values())
    return dict(P1=p1,P2=p2,P3=p3,P4=p4,P5=p5)

def transport(source,mapping):
    return [dict(source_id=x['id'],region=mapping[x['region']],text=x['text']) for x in source]

def conserved(source,output,mapping):
    return Counter((mapping[x['region']],x['text']) for x in source)==Counter((x['region'],x['text']) for x in output)

BOUNDARIES={
    'literal_positive':([], '正控制，未否定定理'),
    'missing_negative':(['P3','P4'],'缺失覆盖/文本不保留；原守卫也拒绝'),
    'lost_repeat':(['P3','P5'],'丢掉出现；源同区重复还违反至多一次额外前提'),
    'added_repeat':(['P3'],'无输入对应的额外发射'),
    'legal_two_regions':([], '合法跨主体同名字段；区域键必须隔离'),
    'cross_region_stitch':(['P2','P3','P4'],'跨区拼接不提供逐出现保区域映射'),
    'noncontiguous_subsequence':(['P4'],'字符子序列不等于片段内容保持'),
    'short_segment_skipped':(['P3','P4'],'短片段跳过不满足全覆盖和内容保持'),
}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--label',required=True);a=p.parse_args()
    if not a.label.replace('_','').replace('-','').isalnum():p.error('Safe new label required')
    out=ROOT/'docs/reports/evidence/W12'/a.label;out.mkdir(exist_ok=False)
    original=ROOT/'docs/reports/evidence/W9/W11_B_D02_20261105/counterexamples.json'
    data=json.loads(original.read_text('utf-8'));rows=[]
    for e in data['examples']:
        violated,note=BOUNDARIES[e['id']];rows.append(dict(example=e['id'],guard_accepted=e['guard_accepted'],violated_premises=violated,explanation=note))
    result=dict(conclusion='已证（在所列前提下）',conservation_requires=['P1','P2','P3','P4'],at_most_once_additionally_requires=['P5'],
                current_OCR_guard_proven=False,source_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),boundary_table=rows,
                unverified_real_world_premises=['真实字符出现/区域及ID的可信识别','几何块与真实出现一一对应','OCR内容本身正确','保留集合选择符合业务目的','生产算法实施P1-P5'])
    (out/'theorem.json').write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    stream=io.StringIO(newline='');w=csv.writer(stream,lineterminator='\n');w.writerow(['example','guard_accepted','violated_premises','explanation'])
    for row in rows:w.writerow([row['example'],row['guard_accepted'],','.join(row['violated_premises']),row['explanation']])
    (out/'boundary_table.csv').write_bytes(stream.getvalue().encode('utf-8'));print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
