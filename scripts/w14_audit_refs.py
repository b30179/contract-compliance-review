"""Read-only audit of concrete repository references in Markdown documents."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = re.compile(
    r'(?<![\w./\\:-])(?P<path>(?:\.\.?[/\\])*(?:src|scripts|tests|docs)[/\\]'
    r'[^\s`<>|"\'：，；。()\[\]]+?\.(?:py(?:\.txt)?|md|bat|cmd|txt|jsonl?|ya?ml|toml))(?![A-Za-z0-9_.])'
    r'(?::(?P<line>\d+)(?:/:(?P<second>\d+))?|#L(?P<anchor>\d+))?'
)
LINK = re.compile(r"\]\((<[^>]+>|[^)\s]+)\)")
EXTENSION = re.compile(r"\.(?:py(?:\.txt)?|md|bat|cmd|txt|jsonl?|ya?ml|toml)$")


def references(line):
    links = list(LINK.finditer(line))
    for match in links:
        value = unquote(match[1].strip("<>"))
        if value.startswith(("http:", "https:", "mailto:", "#")):
            continue
        path, _, anchor = value.partition("#")
        numbers = [int(anchor[1:])] if re.fullmatch(r"L\d+", anchor) else []
        suffix = re.search(r":(\d+)(?:/:(\d+))?$", path)
        if suffix:
            numbers.extend(int(value) for value in suffix.groups() if value)
            path = path[:suffix.start()]
        if EXTENSION.search(path):
            yield path, numbers, True
    for match in REFERENCE.finditer(line):
        if any(link.start() <= match.start() < link.end() for link in links):
            continue
        yield match["path"], [int(value) for value in (match["line"], match["anchor"], match["second"]) if value], False


def documents(root: Path) -> list[Path]:
    return sorted(set([*root.glob("docs/reports/*.md"), *root.glob("docs/plans/*.md"),
                       root / "README.md", root / "docs/交付运行手册.md"]))


def audit(root: Path = ROOT) -> dict:
    issues, checked, patterns = [], 0, []
    for source in documents(root):
        if not source.is_file():
            continue
        name = source.relative_to(root).as_posix()
        text = source.read_text(encoding="utf-8-sig")
        # Explicit historical annotations apply only to the named references.
        retained = set(re.findall(r"<!-- w14-retained-ref: ([^>]+?) -->", text))
        for number, line in enumerate(text.splitlines(), 1):
            if "<!-- w14-retained-ref:" in line:
                continue
            for raw, lines, linked in references(line):
                relative = re.sub(r"[/\\]+", "/", unquote(raw))
                if any(char in relative for char in "*?{}"):
                    patterns.append({"document": name, "line": number, "reference": relative})
                    continue
                path = Path(relative)
                if path.is_absolute():
                    target = path
                elif relative.startswith(("src/", "scripts/", "tests/", "docs/")):
                    target = root / relative
                else:
                    target = (source.parent if linked or relative.startswith(".") else root) / relative
                if not target.resolve().is_relative_to(root.resolve()):
                    continue
                relative = target.resolve().relative_to(root.resolve()).as_posix()
                checked += 1
                kind = "missing_file" if not target.is_file() else None
                length = len(target.read_text(encoding="utf-8-sig", errors="replace").splitlines()) if lines and not kind else None
                bad_lines = [value for value in lines if value < 1 or value > length] if length is not None else []
                if bad_lines:
                    kind = "line_out_of_range"
                if not kind:
                    continue
                retained_key = relative + (":" + "/:".join(map(str, lines)) if lines else "")
                archived = (name.startswith("docs/plans/") or retained_key in retained)
                issues.append({"document": name, "line": number, "reference": relative,
                               "referenced_lines": lines, "file_lines": length, "kind": kind,
                               "classification": "historical" if archived else "active",
                               "reason": ("指令中的历史引用或待处理目标，单列供追溯；不当作现行源码存在断言" if name.startswith("docs/plans/") else
                                          "文档已逐项注明历史引用，不是当前执行入口" if archived else "活动引用须修正")})
    active = [row for row in issues if row["classification"] == "active"]
    return {"status": "FAIL" if active else "PASS", "checked_references": checked,
            "active_errors": active, "historical_issues": [row for row in issues if row not in active],
            "non_concrete_patterns": patterns,
            "missing_file": [row for row in issues if row["kind"] == "missing_file"],
            "line_out_of_range": [row for row in issues if row["kind"] == "line_out_of_range"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    result = audit(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
