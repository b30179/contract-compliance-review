"""Local lexical law retrieval with explicit Chroma embeddings and provenance.

This is a snapshot/date filter, not a certification of current legal validity.
No model, network service, or LLM is used. Similarity is not legal applicability.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LAWS = ROOT / "data/processed/laws.jsonl"
DEFAULT_INDEX = ROOT / "data/indexes/laws-chroma"
VECTOR_CONFIG = {
    "kind": "HashingVectorizer", "analyzer": "char", "ngram_range": [2, 4],
    "n_features": 2048, "alternate_sign": False, "norm": "l2",
    "lowercase": True, "dtype": "float32",
}
FILTER_POLICY = "sqlite-current-three-dates-v1"
STORAGE_POLICY = "project-cwd-ascii-relative-v1"
SIMILARITY_THRESHOLD = 0.12
MIN_BIGRAM_OVERLAP = 3
COLLECTION_NAME = "eligible_law_articles"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _vectorizer() -> HashingVectorizer:
    return HashingVectorizer(
        analyzer="char", ngram_range=(2, 4), n_features=2048,
        alternate_sign=False, norm="l2", lowercase=True, dtype=np.float32,
    )


def eligible_law(record: dict, as_of: str) -> tuple[bool, str]:
    """Return one explicit exclusion reason without changing source metadata."""
    review_date = date.fromisoformat(as_of)
    source = record.get("source", {})
    if source.get("dataset") != "china-law-mcp":
        return False, "unknown_validity_or_unsupported_source"
    raw = record.get("raw_fields", {})
    metadata = record.get("law_metadata", {})
    raw_status, metadata_status = raw.get("status"), metadata.get("status")
    if not raw_status or not metadata_status:
        return False, "missing_nested_status"
    if raw_status != metadata_status:
        return False, "nested_status_mismatch"
    if raw_status != "现行有效":
        return False, "noncurrent_status:" + str(raw_status)
    for key in ("publish_date", "effective_date", "version_date"):
        try:
            value = date.fromisoformat(metadata.get(key, ""))
        except (ValueError, TypeError):
            return False, "missing_or_invalid_date:" + key
        if value > review_date:
            return False, "future_date:" + key
    if not isinstance(record.get("text"), str) or not record["text"].strip():
        return False, "empty_article_text"
    if not record.get("record_id"):
        return False, "missing_record_id"
    return True, "eligible_snapshot_only"


def _snapshot(laws_path: Path, index_root: Path, as_of: str) -> tuple[Path, dict]:
    date.fromisoformat(as_of)
    laws_path, index_root = Path(laws_path).resolve(), Path(index_root).resolve()
    if not index_root.is_relative_to(ROOT):
        raise ValueError("索引写入路径必须位于本项目内。")
    if index_root.is_relative_to((ROOT / "data/raw").resolve()):
        raise ValueError("索引写入路径禁止位于 data/raw 原始资料目录。")
    spec = {
        "laws_path": str(laws_path), "source_sha256": _hash_file(laws_path),
        "as_of": as_of, "vector_config": VECTOR_CONFIG,
        "filter_policy": FILTER_POLICY,
        "storage_policy": STORAGE_POLICY,
    }
    fingerprint = hashlib.sha256(_json(spec).encode("utf-8")).hexdigest()
    spec["fingerprint"] = fingerprint
    return index_root / ("snapshot-" + fingerprint[:24]), spec


def _native_persist_path(path: Path) -> str:
    """Avoid Windows native HNSW's failure to persist under Unicode paths.

    SQLite accepts Unicode absolute paths but the bundled native HNSW writer
    can silently omit binary files there. An ASCII relative path works under
    the same physical Unicode project directory. Never globally change cwd:
    concurrent graph nodes and file readers must retain a stable directory.
    """
    path = path.resolve()
    if os.name != "nt":
        return str(path)
    if Path.cwd().resolve() != ROOT:
        raise ValueError("Windows Chroma 索引请从项目根目录运行，需使用 ASCII 相对持久化路径。")
    relative = path.relative_to(ROOT)
    if not str(relative).isascii():
        raise ValueError("Windows Chroma 索引子路径须使用 ASCII 名称，以保证 HNSW 跨进程持久化。")
    return str(relative)


def _client(path: Path):
    return chromadb.PersistentClient(
        path=_native_persist_path(path), settings=Settings(anonymized_telemetry=False),
    )


def build_index(laws_path: Path, index_root: Path, as_of: str) -> dict:
    """Build/reuse a fingerprinted persistent snapshot; never edit raw sources."""
    laws_path = Path(laws_path).resolve()
    directory, spec = _snapshot(laws_path, index_root, as_of)
    manifest_path = directory / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("fingerprint") != spec["fingerprint"]:
            raise ValueError("索引清单指纹不一致，拒绝使用旧索引。")
        client = _client(directory / "chroma")
        try:
            collection = client.get_collection(COLLECTION_NAME, embedding_function=None)
            if collection.count() != manifest["indexed_count"]:
                raise ValueError("索引条数与完整清单不一致，拒绝使用不完整索引。")
        finally:
            client.close()
        return manifest

    directory.mkdir(parents=True, exist_ok=True)
    counts: Counter = Counter()
    excluded: list[dict] = []
    client = _client(directory / "chroma")
    vectorizer = _vectorizer()
    batch: list[dict] = []
    accepted_ids: set[str] = set()
    first_document = None
    try:
        collection = client.get_or_create_collection(
            COLLECTION_NAME, embedding_function=None,
            metadata={"hnsw:space": "cosine", "source_fingerprint": spec["fingerprint"]},
        )

        def flush() -> None:
            if not batch:
                return
            documents = [record["text"] for record in batch]
            metadatas = []
            for record in batch:
                ref = (record.get("law_ref") or [{}])[0]
                metadata = record.get("law_metadata", {})
                metadatas.append({
                    "record_id": str(record["record_id"]),
                    "law_title": str(ref.get("law_title") or metadata.get("law_name") or ""),
                    "article_number": str(ref.get("article_number") or ""),
                    "provenance_json": _json({
                        "source": record.get("source", {}),
                        "raw_fields": record.get("raw_fields", {}),
                        "law_metadata": metadata,
                        "law_ref": record.get("law_ref", []),
                    }),
                })
            # All embeddings are explicit: no default embedding function/model is invoked.
            collection.upsert(
                ids=[str(record["record_id"]) for record in batch],
                documents=documents, metadatas=metadatas,
                embeddings=vectorizer.transform(documents).toarray().tolist(),
            )
            batch.clear()

        with laws_path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                record = json.loads(line)
                counts["input_count"] += 1
                allowed, reason = eligible_law(record, as_of)
                if not allowed:
                    counts["excluded_count"] += 1
                    counts["reason:" + reason] += 1
                    excluded.append({"record_id": record.get("record_id"),
                                     "line_number": line_number, "reason": reason})
                    continue
                record_id = str(record["record_id"])
                if record_id in accepted_ids:
                    raise ValueError("法规 record_id 重复，拒绝静默覆盖：" + record_id)
                accepted_ids.add(record_id)
                if first_document is None:
                    first_document = record["text"]
                batch.append(record)
                if len(batch) >= 128:
                    flush()
        flush()
        indexed_count = collection.count()
        if indexed_count != len(accepted_ids):
            raise ValueError("构建索引实际条数与合格记录数不一致。")
        if first_document is not None:
            probe = collection.query(
                query_embeddings=vectorizer.transform([first_document]).toarray().tolist(),
                n_results=1, include=["distances"],
            )
            if not probe["ids"][0]:
                raise ValueError("构建后真实法条向量查询未返回结果。")
        native_files = [str(item.relative_to(directory / "chroma"))
                        for item in (directory / "chroma").glob("*/*.bin")]
        if indexed_count >= 1000 and not any(Path(item).name == "header.bin" for item in native_files):
            raise ValueError("HNSW 已达落盘阈值但缺少 header.bin；拒绝把不完整持久化索引标记完成。")
        manifest = {
            **spec, "index_directory": str(directory),
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "input_count": counts["input_count"], "indexed_count": indexed_count,
            "excluded_count": counts["excluded_count"],
            "exclusion_counts": {key[7:]: value for key, value in counts.items()
                                 if key.startswith("reason:")},
            "excluded_records": excluded,
            "similarity_threshold": SIMILARITY_THRESHOLD,
            "min_bigram_overlap": MIN_BIGRAM_OVERLAP,
            "embedding_function": None, "network_model_download": False,
            "build_query_verified": first_document is not None,
            "native_index_files": native_files,
            "validity_scope": "上游快照状态与日期筛选；未联网认证审查日法律时效。",
        }
        manifest_path.write_text(_json(manifest) + "\n", encoding="utf-8")
        return manifest
    finally:
        client.close()


def _bigrams(text: str) -> set[str]:
    """Actual two-character lexical overlap, independent of hashing collisions."""
    normalized = "".join(char.lower() for char in text if char.isalnum())
    return {normalized[index:index + 2] for index in range(len(normalized) - 1)}


class LawRetriever:
    """Context-managed persistent retrieval; candidates never confirm applicability."""

    def __init__(self, laws_path: Path = DEFAULT_LAWS,
                 index_root: Path = DEFAULT_INDEX, as_of: str | None = None):
        as_of = _review_date(as_of)
        self.manifest = build_index(Path(laws_path), Path(index_root), as_of)
        self.client = _client(Path(self.manifest["index_directory"]) / "chroma")
        self.collection = self.client.get_collection(COLLECTION_NAME, embedding_function=None)
        self.vectorizer = _vectorizer()

    def search(self, text: str, top_k: int = 3) -> list[dict]:
        if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
            raise ValueError("top_k 必须是正整数。")
        if not isinstance(text, str) or not text.strip() or self.collection.count() == 0:
            return []
        query_terms = _bigrams(text)
        if len(query_terms) < MIN_BIGRAM_OVERLAP:
            return []
        # Search more than k, then apply the explicit collision-resistant overlap gate.
        result = self.collection.query(
            query_embeddings=self.vectorizer.transform([text]).toarray().tolist(),
            n_results=min(max(top_k * 4, 12), self.collection.count()),
            include=["metadatas", "documents", "distances"],
        )
        candidates = []
        for record_id, document, metadata, distance in zip(
                result["ids"][0], result["documents"][0],
                result["metadatas"][0], result["distances"][0]):
            similarity = max(0.0, min(1.0, 1.0 - float(distance)))
            overlap = sorted(query_terms & _bigrams(document))
            if similarity < SIMILARITY_THRESHOLD or len(overlap) < MIN_BIGRAM_OVERLAP:
                continue
            provenance = json.loads(metadata["provenance_json"])
            candidates.append({
                "record_id": record_id, "law_title": metadata["law_title"],
                "article_number": metadata["article_number"], "text": document,
                "similarity": round(similarity, 6),
                "bigram_overlap_count": len(overlap), "matched_bigrams": overlap,
                "candidate_only": True, "as_of": self.manifest["as_of"],
                "source_fingerprint": self.manifest["fingerprint"], **provenance,
            })
            if len(candidates) >= top_k:
                break
        return candidates

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def _review_date(as_of: str | None) -> str:
    """Default to the user's UTC+8 date; explicit historical dates remain intact."""
    return as_of if as_of is not None else datetime.now(
        timezone(timedelta(hours=8))).date().isoformat()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--laws", type=Path, default=DEFAULT_LAWS)
    parser.add_argument("--index-root", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--as-of", default=None)
    parser.add_argument("--query")
    arguments = parser.parse_args()
    arguments.as_of = _review_date(arguments.as_of)
    if arguments.query is not None:
        with LawRetriever(arguments.laws, arguments.index_root, arguments.as_of) as retriever:
            print(_json({"candidates": retriever.search(arguments.query),
                         "fingerprint": retriever.manifest["fingerprint"]}))
    else:
        manifest = build_index(arguments.laws, arguments.index_root, arguments.as_of)
        print(_json({key: value for key, value in manifest.items() if key != "excluded_records"}))


if __name__ == "__main__":
    main()
