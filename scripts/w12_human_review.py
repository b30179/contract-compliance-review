"""Read-only human label scoring; never creates/edits CSV or writes guessed labels."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.services.human_review import HumanReviewStore,DATASET,HUMAN_CSV

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',type=Path,default=DATASET)
    p.add_argument('--csv',type=Path,default=HUMAN_CSV);a=p.parse_args()
    print(json.dumps(HumanReviewStore(a.dataset,a.csv).summary(),ensure_ascii=False,indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
