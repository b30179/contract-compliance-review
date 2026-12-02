"""从 W100 已验收的文件指纹生成软件交付包。"""
from argparse import ArgumentParser
from hashlib import file_digest, sha256
from itertools import combinations
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[4]
RECEIPT = ROOT / "docs/reports/evidence/W100/business/snapshot.json"
EXTRA = (
    "README.md", "docs/runtime.md", "docs/deployment.md", "docs/ocr_runtime.md", "docs/软件交付说明.md",
    "docs/sql/schema.sql", "data/README.md", "data/raw/_sources.md", "tests/test_project_launcher.py",
)
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@.*$", re.MULTILINE)


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def match_digest(blob, expected):
    normalized = blob.replace(b"\r\n", b"\n")
    for candidate in (blob, normalized, normalized.replace(b"\n", b"\r\n")):
        if sha256(candidate).hexdigest() == expected:
            return candidate
    return None


def recover_w100(path, head, expected, current):
    candidate = match_digest(git("show", f"{head}:{path}"), expected)
    if candidate is not None:
        return candidate
    diff = git("diff", "--text", "--unified=0", "--no-color", head, "--", path).decode("utf-8")
    headers = list(HUNK.finditer(diff))
    revert = []
    for i, match in enumerate(headers):
        tail = headers[i + 1].start() if i + 1 < len(headers) else len(diff)
        hunk = diff[match.end() + 1:tail]
        if ("law_sync" not in hunk and "sync_online_laws" not in hunk and "law-sync" not in hunk
                and not (path == "src/ui/workspace.py" and "@@ def _default_review_mode" in match[0])):
            continue
        count = int(match[2] or 1)
        position = int(match[1]) - int(count != 0)
        old = [line[1:] + "\n" for line in hunk.split("\n") if line.startswith("-")]
        revert.append((position, count, old))
    original = current.replace(b"\r\n", b"\n").decode("utf-8").splitlines(keepends=True)
    for count in range(1, len(revert) + 1):
        for group in combinations(revert, count):
            lines = original.copy()
            for start, size, old in reversed(group):
                lines[start:start + size] = old
            candidate = match_digest("".join(lines).encode(), expected)
            if candidate is not None:
                return candidate
    raise ValueError(f"无法恢复到 W100 已验收字节：{path}")


def stage(target):
    with RECEIPT.open("rb") as stream:
        receipt_sha = file_digest(stream, "sha256").hexdigest()
    frozen = json.loads(RECEIPT.read_bytes())
    head = frozen["head"]
    recovered = []
    for rel, expected in frozen["files"].items():
        dest = target / rel
        source = ROOT / rel
        assert dest.resolve().is_relative_to(target) and source.resolve().is_relative_to(ROOT)
        current = source.read_bytes()
        if sha256(current).hexdigest() == expected:
            exact = current
        else:
            exact = recover_w100(rel, head, expected, current)
            recovered.append(rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(exact)

    extra = {}
    for rel in EXTRA:
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        content = (ROOT / rel).read_bytes()
        with dest.open("xb") as stream:
            stream.write(content)
        extra[rel] = sha256(content).hexdigest()
    release = {"label": "W100 软件验收版", "packaged_on": "2026-12-02", "git_base": head,
               "source_snapshot_sha256": receipt_sha, "frozen_paths_verified": len(frozen["files"]),
               "restored_from_w100": recovered, "additional_documents_and_test": extra}
    (target / "交付版本.json").write_text(json.dumps(release, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"snapshot": release["frozen_paths_verified"], "restored": recovered}, ensure_ascii=False), flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.out_dir.resolve()
    if output.exists():
        raise FileExistsError(output)
    parent = (Path(os.environ["LOCALAPPDATA"]) / "Temp").resolve()
    with TemporaryDirectory(prefix="w102-frozen-", dir=parent) as folder:
        stage_root = Path(folder).resolve()
        assert stage_root.parent == parent and stage_root.name.startswith("w102-frozen-")
        stage(stage_root)
        subprocess.run([sys.executable, "-B", str(ROOT / "scripts/package_release.py"), "--target", "software",
                        "--root", str(stage_root), "--out-dir", str(output), "--build"], check=True)
    assert not stage_root.exists()


if __name__ == "__main__":
    main()
