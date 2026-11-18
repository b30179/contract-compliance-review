"""Bind only authorized W42 delivery files, excluding native runtime artifacts."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_audit import allowed
from scripts.w42_protection import digest
BASE=ROOT/'docs/reports/evidence/W42'


def files():
    paths={ROOT/'README.md',ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md',ROOT/'docs/reports/W42_report.md'}
    paths.update(p for p in BASE.rglob('*') if p.is_file() and p.name!='final_manifest.json' and '__pycache__' not in p.parts)
    paths.update(p for p in (ROOT/'docs/plans/w42').rglob('*') if p.is_file())
    for pattern in ('scripts/w42_*.py','tests/test_w42_*.py'):paths.update(ROOT.glob(pattern))
    result={p.relative_to(ROOT).as_posix():{'bytes':p.stat().st_size,'sha256':digest(p)} for p in sorted(paths)}
    if not all(allowed(n) for n in result):raise ValueError('manifest includes unauthorized path')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check-only',action='store_true');parser.add_argument('--staged',action='store_true');args=parser.parse_args()
    path=BASE/'final_manifest.json';observed=files()
    if args.check_only:
        recorded=json.loads(path.read_text('utf-8'))
        if recorded['files']!=observed:raise ValueError('delivery differs from manifest')
    else:
        record={'files':observed,'file_count':len(observed),'total_bytes':sum(r['bytes'] for r in observed.values()),
            'native_raw_artifacts_included':False,'original_local_artifacts_included':False,
            'note':'final_manifest excludes itself; native products/stdout/resource receipts remain untracked in .runtime/w42'}
        path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    staged=None
    if args.staged:
        names=subprocess.check_output(['git','diff','--cached','--name-only','-z'],cwd=ROOT).decode('utf-8').split('\0')
        staged=set(filter(None,names));expected=set(observed)|{'docs/reports/evidence/W42/final_manifest.json'}
        if staged!=expected:raise ValueError('staged paths differ from authorized manifest membership')
        for name in sorted(staged):
            from hashlib import sha256
            raw=subprocess.check_output(['git','show',':'+name],cwd=ROOT)
            if sha256(raw).hexdigest()!=digest(ROOT/name):raise ValueError('staged byte mismatch: '+name)
    print(json.dumps({'manifest_files':len(observed),'total_bytes':sum(r['bytes'] for r in observed.values()),
        'staged_file_count':len(staged) if staged is not None else None,'checks_passed':True},ensure_ascii=False))


if __name__=='__main__':main()
