"""Snapshot W37 inputs and prepare a detached, network-blocked verifier."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent
INPUTS = {
    'samples':ROOT/'docs/reports/evidence/W32/direction_20261113_r3/samples.json',
    'pairs':ROOT/'docs/reports/evidence/W32/retrieved_pairs/paired_inputs.json',
    'replay':ROOT/'docs/reports/evidence/W32/cache_replay/directions_pass1.json',
}


def tree_digest(root):
    digest = sha256()
    files = sorted([p for p in root.rglob('*') if p.is_file()],key=lambda p:p.relative_to(root).as_posix())
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode('utf-8'))
        digest.update(b'\n')
        digest.update(sha256(path.read_bytes()).hexdigest().encode('ascii'))
        digest.update(b'\n')
    return digest.hexdigest()


def group(row):
    if row['dataset']=='A':
        return {'exemption_block':'A_blocks','control_section':'A_sections'}[row['unit']]
    return row['dataset']


def prepare():
    if (BASE/'runner.py').exists():
        raise ValueError('already prepared')
    for name in ('scripts/w37_direction_human_eval.py','tests/test_w37_direction_human_eval.py'):
        if (ROOT/name).exists():
            raise ValueError('W37 requires a new file, existing file found: '+name)
    text = (ROOT/'docs/reports/evidence/W34c/runner.py').read_text(encoding='utf-8')
    (BASE/'runner.py').write_text(text.replace('W34c','W37').replace('w34c','w37'),encoding='utf-8',newline='\n')
    folder = BASE/'network_bootstrap'
    folder.mkdir()
    text = (ROOT/'docs/reports/evidence/W34c/network_bootstrap/sitecustomize.py').read_text(encoding='utf-8')
    (folder/'sitecustomize.py').write_text(text.replace('W34c','W37').replace('w34c','w37'),encoding='utf-8',newline='\n')
    # Existing CSV templates are deliberately outside these attribute patterns.
    (BASE/'.gitattributes').write_text('*.json -text -whitespace\n*.jsonl -text -whitespace\n*.log -text -whitespace\n*.md -text -whitespace\n*.py -text -whitespace\n',encoding='utf-8',newline='\n')
    print('W37 verifier prepared; labels remain read only')


def snapshot():
    if (BASE/'start.json').exists():
        raise ValueError('start snapshot already exists')
    protected = gate.json_file(ROOT/'docs/reports/evidence/W34c/boundaries.json')['protected_after']
    observed = {name:gate.digest(ROOT/name) for name in protected}
    previous = gate.json_file(ROOT/'docs/reports/evidence/W36/boundaries.json')['authorized_modified']
    prior = {row['path']:row for row in previous}
    changed = [name for name in protected if protected[name]!=observed[name]]
    if any(name not in prior or observed[name]!=prior[name]['after'] or protected[name]!=prior[name]['before'] for name in changed):
        raise ValueError('unrecognized protected drift before W37')
    folders = ['src','tests','data/raw/chinese_contracts/CCL-DRR',
               *('docs/reports/evidence/W'+str(n) for n in range(28,37)),
               'docs/reports/evidence/W34b','docs/reports/evidence/W34c']
    frozen = {p.relative_to(ROOT).as_posix():gate.digest(p) for folder in folders
              for p in sorted((ROOT/folder).rglob('*')) if p.is_file() and p.name!='test_w37_direction_human_eval.py'}
    for path in (ROOT/'scripts').glob('*.py'):
        if path.name!='w37_direction_human_eval.py':
            frozen[path.relative_to(ROOT).as_posix()] = gate.digest(path)
    for name in ('README.md','docs/runtime.md','requirements.txt','.env','.gitattributes',
                 'docs/plans/毕设-W37-Codex-开工指令-2026-11-15.md'):
        if (ROOT/name).is_file():
            frozen[name] = gate.digest(ROOT/name)
    input_data,input_hashes = {},{}
    for name,path in INPUTS.items():
        raw = path.read_bytes()
        input_hashes[name] = sha256(raw).hexdigest()
        input_data[name] = json.loads(raw)
    labels = {}
    for path in sorted((BASE/'labels').glob('*.csv')):
        raw = path.read_bytes()
        with path.open(encoding='utf-8-sig',newline='') as stream:
            reader = csv.DictReader(stream)
            rows = list(reader)
        labels[path.relative_to(ROOT).as_posix()] = {'sha256':sha256(raw).hexdigest(),'bytes':len(raw),
            'columns':reader.fieldnames,'rows':len(rows),'keys':[[row['sample_id'],int(row['clause_index']),row['candidate_record_id']] for row in rows]}
    from src.services.direction import OBLIGORS,DIRECTIONS,CONDITIONS
    samples,pairs,replay = (input_data[name] for name in ('samples','pairs','replay'))
    sample_by_id = {r['id']:r for r in samples}
    group_counts = {name:{'units':sum(group(r)==name for r in samples),
                         'pairs':sum(len(r['items']) for r in replay['cases'] if group(r)==name)}
                    for name in ('A_blocks','A_sections','B','C','D')}
    label_file = next(value for name,value in labels.items() if name.endswith('direction_rater1.csv'))
    source_counts = Counter(group(sample_by_id[key[0]]) for key in label_file['keys'])
    trees = {name:tree_digest(ROOT/name) for name in ('docs/reports/evidence/W32','docs/reports/evidence/W32/cache_replay')}
    scripts = {name:gate.digest(ROOT/name) for name in ('scripts/w32_direction_bench.py','src/services/direction.py','scripts/w32_direction_cache.py')}
    def git(*args):
        return subprocess.check_output(['git','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()
    row = {'head':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),'status':git('status','--short').splitlines(),
        'protected_W34c':protected,'protected_at_start':observed,'W34c_literal_differences':changed,
        'inherited_W36_authorized_modified':[prior[name] for name in changed],
        'frozen':frozen,'frozen_folders':folders,'labels':labels,'input_sha256':input_hashes,
        'W32_scripts':scripts,'W32_trees':trees,'tree_algorithm':'W37 §0.1.1: sorted POSIX relative path LF + content SHA256 LF, then SHA256',
        'domain_tier_sha256':gate.digest(ROOT/'src/rag/domain_tier.py'),
        'inventory':{'samples':len(samples),'paired_inputs':len(pairs),
            'sample_pair_id_intersection':len(set(sample_by_id)&{r['id'] for r in pairs}),
            'replay_cases':len(replay['cases']),'replay_items':sum(len(r['items']) for r in replay['cases']),
            'groups':group_counts,'enums':{'obligor':list(OBLIGORS),'direction':list(DIRECTIONS),'condition':list(CONDITIONS)},
            'label_group_counts':dict(source_counts),'all_human_baselines_null':all(all(v is None for v in r['human_baseline'].values()) for r in samples)},
        'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(BASE/'start.json',row)
    print(json.dumps({key:row[key] for key in ('head','W34c_literal_differences','W32_scripts','W32_trees','inventory')},ensure_ascii=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','snapshot'))
    args = parser.parse_args()
    prepare() if args.action=='prepare' else snapshot()
