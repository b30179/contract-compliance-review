"""Run the six W40 corpus comparisons sequentially, with independent processes."""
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
    parser.add_argument('--out',type=Path,required=True,help='new directory below W40')
    parser.add_argument('--alignment',type=Path,required=True,help='new aggregate JSON below W40')
    args=parser.parse_args();project=args.project.resolve();out=args.out.resolve();alignment=args.alignment.resolve()
    if project.is_relative_to(ROOT) or not out.is_relative_to(BASE) or not alignment.is_relative_to(BASE):parser.error('external copy and W40 outputs required')
    if out.exists() or alignment.exists():parser.error('fresh output paths required')
    out.mkdir(parents=True)
    driver=project/'scripts/w40_corpus_alignment.py';receipts=[]
    def job(name,arguments):
        destination=out/(name+'-job');destination.mkdir()
        command=[sys.executable,'-B',str(BASE/'runner.py'),'--out',str(destination),'--cwd',str(project),'job','--',str(driver),*arguments]
        subprocess.run(command,cwd=ROOT,check=True)
    inventory=out/'inventory.json';job('inventory',['inventory','--out',str(inventory)])
    for snapshot in ('default','r5'):
        for mode in ('lexical','prior','prior_law'):
            name=snapshot+'-'+mode;receipt=out/(name+'.json')
            job(name,['measure','--snapshot',snapshot,'--mode',mode,'--out',str(receipt)]);receipts.append(receipt)
    subprocess.run([sys.executable,'-B',str(driver),'aggregate','--inventory',str(inventory),'--measurements',*[str(p) for p in receipts],'--out',str(alignment)],cwd=project,check=True)
    print(json.dumps({'alignment':str(alignment),'measurement_count':len(receipts),'sequential':True}))


if __name__=='__main__':main()
