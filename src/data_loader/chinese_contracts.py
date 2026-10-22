"""Validate two explicitly approved Beijing public-template sources, offline."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit


DATASET = "beijing-official-contracts"
SOURCE_DIR = Path("data/raw/chinese_contracts") / DATASET
NORMALIZED_PATH = SOURCE_DIR / "normalized_contracts.jsonl"
CONTRACT_TYPES = {"采购", "销售", "劳务", "租赁", "其他"}
LICENSE = "BeijingGov-NC-Attribution"
# Ordered by preferred source. Never discover or ingest arbitrary raw folders.
APPROVED_SOURCES = {
    "beijing-market-contracts": {
        "host": "scjgj.beijing.gov.cn", "body_class": "view",
        "license": "BeijingSAMR-NC-Attribution",
        "license_url": "https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html",
    },
    DATASET: {
        "host": "www.beijing.gov.cn", "body_class": "text_box", "license": LICENSE,
        "license_url": "https://www.beijing.gov.cn/shouye/zdxx/202512/t20251226_4365275.html",
    },
}
CHINESE_DATASET_GROUP = "approved-chinese-contracts"


def _dataset_dir(dataset: str) -> Path:
    return Path("data/raw/chinese_contracts") / dataset


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _source_file(root: Path, value: str, dataset: str, *, attachment: bool = False) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Chinese source file path must be a nonempty string")
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Chinese source path must stay inside its dataset: {value}")
    source_dir = _dataset_dir(dataset)
    if attachment and not relative.is_relative_to(source_dir):
        relative = source_dir / relative
    absolute = (root / relative).resolve()
    if not absolute.is_relative_to((root / source_dir).resolve()) or not absolute.is_file():
        raise ValueError(f"Chinese source file missing or outside dataset: {value}")
    return absolute


def _official_url(value: str, host: str) -> None:
    if not isinstance(value, str):
        raise ValueError("Beijing provenance URL must be a string")
    parts = urlsplit(value)
    if (parts.scheme not in {"http", "https"} or parts.username or parts.password
            or parts.hostname != host or parts.port not in {None, 80, 443}):
        raise ValueError(f"Expected an official Beijing provenance URL: {value}")


def _check_hash(path: Path, expected: str) -> None:
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError(f"Missing or invalid SHA256 for Chinese source file: {path.name}")
    if _sha256(path) != expected.lower():
        raise ValueError(f"Chinese source SHA256 mismatch: {path.name}")


class _BodyTextParser(HTMLParser):
    """Independently reproduce the approved first body stripped-text extraction."""

    _void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, body_class: str) -> None:
        super().__init__(convert_charrefs=True)
        self.body_class = body_class
        self.found = False
        self.stack: list[str] = []
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.stack:
            if tag not in self._void:
                self.stack.append(tag)
        elif not self.found and self.body_class in (dict(attrs).get("class") or "").split():
            self.found = True
            self.stack = [tag]

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in self._void:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.stack:
            del self.stack[len(self.stack) - 1 - self.stack[::-1].index(tag):]

    def handle_data(self, data: str) -> None:
        if self.stack and not {"script", "style", "template"}.intersection(self.stack):
            text = data.strip()
            if text:
                self.parts.append(text)


def extract_official_body(html: str, dataset: str = DATASET) -> str:
    if dataset not in APPROVED_SOURCES:
        raise ValueError("Unsupported Chinese HTML source")
    body_class = APPROVED_SOURCES[dataset]["body_class"]
    parser = _BodyTextParser(body_class)
    parser.feed(html)
    parser.close()
    if not parser.found or not parser.parts:
        raise ValueError(f"Official HTML has no nonempty .{body_class} contract body")
    return "\n".join(parser.parts)


def validate_chinese_record(row: dict, root: Path) -> list[Path]:
    """Reject edited text, unsupported origins or absent originals before output."""
    if not isinstance(row, dict):
        raise ValueError("Chinese contract record must be an object")
    for key in ("record_id", "contract_id", "title", "text", "original_type", "type_reason"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"Missing Chinese contract field: {key}")
    expected = {"record_kind": "contract", "language": "zh", "document_status": "public_template",
                "type_method": "source_title_review_v1", "clauses": [], "risk_score": None,
                "risk_score_scale": None, "law_ref": []}
    for key, value in expected.items():
        if key not in row or row[key] != value:
            raise ValueError(f"Unexpected public-template field: {key}")
    if row.get("type") not in CONTRACT_TYPES:
        raise ValueError("Chinese contract type is outside the five-category taxonomy")
    if not re.search(r"[\u4e00-\u9fff]", row["text"]):
        raise ValueError("Chinese contract has no Chinese text")
    provenance = row.get("source")
    if not isinstance(provenance, dict) or provenance.get("dataset") not in APPROVED_SOURCES:
        raise ValueError("Chinese contract is not from the configured approved dataset")
    dataset = provenance["dataset"]
    approved = APPROVED_SOURCES[dataset]
    for key in ("record_id", "license_note", "downloaded_at_utc"):
        if not isinstance(provenance.get(key), (str, int)) or not str(provenance[key]).strip():
            raise ValueError(f"Missing Chinese source provenance: {key}")
    if provenance.get("license") != approved["license"]:
        raise ValueError("Chinese source license must retain the approved attribution/noncommercial terms")
    if provenance.get("license_url") != approved["license_url"]:
        raise ValueError("Chinese source license URL must be the explicitly reviewed statement")
    for key in ("upstream_url", "original_url", "license_url"):
        _official_url(provenance.get(key), approved["host"])
    try:
        downloaded = datetime.fromisoformat(provenance["downloaded_at_utc"].replace("Z", "+00:00"))
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("Invalid downloaded_at_utc provenance") from error
    if downloaded.utcoffset() != timedelta(0):
        raise ValueError("downloaded_at_utc must include a UTC offset")
    original = _source_file(root, provenance.get("path"), dataset)
    if original.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Configured Beijing source requires the original detail HTML")
    _check_hash(original, provenance.get("sha256"))
    if "raw_sha256" in provenance:
        _check_hash(original, provenance["raw_sha256"])
    extracted = _source_file(root, provenance.get("extracted_text_path"), dataset)
    _check_hash(extracted, provenance.get("text_sha256"))
    text_bytes = extracted.read_bytes()
    if text_bytes.decode("utf-8") != row["text"]:
        raise ValueError("Chinese normalized text differs from its extracted UTF-8 evidence")
    if extract_official_body(original.read_text(encoding="utf-8-sig"), dataset) != row["text"]:
        raise ValueError("Chinese normalized text differs from the original official HTML body")
    if not isinstance(row.get("fulltext_quality"), dict) or row["fulltext_quality"].get("complete_body") is not True:
        raise ValueError("Chinese source has not passed full-body quality review")
    quality = row["fulltext_quality"]
    if "extraction_selector" in quality and quality["extraction_selector"] != "." + approved["body_class"]:
        raise ValueError("Chinese source has an unapproved HTML extraction selector")
    if "text_characters" in quality and quality["text_characters"] != len(row["text"]):
        raise ValueError("Chinese source full-text character count does not match the original")
    paths = [original, extracted]
    attachments = provenance.get("attachments", [])
    if not isinstance(attachments, list):
        raise ValueError("Chinese attachment provenance must be a list")
    for attachment in attachments:
        if not isinstance(attachment, dict):
            raise ValueError("Chinese attachment provenance must be an object")
        path = _source_file(root, attachment.get("path"), dataset, attachment=True)
        _check_hash(path, attachment.get("sha256"))
        for key in ("url", "final_url"):
            if key in attachment:
                _official_url(attachment[key], approved["host"])
        paths.append(path)
    return [path.relative_to(root.resolve()) for path in paths]


def _template_key(row: dict) -> tuple[str, str | None]:
    title = re.sub(r"\s+", "", unicodedata.normalize("NFKC", row["title"]))
    compact = re.sub(r"\s+", "", unicodedata.normalize("NFKC", row["text"]))
    compact = re.sub(r"[—–－﹣-]+", "-", compact)
    match = re.search(r"(?<![A-Z0-9])([BG]F-?\d{4}-\d{3,6})(?!\d)", compact, flags=re.I)
    return title, match.group(1).upper() if match else None


def load_chinese_contracts(root: Path) -> tuple[list[dict], dict]:
    """Validate all originals, then keep one preferred record per shared template.

    Returned records remain byte-for-byte equal as JSON objects to their raw
    normalized records. Alias provenance lives in the manifest, not edited rows.
    """
    root = root.resolve()
    records: list[dict] = []
    inputs: set[Path] = set()
    identifiers: set[str] = set()
    contract_ids: set[str] = set()
    source_summaries: dict[str, dict] = {}
    aliases: list[dict] = []
    by_text: dict[str, dict] = {}
    by_title: dict[str, list[tuple[str | None, dict]]] = {}
    for dataset in APPROVED_SOURCES:
        relative = _dataset_dir(dataset) / "normalized_contracts.jsonl"
        path = root / relative
        if not path.is_file():
            source_summaries[dataset] = {"status": "source_not_present", "source_records": 0, "retained_records": 0}
            continue
        inputs.add(relative)
        dataset_rows: list[dict] = []
        dataset_contents: set[str] = set()
        with path.open(encoding="utf-8") as stream:
            # Physical LF only: U+2028 is legal inside a JSON string.
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if row.get("source", {}).get("dataset") != dataset:
                        raise ValueError("Normalized source dataset does not match its whitelisted directory")
                    inputs.update(validate_chinese_record(row, root))
                except (ValueError, UnicodeError, AttributeError) as error:
                    raise ValueError(f"Invalid Chinese contract at {relative}:{line_no}: {error}") from error
                exact_hash = hashlib.sha256(row["text"].encode("utf-8")).hexdigest()
                if row["record_id"] in identifiers or row["contract_id"] in contract_ids or exact_hash in dataset_contents:
                    raise ValueError(f"Duplicate Chinese contract identity or full text: {row['record_id']}")
                identifiers.add(row["record_id"])
                contract_ids.add(row["contract_id"])
                dataset_contents.add(exact_hash)
                dataset_rows.append(row)
        dataset_rows.sort(key=lambda row: (str(row["source"]["record_id"]), row["record_id"]))
        retained = 0
        for row in dataset_rows:
            compact = re.sub(r"\s+", "", unicodedata.normalize("NFKC", row["text"]))
            text_hash = hashlib.sha256(compact.encode("utf-8")).hexdigest()
            title, code = _template_key(row)
            duplicate = by_text.get(text_hash)
            reason = "NFKC whitespace-insensitive full-text SHA256"
            if duplicate is None:
                for existing_code, candidate in by_title.get(title, []):
                    if code and existing_code and code != existing_code:
                        continue
                    duplicate = candidate
                    reason = ("same NFKC whitespace-insensitive title and explicit BF/GF template number"
                              if code and existing_code else
                              "same NFKC whitespace-insensitive title; at least one template number is missing, conservatively counted once")
                    break
            if duplicate is not None:
                if duplicate["source"]["dataset"] == dataset:
                    raise ValueError(f"Duplicate Chinese contract template inside dataset: {row['record_id']}")
                aliases.append({"record_id": row["record_id"], "retained_record_id": duplicate["record_id"],
                                "reason": reason, "title": row["title"], "template_number": code,
                                "retained_template_number": _template_key(duplicate)[1],
                                "source": row["source"], "type": row["type"],
                                "source_text_sha256": row["source"]["text_sha256"]})
                continue
            records.append(row)
            retained += 1
            by_text[text_hash] = row
            by_title.setdefault(title, []).append((code, row))
        source_summaries[dataset] = {"status": "validated", "source_records": len(dataset_rows),
                                     "retained_records": retained, "alias_records": len(dataset_rows) - retained,
                                     "type_counts": dict(Counter(row["type"] for row in dataset_rows))}
    return records, {"dataset": CHINESE_DATASET_GROUP,
                     "status": "validated" if inputs else "source_not_present", "records": len(records),
                     "type_counts": dict(Counter(row["type"] for row in records)),
                     "source_records": sum(item["source_records"] for item in source_summaries.values()),
                     "source_priority": list(APPROVED_SOURCES), "sources": source_summaries,
                     "deduplicated_aliases": aliases,
                     "deduplication": "Across sources: NFKC/whitespace full-text hash OR identical normalized title unless both BF/GF template numbers are explicit and different; repeated dashes normalized. Missing-code title matches conservatively count once. Market source first. Within-source duplicates rejected. Original records unchanged.",
                     "language": "zh", "document_status": "public_template",
                     "input_paths": [path.as_posix() for path in sorted(inputs)],
                     "text_validation": "Exact independent stdlib HTMLParser extraction (.view or .text_box by source), original HTML/attachments and UTF-8 sidecar SHA256; no generated text accepted."}
