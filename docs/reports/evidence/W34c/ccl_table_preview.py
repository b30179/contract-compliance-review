"""Read completed CCL receipts and print the complete fixed-denominator table."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts.w34c_analysis import receipt,compare

fields = ('judged_pairs','hit_at_1','hit_at_3','hit_at_5','hit_at_10','mrr','production_hit_at_3')
result = {}
for split in ('test','dev'):
    for mode in ('lexical','prior','prior_law'):
        baseline = receipt('r5','v1',split,mode)
        for corpus in ('r5','w34'):
            values = []
            for version in ('v1','v2'):
                fixed = compare(baseline,receipt(corpus,version,split,mode))['after']
                values.append({key:fixed[key] for key in fields})
            result[corpus+'/'+split+'/'+mode] = values
print(json.dumps({'scope':'v1 then v2, fresh r5 fixed denominator','rows':result},ensure_ascii=False))
