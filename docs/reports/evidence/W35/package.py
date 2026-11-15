"""Verify source-bound receipts and seal W35 delivery hashes."""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w35_ccl_bench as bench
from scripts import w33_runner as util

BASE=Path(__file__).resolve().parent
REPORT=ROOT/'docs/reports/W35_report.md'

def main():
    inventory=gate.json_file(BASE/'data_inventory.json')
    batch=gate.json_file(BASE/'batch_status.json')
    if not batch['all_completed']:
        raise ValueError('full measurements incomplete; no placeholder metrics permitted')
    source_data={split:gate.json_file(bench.DATA/(split+'.json')) for split in ('test','dev')}
    verified=0
    for task in batch['completed']:
        row=gate.json_file(ROOT/task['receipt'])
        raw=source_data[row['split']]
        if row['rows']!=len(raw) or len(row['cases'])!=len(raw):
            raise ValueError('full original row count was not retained')
        if row['dataset']['sha256']!=inventory['splits'][row['split']]['source_sha256']:
            raise ValueError('dataset hash mismatch')
        if row['corpus']['sha256']!=inventory['corpora'][task['corpus']]['sha256']:
            raise ValueError('corpus hash mismatch')
        if not row['code_unchanged'] or row['code_sha256']['scripts/w35_ccl_bench.py']!=batch['source_sha256']:
            raise ValueError('benchmark source mismatch')
        for i,(case,original) in enumerate(zip(row['cases'],raw),1):
            if case['source_row']!=i or case['query_sha256']!=sha256(original['contract_clause'].encode('utf-8')).hexdigest():
                raise ValueError('query was not the original source clause')
            if case['reference_sha256']!=sha256(original['law_reference'].encode('utf-8')).hexdigest():
                raise ValueError('reference identity mismatch')
            if len(case['returned'])>10 or len(case['production_returned'])>3:
                raise ValueError('top-k changed')
        coverage,recall=gate.summarize(row['cases'])
        if coverage!=row['coverage'] or recall!=row['recall']:
            raise ValueError('summary differs from original gate recomputation')
        if row['network_access'] is not False or row['new_index_builds']!=0 or row['formal_writes']!=0:
            raise ValueError('execution scope mismatch')
        verified+=1
    text=REPORT.read_text(encoding='utf-8')
    if len(re.findall(r'^## \d+\.',text,re.M))!=14:
        raise ValueError('fourteen report items required')
    limits_spec=__import__('importlib.util',fromlist=['spec_from_file_location'])
    spec=limits_spec.spec_from_file_location('w35_report_spec',BASE/'finish.py')
    limits=limits_spec.module_from_spec(spec)
    spec.loader.exec_module(limits)
    if any(value not in text for value in limits.LIMITS) or len(limits.NEXT)>200:
        raise ValueError('mandatory scope paragraph or recommendation missing')
    forbidden=['语义理解能力提升','优于 SOTA','与论文基线对比']
    if any(value in text for value in forbidden):
        raise ValueError('report contains forbidden scope wording')
    references=[]
    for relative,digest in re.findall(r'\]\((evidence/W35/[^)]+)\) — SHA256 `([a-f0-9]{64})`',text):
        actual=util.digest(REPORT.parent/relative)
        if actual!=digest:
            raise ValueError('report link hash mismatch: '+relative)
        references.append({'path':relative,'sha256':actual})
    token=re.compile(r'sk-(?:api-)?[A-Za-z0-9_-]{20,}')
    files=[p for p in BASE.rglob('*') if p.is_file()]
    outside=[ROOT/'scripts/w35_ccl_bench.py',ROOT/'tests/test_w35_ccl_bench.py',ROOT/'data/README.md',REPORT]
    for path in files+outside:
        if path.suffix in ('.txt','.json','.jsonl','.py','.md','.log'):
            if token.search(path.read_text(encoding='utf-8',errors='replace')):
                raise ValueError('credential-shaped data found; values withheld')
    checks=gate.json_file(BASE/'checks.json')
    qa={'full_receipts_verified':verified,'original_queries_verified':sum(len(source_data[t['split']]) for t in batch['completed']),
        'gate_summaries_recomputed':verified,'numbered_sections':14,'references_checked':len(references),
        'references':references,'mandatory_limits_verbatim':True,'recommendation_characters':len(limits.NEXT),
        'credential_findings':0,'report_sha256':util.digest(REPORT),'accepted':True,
        'overall_gates_passed':checks['accepted'],'scope_status':checks['status']}
    gate.atomic_json(BASE/'report_qa.json',qa)
    for name in ('scripts/w35_ccl_bench.py','tests/test_w35_ccl_bench.py'):
        target=BASE/'executed_source'/(Path(name).name+'.txt')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((ROOT/name).read_bytes())
    evidence={p.relative_to(ROOT).as_posix():util.digest(p) for p in sorted(BASE.rglob('*'))
              if p.is_file() and p.name!='file_manifest.json'}
    delivery={p.relative_to(ROOT).as_posix():util.digest(p) for p in outside}
    gate.atomic_json(BASE/'file_manifest.json',{'evidence_files':evidence,'new_and_modified_files':delivery,
        'evidence_file_count':len(evidence),'manifest_excludes_itself':True,
        'data_files_tracked':False,'index_files_tracked':False,'all_source_inputs_read_only':True,
        'overall_gates_passed':checks['accepted'],'scope_status':checks['status'],
        'CCL_relative_redline_passed':checks['CCL_relative_redline_passed'],
        'network_access':False,'external_requests':0,'provider_response_calls':0,
        'actual_model':None,'human_reviewed':0,'activated':False,'push_performed':False,'next_round_started':False})
    print(json.dumps({'verified_full_receipts':verified,'report_references':len(references),
        'evidence_files':len(evidence),'report_sha256':util.digest(REPORT),
        'manifest_sha256':util.digest(BASE/'file_manifest.json'),'scope_status':checks['status']},ensure_ascii=False))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
