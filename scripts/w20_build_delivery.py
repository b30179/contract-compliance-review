"""Build or verify a privacy-screened W20 delivery bundle."""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = next(path for path in Path(__file__).resolve().parents if (path / "env.example").is_file())
RECEIPT = "PACKAGE_RECEIPT.json"
REQUIRED_ROLES = {
    "proposal-docx", "proposal-pdf", "manual-docx", "manual-pdf", "defense-qa", "video-script",
    "manuscript-summary", "metrics", "runbook", "readme", "env-template",
}
METRIC_FILE = re.compile(r"(?:(?:[a-z0-9_-]+_)?(?:checks|counts|metrics|numbers|summary|latency))\.json", re.I)
PII_RULES = {
    "contact_email": r"(?i)\b[A-Z0-9._%+-]+@(?!example\.(?:com|org|net)\b)[A-Z0-9.-]+\.[A-Z]{2,}\b",
    "mobile_phone": r"(?<![\d.])(?:\+?86[ -]?)?1[3-9]\d{9}(?!\d)",
    "identity_number": r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)",
    "student_or_account_number": r"(?:学\s*号|身份证(?:号码)?|银行卡号|银行账号|student[_ ]id)[ \t:：=|]{0,10}\d{5,}",
    "labeled_person": r"(?:作者|学生姓名|复核者姓名|姓名|指导(?:教师|老师)|导师|签名)[ \t]*[:：][ \t]*[\u3400-\u9fff]{2,4}(?=[ \t·，,。；;|)\]\n]|$)",
    "personal_home_path": r"(?i)(?:[a-z]:[\\/]+users[\\/]+|/home/)[^/\\\s\"']+",
    "credential_like_value": r"(?i)(?:\bsk-(?:api-)?[a-z0-9_-]{20,}|\bgh[pousr]_[a-z0-9]{20,}|\beyJ[a-z0-9_-]{10,}\.[a-z0-9_-]{10,}\.[a-z0-9_-]{10,})",
}
PII_RULES = {name: re.compile(pattern) for name, pattern in PII_RULES.items()}
NARRATIVE_FIELDS = {"contract_text", "text_preview", "raw_text", "report_markdown", "source_excerpt",
                    "document_excerpt", "source_text", "left_snippet", "right_snippet", "matched_text",
                    "missed_excerpt", "reviewer", "reviewer_name", "request_body", "response_body"}


@dataclass(frozen=True)
class Candidate:
    source: Path
    path: str
    role: str


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def candidates(materials, projects):
    items = []
    for folder, title, role in (("开题", "开题报告", "proposal"), ("说明书", "说明书", "manual")):
        for suffix in ("docx", "pdf"):
            files = sorted(path for path in (materials / folder).glob(f"*.{suffix}") if title in path.stem)
            for i, path in enumerate(files, 1):
                label = title if len(files) == 1 else f"{title}-{i:02}"
                items.append(Candidate(path, f"材料/{folder}/{label}.{suffix}", f"{role}-{suffix}"))
    for pattern, label, role in (
        ("毕设-答辩问答预案-*.md", "答辩问答预案", "defense-qa"),
        ("毕设-演示与答辩视频脚本-*.md", "演示与答辩视频脚本", "video-script"),
        ("毕设-说明书-章节汇总与合稿说明-*.md", "章节汇总与合稿说明", "manuscript-summary"),
    ):
        versions = [p for p in projects.glob(pattern) if re.search(r"\d{4}-\d{2}-\d{2}$", p.stem)]
        if versions:
            path = max(versions, key=lambda p: p.stem[-10:])
            items.append(Candidate(path, f"材料/答辩/{label}.md", role))
    items.extend(
        Candidate(ROOT / path, path, role) for path, role in (
            ("README.md", "readme"), ("env.example", "env-template"),
            ("docs/交付运行手册.md", "runbook"), ("docs/reports/W9_答辩数字速查.md", "quick-reference")
        )
    )
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "docs/reports/evidence"], cwd=ROOT)
    for name in tracked.decode("utf-8").rstrip("\0").split("\0"):
        if METRIC_FILE.fullmatch(PurePosixPath(name).name):
            items.append(Candidate(ROOT / name, name, "metrics"))
    return sorted(items, key=lambda item: item.path)


