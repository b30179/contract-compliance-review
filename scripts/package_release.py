"""毕设交付导出器 —— 一份项目目录，导出三种形态。

用法：
    python scripts\\package_release.py --list                    # 看三种方案包含什么
    python scripts\\package_release.py --target github --dry-run # 预览 GitHub 包
    python scripts\\package_release.py --target github --build   # 生成 GitHub zip
    python scripts\\package_release.py --target school --build
    python scripts\\package_release.py --target defense --build
    python scripts\\package_release.py --target all --dry-run    # 一次看三份

规划见：项目文件\\交付规划.md
"""
import argparse
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(r'D:\ZM\基于多Agent协作的合同合规审查系统')

TITLE = '基于多Agent协作的合同合规审查系统'

# 永远排除（全方案通用）
COMMON_EXCLUDE_DIR = {
    '__pycache__', '.venv', 'venv', '.runtime', '.git', '.pytest_cache',
    '.mypy_cache', '.ruff_cache', '.idea', '.vscode', 'node_modules',
    # Yuki 与 AI 的协作脚手架 —— 不是毕设产物，永不进任何包
    '话术', '_archive_CLI版', '.claude', '.agents', '备份',
}
COMMON_EXCLUDE_SUFFIX = {
    '.pyc', '.pyo', '.log', '.tmp', '.bak', '.ckpt', '.pt', '.safetensors',
}
COMMON_EXCLUDE_NAME = {
    'package_release.py',   # 打包器自己不进包
    # 协作脚手架：入库给 Codex 读，但不是毕设产物，三种交付包都不含（2026-11-21 D-7）
    'AGENTS.md', 'PROJECT.md', 'TASKS.md', 'DECISIONS.md',
    # 口径快照：AGENTS.md 的易过期配套件（2026-11-25 重构），同样永不入包
    '口径快照.md',
}

RUNTIME_FILES = [
    'README.md',
    'requirements.txt',
    'requirements-ocr.txt',
    'start.bat',
    '一键启动.cmd',
    'env.example',
    'docs/runtime.md',
    'docs/deployment.md',
    'docs/design/components/styles.css',
    'docs/design/components/fonts/InterVariable.woff2',
    'docs/design/components/fonts/SourceHanSansSC-Regular.otf',
    'docs/design/components/fonts/SourceHanSansSC-Bold.otf',
    'docs/design/components/fonts/Inter-OFL.txt',
    'docs/design/components/fonts/SourceHanSansSC-OFL.txt',
    'docs/design/components/fonts/manifest.json',
    'docs/reports/evidence/W29/citation_map_20261110/citation_map.json',
    'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json',
    'docs/reports/evidence/W36/rule_basis_map.json',
    'docs/reports/evidence/W19/recall_corpus_20261109/samples.json',
    'docs/reports/evidence/W22/rule_gate_20261109/samples.json',
    'scripts/bootstrap.py',
    'scripts/ci_local.py',
    'scripts/launch_project.py',
    'scripts/migrate_w15_schema.py',
    'scripts/migrate_w5_auth.py',
    'scripts/preflight_env.py',
    'scripts/prepare_database.py',
    'scripts/verify_w4_round3.py',
    'scripts/verify_w5_runtime.py',
    'scripts/w11_eval_version_diff.py',
    'scripts/w12_risk_clause_bench.py',
    'scripts/w13_desensitize.py',
    'scripts/w14_audit_refs.py',
    'scripts/w14_check_docx_tables.py',
    'scripts/w14_ci_probe.py',
    'scripts/w28_html_report.py',
    'scripts/w28_retrieval_gate.py',
]

TARGETS = {
    'github': {
        'desc': 'GitHub 公开仓库（源码 + 精简数据 + 文档 + PPT/视频）',
        'dirs': ['src', 'tests', 'docs', '项目文件', 'scripts'],
        'files': ['README.md', 'requirements.txt', 'requirements-ocr.txt', 'start.bat', '一键启动.cmd', 'env.example', '.gitignore'],
        'data_allow': [
            'README.md',
            # 法规库 —— 主人说合理
            'raw/chinese_contracts/china-law-mcp',
            'raw/chinese_contracts/CCL-DRR',
            'raw/cuad/data.zip',
            # 核心产出
            'processed/contracts.jsonl',
            'raw/_missing.md',
        ],
        'max_mb': 500,
    },
    'school': {
        'desc': '学校提交包（说明书 + 源码 + 题目定稿）',
        'dirs': ['src', 'tests'],
        'files': list(RUNTIME_FILES),
        'data_allow': ['README.md', 'raw/_missing.md'],
        'extra_docs': ['docs/答辩材料/毕业设计说明书.docx',
                       'docs/答辩材料/毕业设计说明书.pdf'],
        '项目文件': ['项目文件/毕设材料'],
        'max_mb': 200,
    },
    'defense': {
        'desc': '答辩包（PPT + 视频 + 说明书 + 源码）',
        'dirs': ['src', 'tests'],
        'files': list(RUNTIME_FILES),
        'data_allow': ['README.md', 'raw/_missing.md'],
        'extra_docs': ['docs/答辩材料'],
        'max_mb': 500,
    },
}


def human(n):
    for u in ('B', 'KB', 'MB', 'GB'):
        if n < 1024:
            return f'{n:.1f} {u}'
        n /= 1024
    return f'{n:.1f} TB'


