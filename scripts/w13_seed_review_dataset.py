"""W13-C: 把人工填好的保险合同条款标注导入评测语料台账。

只导入真实填过的行：必填列任一为空即跳过该行；`sample_id` 以「示例」开头的行跳过。
列名与模板不一致直接报错，不写盘（不静默丢数据，也不造数据）。
输出 `data/eval/w13_insurance_labels.csv`（追加写入，同一 sample_id 以新行为准）。
"""

from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_FIELDS = (
    'sample_id', 'source', 'page', 'clause_no', 'clause_text', 'risk_type',
    'severity', 'label', 'basis', 'reviewer', 'reviewed_at', 'notes',
)
REQUIRED = ('sample_id', 'source', 'clause_text', 'risk_type', 'label', 'reviewer')
TARGET = ROOT / 'data/eval/w13_insurance_labels.csv'
ALLOWED_LABELS = ('有效', '无效', '待定')
ALLOWED_SEVERITY = ('高', '中', '低')


def read_rows(path: Path) -> list:
    raw = path.read_bytes().decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(raw, newline=''))
    fields = tuple(reader.fieldnames or ())
    if fields != TEMPLATE_FIELDS:
        raise SystemExit(
            '列名与模板不一致，未写入任何数据。\n期望: %s\n实际: %s' % (
                ','.join(TEMPLATE_FIELDS), ','.join(fields)))
    rows = []
    for row in reader:
        if not row.get('sample_id') or str(row['sample_id']).startswith('示例'):
            continue
        missing = [name for name in REQUIRED if not str(row.get(name) or '').strip()]
        if missing:
            continue
        label = str(row['label']).strip()
        if label not in ALLOWED_LABELS:
            raise SystemExit('label 只能是 %s，实际: %s' % ('/'.join(ALLOWED_LABELS), label))
        severity = str(row['severity'] or '').strip()
        if severity and severity not in ALLOWED_SEVERITY:
            raise SystemExit('severity 只能是 %s，实际: %s' % ('/'.join(ALLOWED_SEVERITY), severity))
        rows.append({name: str(row.get(name) or '').strip() for name in TEMPLATE_FIELDS})
    return rows


def write_rows(rows: list, target: Path) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if target.exists():
        raw = target.read_bytes().decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(raw, newline=''))
        for row in reader:
            existing[row.get('sample_id', '')] = row
    for row in rows:
        existing[row['sample_id']] = row
    ordered = [existing[key] for key in sorted(existing)]
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=TEMPLATE_FIELDS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(ordered)
    target.write_bytes(buffer.getvalue().encode('utf-8'))
    return len(ordered)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='导入保险合同条款人工标注（W13-C）')
    parser.add_argument('inputs', nargs='+', help='填好的标注 CSV（可多份）')
    parser.add_argument('--target', default=str(TARGET), help='输出台账路径')
    parser.add_argument('--dry-run', action='store_true', help='只校验与统计，不写盘')
    args = parser.parse_args(argv)

    rows = []
    for item in args.inputs:
        path = Path(item)
        if not path.exists():
            raise SystemExit('输入不存在：%s' % path)
        rows.extend(read_rows(path))

    print('[导入] 有效行', len(rows))
    kinds = {}
    for row in rows:
        kinds[row['label']] = kinds.get(row['label'], 0) + 1
    print('[导入] 标签分布', kinds)
    if args.dry_run:
        print('[导入] dry-run，未写盘')
        return 0
    total = write_rows(rows, Path(args.target))
    print('[导入] 台账合计', total, '->', args.target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
