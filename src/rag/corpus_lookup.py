"""只读候选法条正文全域查找与独立条款文本去重工具（不修改原始语料或索引）。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LAWS = ROOT / "data/processed/laws.jsonl"
DEFAULT_EXTRA_PROCESSED = ROOT / ".runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl"
DEFAULT_REGULATIONS_ARTICLES = ROOT / "data/raw/regulations/flk_20261110/articles.jsonl"


def _normalize_title(title: str | None) -> str:
    return (title or "").strip().replace("(", "（").replace(")", "）")


def _extract_processed_meta(row: dict) -> tuple[str, str]:
    refs = row.get("law_ref") or []
    first = refs[0] if isinstance(refs, list) and refs else {}
    title = first.get("law_title") or row.get("law_title") or ""
    article = first.get("article_number") or row.get("article_number") or ""
    return str(title), str(article)


def load_candidate_texts(
    records_spec: Iterable[str | dict],
    *,
    laws_path: Path | None = DEFAULT_LAWS,
    extra_processed: Path | None = DEFAULT_EXTRA_PROCESSED,
    regulations_articles: Path | None = DEFAULT_REGULATIONS_ARTICLES,
) -> dict[str, dict]:
    """覆盖 processed laws 与 regulations 库查找候选法条正文，不静默丢弃未命中项。"""
    targets: dict[str, dict] = {}
    ordered_ids: list[str] = []
    for item in records_spec:
        if isinstance(item, str):
            rid = item
            spec = {"record_id": rid, "law_title": "", "article_number": ""}
        elif isinstance(item, dict):
            rid = str(item.get("record_id") or item.get("candidate_record_id") or "")
            spec = {
                "record_id": rid,
                "law_title": str(item.get("law_title") or ""),
                "article_number": str(item.get("article_number") or ""),
            }
        else:
            continue
        if not rid or rid in targets:
            continue
        targets[rid] = spec
        ordered_ids.append(rid)

    results: dict[str, dict] = {}
    remaining = set(ordered_ids)

    for source_path in (laws_path, extra_processed):
        if not remaining or source_path is None:
            continue
        path = Path(source_path)
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                rid = str(row.get("record_id") or "")
                if rid not in remaining:
                    continue
                title, article = _extract_processed_meta(row)
                results[rid] = {
                    "found": True,
                    "record_id": rid,
                    "law_title": title or targets[rid]["law_title"],
                    "article_number": article or targets[rid]["article_number"],
                    "text": str(row.get("text") or ""),
                    "source_path": path.as_posix(),
                    "source_line": line_no,
                }
                remaining.remove(rid)
                if not remaining:
                    break

    if remaining and regulations_articles is not None:
        reg_path = Path(regulations_articles)
        if reg_path.is_file():
            key_to_rids: dict[tuple[str, str], list[str]] = {}
            for rid in remaining:
                spec = targets[rid]
                if spec["law_title"] and spec["article_number"]:
                    key = (_normalize_title(spec["law_title"]), spec["article_number"].strip())
                    key_to_rids.setdefault(key, []).append(rid)
            if key_to_rids:
                grouped_lines: dict[tuple[str, str], list[tuple[int, str, str, str]]] = {}
                with reg_path.open(encoding="utf-8") as stream:
                    for line_no, line in enumerate(stream, 1):
                        if not line.strip():
                            continue
                        row = json.loads(line)
                        key = (_normalize_title(row.get("law_title")), str(row.get("article_number") or "").strip())
                        if key in key_to_rids:
                            grouped_lines.setdefault(key, []).append(
                                (line_no, str(row.get("law_title") or ""), str(row.get("article_number") or ""),
                                 str(row.get("text") or ""))
                            )
                for key, rids in key_to_rids.items():
                    hits = grouped_lines.get(key)
                    if not hits:
                        continue
                    combined_text = "\n".join(item[3] for item in hits if item[3])
                    line_nos = [item[0] for item in hits]
                    for rid in rids:
                        results[rid] = {
                            "found": True,
                            "record_id": rid,
                            "law_title": hits[0][1],
                            "article_number": hits[0][2],
                            "text": combined_text,
                            "source_path": reg_path.as_posix(),
                            "source_lines": line_nos,
                        }
                        remaining.discard(rid)

    for rid in ordered_ids:
        if rid not in results:
            spec = targets[rid]
            results[rid] = {
                "found": False,
                "record_id": rid,
                "law_title": spec["law_title"],
                "article_number": spec["article_number"],
                "text": "",
                "source_path": None,
            }
    return results


def deduplicate_clause_units(
    rows: Iterable[dict],
    *,
    text_key: str = "clause_text",
    id_key: str = "sample_id",
) -> dict:
    """按条款全文 UTF-8 SHA-256 保序去重，避免重复文本虚增评测分母。"""
    source_rows = list(rows)
    units_by_sha: dict[str, dict] = {}
    ordered_shas: list[str] = []

    for idx, row in enumerate(source_rows):
        text = str(row.get(text_key) or "")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        sid = row.get(id_key, f"row-{idx}")
        if digest not in units_by_sha:
            units_by_sha[digest] = {
                **dict(row),
                "clause_sha256": digest,
                "group_sample_ids": [sid],
                "duplicate_count": 0,
            }
            ordered_shas.append(digest)
        else:
            entry = units_by_sha[digest]
            entry["group_sample_ids"].append(sid)
            entry["duplicate_count"] += 1

    units = [units_by_sha[sha] for sha in ordered_shas]
    duplicate_groups = [
        {"clause_sha256": u["clause_sha256"], "group_sample_ids": list(u["group_sample_ids"]),
         "duplicate_count": u["duplicate_count"]}
        for u in units if u["duplicate_count"] > 0
    ]
    return {
        "input_count": len(source_rows),
        "unique_count": len(units),
        "duplicate_count": len(source_rows) - len(units),
        "units": units,
        "duplicate_groups": duplicate_groups,
    }
