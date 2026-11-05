"""Evaluate the real UI comparator against an edit-ledger oracle, not human accuracy."""
import argparse,csv,hashlib,io,json,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.version_diff.service import compare_texts

def locations(rows):
    result=set()
    for row in rows:
        if row['change']=='unchanged':continue
        for side in ('left','right'):
            first,last=row[side+'_start'],row[side+'_end']
            if not 0<=first<=last:raise ValueError('Invalid half-open line interval')
            result.update((side,i) for i in range(first,last))
    return result

def signature(row):return tuple(row[k] for k in ('change','left_start','left_end','right_start','right_end'))
def divide(a,b,empty=1.0):return a/b if b else empty

def score(gold,predicted,left_count,right_count):
    expected=locations(gold);observed=locations(predicted)
    grid={('left',i) for i in range(left_count)}|{('right',i) for i in range(right_count)}
    if not (expected|observed)<=grid:raise ValueError('Location outside the actual pair')
    tp=len(expected&observed);fp=len(observed-expected);fn=len(expected-observed);tn=len(grid-(expected|observed))
    a=Counter(signature(r) for r in gold);b=Counter(signature(r) for r in predicted if r['change']!='unchanged');strict_tp=sum((a&b).values())
    return {'tp':tp,'fp':fp,'fn':fn,'tn':tn,'line_cells':len(grid),'localization_accuracy':divide(tp+tn,len(grid)),'precision':divide(tp,tp+fp),'recall':divide(tp,tp+fn),'false_positive_rate':divide(fp,fp+tn,0.0),'strict_event_tp':strict_tp,'gold_events':sum(a.values()),'predicted_events':sum(b.values()),'strict_event_recall':divide(strict_tp,sum(a.values())),'exact_event_set':a==b}

def run(dataset):
    results=[]
    for case in dataset['cases']:
        before,after=case['left_text'],case['right_text']
        assert hashlib.sha256(before.encode()).hexdigest()==case['left_text_sha256']
        assert hashlib.sha256(after.encode()).hexdigest()==case['right_text_sha256']
        compared=compare_texts(before,after);pred=[r for r in compared['line_diff'] if r['change']!='unchanged']
        metrics=score(case['oracle'],pred,len(before.splitlines(keepends=True)),len(after.splitlines(keepends=True)))
        notes=[]
        if metrics['fp'] or metrics['fn']:notes.append('标记行位置与受控编辑台账不一致；重复文本可能有等价对齐，需逐例人工复核。')
        if not metrics['exact_event_set'] and not (metrics['fp'] or metrics['fn']):notes.append('行覆盖相同，但原子编辑与连续差异块的边界/分组合并不同；不是漏掉字符的证明。')
        results.append({'id':case['id'],'category':case['category'],'metrics':metrics,'gold':case['oracle'],'predicted':[dict(r,left_text=r['left_text'][:200],right_text=r['right_text'][:200]) for r in pred],'reconstruction':compared['verification'],'clause_counts':compared['counts'],'notes':notes,'case_design_note':case['note'],'human_review_status':case['human_review_status']})
    totals={k:sum(r['metrics'][k] for r in results) for k in ('tp','fp','fn','tn','line_cells','strict_event_tp','gold_events','predicted_events')}
    tp,fp,fn,tn=[totals[k] for k in ('tp','fp','fn','tn')]
    totals.update(localization_accuracy=divide(tp+tn,totals['line_cells']),precision=divide(tp,tp+fp),recall=divide(tp,tp+fn),false_positive_rate=divide(fp,fp+tn,0.0),strict_event_precision=divide(totals['strict_event_tp'],totals['predicted_events']),strict_event_recall=divide(totals['strict_event_tp'],totals['gold_events']))
    return {'pair_count':len(results),'metrics':totals,'pairs_with_line_errors':sum(bool(r['metrics']['fp'] or r['metrics']['fn']) for r in results),'pairs_with_strict_boundary_errors':sum(not r['metrics']['exact_event_set'] for r in results),'annotation_scope':'Controlled edit ledger with pending human review; not a human-gold evaluation or real business revision corpus.','human_reviewed_pairs':0,'metric_policy':{'unit':'(side, zero-based line index), both versions counted; half-open intervals','localization_accuracy':'(TP+TN)/(TP+FP+FN+TN); unchanged lines can inflate this value, so precision/recall/FP and strict-boundary metrics are reported together','precision':'TP/(TP+FP)','recall':'TP/(TP+FN)','false_positive_rate':'FP/(FP+TN)','strict_event_match':'one-to-one equality of change type and both half-open line ranges, no fuzzy tolerance','zero_denominators':'empty precision/recall=1; empty false-positive rate=0'},'cases':results}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',type=Path,default=ROOT/'data/eval/w11_version_pairs.json');p.add_argument('--label',required=True);a=p.parse_args()
    if not a.label.replace('-','').replace('_','').isalnum():p.error('Safe new label required')
    out=ROOT/'docs/reports/evidence/W9'/a.label
    if out.exists():p.error('New evidence label required')
    a.dataset=a.dataset.resolve()
    data=json.loads(a.dataset.read_text('utf-8'));result=run(data);result.update(dataset_path=str(a.dataset.relative_to(ROOT)),dataset_sha256=hashlib.sha256(a.dataset.read_bytes()).hexdigest(),product_path='src/version_diff/service.py',product_sha256=hashlib.sha256((ROOT/'src/version_diff/service.py').read_bytes()).hexdigest())
    out.mkdir();(out/'evaluation.json').write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    stream=io.StringIO(newline='');writer=csv.writer(stream,lineterminator='\n');writer.writerow(['case','category','tp','fp','fn','strict_event_tp','gold_events','predicted_events','analysis'])
    for r in result['cases']:
        m=r['metrics'];writer.writerow([r['id'],r['category'],m['tp'],m['fp'],m['fn'],m['strict_event_tp'],m['gold_events'],m['predicted_events'],' '.join(r['notes'])])
    (out/'failures_and_cases.csv').write_bytes(stream.getvalue().encode('utf-8'))
    print(json.dumps({k:v for k,v in result.items() if k not in ('cases','metric_policy')},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
