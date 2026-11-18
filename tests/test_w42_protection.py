"""Real isolated Git tracking; byte changes stay strict, local changes are metadata."""
import os
from pathlib import Path
import subprocess
import pytest
from scripts import w42_protection as policy


def fixture(tmp_path):
    subprocess.run(['git','init','--quiet'],cwd=tmp_path,check=True,capture_output=True)
    for name in ('first.txt','second.txt'):(tmp_path/name).write_bytes(b'unchanged')
    (tmp_path/'local.bin').write_bytes(b'local')
    subprocess.run(['git','-c','core.autocrlf=false','add','--','first.txt','second.txt'],cwd=tmp_path,check=True,capture_output=True)
    members={'first.txt','second.txt','local.bin'};tracked,local=policy.partition(tmp_path,members)
    assert tracked==['first.txt','second.txt'] and local==['local.bin']
    return members,{n:policy.digest(tmp_path/n) for n in tracked},{n:policy.observe_local(tmp_path,n) for n in local}


def test_one_tracked_byte_change_fails_even_at_same_size(tmp_path):
    members,expected,local=fixture(tmp_path)
    (tmp_path/'first.txt').write_bytes(b'Unchanged')
    result=policy.evaluate(tmp_path,members,expected,local)
    assert not result['tracked_byte_gate_passed'] and not result['approved_G3_policy_passed']
    assert result['unchanged_match_count']==1 and result['tracked_protected_count']==2
    assert [r['path'] for r in result['tracked_protected_differences']]==['first.txt']


def test_local_size_and_mtime_change_reported_without_byte_gate_failure(tmp_path,monkeypatch):
    members,expected,local=fixture(tmp_path)
    target=tmp_path/'local.bin';target.write_bytes(b'changed local size')
    stamp=local['local.bin']['mtime_ns']+2_000_000_000;os.utime(target,ns=(stamp,stamp))
    original=policy.digest
    def tracked_only(path):
        assert Path(path).name!='local.bin','local contents must not be hashed'
        return original(path)
    monkeypatch.setattr(policy,'digest',tracked_only)
    result=policy.evaluate(tmp_path,members,expected,local)
    assert result['tracked_byte_gate_passed'] and result['approved_G3_policy_passed']
    assert result['unchanged_match_count']==2 and result['local_artifacts_count']==1
    assert [r['path'] for r in result['unresolved_local_artifact_differences']]==['local.bin']
    assert set(result['unresolved_local_artifact_differences'][0]['metadata_changes'])=={'bytes','mtime_ns'}


def test_partition_cannot_silently_drop_a_protected_member(tmp_path):
    members,expected,local=fixture(tmp_path);expected.pop('first.txt')
    with pytest.raises(ValueError,match='every original member'):policy.evaluate(tmp_path,members,expected,local)


def test_missing_local_artifact_stays_listed_with_unknown_size(tmp_path):
    members,expected,local=fixture(tmp_path);(tmp_path/'local.bin').unlink()
    result=policy.evaluate(tmp_path,members,expected,local)
    assert result['all_original_members_retained'] and result['tracked_byte_gate_passed']
    assert result['missing_local_artifacts']==['local.bin']
    assert result['local_artifacts'][0]['bytes'] is None
    assert result['unresolved_local_artifact_differences'][0]['metadata_changes']['exists']['after'] is False
