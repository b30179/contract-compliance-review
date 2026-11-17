"""Sequential W40 verification in an already prepared, external project copy."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/reports/evidence/W40'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();project=args.project.resolve();out=args.out.resolve()
    if project.is_relative_to(ROOT) or not (project/'src').is_dir():parser.error('prepared external project required')
    if not out.is_relative_to(BASE) or out.exists():parser.error('new evidence directory under W40 required')
    out.mkdir(parents=True)
    def job(name,arguments,cwd=project):
        destination=out/name;destination.mkdir()
        subprocess.run([sys.executable,'-B',str(BASE/'runner.py'),'--out',str(destination),'--cwd',str(cwd),'job','--',*map(str,arguments)],cwd=ROOT,check=True)
    job('pytest',['-m','pytest','-q','tests','docs/reports/evidence/W34/verification.py'])
    job('numbers',['scripts/w13_verify_numbers.py','--format','json'])
    job('corpus-series',[ROOT/'scripts/w40_run_measurements.py','--project',project,'--out',out/'corpus','--alignment',out/'corpus_alignment.json'],ROOT)
    job('index',['scripts/w40_index_guard_probe.py','--out',out/'index_guard.json'])
    job('mysql',['scripts/w40_ui_acceptance.py','--run','--out-root',out/'ui','--base-root',project.parent/('mysql-'+out.name)])
    print(json.dumps({'execution_completed':True,'output':str(out),'sequence':['pytest','numbers','six corpus comparisons','new 20k index shard','exclusive MySQL and Chrome'],
                      'scope':'verification on existing local dependencies/materials; no original-data repair, no formal switch, no new baseline approval'},ensure_ascii=False))


if __name__=='__main__':main()
