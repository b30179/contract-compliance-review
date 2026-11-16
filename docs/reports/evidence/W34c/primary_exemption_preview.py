"""Count already completed primary-mode observations; no retrieval or tuning."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w34c_analysis as analysis

BASE = Path(__file__).resolve().parent
queries = analysis.query_maps()
rows = {}
unions = [set(),set()]
counts = [0,0]
for dataset in ('gold','independent','test','dev'):
    path = analysis.folder('w34','v2','internal' if dataset in ('gold','independent') else dataset,'prior_law')
    receipt = analysis.receipt('w34','v2',dataset,'prior_law')
    row = analysis.exemption_statistics(path,receipt['cases'],queries[dataset])
    rows[dataset] = row
    applicable = {analysis.gate.text_digest(queries[dataset][case['id']]) for case in receipt['cases']
                  if any(item['status']!='not_in_corpus' for item in case['expected'])}
    observed = analysis.effects(path)
    for i,version in enumerate(('v1','v2')):
        counts[i] += row['weighted_query_record_exemptions_'+version]
        for sha in applicable:
            unions[i].update(observed.get(sha,{}).get('exempt_ids_'+version,()))
result = {'scope':'completed prior_law observations only, original case-row weights, probes excluded',
          'datasets':rows,'weighted_v1':counts[0],'weighted_v2':counts[1],
          'union_v1':len(unions[0]),'union_v2':len(unions[1]),'network_access':False}
analysis.gate.atomic_json(BASE/'primary_exemption_preview.json',result)
print(json.dumps({k:v for k,v in result.items() if k!='datasets'},ensure_ascii=False))
