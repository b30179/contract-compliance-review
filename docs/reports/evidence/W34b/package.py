"""Hash the finished W34b archive. No source, corpus or old evidence writes."""
from pathlib import Path
import importlib.util
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def main():
    if not gate.json_file(BASE / 'batch_status.json')['all_completed']:
        raise ValueError('measurements incomplete')
    if not gate.json_file(BASE / 'boundaries.json')['passed']:
        raise ValueError('boundary drift must be resolved before archiving')
    # Include the now-completed finalizer's process receipt before hashing the
    # archive. This only refreshes evidence, never code or retrieval decisions.
    spec = importlib.util.spec_from_file_location('w34b_archive_finalize', BASE / 'finalize.py')
    finalize = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(finalize)
    resources = finalize.resources()
    checks = gate.json_file(BASE / 'checks.json')
    checks['memory_passed'] = resources['working_set_passed']
    gate.atomic_json(BASE / 'checks.json', checks)
    finalize.report(gate.json_file(BASE / 'comparisons.json'), gate.json_file(BASE / 'coverage.json'), checks,
                    gate.json_file(BASE / 'boundaries.json'), resources, gate.json_file(BASE / 'batch_status.json'))
    target = BASE / 'file_manifest.json'
    files = [p for p in BASE.rglob('*') if p.is_file() and p != target]
    files += [ROOT / 'docs/reports/W34b_report.md', ROOT / 'src/rag/domain_tier.py', ROOT / 'src/rag/ranking.py',
              *ROOT.glob('scripts/w34b_*.py'), *ROOT.glob('tests/test_w34b_*.py')]
    manifest = {p.relative_to(ROOT).as_posix(): {'bytes': p.stat().st_size, 'sha256': gate.digest(p)} for p in sorted(files)}
    gate.atomic_json(target, {'files': manifest, 'excluded_self': target.relative_to(ROOT).as_posix(),
                             'archive_commit_hash': 'provided in final response; not self-embedded',
                             'raw_outputs_retained': True, 'network_access': False})
    print(json.dumps({'files': len(manifest), 'total_bytes': sum(v['bytes'] for v in manifest.values()),
                      'manifest_sha256': gate.digest(target)}))


if __name__ == '__main__':
    main()
