"""Read labels and batches. Explicit exports go to JSON or ZIP, never the ledger."""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.services.human_review import DATASET, HUMAN_CSV, HumanReviewStore, annotation_zip


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--csv', type=Path, default=HUMAN_CSV, help='只读人工台账')
    parser.add_argument('--progress', action='store_true', help='显示复核统计和批次进度')
    parser.add_argument('--batch', type=Path, help='只读导入 edit_id 的 CSV 或 JSON 批次清单')
    parser.add_argument('--export', type=Path, help='新 JSON 文件或含 JSON、CSV 的 ZIP 文件')
    args = parser.parse_args(argv)
    if args.export and args.export.suffix.lower() not in {'.json', '.zip'}:
        parser.error('导出路径须为 .json 或 .zip。')
    try:
        store = HumanReviewStore(args.dataset, args.csv)
        batch = store.parse_batch(args.batch.read_bytes(), name=args.batch.stem) if args.batch else None
        summary = store.summary()
        if args.progress or batch:
            _, summary['batch'] = store.queue(batch)
        if args.export:
            json_data, csv_data = store.export_package(batch)
            output = annotation_zip(json_data, csv_data) if args.export.suffix.lower() == '.zip' else json_data
            with args.export.open('xb') as file:
                file.write(output)
    except (ValueError, csv.Error, OSError) as error:
        parser.error(str(error))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
