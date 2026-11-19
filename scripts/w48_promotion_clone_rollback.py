"""Rehearse W48's verified cutover and rollback in a disposable repository copy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w42_protection import digest, tree
from src.rag import index as rag

EVIDENCE = ROOT / 'docs/reports/evidence/W48'
CANDIDATE = ROOT / '.runtime/w29/narrow-20261111-r5'
LAWS = Path('data/processed/laws.jsonl')
INDEX = Path('data/indexes/laws-chroma')
LIVE = (LAWS, INDEX)
COPY_SCOPE = {
    Path('.'): {'src', 'scripts', 'data', 'README.md', 'requirements.txt', 'pytest.ini'},
    Path('scripts'): {'w28_retrieval_gate.py', 'w30_candidate_promotion.py', 'w42_protection.py', Path(__file__).name},
    Path('data'): {'indexes', 'processed'},
    Path('data/indexes'): {'laws-chroma'},
    Path('data/processed'): {'laws.jsonl'},
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plain(path):
    mode = path.lstat()
    if stat.S_ISLNK(mode.st_mode) or getattr(mode, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f'复制边界内不允许链接或重解析点: {path}')


def copy_filter(source, names):
    folder = Path(source)
    allowed = COPY_SCOPE.get(folder.relative_to(ROOT))
    ignored = set(names) - allowed if allowed is not None else {'__pycache__'} & set(names)
    for name in set(names) - ignored:
        plain(folder / name)
    return ignored


def physical_children(source, names):
    for name in names:
        plain(Path(source) / name)
    return []


def snapshot(root):
    return {'laws_sha256': digest(root / LAWS), 'index_root': tree(root / INDEX)}


def checked_candidates(plan_path, before):
    plan = gate.json_file(plan_path)
    require((plan['status'], plan['activated'], plan['formal_writes']) == ('awaiting_owner_confirmation', False, 0),
            '需要 W48 plan-only 计划')
    receipt_path = (ROOT / plan['receipt']['path']).resolve()
    require(receipt_path.is_relative_to(EVIDENCE) and digest(receipt_path) == plan['receipt']['sha256'], '准入收据摘要失配')
    receipt = gate.json_file(receipt_path)
    require(receipt['validate_admission']['passed'] is True and receipt['status'] == 'candidate_ready'
            and receipt['code_sha256'] == gate.code_identity(), '准入或检索代码身份失配')
    candidate_laws = CANDIDATE / LAWS
    require((ROOT / plan['candidate']['laws']).resolve() == candidate_laws, '候选路径不符')
    for path in (ROOT / LAWS, ROOT / INDEX, candidate_laws, CANDIDATE / 'indexes'):
        require(path.resolve() == path, f'法规或索引路径必须为物理路径: {path}')
        plain(path)
    formal_path, formal_spec = rag._snapshot(ROOT / LAWS, ROOT / INDEX, gate.AS_OF)
    chosen, candidate_spec = rag._snapshot(candidate_laws, CANDIDATE / 'indexes', gate.AS_OF)
    for role, spec in [('formal', formal_spec), ('candidate', candidate_spec)]:
        identity = plan[role]
        require((identity['fingerprint'], identity['laws_sha256'], identity['rows']) ==
                (spec['fingerprint'], spec['source_sha256'], len(spec['record_hashes'])), f'{role} 语料身份失配')
    formal_files = {row['path']: row['sha256'] for row in plan['formal']['index_files']}
    active_name = formal_path.name + '/'
    measured_files = {name[len(active_name):]: value for name, value in before['index_root']['files'].items()
                      if name.startswith(active_name)}
    require(formal_files and formal_files == measured_files, '正式索引与计划的文件摘要不符')
    source_index = tree(CANDIDATE / 'indexes')
    require(source_index['files'] and tree(chosen) == receipt['inputs']['candidate']['files'], '候选索引与准入收据不符')
    return plan, chosen.name, source_index


def stage_candidate(staged, project, plan, selected, source_index):
    (staged / LAWS).parent.mkdir(parents=True)
    shutil.copy2(CANDIDATE / LAWS, staged / LAWS)
    (staged / INDEX).parent.mkdir(parents=True)
    shutil.copytree(CANDIDATE / 'indexes', staged / INDEX, ignore=physical_children)
    require(snapshot(staged) == {'laws_sha256': plan['candidate']['laws_sha256'], 'index_root': source_index},
            '候选准备区没有逐文件复制原快照')
    relative = f'{selected}/manifest.json'
    path = staged / INDEX / relative
    manifest = gate.json_file(path)
    updated = {**manifest, 'index_directory': str(project / INDEX / selected), 'laws_path': str(project / LAWS)}
    require(updated['fingerprint'] == rag._stored_fingerprint(updated) == plan['candidate']['fingerprint'],
            '路径迁移后候选指纹失配')
    gate.atomic_json(path, updated)
    return relative, digest(path)


def switch(project, staged, backup, moved):
    for part in LIVE:
        (backup / part).parent.mkdir(parents=True, exist_ok=True)
        (project / part).rename(backup / part)
        moved.append(part)  # Record each move before installing its replacement.
        (staged / part).rename(project / part)


def restore(project, backup, discarded, moved):
    errors = []
    for part in reversed(moved):
        try:
            if (project / part).exists():
                (discarded / part).parent.mkdir(parents=True, exist_ok=True)
                (project / part).rename(discarded / part)
            (backup / part).rename(project / part)
        except OSError as error:
            errors.append(f'{part.as_posix()}: {error}')
    require(not errors, '克隆恢复失败: ' + '; '.join(errors))


def literal_match(root, project, names):
    for relative in (LAWS, *(INDEX / name for name in names)):
        with (root / relative).open('rb') as left, (project / relative).open('rb') as right:
            while True:
                data = left.read(1024 * 1024)
                if data != right.read(1024 * 1024):
                    return False
                if not data:
                    break
    return True


def rehearsal(plan_path):
    start = perf_counter()
    initial = snapshot(ROOT)
    plan, selected, candidate_index = checked_candidates(plan_path, initial)
    temp_parent = Path(tempfile.gettempdir()).resolve()
    require(not temp_parent.is_relative_to(ROOT), '克隆临时根必须在仓库外')
    scratch = Path(tempfile.mkdtemp(prefix='w48-promotion-', dir=temp_parent))
    project, staged, backup, discarded = (scratch / name for name in ('clone', 'staged', 'backup', 'discarded'))
    data = {'status': 'failed', 'plan_sha256': digest(plan_path), 'plan': plan_path.relative_to(ROOT).as_posix(),
            'activated': False, 'formal_writes': 0, 'clone_activated': False, 'rollback_verified': False,
            'formal_before': initial, 'formal_after': None, 'clone_before': None, 'clone_switched': None,
            'clone_after': None, 'clone_root': str(project), 'temporary_root': str(scratch), 'cleanup': None,
            'switch_seconds': None, 'cutover_rename_seconds': None, 'rollback_seconds': None,
            'rollback_rename_seconds': None, 'errors': [], 'verified_native_files_basis': 'W48 task1 source hashes',
            'candidate_source': {'fingerprint': plan['candidate']['fingerprint'], 'laws_sha256': plan['candidate']['laws_sha256'],
                                 'index_root': candidate_index}, 'literal_rollback_match': None}
    moved = []
    try:
        print('W48: create a physical copy outside the repository', flush=True)
        shutil.copytree(ROOT, project, ignore=copy_filter)
        data['clone_before'] = snapshot(project)
        require(data['clone_before'] == initial, '克隆开工快照与实际正式库不等')
        print('W48: stage and switch the verified candidate in the clone', flush=True)
        started = perf_counter()
        relocated, manifest_sha = stage_candidate(staged, project, plan, selected, candidate_index)
        rename_start = perf_counter()
        switch(project, staged, backup, moved)
        data['cutover_rename_seconds'] = round(perf_counter() - rename_start, 3)
        data['clone_activated'] = True
        data['clone_switched'] = snapshot(project)
        expected = {**candidate_index['files'], relocated: manifest_sha}
        require(data['clone_switched']['laws_sha256'] == plan['candidate']['laws_sha256']
                and data['clone_switched']['index_root']['files'] == expected, '克隆切换后摘要与候选暂存不符')
        require(data['clone_switched'] != data['clone_before'], '克隆没有发生切换')
        data['relocated_manifest'] = {'path': relocated, 'source_sha256': candidate_index['files'][relocated],
                                      'clone_sha256': manifest_sha, 'updated_fields': ['index_directory', 'laws_path']}
        data['switch_seconds'] = round(perf_counter() - started, 3)
    except (OSError, ValueError, KeyError) as error:
        data['errors'].append(f'{type(error).__name__}: {error}')
    finally:
        if moved:
            try:
                print('W48: restore the clone from backup and compare every byte', flush=True)
                started = perf_counter()
                restore(project, backup, discarded, moved)
                data['rollback_rename_seconds'] = round(perf_counter() - started, 3)
                data['clone_after'] = snapshot(project)
                hashes_match = data['clone_before'] == data['clone_after']
                data['literal_rollback_match'] = hashes_match and literal_match(ROOT, project, initial['index_root']['files'])
                data['rollback_verified'] = bool(data['clone_activated'] and hashes_match and data['literal_rollback_match'])
                data['rollback_seconds'] = round(perf_counter() - started, 3)
                require(data['rollback_verified'], '克隆还原未完成逐字节验证')
            except (OSError, ValueError, KeyError) as error:
                data['errors'].append(f'{type(error).__name__}: {error}')
        try:
            plain(scratch)
            require(scratch.resolve() == scratch and scratch.parent == temp_parent and
                    scratch.name.startswith('w48-promotion-') and not scratch.is_relative_to(ROOT), '临时目录边界校验失败')
            shutil.rmtree(scratch)
            data['cleanup'] = {'removed': not scratch.exists(), 'error': None}
        except (OSError, ValueError) as error:
            data['cleanup'] = {'removed': False, 'error': str(error)}
            data['errors'].append(f'{type(error).__name__}: {error}')
    data['formal_after'] = snapshot(ROOT)
    data['formal_snapshot_unchanged'] = data['formal_before'] == data['formal_after']
    if not data['formal_snapshot_unchanged']:
        data['errors'].append('实库快照在演练窗口内变化')
    data['clone_snapshot_restored'] = data['clone_before'] is not None and data['clone_before'] == data['clone_after']
    data['status'] = 'ok' if data['rollback_verified'] and data['cleanup']['removed'] and not data['errors'] else 'failed'
    data['total_seconds'] = round(perf_counter() - start, 3)
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=EVIDENCE / 'promotion_20261119/plan.json')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    plan, out = args.plan.resolve(), args.out.resolve()
    if not plan.is_relative_to(EVIDENCE) or not out.is_relative_to(EVIDENCE) or out == EVIDENCE or out.exists():
        parser.error('使用 W48 内的现有计划和新演练收据路径')
    value = rehearsal(plan)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({name: value[name] for name in ('status', 'activated', 'formal_writes', 'clone_activated',
                       'rollback_verified', 'cleanup', 'switch_seconds', 'rollback_seconds', 'errors')}, ensure_ascii=False))
    return 0 if value['status'] == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
