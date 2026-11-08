from pathlib import Path
import zipfile

import pytest

from scripts.w16_delivery_walkthrough import (
    clean_environment, extract_source, fresh_directory, main, verify_mysql_identity,
)


def test_walkthrough_strips_existing_business_credentials():
    clean = clean_environment({'CONTRACT_REVIEW_DB_PASSWORD': 'private',
                               'CONTRACT_REVIEW_LLM_API_KEY': 'private', 'PATH': 'retained'})
    assert not any(key.startswith('CONTRACT_REVIEW_') for key in clean)
    assert clean['PATH'] == 'retained'


def test_existing_or_author_directory_is_never_adopted(tmp_path):
    with pytest.raises(ValueError):
        fresh_directory(tmp_path)
    with pytest.raises(ValueError):
        fresh_directory(tmp_path / 'new', source=tmp_path)


@pytest.mark.parametrize('member', ['../outside.txt', '/outside.txt', 'C:/outside.txt', 'a\\..\\outside'])
def test_archive_must_not_escape_fresh_directory(tmp_path, member):
    archive = tmp_path / 'input.zip'
    with zipfile.ZipFile(archive, 'w') as stream:
        stream.writestr(member, 'fixture')
    with pytest.raises(ValueError):
        extract_source(archive, tmp_path / 'fresh')
    assert not (tmp_path / 'outside.txt').exists()


def test_mysql_shutdown_requires_both_own_directory_and_port(tmp_path):
    own = tmp_path / 'mysql'
    verify_mysql_identity((str(own), 39001), own, 39001)
    for row in ((str(tmp_path / 'other'), 39001), (str(own), 3306)):
        with pytest.raises(RuntimeError):
            verify_mysql_identity(row, own, 39001)
    with pytest.raises(RuntimeError):
        verify_mysql_identity((str(own), 3306), own, 3306)


def test_default_command_has_no_execution(monkeypatch):
    monkeypatch.setattr(Path, 'mkdir', lambda *a, **k: pytest.fail('默认命令不可写文件'))
    assert main([]) == 0
