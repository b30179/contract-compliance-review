"""Replay W40 readers and aggregation without rewriting historical documents."""
from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
BASE=Path(__file__).resolve().parent


def main():
    from scripts.w40_evidence_reference import encoded,load_receipt
    evidence=json.loads((BASE/'evidence_slimming.json').read_text('utf-8'))
    original=evidence['files'][0]['before_sha256'];readers={}
    for name in ('w40_write_docs','w40_write_report','w40_audit'):
        module=importlib.import_module('scripts.'+name)
        value=module.read('corpus_alignment.json');digest=sha256(encoded(value)).hexdigest()
        assert digest==original
        readers[name]={'expanded_sha256':digest,'original_sha256':original,'match':True}
    # Aggregate all six unchanged raw per-query receipts. This does not execute
    # retrieval, create/open native indexes, or write README/appendix/W40 report.
    from scripts.w40_corpus_alignment import aggregate
    measurements=[ROOT/'docs/reports/evidence/W40/corpus/final'/f'{snapshot}-{mode}.json'
                  for snapshot in ('default','r5') for mode in ('lexical','prior','prior_law')]
    out=BASE/'aggregate_replay.json'
    aggregate(ROOT/'docs/reports/evidence/W40/corpus/final/inventory.json',measurements,out)
    restored=load_receipt(out);actual=sha256(encoded(restored)).hexdigest()
    assert actual==original,(actual,original)
    row={'readers':readers,'six_raw_receipts_aggregated':len(measurements),'aggregate_reconstructed_sha256':actual,
        'original_alignment_sha256':original,'aggregate_raw_original_match':True,'output_is_summary_reference':True,
        'native_indexes_opened':0,'native_indexes_rebuilt':0,'model_calls':0,'historical_documents_written':False,
        'external_requests':0,'provider_response_calls':0,'actual_model':None}
    (BASE/'compatibility.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(row,ensure_ascii=False))


if __name__=='__main__':main()
