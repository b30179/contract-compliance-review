"""毕设收尾清理：把「Yuki 协作脚手架」移出项目目录，让项目只剩毕设产物。

用法（项目全部做完、准备提交/打包时跑一次）：
    python scripts\\biset_cleanup.py --dry-run    # 先看会移走什么
    python scripts\\biset_cleanup.py --apply      # 实际执行

移走的内容 → D:\\Yuki\\毕设工作区\\脚手架归档\\
（保留可追溯性，但不留在毕设里）
"""
import argparse
import shutil
import sys
import time
from pathlib import Path

PROJ = Path(r'D:\ZM\基于多Agent协作的合同合规审查系统')
ARCHIVE = Path(r'D:\Yuki\毕设工作区\脚手架归档')

# 要移走的脚手架（相对项目根）
SCAFFOLD = [
    'docs/话术',                      # Codex/OD 开场白（沟通工具，非毕设产物）
    'docs/话术/_archive_CLI版',        # 旧 CLI prompt
]

# 检查清单：这些是毕设产物，**不能动**
KEEP = [
    'docs/reports',                   # 每周报告（论文/答辩要引用）
    'docs/design',                    # OD 设计稿（W3 UI 依据）
    '项目文件/README.md',              # 项目总览（里程碑/决策/风险，论文素材）
    '项目文件/任务书',                 # 任务书
    '项目文件/研究资料',               # 选题研究（论文引言可用）
    '项目文件/毕设材料',               # 题目定稿
    'data', 'src', 'tests', 'scripts',
]


def human(n):
    for u in ('B', 'KB', 'MB'):
        if n < 1024:
            return f'{n:.1f} {u}'
        n /= 1024
    return f'{n:.1f} TB'


def dir_stats(p: Path):
    if not p.exists():
        return 0, 0
    n = 0
    s = 0
    for f in p.rglob('*'):
        if f.is_file():
            n += 1
            s += f.stat().st_size
    return n, s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='实际执行（默认 dry-run）')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    apply = args.apply

    print('=' * 62)
    print('毕设收尾清理' + ('（实际执行）' if apply else '（DRY-RUN，不会改任何东西）'))
    print('=' * 62)
    print(f'项目根：{PROJ}')
    print(f'归档到：{ARCHIVE}')
    print()

    # 1. 要移走的
    print('【将移走的脚手架】')
    total = 0
    for rel in SCAFFOLD:
        p = PROJ / rel
        if not p.exists():
            print(f'  - {rel}  (不存在，跳过)')
            continue
        n, s = dir_stats(p)
        total += s
        print(f'  - {rel}  ({n} 文件 / {human(s)})')

    # 2. 必须保留的
    print('\n【必须保留（毕设产物，不动）】')
    for rel in KEEP:
        p = PROJ / rel
        mark = 'OK ' if p.exists() else '缺 '
        n, s = dir_stats(p) if p.exists() and p.is_dir() else (
            1, p.stat().st_size if p.exists() else 0)
        print(f'  {mark}{rel}  ({n} 项 / {human(s)})')

    # 3. 悬空引用检查
    print('\n【检查是否有文档引用了要移走的路径】')
    dangling = []
    for rel in SCAFFOLD:
        needle = rel.replace('/', '\\')
        for f in PROJ.rglob('*.md'):
            if any(needle.split('\\')[-1] in str(f) for _ in [0]):
                continue
            try:
                t = f.read_text(encoding='utf-8')
            except Exception:
                continue
            if needle in t or rel in t:
                dangling.append(str(f.relative_to(PROJ)))
    print('  ', dangling if dangling else '无悬空引用 ✅')

    print(f'\n合计将移走：{human(total)}')

    if not apply:
        print('\n>>> 这是 DRY-RUN。确认无误后加 --apply 执行。')
        return

    if dangling:
        print('\n⚠️ 存在悬空引用，先修引用再清理（或忽略，因为话术本身是临时物）。')

    stamp = time.strftime('%Y%m%d-%H%M%S')
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    moved = 0
    for rel in SCAFFOLD:
        s = PROJ / rel
        if not s.exists():
            continue
        d = ARCHIVE / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        if d.exists():
            d = d.with_name(d.name + f'.BAK-{stamp}')
        shutil.move(str(s), str(d))
        print(f'  moved -> {d}')
        moved += 1

    # 残留空目录
    for p in [PROJ / 'docs/话术']:
        if p.parent.exists() and p.parent.is_dir() and not any(p.parent.iterdir()):
            p.parent.rmdir()
            print(f'  removed empty dir: {p}')

    print(f'\n✅ 完成，移走 {moved} 项。归档在 {ARCHIVE}')
    print(f'   如需回滚：把 {ARCHIVE} 下对应目录移回 {PROJ}')


if __name__ == '__main__':
    main()