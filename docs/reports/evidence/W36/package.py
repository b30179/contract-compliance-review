"""Refresh final resource receipts and hash the W36 archive without self-reference."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from finalize import resources
from write_report import write_report

BASE = Path(__file__).resolve().parent


def main():
    checks = gate.json_file(BASE/'checks.json')
    bounds = gate.json_file(BASE/'boundaries.json')
    if not checks['passed'] or not bounds['passed']:
        raise ValueError('do not package failed or incomplete W36 acceptance as passed')
    memory = resources()
    if not memory['passed'] or memory['blocked_external_attempts']:
        raise ValueError('resource or network receipt failed')
    checks['memory_passed'] = memory['passed']
    checks['blocked_external_attempts'] = memory['blocked_external_attempts']
    gate.atomic_json(BASE/'checks.json',checks)
    write_report(checks,bounds,memory)
    target = BASE/'file_manifest.json'
    paths = [p for p in BASE.rglob('*') if p.is_file() and p!=target]
    paths += [ROOT/'docs/reports/W36_report.md',ROOT/'src/agents/rule_statute_basis.py',
              ROOT/'src/agents/report_generator.py',ROOT/'src/services/review.py',
              ROOT/'src/rag/domain_tier.py',*ROOT.glob('tests/test_w36_*.py')]
    result = {p.relative_to(ROOT).as_posix():{'bytes':p.stat().st_size,'sha256':gate.digest(p)} for p in sorted(paths)}
    gate.atomic_json(target,{'files':result,'excluded_self':target.relative_to(ROOT).as_posix(),
                            'archive_commit':'provided in final reply to avoid self-reference',
                            'raw_outputs_retained':True,'external_requests':0,'provider_response_calls':0})
    print(json.dumps({'files':len(result),'bytes':sum(v['bytes'] for v in result.values()),'sha256':gate.digest(target)}))


if __name__=='__main__':
    main()