def excluded(p: Path):
    if set(p.parts) & COMMON_EXCLUDE_DIR:
        return True
    if p.suffix.lower() in COMMON_EXCLUDE_SUFFIX:
        return True
    if p.name in COMMON_EXCLUDE_NAME:
        return True
    if 'BAK-' in p.name:
        return True
    return False


def collect(t: str):
    cfg = TARGETS[t]
    items = []
    skipped = {'raw_data': 0, 'raw_mb': 0.0, 'other': 0, 'other_mb': 0.0}

    for f in cfg['files']:
        p = ROOT / f
        if p.exists() and not excluded(p):
            items.append((f, p.stat().st_size))

    for d in cfg['dirs']:
        base = ROOT / d
        if not base.exists():
            continue
        for f in base.rglob('*'):
            if not f.is_file():
                continue
            rel = str(f.relative_to(ROOT)).replace('\\', '/')
            if excluded(f):
                skipped['other'] += 1
                skipped['other_mb'] += f.stat().st_size / 1024 / 1024
                continue
            items.append((rel, f.stat().st_size))

    # data 白名单
    data_base = ROOT / 'data'
    if data_base.exists():
        for allow in cfg['data_allow']:
            src = data_base / allow
            if not src.exists():
                continue
            if src.is_file():
                items.append((f'data/{allow}', src.stat().st_size))
            else:
                for f in src.rglob('*'):
                    if f.is_file() and not excluded(f):
                        items.append(
                            ('data/' + str(f.relative_to(data_base)).replace('\\', '/'),
                             f.stat().st_size))
        # 统计被挡掉的 raw
        for f in data_base.rglob('*'):
            if f.is_file() and not excluded(f):
                rel = 'data/' + str(f.relative_to(data_base)).replace('\\', '/')
                if rel not in [i[0] for i in items]:
                    skipped['raw_data'] += 1
                    skipped['raw_mb'] += f.stat().st_size / 1024 / 1024

    # 附加文档（论文/PPT/视频/题目）
    for key in ('extra_docs', '项目文件'):
        for rel in cfg.get(key, []) or []:
            src = ROOT / rel
            if not src.exists():
                continue
            if src.is_file():
                items.append((rel, src.stat().st_size))
            else:
                for f in src.rglob('*'):
                    if f.is_file() and not excluded(f):
                        items.append(
                            (str(f.relative_to(ROOT)).replace('\\', '/'),
                             f.stat().st_size))

    seen, out = set(), []
    for rel, sz in items:
        if rel not in seen:
            seen.add(rel)
            out.append((rel, sz))
    return out, skipped


def show_list():
    print('=' * 72)
    print('  毕设交付导出器 —— 三种方案')
    print('=' * 72)
    for t, cfg in TARGETS.items():
        print(f'\n  【{t}】{cfg["desc"]}')
        print(f'    目录: {" ".join(cfg["dirs"])}')
        print(f'    文件: {" ".join(cfg["files"])}')
        print(f'    数据白名单:')
        for a in cfg['data_allow']:
            print(f'        - data/{a}')
        for k in ('extra_docs', '项目文件'):
            for a in cfg.get(k) or []:
                print(f'        - {a}  ({k})')
        print(f'    体积上限: {cfg["max_mb"]} MB')
    print('\n  ' + '=' * 72)
    print('  永不带：话术 / 任务书 / AGENTS.md / PROJECT.md / TASKS.md / DECISIONS.md / 口径快照.md / .venv / __pycache__ / *.log / *.bak')
    print('  命令：python scripts\\package_release.py --target <github|school|defense|all> [--build]')
    print('  规划：项目文件\\交付规划.md')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', choices=['github', 'school', 'defense', 'all'])
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--build', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    if args.list or not args.target:
        show_list()
        return

    targets = list(TARGETS) if args.target == 'all' else [args.target]
    outdir = ROOT.parent

    for t in targets:
        cfg = TARGETS[t]
        items, sk = collect(t)
        total = sum(s for _, s in items)

        print('=' * 72)
        print(f'  方案 {t.upper()} · {cfg["desc"]}')
        print('=' * 72)
        by = {}
        for rel, sz in items:
            top = rel.split('/')[0] if '/' in rel else '(根)'
            by.setdefault(top, [0, 0])
            by[top][0] += 1
            by[top][1] += sz
        for d, (n, s) in sorted(by.items(), key=lambda x: -x[1][1]):
            print(f'    {d:<22} {n:>4} 文件  {human(s):>10}')
        print(f'    {"─" * 46}')
        print(f'    {"合计":<22} {len(items):>4} 文件  {human(total):>10}')
        print(f'    目标上限 {cfg["max_mb"]} MB → '
              f'{"✅ 达标" if total / 1024 / 1024 <= cfg["max_mb"] else "⚠️ 超出"}')
        print(f'  已排除：data 内 {sk["raw_data"]} 文件 / {sk["raw_mb"]:.1f} MB'
              f'；其他 {sk["other"]} 文件 / {sk["other_mb"]:.1f} MB')
        big = [(r, s) for r, s in items if s > 100 * 1024 * 1024]
        if big:
            print('  ⚠️ 超 GitHub 单文件 100MB 限制：')
            for r, s in big:
                print(f'      {r}  {human(s)}')

        if not args.build:
            print('  >>> DRY-RUN')
            continue

        stamp = datetime.now().strftime('%Y%m%d')
        zp = outdir / f'{TITLE}-{t}-{stamp}.zip'
        with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for rel, _ in items:
                z.write(ROOT / rel, f'{TITLE}/{rel}')
        print(f'  ✅ {zp}  ({human(zp.stat().st_size)})')


if __name__ == '__main__':
    main()