"""W1 read-only ingestion of the local datasets; no third-party code is executed."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
from urllib.parse import urlsplit
import zipfile

from .chinese_contracts import CONTRACT_TYPES, CHINESE_DATASET_GROUP, load_chinese_contracts


ROOT = Path(__file__).resolve().parents[2]
CCL = Path("data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main")
CHINA = Path("data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main")
CASES = Path("data/raw/chinese_contracts/xingzheng-susongfa-case-index/xingzheng-susongfa-case-index-main")
FILENAMES = {
    "contract": "contracts.jsonl",
    "contract_clause": "clauses.jsonl",
    "law": "laws.jsonl",
    "case": "cases.jsonl",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8-sig") as handle:
        return json.load(handle)


def inspect_flk_metadata(root: Path) -> dict | None:
    """Recognize recovered directory metadata without inventing legal text."""
    path = Path("data/raw/flk_npc/recovery/07_contract_search_all.json")
    if not (root / path).is_file():
        return None
    payload = read_json(root / path)
    rows = payload["rows"]
    text_fields = {"article_text", "article_content", "fulltext", "contract_text"}
    if any(str(item.get(key) or "").strip() for item in rows for key in text_fields):
        raise ValueError("FLK recovery now contains text; review and normalize it before ingestion")
    return {
        "path": path.as_posix(), "raw_metadata_records": len(rows),
        "upstream_total": payload["total"], "unique_bbbs": len({item["bbbs"] for item in rows}),
        "contracts_processed": 0, "legal_articles_processed": 0,
        "ingested": False, "reason": "Official search results contain only law-directory metadata, not contracts or article text.",
        "upstream_url": "https://flk.npc.gov.cn/law-search/search/list",
    }


def normalize_type(original_type: str) -> str:
    """Weak display taxonomy, not legal classification or model inference."""
    text = original_type.lower()
    purchase = bool(re.search(r"\bpurchas(?:e|ing)\b|\bprocurement\b|采购", text))
    sales = bool(re.search(r"\bsales?\b|销售", text))
    if "买卖/交易" in text or (purchase and sales):
        return "其他"
    if purchase:
        return "采购"
    if sales:
        return "销售"
    if re.search(r"\bleas(?:e|ing)\b|\brental\b|租赁", text):
        return "租赁"
    if re.search(r"\bconsult(?:ing|ancy|ant)\b|\bservices?\b|劳务|服务/顾问", text):
        return "劳务"
    # Employment/labor is legally distinct from service contracting.
    return "其他"


def source(dataset: str, path: Path, record_id: Any, split: str | None = None) -> dict:
    settings = {
        "CUAD": ("https://github.com/TheAtticusProject/cuad", "CC-BY-4.0", "https://creativecommons.org/licenses/by/4.0/"),
        "CCL-DRR": ("https://github.com/im1129/CCL-DRR", "MIT", "https://opensource.org/license/mit"),
        "china-law-mcp": ("https://github.com/thu-lawyer/china-law-mcp", "MIT", "https://opensource.org/license/mit"),
        "xingzheng-susongfa-case-index": ("https://github.com/thu-lawyer/xingzheng-susongfa-case-index", "CC-BY-NC-4.0; metadata CC0-1.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
    }
    upstream, license_name, license_url = settings[dataset]
    result = {
        "dataset": dataset, "path": path.as_posix(), "record_id": record_id,
        "split": split, "upstream_url": upstream,
        "license": license_name, "license_url": license_url,
    }
    if dataset == "CUAD":
        result["license_verification_url"] = "https://www.atticusprojectai.org/legal/"
    if dataset == "xingzheng-susongfa-case-index":
        result["license_note"] = "Full text originates from PKULaw; upstream terms may limit redistribution."
    return result


def base_record(record_id: str, kind: str, text: str, original_type: str, provenance: dict) -> dict:
    return {
        "record_id": record_id, "record_kind": kind,
        "contract_id": record_id if kind == "contract" else None,
        "type": normalize_type(original_type) if kind in {"contract", "contract_clause"} else "其他",
        "original_type": original_type, "type_method": "weak_rule_v1" if kind in {"contract", "contract_clause"} else "not_applicable",
        "text": text, "clauses": [], "risk_score": None, "risk_score_scale": None,
        "law_ref": [], "source": provenance,
    }


REGULATIONS = Path("data/raw/regulations")
REGULATION_DATASET = "yuki-regulations"
REGULATION_KINDS = {"部门规章", "司法解释"}
REGULATION_ARTICLE = re.compile(r"第[〇零一二三四五六七八九十百千万两0-9]+条(?:之[〇零一二三四五六七八九十百千0-9]+)?")


def _regulation_record(raw, path, line_number, file_sha, line):
    source_fields = ("dataset", "upstream_url", "license", "license_url", "fetched_at")
    provenance = raw["source"]
    title, number, text = (raw[key] for key in ("law_title", "article_number", "text"))
    kind, status = raw["document_kind"], raw["status"]
    dates = {key: raw[key] for key in ("publish_date", "effective_date", "version_date")}
    if (kind not in REGULATION_KINDS or not isinstance(title, str) or not title.strip()
            or title != title.strip() or not REGULATION_ARTICLE.fullmatch(number)
            or not isinstance(text, str) or not text.strip()
            or not isinstance(status, str) or not status.strip()):
        raise ValueError("需要文书类型、全称、规范条号、正文与原始状态")
    if any(not isinstance(provenance.get(key), str) or not provenance[key].strip() for key in source_fields):
        raise ValueError("缺少可核验的来源、许可或采集时间")
    for key in ("upstream_url", "license_url"):
        url = urlsplit(provenance[key])
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            raise ValueError("来源及许可必须是公开 HTTP(S) 网址")
    if datetime.fromisoformat(provenance["fetched_at"]).utcoffset() is None:
        raise ValueError("采集时间须含时区")
    for value in dates.values():
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("状态日期须为 ISO YYYY-MM-DD")
    key = "\0".join((title, number, dates["version_date"]))
    rid = "yuki-regulation:" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    meta = {"law_name": title, "document_kind": kind, "status": status, **dates}
    recorded = {
        "dataset": REGULATION_DATASET, "upstream_dataset": provenance["dataset"],
        "path": path.as_posix(), "line": line_number,
        **{key: provenance[key] for key in source_fields if key != "dataset"},
        "raw_sha256": file_sha, "raw_record_sha256": hashlib.sha256(line).hexdigest(),
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
    record = base_record(rid, "law", text, "", recorded)
    record.update(law_ref=[{"law_title": title, "article_number": number, "status": status}],
                  raw_fields=raw, law_metadata=meta)
    return record


FLK_STATUS = {1: "已废止", 2: "已修改", 3: "现行有效", 4: "尚未生效"}
# FLK 的明确类别。法律批次使用与司法解释相同的清单、状态和指纹校验。
FLK_KINDS = frozenset({"部门规章", "司法解释", "行政法规", "法律解释", "法律"})
FLK_LAW_MANIFEST_ALLOWLIST = "flk_laws_20261110"
_FLK_BASE_ARTICLE = r"第[〇零一二三四五六七八九十百千]+条"
_FLK_HEADING = re.compile(rf"(?P<number>{_FLK_BASE_ARTICLE}(?:之[〇零一二三四五六七八九十百千]+)?)(?:[\u3000\t]| {{2,}}|\r?\n)")


def _flk_numeral(number):
    digits = dict(zip("〇一二三四五六七八九", range(10))) | {"零": 0}
    units = {"十": 10, "百": 100, "千": 1000}
    total = digit = 0
    for char in number:
        if char in digits:
            digit = digits[char]
        else:
            total += (digit or 1) * units[char]
            digit = 0
    return total + digit


def _flk_sections(group, *, allow_duplicate_headings):
    headings, raw_numbers = [], Counter()
    for position, (_, _, row) in enumerate(group):
        number, text = row["article_number"], row["text"]
        if (not isinstance(text, str) or not text or number is not None
                and (not re.fullmatch(_FLK_BASE_ARTICLE, number) or not text.startswith(number))):
            raise ValueError("FLK 采集片段的原始条号与正文不符")
        if number:
            raw_numbers[number] += 1
            if match := _FLK_HEADING.match(text):
                headings.append((position, match["number"]))
    by_number = {}
    starts = [position for position, _ in headings]
    for (start, number), end in zip(headings, starts[1:] + [len(group)]):
        part = group[start:end]
        length = sum(len(row["text"]) for _, _, row in part)
        if number in by_number and not allow_duplicate_headings:
            return [], starts, raw_numbers
        if number not in by_number or length > by_number[number][0]:
            by_number[number] = length, part
    ordinals = []
    for number in by_number:
        main, _, sub = number[1:].partition("条")
        ordinals.append((_flk_numeral(main), _flk_numeral(sub[1:]) if sub else 0))
    main = [number for number, sub in ordinals if not sub]
    if (not main or main != list(range(1, len(main) + 1))
            or ordinals != sorted(set(ordinals))
            or any(number not in main for number, sub in ordinals if sub)):
        return [], starts, raw_numbers
    return [(number, part) for number, (_, part) in by_number.items()], starts, raw_numbers


def _flk_batch(root, file, payload, file_sha):
    """Accept only completed manifest documents with a defensible article sequence."""
    manifest_file = file.with_name("manifest.json")
    if manifest_file.resolve() != manifest_file or not manifest_file.is_file():
        raise ValueError("FLK 批次缺少同目录 manifest.json")
    manifest_data = manifest_file.read_bytes()
    manifest = json.loads(manifest_data)
    manifest_sha = hashlib.sha256(manifest_data).hexdigest()
    if manifest["source"] != "国家法律法规数据库 flk.npc.gov.cn":
        raise ValueError("FLK 批次来源不符")
    fetched = manifest["finished_at"]
    datetime.fromisoformat(fetched)
    versions = {item["bbbs"]: item for item in manifest["titles"]}
    groups = {key: [] for key in versions}
    reconcile = file.parent.name == FLK_LAW_MANIFEST_ALLOWLIST
    extras = Counter()
    for line_number, line in enumerate(payload.splitlines(keepends=True), 1):
        if line.strip():
            row = json.loads(line)
            source_id = row["source_id"]
            if source_id not in groups:
                if not reconcile or not re.fullmatch(r"[0-9a-f]{32}", source_id):
                    raise ValueError("FLK 文件还有清单未覆盖的文书，请先固定采集检查点")
                extras[source_id] += 1
            else:
                groups[source_id].append((line_number, line, row))
    if (len(versions) != len(manifest["titles"]) or len(versions) != manifest["documents"]
            or sum(len(rows) for rows in groups.values()) != manifest["articles"]
            or any(len(rows) != versions[key]["articles"] for key, rows in groups.items())):
        raise ValueError("FLK 文件和采集清单行数不一致，请等待完成或固定检查点")

    def record_for(part, meta, source_id, ordinal, number, path):
        first, last = part[0][0], part[-1][0]
        # Preserve inline references split by the collector in their observed order.
        # A fragment such as “第五十八条、” is often part of the previous article.
        text = "".join(row["text"] for _, _, row in part)
        status = FLK_STATUS[meta["sxx"]]
        origin = f"https://flk.npc.gov.cn/law-search/download/pc?bbbs={source_id}&format=docx"
        provenance = {
            "dataset": REGULATION_DATASET, "upstream_dataset": "flk.npc.gov.cn",
            "path": path.as_posix(), "line_start": first, "line_end": last,
            "upstream_url": origin, "license": "未载明", "license_url": None,
            "fetched_at": fetched, "fetched_at_basis": "采集清单批次完成时间（保留源时间）",
            "raw_sha256": file_sha, "manifest_sha256": manifest_sha,
            "raw_record_sha256": hashlib.sha256(b"".join(line for _, line, _ in part)).hexdigest(),
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "source_file_sha256": meta["sha256"], "source_id": source_id,
        }
        identity = hashlib.sha256(f"{source_id}:{ordinal}".encode("utf-8")).hexdigest()[:32]
        record = base_record(f"yuki-regulation:{identity}", "law", text, "", provenance)
        record.update(law_ref=[{"law_title": meta["title"], "article_number": number, "status": status}],
                      raw_fields={"status": status, "status_code": meta["sxx"], "source_id": source_id,
                                  "source_file_sha256": meta["sha256"], "collector_fragments": len(part)},
                      law_metadata={"law_name": meta["title"], "document_kind": meta["flxz"],
                                    "issuing_body": meta["zdjg"], "status": status,
                                    "publish_date": meta["gbrq"], "effective_date": meta["sxrq"],
                                    "version_date": meta["gbrq"], "version_date_basis": "该来源版本清单公布日期"})
        return record

    records, accepted, rejected = [], [], []
    duplicate_documents = 0
    duplicate_fragments = 0
    path = file.relative_to(root)
    for source_id, group in groups.items():
        meta = versions[source_id]
        title, kind = meta["title"], meta["flxz"]
        dates = (meta["gbrq"], meta["sxrq"])
        fields = ("law_title", "law_kind", "publish_date", "effective_date", "status_code",
                  "issuing_body", "source_file_sha256", "source")
        expected = (title, kind, *dates, meta["sxx"], meta["zdjg"], meta["sha256"], "flk.npc.gov.cn")
        if (not re.fullmatch(r"[0-9a-f]{32}", source_id) or not re.fullmatch(r"[0-9a-f]{64}", meta["sha256"])
                or not title or kind not in FLK_KINDS or meta["sxx"] not in FLK_STATUS
                or any(tuple(row.get(key) for key in fields) != expected for _, _, row in group)):
            raise ValueError("FLK 文书来源、身份、日期或原件摘要与清单不一致")
        for value in dates:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError("FLK 文书日期须为 ISO YYYY-MM-DD")
        sections, starts, raw_numbers = _flk_sections(group, allow_duplicate_headings=reconcile)
        duplicates = sum(count - 1 for count in raw_numbers.values())
        duplicate_documents += bool(duplicates)
        duplicate_fragments += duplicates
        if not sections:
            rejected.append({"source_id": source_id, "law_title": title, "fragments": len(group),
                             "reason": "未能用正文排版和连续条号确认条款边界"})
            continue
        for ordinal, (number, part) in enumerate(sections, 1):
            records.append(record_for(part, meta, source_id, ordinal, number, path))
        accepted.append({"source_id": source_id, "law_title": title, "articles": len(sections),
                         "preamble_fragments": starts[0], "source_file_sha256": meta["sha256"]})

    return records, {
        "path": path.as_posix(), "sha256": file_sha, "bytes": len(payload), "records": len(records),
        "dataset": REGULATION_DATASET, "record_kind": "law",
        "manifest_path": manifest_file.relative_to(root).as_posix(), "manifest_sha256": manifest_sha,
        "raw_fragments": manifest["articles"], "accepted_documents": accepted, "rejected_documents": rejected,
        "manifest_policy": "bbbs_allowlist" if reconcile else "strict_exact",
        "unlisted_documents": len(extras), "unlisted_rows": sum(extras.values()),
        "unlisted_source_ids": sorted(extras),
        "duplicate_number_documents": duplicate_documents, "duplicate_number_fragments": duplicate_fragments,
        "collector_error_count": len(manifest["errors"]), "checkpoint_finished_at": fetched,
    }


def load_regulations(root: Path):
    """Validate a whole local collector batch before opening processed outputs."""
    root = Path(root).resolve()
    directory = root / REGULATIONS
    if not directory.exists():
        return [], []
    if directory.resolve() != directory or not directory.is_dir():
        raise ValueError("规章采集目录须是本项目内的普通目录")
    files = sorted(directory.rglob("*.jsonl"))
    if not files:
        raise ValueError("data/raw/regulations 内缺少带来源的 JSONL 采集产物")
    records, inputs, ids = [], [], set()
    for file in files:
        if file.resolve() != file or not file.is_file():
            raise ValueError("规章采集产物须是采集目录内的普通文件")
        path = file.relative_to(root)
        payload = file.read_bytes()
        file_sha = hashlib.sha256(payload).hexdigest()
        if file.name == "articles.jsonl" and file.with_name("manifest.json").is_file():
            batch, summary = _flk_batch(root, file, payload, file_sha)
            batch_ids = {row["record_id"] for row in batch}
            if ids & batch_ids or len(batch_ids) != len(batch):
                raise ValueError("规章采集批次重复来源版本")
            ids.update(batch_ids)
            records.extend(batch)
            inputs.append(summary)
            continue
        count = 0
        for line_number, line in enumerate(payload.splitlines(keepends=True), 1):
            if not line.strip():
                continue
            try:
                record = _regulation_record(json.loads(line), path, line_number, file_sha, line)
                if record["record_id"] in ids:
                    raise ValueError("重复法律全称、条号和版本日期")
            except (AttributeError, KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{path.as_posix()}:{line_number} {error}") from error
            ids.add(record["record_id"])
            records.append(record)
            count += 1
        inputs.append({"path": path.as_posix(), "sha256": file_sha, "bytes": len(payload),
                       "records": count, "dataset": REGULATION_DATASET, "record_kind": "law"})
    if not records:
        raise ValueError("规章采集产物没有可入库的记录")
    return records, inputs


def apply_chinese_classification_override(record: dict) -> dict:
    """Apply one content-reviewed taxonomy correction without changing raw rows."""
    if record.get("record_id") != "beijing-market-contracts-t20191129_740055":
        return record
    evidence = ["收购方", "供货方", "收购价格", "收购款"]
    compact_text = re.sub(r"\s+", "", record["text"])
    if (record["source"]["dataset"] != "beijing-market-contracts"
            or record["type"] != "其他"
            or any(fragment not in compact_text for fragment in evidence)):
        raise ValueError("Reviewed Chinese classification source or evidence changed: " + record["record_id"])
    override = {
        "source_type": record["type"], "type": "采购",
        "reason": "正文明确收购方/供货方、收购价格和收购款，属于农产品收购业务，与同源其他收购合同统一归采购。",
        "review_method": "manual_source_content_review_v1", "evidence": evidence,
        "source_type_method": record["type_method"], "source_type_reason": record["type_reason"],
    }
    return {**record, "type": override["type"], "type_method": "source_content_review_v1",
            "type_reason": override["reason"], "classification_override": override}


def build_ccl_split_manifest(rows: list[dict]) -> dict:
    """Derive exact-text held-out views without editing source rows or splits."""
    priority = {"train": 0, "dev": 1, "test": 2}
    groups: dict[str, list[dict]] = {}
    seen: set[str] = set()
    for row in rows:
        if row["record_id"] in seen:
            raise ValueError(f"Duplicate CCL record ID: {row['record_id']}")
        seen.add(row["record_id"])
        split = row["source"]["split"]
        if split not in priority:
            raise ValueError(f"Unexpected CCL source split: {split}")
        group_id = hashlib.sha256(row["text"].encode("utf-8")).hexdigest()
        groups.setdefault(group_id, []).append(row)
    assignments = {group: max((r["source"]["split"] for r in members), key=priority.get)
                   for group, members in groups.items()}
    views = {split: {"record_ids": [], "records": 0, "unique_groups": 0} for split in priority}
    excluded = []
    for row in rows:
        group_id = hashlib.sha256(row["text"].encode("utf-8")).hexdigest()
        split = row["source"]["split"]
        if assignments[group_id] == split:
            views[split]["record_ids"].append(row["record_id"])
        else:
            excluded.append({"record_id": row["record_id"], "group_id": group_id,
                             "original_split": split, "retained_split": assignments[group_id]})
    for split, view in views.items():
        view["records"] = len(view["record_ids"])
        view["unique_groups"] = sum(value == split for value in assignments.values())
    repeated = []
    for group_id, members in sorted(groups.items()):
        if len(members) > 1:
            splits = sorted({r["source"]["split"] for r in members}, key=priority.get)
            repeated.append({"group_id": group_id, "splits": splits, "cross_split": len(splits) > 1,
                             "retained_split": assignments[group_id],
                             "members": [{"record_id": r["record_id"], "source": r["source"],
                                          "variation_id": r["annotation"]["variation_id"]} for r in members]})
    return {"algorithm": "sha256(exact original text UTF-8); no normalization",
            "priority": ["test", "dev", "train"], "source_records": len(rows),
            "source_split_counts": dict(Counter(r["source"]["split"] for r in rows)),
            "unique_groups": len(groups), "duplicate_groups": repeated,
            "excluded_from_lower_priority_views": excluded, "views": views,
            "source_rows_modified": False,
            "limitation": "Exact-text cross-split overlap only. Within-split duplicates and paraphrases are not removed; evaluate by unique group or explicit weighting."}


def write_ccl_split_views(rows: list[dict], output_dir: Path) -> dict:
    manifest = build_ccl_split_manifest(rows)
    for split, view in manifest["views"].items():
        path = output_dir / f"ccl_{split}_no_leakage.jsonl"
        selected = set(view["record_ids"])
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                if row["record_id"] in selected:
                    stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        view.update(path=f"data/processed/{path.name}", bytes=path.stat().st_size, sha256=sha256_file(path))
    manifest["source"] = {"path": "data/processed/clauses.jsonl", "sha256": sha256_file(output_dir / "clauses.jsonl")}
    path = output_dir / "ccl_split_manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"manifest_path": f"data/processed/{path.name}", "manifest_sha256": sha256_file(path),
            "source_records": manifest["source_records"], "unique_groups": manifest["unique_groups"],
            "cross_split_groups": sum(g["cross_split"] for g in manifest["duplicate_groups"]),
            "excluded_records": len(manifest["excluded_from_lower_priority_views"]),
            "views": {split: {k: v for k, v in info.items() if k != "record_ids"}
                      for split, info in manifest["views"].items()}}


def preprocess(root: Path = ROOT, *, require_chinese: bool = True) -> dict:
    started = time.perf_counter()
    # Validate new source evidence before opening/truncating any existing output.
    regulation_rows, regulation_inputs = load_regulations(root)
    chinese_rows, chinese_diagnostics = load_chinese_contracts(root)
    if require_chinese is not True:
        raise ValueError("P0 requires the Chinese full-contract gate; it cannot be disabled")
    if len(chinese_rows) < 50 or {r["type"] for r in chinese_rows} != CONTRACT_TYPES:
        raise ValueError("P0 requires at least 50 verified Chinese full contracts and all five actual types")
    derived_chinese_rows = [apply_chinese_classification_override(row) for row in chinese_rows]
    if {row["type"] for row in derived_chinese_rows} != CONTRACT_TYPES:
        raise ValueError("P0 requires all five actual types after reviewed classification overrides")
    chinese_classification = {
        "records": len(chinese_rows),
        "source_type_counts": dict(Counter(row["type"] for row in chinese_rows)),
        "type_counts": dict(Counter(row["type"] for row in derived_chinese_rows)),
        "overrides": [{"record_id": row["record_id"], **row["classification_override"]}
                      for row in derived_chinese_rows if "classification_override" in row],
        "raw_records_modified": False,
        "policy": "Only explicitly content-reviewed record IDs are overridden in processed outputs; source diagnostics retain original categories and every source field is unchanged.",
    }
    output_dir = root / "data/processed"
    output_dir.mkdir(parents=True, exist_ok=True)
    inputs: list[dict] = []
    diagnostics: dict = {}
    counts: Counter = Counter()
    type_counts: dict[str, Counter] = {kind: Counter() for kind in FILENAMES}
    seen_ids: set[str] = set()
    ccl_rows: list[dict] = []

    def register(path: Path, **metadata: Any) -> None:
        inputs.append({"path": path.as_posix(), "bytes": (root / path).stat().st_size,
                       "sha256": sha256_file(root / path), **metadata})

    with ExitStack() as stack:
        writers = {kind: stack.enter_context((output_dir / filename).open("w", encoding="utf-8", newline="\n"))
                   for kind, filename in FILENAMES.items()}
        corpus = stack.enter_context((output_dir / "corpus.jsonl").open("w", encoding="utf-8", newline="\n"))

        def emit(record: dict) -> None:
            rid, kind = record["record_id"], record["record_kind"]
            if rid in seen_ids:
                raise ValueError(f"Duplicate normalized record ID: {rid}")
            if not record["text"].strip():
                raise ValueError(f"Empty normalized text: {rid}")
            seen_ids.add(rid)
            line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            writers[kind].write(line)
            corpus.write(line)
            counts[kind] += 1
            type_counts[kind][record["type"]] += 1

        for path in chinese_diagnostics["input_paths"]:
            relative = Path(path)
            register(relative, dataset=relative.parts[3])
        for row in derived_chinese_rows:
            emit(row)
        diagnostics[CHINESE_DATASET_GROUP] = chinese_diagnostics

        # CUAD: stream the ZIP member, never extract or ingest duplicate splits.
        zip_path = Path("data/raw/cuad/data.zip")
        register(zip_path)
        with zipfile.ZipFile(root / zip_path) as archive:
            with archive.open("test.json") as handle:
                test_titles = {item["title"] for item in json.load(handle)["data"]}
            with archive.open("CUADv1.json") as handle:
                data = json.load(handle)
            documents = data["data"]
            titles = {item["title"] for item in documents}
            if len(titles) != len(documents) or not test_titles <= titles:
                raise ValueError("CUAD duplicate titles or test titles absent from main dataset")
            qa_count = answer_count = 0
            for item in documents:
                title = item["title"]
                rid = "cuad:" + hashlib.sha256(title.encode("utf-8")).hexdigest()[:24]
                split = "test" if title in test_titles else "train"
                provenance = source("CUAD", zip_path, title, split)
                provenance.update(archive_member="CUADv1.json", annotation_origin="expert_annotated", dataset_version=data.get("version"))
                name_answers = [a["text"] for p in item["paragraphs"] for q in p["qas"]
                                if q["id"].endswith("__Document Name") for a in q["answers"]]
                original_type = "; ".join(name_answers) or title
                text = "\n\n".join(p["context"] for p in item["paragraphs"])
                row = base_record(rid, "contract", text, original_type, provenance)
                row["title"] = title
                row["paragraphs"] = []
                cursor = 0
                for pi, paragraph in enumerate(item["paragraphs"]):
                    context = paragraph["context"]
                    row["paragraphs"].append({"text_start": cursor, "text_end": cursor + len(context), "qas": paragraph["qas"]})
                    for qa in paragraph["qas"]:
                        qa_count += 1
                        clause_type = qa["id"].split("__", 1)[-1]
                        for answer in qa["answers"]:
                            local_start = answer["answer_start"]
                            if context[local_start:local_start + len(answer["text"])] != answer["text"]:
                                raise ValueError(f"CUAD answer offset mismatch: {qa['id']}")
                            row["clauses"].append({"text": answer["text"], "clause_type": clause_type,
                                                   "qa_id": qa["id"], "paragraph_index": pi,
                                                   "answer_start": local_start, "start": cursor + local_start,
                                                   "end": cursor + local_start + len(answer["text"])})
                            answer_count += 1
                    cursor += len(context) + 2
                emit(row)
        diagnostics["CUAD"] = {"raw_main_contracts": len(documents), "raw_test_contracts": len(test_titles),
                               "derived_train_contracts": len(titles - test_titles), "qas": qa_count,
                               "answer_spans": answer_count, "offset_mismatches": 0,
                               "train_separate_questions_ingested": False,
                               "license_correction": "Project notes say MIT; dataset publisher states CC BY 4.0."}

        # CCL-DRR rows are generated clauses, not full contracts.
        split_clauses: dict[str, set] = {}
        all_clause_texts: set[str] = set()
        ccl_counts: dict[str, int] = {}
        ccl_unique: dict[str, int] = {}
        test_by_id: dict = {}
        for split in ("train", "dev", "test"):
            path = CCL / f"{split}.json"
            rows = read_json(root / path)
            register(path, records=len(rows), record_kind="contract_clause")
            ccl_counts[split] = len(rows)
            split_clauses[split] = {r["contract_clause"] for r in rows}
            ccl_unique[split] = len(split_clauses[split])
            all_clause_texts.update(split_clauses[split])
            for raw in rows:
                score = raw["overall_score"]
                if not isinstance(score, int) or not 0 <= score <= 4:
                    raise ValueError(f"CCL score outside original 0-4 scale: {raw['id']}")
                provenance = source("CCL-DRR", path, raw["id"], split)
                provenance.update(variation_id=raw["variation_id"], text_origin="upstream_generated_clause",
                                  annotation_origin="upstream_dual_role_annotation")
                rid = f"ccl-drr:{split}:{raw['id']}:{raw['variation_id']}"
                row = base_record(rid, "contract_clause", raw["contract_clause"], raw["contract_type"], provenance)
                row.update(clauses=[{"text": raw["contract_clause"], "clause_type": raw["label"],
                                     "start": 0, "end": len(raw["contract_clause"])}],
                           risk_score=score, risk_score_scale={"minimum": 0, "maximum": 4, "meaning": "upstream sum of two role scores"},
                           law_ref=[raw["law_reference"]],
                           annotation={key: raw[key] for key in ("id", "variation_id", "analysis", "label", "summary")})
                emit(row)
                ccl_rows.append(row)
                if split == "test":
                    test_by_id[raw["id"]] = raw["contract_clause"]
        query_path = CCL / "test_query.json"
        queries = read_json(root / query_path)
        if len(queries) != len(test_by_id) or any(test_by_id.get(q["id"]) != q["query"] for q in queries):
            raise ValueError("CCL test_query differs from test clause projection")
        register(query_path, records=len(queries), ingested=False, reason="Exact test-set query projection")
        diagnostics["CCL-DRR"] = {"raw_clause_records_by_split": ccl_counts, "unique_clause_texts_by_split": ccl_unique,
                                  "unique_clause_texts_total": len(all_clause_texts),
                                  "duplicate_text_extra_rows_retained": sum(ccl_counts.values()) - len(all_clause_texts),
                                  "cross_split_shared_texts": {f"{a}/{b}": len(split_clauses[a] & split_clauses[b])
                                                               for a, b in (("train", "dev"), ("train", "test"), ("dev", "test"))},
                                  "query_projection_rows_skipped": len(queries),
                                  "note": "Generated clause-level data. Preserve distinct annotations; do not claim full Chinese contracts or leakage-free splits."}

        candidate_path = CCL / "candidate_law_4327.json"
        candidates = read_json(root / candidate_path)
        register(candidate_path, records=len(candidates), record_kind="law")
        for raw in candidates:
            row = base_record(f"ccl-law:{raw['id']}", "law", raw["article_content"], "", source("CCL-DRR", candidate_path, raw["id"]))
            row.update(raw_fields=raw, law_ref=[{"law_title": raw["law_title"], "article_number": raw["article_number"]}])
            emit(row)
        diagnostics["CCL-DRR"]["candidate_legal_articles"] = len(candidates)

        # SQLite connection is explicitly read-only; bundled duplicate is not ingested.
        db_path = CHINA / "data/laws.db"
        conn = sqlite3.connect((root / db_path).resolve().as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        with conn:
            law_meta = {r["law_id"]: dict(r) for r in conn.execute("SELECT * FROM laws")}
            article_count = conn.execute("SELECT count(*) FROM articles").fetchone()[0]
            register(db_path, records=article_count, law_metadata_records=len(law_meta), record_kind="law")
            statuses: Counter = Counter()
            for item in conn.execute("SELECT * FROM articles ORDER BY id"):
                raw = dict(item)
                statuses[raw["status"]] += 1
                if raw["law_id"] not in law_meta:
                    raise ValueError(f"Article references absent law: {raw['id']}")
                row = base_record(f"china-law:{raw['id']}", "law", raw["article_text"], "", source("china-law-mcp", db_path, raw["id"]))
                row.update(raw_fields=raw, law_metadata=law_meta[raw["law_id"]],
                           law_ref=[{"law_id": raw["law_id"], "law_title": raw["law_name"], "article_number": raw["article_no"], "status": raw["status"]}])
                emit(row)
            unique_texts = conn.execute("SELECT count(DISTINCT article_text) FROM articles").fetchone()[0]
            unique_law_article = conn.execute("SELECT count(*) FROM (SELECT DISTINCT law_id,article_no FROM articles)").fetchone()[0]
        conn.close()
        duplicate_db = CHINA / "src/china_law_mcp/data/laws.db"
        if (root / duplicate_db).exists():
            same = sha256_file(root / duplicate_db) == sha256_file(root / db_path)
            register(duplicate_db, ingested=False, identical_to=db_path.as_posix() if same else None)
            if not same:
                raise ValueError("Bundled SQLite copy differs; manual provenance reconciliation required")
        diagnostics["china-law-mcp"] = {"raw_articles": article_count, "law_metadata_records": len(law_meta),
                                        "status_counts": dict(statuses), "distinct_article_texts": unique_texts,
                                        "distinct_law_id_article_no": unique_law_article,
                                        "duplicate_database_ingested": False,
                                        "note": "All source statuses preserved; do not treat historical/repealed articles as current law."}

        if regulation_rows:
            inputs.extend(regulation_inputs)
            for row in regulation_rows:
                emit(row)
            diagnostics[REGULATION_DATASET] = {
                "articles": len(regulation_rows),
                "titles": len({row["law_ref"][0]["law_title"] for row in regulation_rows}),
                "source_counts": dict(Counter(row["source"]["upstream_dataset"] for row in regulation_rows)),
            }

        case_path = CASES / "data/judgments.jsonl"
        case_rows = []
        missing_cases = []
        matched = 0
        with (root / case_path).open(encoding="utf-8-sig") as handle:
            for line_no, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                raw = json.loads(line)
                case_rows.append(raw)
                matched += bool(raw.get("matched_title", "").strip())
                if not raw.get("fulltext", "").strip():
                    missing_cases.append({"line": line_no, "case_name": raw["case_name"],
                                          "matched_title": raw.get("matched_title"), "reason": "Full text absent in upstream snapshot"})
                    continue
                provenance = source("xingzheng-susongfa-case-index", case_path, raw["case_name"])
                provenance.update(line=line_no, original_url=raw.get("pkulaw_url"))
                rid = "case:" + hashlib.sha256((raw["category"] + "|" + raw["case_name"]).encode("utf-8")).hexdigest()[:24]
                row = base_record(rid, "case", raw["fulltext"], "", provenance)
                row["metadata"] = {key: value for key, value in raw.items() if key != "fulltext"}
                emit(row)
        register(case_path, records=len(case_rows), record_kind="case")
        diagnostics["xingzheng-susongfa-case-index"] = {
            "raw_index_records": len(case_rows), "markdown_files": len(list((root / CASES / "cases").glob("*.md"))),
            "matched_titles": matched, "fulltexts_processed": counts["case"],
            "missing_fulltext_count": len(missing_cases), "missing_fulltext_records": missing_cases,
            "note": "Markdown contains placeholders and repeats JSONL contents; only nonempty JSONL fulltexts are ingested. Administrative judgments are not contracts.",
        }

        flk = inspect_flk_metadata(root)
        if flk is not None:
            register(Path(flk["path"]), records=flk["raw_metadata_records"], ingested=False, reason=flk["reason"])
            diagnostics["flk_npc"] = flk

    ccl_views = write_ccl_split_views(ccl_rows, output_dir)
    outputs = {}
    for kind, filename in FILENAMES.items():
        path = output_dir / filename
        outputs[filename] = {"records": counts[kind], "record_kind": kind, "bytes": path.stat().st_size,
                             "sha256": sha256_file(path), "type_counts": dict(type_counts[kind])}
    corpus_path = output_dir / "corpus.jsonl"
    outputs["corpus.jsonl"] = {"records": sum(counts.values()), "record_kinds": dict(counts),
                               "bytes": corpus_path.stat().st_size, "sha256": sha256_file(corpus_path)}
    manifest = {
        "schema_version": "w2.1", "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(time.perf_counter() - started, 3),
        "raw_input_policy": "Read-only; ZIP entries streamed; SQLite mode=ro; no upstream Python code executed.",
        "inputs": inputs, "outputs": outputs,
        "derived_outputs": {"ccl_split_views": ccl_views, "chinese_classification": chinese_classification},
        "diagnostics": diagnostics,
        "classification_note": "Chinese source diagnostics retain original source_title_review_v1 counts; derived_outputs.chinese_classification records source counts, content-reviewed overrides and processed counts. Other Chinese records and original CUAD/CCL weak_rule_v1 categories remain unchanged. No model classification is claimed.",
        "contract_order_note": "Verified Chinese full public templates precede the unchanged CUAD supplementary English set.",
        "risk_note": "Only CCL upstream annotations supply risk_score (0-4); all other scores are null, never imputed.",
        "duplication_note": "corpus.jsonl is the union of the four typed outputs. Do not concatenate corpus with those outputs; laws preserve cross-source overlap.",
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-chinese", action="store_true", default=True,
                        help="Compatibility flag: P0 >=50 verified Chinese contracts and all five types is always required before writing outputs")
    args = parser.parse_args()
    manifest = preprocess(require_chinese=args.require_chinese)
    for filename, info in manifest["outputs"].items():
        print(f"{filename}: {info['records']} records; sha256={info['sha256']}")
    print(f"manifest.json written; elapsed={manifest['duration_seconds']:.3f}s")


if __name__ == "__main__":
    main()
