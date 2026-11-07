"""Import reviewed, desensitized insurance clause annotations into an evaluation CSV."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_FIELDS = (
    "样本ID", "来源", "页码", "条款号", "条款原文片段",
    "风险类型", "严重度", "复核人", "复核时间", "备注",
)
TARGET = ROOT / "data/eval/w13_insurance_labels.csv"


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if tuple(reader.fieldnames or ()) != TEMPLATE_FIELDS:
            raise ValueError("CSV 列名或顺序与 W13 标注模板不一致。")
        rows = []
        for row in reader:
            number = reader.line_num
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"第 {number} 行列数不符。")
            if not any(value.strip() for value in row.values()):
                continue
            if any(not row[field].strip() for field in TEMPLATE_FIELDS[:-1]):
                raise ValueError(f"第 {number} 行缺少人工标注必填项。")
            page = row["页码"].strip()
            if not page.isascii() or not page.isdecimal() or len(page) > 6 or int(page) < 1:
                raise ValueError(f"第 {number} 行页码须为从 1 开始的正整数。")
            time = row["复核时间"].strip()
            try:
                if len(time) < 16 or time[10] not in "T ":
                    raise ValueError()
                datetime.fromisoformat(time)
            except ValueError as error:
                raise ValueError(f"第 {number} 行复核时间须包含实际日期和时刻。") from error
            if row["样本ID"].strip().casefold().startswith(("示例", "example", "fixture")):
                raise ValueError(f"第 {number} 行使用了示例标识。")
            rows.append(row)
    return rows


def _unique_keys(rows: list[dict[str, str]]) -> None:
    keys = {
        (row["样本ID"].strip(), int(row["页码"]), row["条款号"].strip(), row["复核人"].strip())
        for row in rows
    }
    if len(keys) != len(rows):
        raise ValueError("同一人对同一样本、页码和条款存在重复标注，请人工确认后重新导入。")


def write_rows(rows: list[dict[str, str]], target: Path) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=TEMPLATE_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="") as output:
        output.write(buffer.getvalue())


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="导入已脱敏的保险条款人工标注（W13-C）")
    parser.add_argument("inputs", nargs="+", type=Path, help="填好的标注 CSV")
    parser.add_argument("--target", type=Path, default=TARGET, help="新评测 CSV 路径")
    parser.add_argument("--dry-run", action="store_true", help="只校验与统计")
    parser.add_argument("--confirm-human", action="store_true", help="确认行均由人工填写且原文片段已脱敏")
    args = parser.parse_args(argv)

    try:
        rows = [row for path in args.inputs for row in read_rows(path)]
        _unique_keys(rows)
        print(f"可导入人工标注 {len(rows)} 行。")
        if not rows or args.dry_run:
            print("未创建评测 CSV。")
            return 0
        if not args.confirm_human:
            parser.error("写入须加 --confirm-human 确认真实人工标注及脱敏状态。")
        write_rows(rows, args.target)
    except FileExistsError:
        parser.exit(2, "目标已存在。请使用新的 --target 路径。\n")
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        message = str(error) if type(error) is ValueError else "请检查输入 CSV、UTF-8 编码和目录权限。"
        parser.exit(2, f"导入失败。{message}\n")
    print(f"写入 {len(rows)} 行至 {args.target}。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