def pii_text(text, known_names):
    text = unicodedata.normalize("NFKC", text)
    findings = {name for name, pattern in PII_RULES.items() if pattern.search(text)}
    compact = re.sub(r"\s+", "", text)
    if any(name in compact for name in known_names):
        findings.add("known_person_name")
    return findings


def docx_text(raw):
    chunks, blocked = [], set()
    with ZipFile(BytesIO(raw)) as doc:
        for entry in doc.infolist():
            name = entry.filename
            if name.startswith(("word/media/", "word/embeddings/", "word/activeX/")):
                blocked.add("embedded_object_unscanned")
            if name.startswith(("docProps/", "word/", "customXml/")) and name.endswith((".xml", ".rels")):
                tree = ET.fromstring(doc.read(entry))
                for node in tree.iter():
                    local = node.tag.rsplit("}", 1)[-1]
                    if local=="Relationship" and node.get("Target"):
                        chunks.append(node.get("Target"))
                    if local in {"creator", "lastModifiedBy"} and (node.text or "").strip():
                        blocked.add("document_person_metadata")
                    if any(key.rsplit("}", 1)[-1] == "author" and value.strip()
                           for key, value in node.attrib.items()):
                        blocked.add("document_person_metadata")
                    if local == "p":
                        chunks.append("".join(child.text or "" for child in node.iter()
                                              if child.tag.rsplit("}", 1)[-1] in {"t", "delText", "instrText"}))
                    elif local in {"title", "subject", "description", "creator", "lastModifiedBy"} and node.text:
                        chunks.append(node.text)
    if not any(line.strip() for line in chunks):
        blocked.add("missing_text_layer")
    return "\n".join(chunks), blocked


def pdf_text(raw):
    import fitz

    chunks, blocked = [], set()
    with fitz.open(stream=raw, filetype="pdf") as doc:
        if doc.needs_pass:
            return "", {"protected_document"}
        metadata = doc.metadata or {}
        if str(metadata.get("author") or "").strip():
            blocked.add("document_person_metadata")
        if doc.embfile_count():
            blocked.add("embedded_object_unscanned")
        chunks.extend(str(value) for value in metadata.values() if value)
        for page in doc:
            chunks.append(page.get_text())
            if page.get_image_info() or page.first_annot or page.first_widget:
                blocked.add("image_or_annotation_unscanned")
            if not chunks[-1].strip():
                blocked.add("page_without_text_layer")
    return "\n".join(chunks), blocked


def narrative_fields(data):
    if isinstance(data, dict):
        return any((key.casefold() in NARRATIVE_FIELDS and bool(value)) or narrative_fields(value)
                   for key, value in data.items())
    if isinstance(data, list):
        return any(narrative_fields(item) for item in data)
    return False


def scan(item, raw, known_names):
    findings = pii_text(item.source.name, known_names)
    extension = item.source.suffix.lower()
    try:
        if extension == ".docx":
            body, blocked = docx_text(raw)
            findings |= blocked
        elif extension == ".pdf":
            body, blocked = pdf_text(raw)
            findings |= blocked
        else:
            body = raw.decode("utf-8-sig")
            if extension == ".json":
                data = json.loads(body)
                # Decoded JSON catches values encoded using JSON escapes.
                if narrative_fields(data):
                    findings.add("non_metric_payload")
                body = json.dumps(data, ensure_ascii=False)
        findings |= pii_text(body, known_names)
    except (ImportError, OSError, ValueError, RuntimeError, KeyError, ET.ParseError, BadZipFile):
        findings.add("unreadable_or_unsupported")
    return sorted(findings)


