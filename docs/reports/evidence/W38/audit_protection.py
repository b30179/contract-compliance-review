"""Read-only W38 protection check against W48 and the task's extra frozen inputs."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts.w42_protection import digest, observe_local, partition, tree

BASE = ROOT / 'docs/reports/evidence'
TASK = ROOT / 'docs/plans/毕设-W38-Codex-开工指令-2026-11-17.md'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def read(path):
    return json.loads(path.read_bytes())


def files_expected():
    section = TASK.read_text('utf-8').split('### §0.6 冻结面', 1)[1].split('### §0.7', 1)[0]
    pins = dict(re.findall(r'^\| `([^`]+)`[^|]*\| `([a-f0-9]{64})`', section, re.M))
    files = {path: expected for path, expected in pins.items() if not path.endswith('/')}
    trees = {path.rstrip('/'): expected for path, expected in pins.items() if path.endswith('/')}
    if (len(files), len(trees)) != (11, 5):
        raise ValueError('unexpected §0.6 inventory')
    return files, trees


def audit(base_commit):
    w48 = read(BASE / 'W48/boundaries.json')
    w42 = read(BASE / 'W42/boundaries.json')
    w41 = read(BASE / 'W41/boundaries.json')
    w42_checks = read(BASE / 'W42/checks.json')
    prior = {row['path']: row for row in w48['local_artifacts']}
    expected = w48['tracked_protected_after']
    tracked, local = partition(ROOT, set(prior) | set(expected))
    observed = {name: digest(ROOT / name) if (ROOT / name).is_file() else None for name in tracked}
    tracked_diffs = [{'path': name, 'expected_sha256': expected.get(name), 'actual_sha256': observed.get(name)}
                     for name in sorted(set(expected) | set(observed)) if expected.get(name) != observed.get(name)]
    local_diffs, artifacts = [], []
    for name in local:
        row, old = observe_local(ROOT, name), prior.get(name, {})
        changed = {k: {'W48': old.get(k), 'W38': row[k]} for k in ('exists', 'bytes', 'mtime_ns') if row[k] != old.get(k)}
        artifacts.append({**row, 'changed_in_this_round': bool(changed)})
        if changed:
            local_diffs.append({'path': name, 'changes': changed})

    files, trees = files_expected()
    latest_files = {name: row['after_sha256'] for name, row in w48['frozen_files'].items()}
    latest_trees = {f'docs/reports/evidence/{name}': row['after_sha256'] for name, row in w48['frozen_trees'].items()}
    raw_hashes = {name: digest(ROOT / name) if (ROOT / name).is_file() else None
                  for name in files.keys() | latest_files.keys()}
    tree_hashes = {name: tree(ROOT / name) for name in trees.keys() | latest_trees.keys()}

    def file_matches(pins):
        return {n: {'expected': v, 'observed': raw_hashes[n], 'match': raw_hashes[n] == v}
                for n, v in pins.items()}

    def tree_matches(pins):
        return {n: {'expected': v, 'observed': tree_hashes[n]['sha256'], 'files': tree_hashes[n]['file_count'],
                    'match': tree_hashes[n]['sha256'] == v} for n, v in pins.items()}

    ancestors = {}
    for name in ('src/agents/report_generator.py', 'src/rag/index.py', 'src/services/index_worker.py', 'src/services/review.py'):
        pinned = sha256(git('show', f'9551c4d:{name}')).hexdigest()
        from_chain = w42['inherited_authorized_modified'].get(name)
        latest = w48['tracked_protected_after'].get(name) or w48['hard_files'].get(name, {}).get('after_sha256')
        actual = digest(ROOT / name)
        ancestors[name] = {'W41_commit_sha256': pinned, 'W42_inherited': from_chain,
                           'W48_sha256_if_listed': latest, 'observed': actual,
                           'match': actual == pinned and (not from_chain or actual == from_chain['after_sha256'])
                           and (not latest or actual == latest),
                           'source': 'W42 inheritance ledger' if from_chain else 'W41 approved explicit caller commit'}

    w37 = {}
    items = sorted((BASE / 'W37/labels').glob('*.csv')) + [BASE / 'W37/baseline_resolution.json']
    for path in items:
        name = path.relative_to(ROOT).as_posix()
        raw, then = path.read_bytes(), git('show', f'{base_commit}:{name}')
        if path.suffix == '.csv':
            def parse(data):
                reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''))
                return reader.fieldnames, list(reader)
            cols, rows = parse(raw)
            semantics = {'columns': cols, 'rows': len(rows), 'same': (cols, rows) == parse(then)}
        else:
            semantics = {'same': json.loads(raw) == json.loads(then)}
        w37[name] = {'sha256': sha256(raw).hexdigest(), 'raw_bytes_equal_to_git_blob': raw == then, **semantics}

    preexisting = set(w48['opening_preexisting_untracked'])
    untracked = {row[3:] for row in git('status', '--porcelain=v1', '-z', '--untracked-files=all').decode('utf-8').split('\0')
                 if row.startswith('?? ')}
    changed = set(filter(None, git('diff', '--name-only', '-z', base_commit, '--').decode('utf-8').split('\0'))) | (untracked - preexisting)
    exact = {'scripts/w38_direction_accuracy.py', 'tests/test_w38_direction_accuracy.py', 'docs/reports/W38_report.md'}
    def allowed(name):
        return name in exact or name.startswith(('docs/reports/evidence/W38/', 'docs/plans/w38/'))
    outside = sorted(name for name in changed if not allowed(name))
    additions = sorted(name for name in changed if name.startswith(('src/', 'data/', '.runtime/', '.github/')))
    domain_path = 'src/rag/domain_tier.py'
    expected_domain = read(BASE / 'W37/baseline_resolution.json')['domain_tier_sha256']
    actual_domain = digest(ROOT / domain_path)
    old_literal = w42['original_archived_literal']
    archived_unchanged = old_literal == w41['original_archived_literal'] and old_literal['passed'] is False
    hashes = {'w38_files': file_matches(files), 'w38_trees': tree_matches(trees),
              'w48_files': file_matches(latest_files), 'w48_trees': tree_matches(latest_trees)}
    named, real = 'tests/test_w37_evidence_match.py', 'tests/test_w47_evidence_match.py'
    match = digest(ROOT / real) if (ROOT / real).is_file() else None
    path_note = {'instruction_path': named, 'instruction_path_exists': raw_hashes[named] is not None,
                 'identified_path': real, 'expected': files[named], 'observed': match, 'introduced_by': '62d2b2d',
                 'identified_object_matches': match == files[named] == sha256(git('show', f'62d2b2d:{real}')).hexdigest()}
    members_ok = len(tracked) + len(local) == w48['original_member_count'] and all(
        observed.values()) and all(row['exists'] for row in artifacts) and tracked == sorted(expected) and local == sorted(prior)
    w48_permissions = [{**row, 'observed': digest(ROOT / row['path']),
                         'match': digest(ROOT / row['path']) == row['after_sha256']} for row in w48['authorized_modified']]
    protected = (members_ok and not tracked_diffs and not local_diffs and not outside and not additions
                 and preexisting <= untracked and all(row['match'] for row in ancestors.values())
                 and all(row['match'] for row in w48_permissions) and actual_domain == expected_domain and archived_unchanged
                 and w42_checks['historical_W41_G3_passed'] is False)
    # CSV checkout line endings can differ from the blob. Compare its parsed rows to
    # the opening commit and the actual bytes to the W48 W37 directory digest.
    old_labels_match = (all(row['same'] for row in w37.values())
                        and hashes['w48_trees']['docs/reports/evidence/W37']['match'])
    mismatches = {(key, name) for key, category in hashes.items() for name, row in category.items() if not row['match']}
    frozen = not mismatches and old_labels_match
    return {'comparison_base': base_commit, 'observed_head': git('rev-parse', 'HEAD').decode().strip(),
            'tracked_protected_count': len(tracked), 'tracked_protected_after': observed,
            'tracked_protected_differences': tracked_diffs, 'local_artifacts_count': len(local),
            'local_artifact_bytes': sum(row['bytes'] or 0 for row in artifacts), 'local_artifacts': artifacts,
            'unresolved_local_artifact_differences': local_diffs, 'original_member_count': len(tracked) + len(local),
            'all_original_members_retained': members_ok, 'inherited_authorized_modified': ancestors,
            'inherited_W48_authorized_modified': w48_permissions,
            'domain_tier': {'path': domain_path, 'expected': expected_domain, 'observed': actual_domain},
            'original_archived_literal': old_literal, 'historical_literal_note': w42['historical_literal_note'],
            'historical_W41_G3_passed': w42_checks['historical_W41_G3_passed'],
            'historical_W41_policy': w42['historical_W41_policy'], 'historical_records_unchanged': archived_unchanged,
            'legacy_untracked_files': sorted(preexisting), 'legacy_untracked_preserved': preexisting <= untracked,
            'unauthorized_paths': outside, 'forbidden_additions': additions, 'w37_semantics': w37,
            'frozen': hashes, 'protection_passed': protected, 'freeze_passed': frozen, 'frozen_path_note': path_note,
            'frozen_object_bytes_passed': old_labels_match and (frozen or
                (mismatches == {('w38_files', named)} and path_note['identified_object_matches']))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, help='W38 opening Git revision')
    options = parser.parse_args()
    result = audit(git('rev-parse', '--verify', options.base + '^{commit}').decode().strip())
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    raise SystemExit(0 if result['protection_passed'] and result['freeze_passed'] else 1)
