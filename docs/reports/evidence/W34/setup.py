"""Initialize W34-only evidence and reuse the bounded offline job supervisor."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w33_runner as runner

BASE = Path(__file__).resolve().parent

def digest(path):
    return runner.digest(path)

def save(path, value):
    runner.save(path, value)

def main():
    if (BASE / 'start.json').exists():
        raise ValueError('W34 initialization already exists')
    previous = runner.read(ROOT / 'docs/reports/evidence/W33/final_validation/boundaries.json')
    protected = {name: digest(ROOT / name) for name in previous['protected_after']}
    if protected != previous['protected_after']:
        raise ValueError('W33 protected_after does not match current files')
    frozen = {}
    for folder in ('src', 'tests', '.runtime/w29', *('docs/reports/evidence/W' + str(n) for n in range(28, 34))):
        for path in sorted((ROOT / folder).rglob('*')):
            if path.is_file():
                frozen[path.relative_to(ROOT).as_posix()] = digest(path)
    for path in (ROOT / 'scripts').glob('*.py'):
        frozen[path.relative_to(ROOT).as_posix()] = digest(path)
    for name in ('README.md', 'docs/runtime.md', '.env', 'requirements.txt', '.gitattributes',
                 'docs/reports/W32_report.md', 'docs/reports/W33_report.md',
                 'data/processed/laws.jsonl', 'data/processed/cases.jsonl',
                 'docs/plans/w34_s4_domain_rule_20261114.json'):
        frozen[name] = digest(ROOT / name)
    code = (ROOT / 'scripts/w33_runner.py').read_text(encoding='utf-8')
    code = code.replace("ROOT=Path(__file__).resolve().parents[1]", "ROOT=Path(__file__).resolve().parents[4]")
    code = code.replace('W33', 'W34').replace('w33', 'w34')
    # Only launch/job/status are used. The historic bootstrap is deliberately removed.
    a, b = code.index('def bootstrap():'), code.index('def job(out,args):')
    code = code[:a] + "def bootstrap():\n    raise ValueError('use W34 setup.py')\n\n" + code[b:]
    (BASE / 'runner.py').write_text(code, encoding='utf-8', newline='\n')
    (BASE / '.gitattributes').write_text('** -text -whitespace\n', encoding='utf-8', newline='\n')
    guard = BASE / 'network_bootstrap'
    guard.mkdir()
    original = ROOT / 'docs/reports/evidence/W33/network_bootstrap/sitecustomize.py'
    (guard / 'sitecustomize.py').write_text(original.read_text(encoding='utf-8').replace('W33', 'W34').replace('w33', 'w34'), encoding='utf-8', newline='\n')
    save(BASE / 'start.json', {
        'head': runner.git('rev-parse', 'HEAD'), 'branch': runner.git('branch', '--show-current'),
        'status': runner.git('-c', 'core.quotePath=false', 'status', '--short').splitlines(),
        'instruction_sha256': digest(ROOT / 'docs/plans/毕设-W34-Codex-开工指令-2026-11-14.md'),
        'protected_baseline': 'docs/reports/evidence/W33/final_validation/boundaries.json#protected_after',
        'protected': protected, 'frozen': frozen, 'memory': runner.available_memory(),
        'nohup': runner.find_nohup(), 'python': sys.version,
        'external_requests': 0, 'provider_response_calls': 0,
        'actual_model': None, 'human_reviewed': 0,
    })
    print(json.dumps({'protected': len(protected), 'frozen': len(frozen),
                      'memory': runner.available_memory(), 'nohup': runner.find_nohup()}, ensure_ascii=False))

if __name__ == '__main__':
    main()