def manifest(payload):
    entries = [{"path": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}
               for name, data in sorted(payload.items())]
    aggregate = json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"format": 1, "files": entries, "file_count": len(entries),
            "total_bytes": sum(item["bytes"] for item in entries),
            "aggregate_sha256": sha256(aggregate).hexdigest()}


def checked_names(names):
    seen = set()
    for name in names:
        path = PurePosixPath(name)
        key = unicodedata.normalize("NFC", name).casefold()
        if (path.is_absolute() or ".." in path.parts or ":" in name or "\\" in name
                or name != path.as_posix() or name == "." or key in seen):
            raise ValueError("unsafe or duplicate package member")
        seen.add(key)


def verify(path):
    if path.is_dir():
        folder = path.resolve()
        files = {}
        for file in folder.rglob("*"):
            if file.is_symlink() or not file.resolve().is_relative_to(folder):
                raise ValueError("package directory includes an external link")
            if file.is_file():
                files[file.relative_to(folder).as_posix()] = file.read_bytes()
        checked_names(files)
    else:
        with ZipFile(path) as bundle:
            checked_names(bundle.namelist())
            if any(entry.is_dir() or stat.S_ISLNK(entry.external_attr >> 16) for entry in bundle.infolist()):
                raise ValueError("package zip must contain regular file entries only")
            files = {name: bundle.read(name) for name in bundle.namelist()}
    if RECEIPT not in files:
        raise ValueError("package receipt missing")
    receipt = json.loads(files.pop(RECEIPT))
    actual = manifest(files)
    if receipt != actual:
        raise ValueError("file list, byte count, or SHA256 differs from receipt")
    return {key: value for key, value in actual.items() if key != "files"}


def build(label, materials, projects):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", label):
        raise ValueError("invalid output label")
    root = ROOT / ".runtime/delivery"
    folder, zipped = root / label, root / f"{label}.zip"
    if folder.exists() or zipped.exists():
        raise FileExistsError("use a new package label")
    identity_source = (ROOT / "README.md").read_text(encoding="utf-8")
    names = set(re.findall(r"作者[：:]\s*([\u3400-\u9fff]{2,4})(?=\s|·|$)", identity_source))
    payload, skipped, included = {}, [], Counter()
    items = candidates(materials, projects)
    checked_names(item.path for item in items)
    for item in items:
        try:
            data = item.source.read_bytes()
        except OSError:
            skipped.append({"path": item.path, "role": item.role, "categories": ["unreadable_or_missing"]})
            continue
        findings = scan(item, data, names)
        if findings:
            skipped.append({"path": item.path, "role": item.role, "categories": findings,
                            "source_sha256": sha256(data).hexdigest()})
        else:
            payload[item.path] = data
            included[item.role] += 1
    if not payload:
        raise ValueError("no package payload passed screening")
    receipt = manifest(payload)
    files = {**payload, RECEIPT: json_bytes(receipt)}
    folder.mkdir(parents=True, exist_ok=False)
    with ZipFile(zipped, "x", compression=ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            destination = folder / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(data)
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    return {"directory": folder.as_posix(), "zip": zipped.as_posix(),
            "zip_sha256": sha256(zipped.read_bytes()).hexdigest(),
            **{key: value for key, value in receipt.items() if key != "files"},
            "scanned_count": len(items), "included_by_role": dict(included),
            "missing_required_roles": sorted(REQUIRED_ROLES - included.keys()), "skipped": skipped}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="w20_delivery_20261109")
    parser.add_argument("--materials", type=Path, default=Path("D:/ZM/毕设模板与规范"))
    parser.add_argument("--projects", type=Path, default=Path("D:/Yuki/projects"))
    parser.add_argument("--verify", type=Path, help="verify directory or zip without extraction")
    args = parser.parse_args(argv)
    try:
        result = verify(args.verify) if args.verify else build(args.label, args.materials, args.projects)
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(1, f"{type(error).__name__}: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
