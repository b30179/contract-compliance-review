"""Build a separate offline semantic index; model acquisition is never implicit."""
from argparse import ArgumentParser
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.w30_ranking_bench import block_network
from src.rag.semantic import OfflineEncoder,build_semantic


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    p.add_argument('--model-dir',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--batch-size',type=int,default=16)
    a=p.parse_args(argv);out=a.out.resolve()
    if not out.is_relative_to(ROOT/'.runtime/w30') or out.exists():p.error('语义索引只写.runtime/w30内的新目录')
    if not 1<=a.batch_size<=64:p.error('批量必须为1到64')
    block_network()
    value=build_semantic(ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl',out,
        OfflineEncoder(a.model_dir),pilot=a.pilot,batch_size=a.batch_size)
    print(json.dumps(value,ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
