"""Hash the completed W34c archive; never writes old evidence or corpora."""
from pathlib import Path
import importlib.util
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34c_analysis import completion

BASE = Path(__file__).resolve().parent


def main():
    if not completion()['all_completed']:
        raise ValueError('measurements incomplete')
    bounds = gate.json_file(BASE/'boundaries.json')
    if not bounds['passed']:
        raise ValueError('boundary audit must pass before archiving')
    spec = importlib.util.spec_from_file_location('w34c_archive_finalize',BASE/'finalize.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    memory = module.resources()
    checks = gate.json_file(BASE/'checks.json')
    checks['memory_passed'] = memory['passed']
    checks['evaluation_frozen_sha256'] = module.frozen_evaluations()
    comparisons = gate.json_file(BASE/'comparisons.json')
    checks['fixed_judged_pairs_unchanged'] = all(row['v2']['before']['judged_pairs']==row['v2']['after']['judged_pairs']
                                              for row in comparisons.values())
    checks['blocked_external_attempts'] = sum(row['blocked_external_attempts'] for row in memory['executions'])
    gate.atomic_json(BASE/'checks.json',checks)
    module.report(checks,bounds,memory)
    target = BASE/'file_manifest.json'
    files = [p for p in BASE.rglob('*') if p.is_file() and p!=target]
    files += [ROOT/'docs/reports/W34c_report.md',ROOT/'src/rag/domain_tier.py',ROOT/'src/rag/ranking.py',
              *ROOT.glob('scripts/w34c_*.py'),*ROOT.glob('tests/test_w34c_*.py')]
    manifest = {p.relative_to(ROOT).as_posix():{'bytes':p.stat().st_size,'sha256':gate.digest(p)} for p in sorted(files)}
    gate.atomic_json(target,{'files':manifest,'excluded_self':target.relative_to(ROOT).as_posix(),
                             'archive_commit':'provided in final reply to avoid self-reference',
                             'raw_outputs_retained':True,'network_access':False})
    print(json.dumps({'files':len(manifest),'bytes':sum(v['bytes'] for v in manifest.values()),'sha256':gate.digest(target)}))


if __name__ == '__main__':
    main()
