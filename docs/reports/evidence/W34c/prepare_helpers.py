"""Derive new reporting helpers without changing the W34b originals."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = Path(__file__).resolve().parent
OLD = ROOT/'docs/reports/evidence/W34b'


def main():
    for name in ('coverage.py', 'decision_audit.py', 'static_decision_audit.py', 'ccl_gaps.py'):
        target = BASE/name
        if target.exists():
            raise ValueError('helper already exists: '+name)
        code = (OLD/name).read_text(encoding='utf-8')
        code = code.replace("BASE / 'alias_map_w34b.json'", "ROOT / 'docs/reports/evidence/W34b/alias_map_w34b.json'")
        code = code.replace("BASE / f'after/w34/{split}/prior_law/checks.json'", "BASE / f'runs/w34/v2/{split}/prior_law/checks.json'")
        if name == 'static_decision_audit.py':
            code = code.replace("'scripts/w34_alias_variants.py')", "'scripts/w34_alias_variants.py', 'scripts/w34c_audit.py')")
        target.write_text(code, encoding='utf-8', newline='\n')
    print('derived 4 read-only reporting helpers')


if __name__ == '__main__':
    main()
