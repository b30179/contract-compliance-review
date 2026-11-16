"""Snapshot W34c inputs; earlier receipts and both corpora stay read-only."""
from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w33_runner as util

BASE = Path(__file__).resolve().parent


def main():
    if (BASE / 'start.json').exists():
        raise ValueError('already initialized')
    original = util.read(ROOT / 'docs/reports/evidence/W33/final_validation/boundaries.json')['protected_after']
    previous = util.read(ROOT / 'docs/reports/evidence/W34b/boundaries.json')
    protected = previous['protected_after']
    if set(original) != set(protected) or len(protected) != 240:
        raise ValueError('protected membership changed')
    if {name for name in original if original[name] != protected[name]} != {'src/rag/ranking.py'}:
        raise ValueError('unexpected historical exception')
    if {name: util.digest(ROOT/name) for name in protected} != protected:
        raise ValueError('protected drift before W34c')
    folders = ['src', 'tests', '.runtime/w29/narrow-20261111-r5', '.runtime/w34',
               'data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main',
               *('docs/reports/evidence/W'+str(n) for n in range(28, 36)),
               'docs/reports/evidence/W34b']
    frozen = {p.relative_to(ROOT).as_posix(): util.digest(p)
              for folder in folders for p in sorted((ROOT/folder).rglob('*')) if p.is_file()}
    for p in (ROOT/'scripts').glob('*.py'):
        frozen[p.relative_to(ROOT).as_posix()] = util.digest(p)
    for name in ('README.md', 'data/README.md', 'docs/runtime.md', '.env', 'requirements.txt', '.gitattributes',
                 'docs/reports/W32_report.md', 'docs/reports/W33_report.md', 'docs/reports/W34_report.md',
                 'docs/reports/W34b_report.md', 'docs/reports/W35_report.md'):
        if (ROOT/name).is_file():
            frozen[name] = util.digest(ROOT/name)
    for name in ('runner.py', 'existing_gates.py'):
        code = (ROOT/'docs/reports/evidence/W34b'/name).read_text(encoding='utf-8')
        (BASE/name).write_text(code.replace('W34b', 'W34c').replace('w34b', 'w34c'), encoding='utf-8', newline='\n')
    (BASE/'.gitattributes').write_text('** -text -whitespace\n', encoding='utf-8')
    guard = BASE/'network_bootstrap'
    guard.mkdir()
    code = (ROOT/'docs/reports/evidence/W34b/network_bootstrap/sitecustomize.py').read_text(encoding='utf-8')
    (guard/'sitecustomize.py').write_text(code.replace('W34b', 'W34c').replace('w34b', 'w34c'), encoding='utf-8', newline='\n')
    util.save(BASE/'start.json', {
        'head': util.git('rev-parse', 'HEAD'), 'branch': util.git('branch', '--show-current'),
        'status': util.git('-c', 'core.quotePath=false', 'status', '--short').splitlines(),
        'protected_original_W33': original, 'protected': protected,
        'inherited_authorized_modified': previous['authorized_modified'],
        'frozen': frozen, 'frozen_folders': folders,
        'instruction_sha256': util.digest(ROOT/'docs/plans/毕设-W34c-Codex-开工指令-2026-11-16.md'),
        'memory': util.available_memory(), 'nohup': util.find_nohup(), 'python': sys.version,
        'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None})
    print(json.dumps({'protected':len(protected), 'frozen':len(frozen), 'memory':util.available_memory()}))


if __name__ == '__main__':
    main()
