"""软件交付包的边界与完整性回归。"""
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts import package_release as packager


def write_files(root: Path, names):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")


def test_software_package_allowlist_and_integrity(tmp_path):
    root = tmp_path / ".runtime" / "project"
    allowed = {*packager.TARGETS["software"]["required_files"], "src/runtime.py", "env.example"}
    blocked = {".env", "src/.env.testing", "src/private.key", "tests/test_internal.py", ".runtime/private.json",
               "docs/plans/round.md", "data/raw/chinese_contracts/sample.pdf", "data/indexes/cache.bin"}
    write_files(root, allowed | blocked)

    items, _ = packager.collect("software", root=root)
    assert {name for name, _ in items} == allowed
    archive = tmp_path / "release.zip"
    receipt = packager.build_archive(root, "software", items, archive)
    assert receipt == packager.verify_archive(archive)
    assert receipt["files"] == len(allowed)

    corrupted = tmp_path / "modified.zip"
    with ZipFile(archive) as original, ZipFile(corrupted, "x") as modified:
        for name in original.namelist():
            content = original.read(name)
            modified.writestr(name, b"x" * len(content) if name.endswith("/src/runtime.py") else content)
    with pytest.raises(ValueError, match="文件内容与交付清单不一致"):
        packager.verify_archive(corrupted)


def test_github_package_retains_packager_but_excludes_work_material(tmp_path):
    allowed = {"scripts/package_release.py", "docs/reports/evidence/W34/verification.py"}
    blocked = {"docs/plans/round.md", "docs/labels/internal.csv", "docs/reports/evidence/W38/internal.json"}
    write_files(tmp_path, allowed | blocked)

    items, _ = packager.collect("github", root=tmp_path)
    assert {name for name, _ in items} == allowed
