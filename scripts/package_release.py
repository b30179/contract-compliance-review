"""毕设交付导出器 —— 从项目目录或软件快照导出交付包。

用法：
    python scripts\\package_release.py --list                    # 查看各方案内容
    python scripts\\package_release.py --target software --root <已验收快照目录> --build
    python scripts\\package_release.py --target github --dry-run # 预览 GitHub 包
    python scripts\\package_release.py --target github --build   # 生成 GitHub zip
    python scripts\\package_release.py --target school --build
    python scripts\\package_release.py --target defense --build
    python scripts\\package_release.py --target all --dry-run    # 一次看三份

规划见：项目文件\\交付规划.md
"""
import argparse
from hashlib import file_digest, sha256
import json
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]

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
    '.key', '.pem', '.pfx',
}
COMMON_EXCLUDE_NAME = {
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
    'software': {
        'desc': 'Windows 软件交付（运行源码、法规语料、安装说明及启动回归）',
        'dirs': ['src'],
        'files': [*RUNTIME_FILES, 'docs/ocr_runtime.md', 'docs/软件交付说明.md', 'docs/sql/schema.sql',
                  'tests/test_project_launcher.py', '交付版本.json'],
        'data_allow': ['README.md', 'raw/_sources.md', 'processed/laws.jsonl',
                       'raw/regulations/flk_20261110/articles.jsonl'],
        'required_files': ['交付版本.json', 'docs/软件交付说明.md', 'data/processed/laws.jsonl',
                           '一键启动.cmd', 'scripts/bootstrap.py', 'tests/test_project_launcher.py'],
        'max_mb': 500,
    },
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
        'exclude_prefixes': [
            'docs/plans',
            'docs/labels',
            'docs/reports/evidence/W38',
            # 历史全量压测大体积明细（>500 MB），文字结论保留在 docs/reports/W*_report.md；
            # 保留 docs/reports/evidence/W34/verification.py 供回归测试运行
            'docs/reports/evidence/W34b',
            'docs/reports/evidence/W34c',
            'docs/reports/evidence/W35',
            'docs/reports/evidence/W34/selection.json',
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
    if p.name in COMMON_EXCLUDE_NAME or p.name.startswith('.env'):
        return True
    if 'BAK-' in p.name:
        return True
    return False


def target_excluded(rel: str, cfg: dict) -> bool:
    """按交付方案排除大体积历史证据等前缀路径（不删除仓库内文件）。"""
    norm = rel.replace('\\', '/')
    for prefix in cfg.get('exclude_prefixes') or ():
        clean = prefix.replace('\\', '/').rstrip('/')
        if norm == clean or norm.startswith(clean + '/'):
            return True
    return False


def collect(t: str, *, root: Path | None = None):
    root = ROOT if root is None else root
    cfg = TARGETS[t]
    items = []
    skipped = {'raw_data': 0, 'raw_mb': 0.0, 'other': 0, 'other_mb': 0.0}

    for f in cfg['files']:
        p = root / f
        if p.is_file() and not excluded(Path(f)) and not target_excluded(f, cfg):
            items.append((f, p.stat().st_size))

    for d in cfg['dirs']:
        base = root / d
        if not base.exists():
            continue
        for f in base.rglob('*'):
            if not f.is_file():
                continue
            rel = f.relative_to(root).as_posix()
            if excluded(f.relative_to(root)) or target_excluded(rel, cfg):
                skipped['other'] += 1
                skipped['other_mb'] += f.stat().st_size / 1024 / 1024
                continue
            items.append((rel, f.stat().st_size))

    # data 白名单
    data_base = root / 'data'
    if data_base.exists():
        for allow in cfg['data_allow']:
            src = data_base / allow
            if not src.exists():
                continue
            if src.is_file():
                rel = f'data/{allow}'
                if not excluded(src.relative_to(root)) and not target_excluded(rel, cfg):
                    items.append((rel, src.stat().st_size))
            else:
                for f in src.rglob('*'):
                    if f.is_file() and not excluded(f.relative_to(root)):
                        rel = 'data/' + str(f.relative_to(data_base)).replace('\\', '/')
                        if not target_excluded(rel, cfg):
                            items.append((rel, f.stat().st_size))
        # 统计被挡掉的 raw
        included = {rel for rel, _ in items}
        for f in data_base.rglob('*'):
            if f.is_file() and not excluded(f.relative_to(root)):
                rel = 'data/' + str(f.relative_to(data_base)).replace('\\', '/')
                if rel not in included:
                    skipped['raw_data'] += 1
                    skipped['raw_mb'] += f.stat().st_size / 1024 / 1024

    # 附加文档（论文/PPT/视频/题目）
    for key in ('extra_docs', '项目文件'):
        for rel in cfg.get(key, []) or []:
            src = root / rel
            if not src.exists():
                continue
            if src.is_file():
                if not excluded(src.relative_to(root)) and not target_excluded(rel, cfg):
                    items.append((rel, src.stat().st_size))
            else:
                for f in src.rglob('*'):
                    if f.is_file():
                        sub_rel = f.relative_to(root).as_posix()
                        if not excluded(f.relative_to(root)) and not target_excluded(sub_rel, cfg):
                            items.append((sub_rel, f.stat().st_size))

    seen, out = set(), []
    for rel, sz in items:
        if rel not in seen:
            seen.add(rel)
            out.append((rel, sz))
    return out, skipped


MANIFEST = 'FILE_MANIFEST.json'


def verify_archive(archive: Path) -> dict:
    """在解压前确认路径安全、目录清单及每个成员的字节摘要。"""
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        if len({name.casefold() for name in names}) != len(names) or any(
            not name.startswith(f'{TITLE}/') or '\\' in name or ':' in name
            or any(not part or part.endswith(('.', ' ')) for part in name.split('/'))
            for name in names
        ):
            raise ValueError('ZIP 含重复或不安全的成员路径。')
        manifest_name = f'{TITLE}/{MANIFEST}'
        manifest = json.loads(package.read(manifest_name))
        expected = {f'{TITLE}/{rel}': row for rel, row in manifest['files'].items()}
        if set(names) != expected.keys() | {manifest_name}:
            raise ValueError('ZIP 成员与交付清单不一致。')
        for name, row in expected.items():
            with package.open(name) as stream:
                if package.getinfo(name).file_size != row['bytes'] or file_digest(stream, 'sha256').hexdigest() != row['sha256']:
                    raise ValueError(f'文件内容与交付清单不一致：{name}')
    with archive.open('rb') as stream:
        return {'status': 'passed', 'target': manifest['target'], 'files': len(expected),
                'zip_sha256': file_digest(stream, 'sha256').hexdigest()}


def build_archive(root: Path, target: str, items, archive: Path) -> dict:
    missing = set(TARGETS[target].get('required_files', ())) - {name for name, _ in items}
    if missing:
        raise ValueError('缺少软件交付所需文件：' + '、'.join(sorted(missing)))
    files = {}
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as package:
        for rel, expected_size in sorted(items):
            path = root / rel
            if not path.resolve().is_relative_to(root) or path.is_symlink() or PurePosixPath(rel).is_absolute():
                raise ValueError(f'交付源文件位于指定根目录之外：{rel}')
            content = path.read_bytes()
            if len(content) != expected_size:
                raise ValueError(f'收集后文件大小变化：{rel}')
            files[rel] = {'bytes': len(content), 'sha256': sha256(content).hexdigest()}
            package.writestr(f'{TITLE}/{rel}', content)
        package.writestr(f'{TITLE}/{MANIFEST}', json.dumps({'target': target, 'files': files}, ensure_ascii=False, indent=2) + '\n')
    return verify_archive(archive)


def show_list():
    print('=' * 72)
    print('  毕设交付导出器')
    print('=' * 72)
    for t, cfg in TARGETS.items():
        print(f'\n  【{t}】{cfg["desc"]}')
        print(f'    目录: {" ".join(cfg["dirs"])}')
        print(f'    文件: {" ".join(cfg["files"])}')
        print(f'    数据白名单:')
        for a in cfg['data_allow']:
            print(f'        - data/{a}')
        if cfg.get('exclude_prefixes'):
            print(f'    方案排除前缀:')
            for a in cfg['exclude_prefixes']:
                print(f'        - {a}')
        for k in ('extra_docs', '项目文件'):
            for a in cfg.get(k) or []:
                print(f'        - {a}  ({k})')
        print(f'    体积上限: {cfg["max_mb"]} MB')
    print('\n  ' + '=' * 72)
    print('  永不带：话术 / 任务书 / AGENTS.md / PROJECT.md / TASKS.md / DECISIONS.md / 口径快照.md / .venv / __pycache__ / *.log / *.bak')
    print('  命令：python scripts\\package_release.py --target <software|github|school|defense|all> [--build]')
    print('  规划：项目文件\\交付规划.md')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', choices=[*TARGETS, 'all'])
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--build', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--root', type=Path, default=ROOT, help='使用独立的交付源快照。')
    ap.add_argument('--out-dir', type=Path)
    ap.add_argument('--verify', type=Path, help='校验已生成 ZIP 的成员和 SHA-256。')
    args = ap.parse_args()

    if args.verify:
        print(json.dumps(verify_archive(args.verify), ensure_ascii=False))
        return
    if args.list or not args.target:
        show_list()
        return

    targets = ['github', 'school', 'defense'] if args.target == 'all' else [args.target]
    root = args.root.resolve()
    outdir = args.out_dir or root.parent

    for t in targets:
        cfg = TARGETS[t]
        items, sk = collect(t, root=root)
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

        outdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d')
        zp = outdir / f'{TITLE}-{t}-{stamp}.zip'
        result = build_archive(root, t, items, zp)
        with zp.with_suffix('.zip.sha256').open('x', encoding='ascii') as checksum:
            checksum.write(result['zip_sha256'] + '\n')
        print(f'  ✅ {zp}  ({human(zp.stat().st_size)})')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
