"""Read-only comparison of archived/current rules on unchanged v2/v5 sources."""
from pathlib import Path
from hashlib import sha256
import argparse
import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import types

root = Path.cwd()
sys.path.insert(0, str(root))
from scripts import w12_risk_clause_bench as v2
from scripts.w31_ranking_bench import block_network
from src.agents.compliance_checker import evaluate_rules
from src.rag.resources import peak_memory

block_network()
base = root / 'docs/reports/evidence/W32'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
out = args.out.resolve()
if out.exists() or not out.is_relative_to(base):
    parser.error('a new W32 evidence directory is required')
out.mkdir(parents=True)

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def git(*args):
    return subprocess.check_output(['git', *args], cwd=root).decode('utf-8').strip()

def legacy_rule(commit):
    raw = subprocess.check_output(['git', 'show', f'{commit}:src/agents/compliance_checker.py'], cwd=root)
    module = types.ModuleType('src.agents.w32_archived_' + commit)
    module.__package__ = 'src.agents'
    module.__file__ = str(root / 'src/agents/compliance_checker.py')
    exec(compile(raw, 'git:' + commit + ':src/agents/compliance_checker.py', 'exec'), module.__dict__)
    return module.evaluate_rules, sha256(raw).hexdigest()

script = Path('D:/Yuki/scripts/_policy_terms_eval5_20261106.py')
spec = importlib.util.spec_from_file_location('w32_correction_policy_v5', script)
v5 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v5)
v2_evaluate, v2_root = v2.evaluate_rules, v2.REPO
v5_evaluate, v5_out = v5.evaluate_rules, v5.OUT
versions = {}
try:
    for label, revision in (('archived', '82ddbcd'), ('w20', '7038fc9'), ('current', 'HEAD')):
        target = out / label
        target.mkdir(exist_ok=False)
        function, blob_sha = (evaluate_rules, sha256(subprocess.check_output(
            ['git', 'show', 'HEAD:src/agents/compliance_checker.py'], cwd=root)).hexdigest()) if revision == 'HEAD' else legacy_rule(revision)
        redirected = root / '.runtime/w32-correction-20261113' / out.name / ('v2-' + label)
        assert not redirected.exists()
        v2.evaluate_rules, v2.REPO = function, redirected
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            v2.main()
        result_path = redirected / 'docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json'
        result = json.loads(result_path.read_text(encoding='utf-8'))
        save(target / 'v2_rerun.json', result)
        (target / 'v2_stdout.txt').write_text(capture.getvalue(), encoding='utf-8')
        item = {'source_commit': git('rev-parse', revision), 'rule_git_blob_sha256': blob_sha,
                'v2': result['current_rules'],
                'contrast_hits': {row['id']: [hit['rule_id'] for hit in function(row['text'])] for row in v2.CONTRAST}}
        if label != 'w20':
            v5.evaluate_rules, v5.OUT = function, target / 'v5_rerun.json'
            capture = io.StringIO()
            with contextlib.redirect_stdout(capture):
                v5.main()
            (target / 'v5_stdout.txt').write_text(capture.getvalue(), encoding='utf-8')
            item['v5'] = json.loads(v5.OUT.read_text(encoding='utf-8'))['summary']
        versions[label] = item
finally:
    v2.evaluate_rules, v2.REPO = v2_evaluate, v2_root
    v5.evaluate_rules, v5.OUT = v5_evaluate, v5_out

archived_v2 = json.loads((root / 'docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json').read_text(encoding='utf-8'))
archived_v5 = json.loads((root / 'docs/reports/evidence/W12/policy_terms_20261106/policy_terms_eval_v5.json').read_text(encoding='utf-8'))
current_v2 = json.loads((base / 'direction_20261113_r3/v2_rerun.json').read_text(encoding='utf-8'))
current_v5 = json.loads((base / 'direction_20261113_r3/v5_rerun.json').read_text(encoding='utf-8'))
checks = {
    'archived_v2_matches_original': json.loads((out / 'archived/v2_rerun.json').read_text(encoding='utf-8')) == archived_v2,
    'archived_v5_matches_original': json.loads((out / 'archived/v5_rerun.json').read_text(encoding='utf-8')) == archived_v5,
    'current_v2_matches_w32_r3': json.loads((out / 'current/v2_rerun.json').read_text(encoding='utf-8')) == current_v2,
    'current_v5_matches_w32_r3': json.loads((out / 'current/v5_rerun.json').read_text(encoding='utf-8')) == current_v5,
    'w20_bridge_matches': versions['w20']['v2']['A'] == {'detected': 0, 'total': 8}
        and versions['w20']['v2']['B'] == {'detected': 1, 'total': 5}
        and versions['w20']['v2']['recall_all'] == 0.0769,
    'contrasts_all_zero': all(not hits for row in versions.values() for hits in row['contrast_hits'].values())
}
proof = {'as_of': '2026-11-01', 'versions': versions, 'checks': checks,
         'current_rule_source_sha256': sha256((root / 'src/agents/compliance_checker.py').read_bytes()).hexdigest(),
         'sources': {p: sha256((root / p).read_bytes()).hexdigest() for p in (
             'scripts/w12_risk_clause_bench.py', 'docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json',
             'docs/reports/evidence/W12/policy_terms_20261106/policy_terms_eval_v5.json')},
         'legacy_v5_script': str(script), 'legacy_v5_script_sha256': sha256(script.read_bytes()).hexdigest(),
         'external_requests': 0, 'provider_response_calls': 0, 'index_builds': 0, 'peak_memory': peak_memory()}
save(out / 'recompute.json', proof)
save(out / 'current/provenance.json', {'source_sha256': proof['current_rule_source_sha256'],
                                     'source_commit': versions['current']['source_commit']})
(out / 'recompute.py').write_text(Path(__file__).read_text(encoding='utf-8'), encoding='utf-8')
print(json.dumps({'checks': checks, 'versions': {label: {'v2_A': row['v2']['A'], 'v2_B': row['v2']['B'],
    'recall': row['v2']['recall_all'], 'v5_current': {k: row.get('v5', {}).get(k) for k in (
        'current_hit_exempt_sections', 'current_hit_control_sections')}} for label, row in versions.items()}}, ensure_ascii=False))
assert all(checks.values())
