"""Inventory completed W34 artifacts and verify delivery bytes before Git."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w34_narrow_ingest as ingest
from scripts import w33_runner as runner

BASE=Path(__file__).resolve().parent
REPORT=ROOT/'docs/reports/W34_report.md'

def prepare():
    boundary=gate.json_file(BASE/'boundaries.json')
    if not boundary['accepted']:
        raise ValueError('frozen boundary check failed')
    snapshots={}
    locations=(('before',ingest.PRIOR.parents[2]/'indexes'),('pilot',ingest.WORK/'pilot/indexes'),('after',ingest.WORK/'indexes'))
    for name,folder in locations:
        files=[]
        for path in sorted(folder.rglob('*')):
            if not path.is_file():
                continue
            key=path.relative_to(ROOT).as_posix()
            sha=boundary['after'].get(key) if name=='before' else None
            files.append({'path':key,'bytes':path.stat().st_size,'sha256':sha or runner.digest(path)})
        snapshots[name]={'files':files,'file_count':len(files),'disk_bytes':sum(r['bytes'] for r in files),
                         'hash_source':'complete immutable boundary check' if name=='before' else 'fresh file read after evaluation'}
    gate.atomic_json(BASE/'index_inventory.json',snapshots)
    directory=BASE/'executed_source'
    directory.mkdir()
    sources={}
    for name in ('scripts/w34_narrow_ingest.py','scripts/w34_alias_variants.py'):
        path=ROOT/name
        (directory/path.name).write_bytes(path.read_bytes())
        sources[name]=runner.digest(path)
    if sources['scripts/w34_narrow_ingest.py']!=gate.json_file(BASE/'selection_frozen.json')['generator_sha256']:
        raise ValueError('ingestion generator changed after selection')
    if sources['scripts/w34_alias_variants.py']!=gate.json_file(BASE/'aliases_frozen.json')['alias_generator_sha256']:
        raise ValueError('alias generator changed after freeze')
    gate.atomic_json(BASE/'source_inventory.json',{'generation_sources':sources,
        'evaluation_adapter_sha256':runner.digest(BASE/'evaluate.py'),
        'existing_production_sources_unchanged':boundary['accepted'],
        'existing_bench_defaults_unchanged':boundary['accepted']})
    start=gate.json_file(BASE/'start.json')
    command=['git','diff','--name-only',start['head'],'--','src','tests','README.md','docs/runtime.md',
             'requirements.txt','scripts/w28_retrieval_gate.py','scripts/w29_narrow_ingest.py',
             'scripts/w31_ranking_bench.py','scripts/w33_ranking_bench.py',
             *('docs/reports/evidence/W'+str(n) for n in range(28,34))]
    output=subprocess.check_output(command,cwd=ROOT)
    (BASE/'zero_tracked_changes.txt').write_bytes(output)
    if output:
        raise ValueError('tracked protected paths changed')
    gate.atomic_json(BASE/'zero_tracked_changes_command.json',{'command':command,'exit_code':0,
                     'stdout_sha256':runner.digest(BASE/'zero_tracked_changes.txt'),'matched_paths':0})
    print(json.dumps({name:{k:v[k] for k in ('file_count','disk_bytes')} for name,v in snapshots.items()}))
    return 0

def seal():
    text=REPORT.read_text(encoding='utf-8')
    references=[]
    for relative,sha in re.findall(r'\]\((evidence/W34/[^)]+)\) — SHA256 `([a-f0-9]{64})`',text):
        path=REPORT.parent/relative
        actual=runner.digest(path)
        if actual!=sha:
            raise ValueError('report reference hash mismatch: '+relative)
        references.append({'path':path.relative_to(ROOT).as_posix(),'sha256':actual})
    if len(re.findall(r'^## \d+\.',text,re.M))!=13:
        raise ValueError('report must contain exactly thirteen numbered sections')
    if not gate.json_file(BASE/'checks.json')['hard_gates']['protected_and_frozen']:
        raise ValueError('protected check not accepted')
    candidates=[p for p in BASE.rglob('*') if p.is_file()]
    credential=re.compile(r'sk-(?:api-)?[A-Za-z0-9_-]{20,}')
    findings=[]
    for path in candidates+[ROOT/'scripts/w34_narrow_ingest.py',ROOT/'scripts/w34_alias_variants.py',REPORT]:
        if path.suffix in ('.py','.md','.json','.txt','.log','.jsonl'):
            if credential.search(path.read_text(encoding='utf-8',errors='replace')):
                findings.append(path.relative_to(ROOT).as_posix())
    if findings:
        raise ValueError('credential-shaped text detected; values not printed')
    checks=gate.json_file(BASE/'checks.json')
    jobs={p.parent.relative_to(BASE).as_posix():gate.json_file(p) for p in BASE.rglob('command.json')}
    if any(not job['accepted'] for job in jobs.values()):
        raise ValueError('a supervised command failed; admission failure is separately recorded')
    qa={'report_sha256':runner.digest(REPORT),'numbered_sections':13,'references_checked':len(references),
        'references':references,'credential_findings':0,'accepted':True,
        'candidate_status':checks['status'],'candidate_hard_gates_passed':checks['accepted'],
        'supervised_commands_complete':len(jobs),
        'qualification':'Artifact integrity passed; candidate admission is a separate, failed check.'}
    gate.atomic_json(BASE/'report_qa.json',qa)
    files={p.relative_to(ROOT).as_posix():runner.digest(p) for p in sorted(BASE.rglob('*'))
           if p.is_file() and p.name!='manifest.json'}
    delivery={name:runner.digest(ROOT/name) for name in ('scripts/w34_narrow_ingest.py','scripts/w34_alias_variants.py',
                                                        'docs/reports/W34_report.md')}
    gate.atomic_json(BASE/'manifest.json',{'evidence_files':files,'delivery_files':delivery,
        'evidence_file_count':len(files),'manifest_excludes_itself':True,
        'existing_rule_file_sha256':runner.digest(ingest.RULE),
        'protected_baseline':'W33/final_validation/boundaries.json#protected_after',
        'actual_model':None,'human_reviewed':0,'external_requests':0,'provider_response_calls':0,
        'candidate_status':checks['status'],'candidate_hard_gates_passed':checks['accepted'],
        'activated':False,'no_push':True,'no_next_round':True})
    print(json.dumps({'evidence_files':len(files),'report_references_verified':len(references),
                      'report_sha256':runner.digest(REPORT),'manifest_sha256':runner.digest(BASE/'manifest.json'),
                      'credential_findings':0},ensure_ascii=False))
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','seal'])
    a=p.parse_args()
    return prepare() if a.action=='prepare' else seal()

if __name__=='__main__':
    raise SystemExit(main())
