"""Local lexical law retrieval with explicit Chroma embeddings and provenance.

This is a snapshot/date filter, not a certification of current legal validity.
No model, network service, or LLM is used. Similarity is not legal applicability.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
import shutil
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
    if source.get("dataset") not in {"china-law-mcp", "yuki-regulations"}:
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


def _selection(laws_path: Path, as_of: str) -> dict:
    """Fingerprint the eligible records, including their displayed provenance."""
    hashes, excluded, counts = {}, [], Counter()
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
            if record_id in hashes:
                raise ValueError("法规 record_id 重复，拒绝静默覆盖：" + record_id)
            hashes[record_id] = hashlib.sha256(_json(record).encode("utf-8")).hexdigest()
    return {"eligible_sha256": hashlib.sha256(
                _json(sorted(hashes.items())).encode("utf-8")).hexdigest(),
            "record_hashes": hashes, "input_count": counts["input_count"],
            "excluded_count": counts["excluded_count"],
            "exclusion_counts": {key[7:]: value for key, value in counts.items()
                                 if key.startswith("reason:")},
            "excluded_records": excluded}


def _fingerprint(spec: dict) -> str:
    identity = {key: spec[key] for key in ("eligible_sha256", "vector_config",
                "filter_policy", "storage_policy", "fingerprint_version")}
    return hashlib.sha256(_json(identity).encode("utf-8")).hexdigest()


def _snapshot(laws_path: Path, index_root: Path, as_of: str) -> tuple[Path, dict]:
    date.fromisoformat(as_of)
    laws_path, index_root = Path(laws_path).resolve(), Path(index_root).resolve()
    if not index_root.is_relative_to(ROOT):
        raise ValueError("索引写入路径必须位于本项目内。")
    if index_root.is_relative_to((ROOT / "data/raw").resolve()):
        raise ValueError("索引写入路径禁止位于 data/raw 原始资料目录。")
    spec = {"laws_path": str(laws_path), "source_sha256": _hash_file(laws_path),
            "as_of": as_of, "vector_config": VECTOR_CONFIG,
            "filter_policy": FILTER_POLICY, "storage_policy": STORAGE_POLICY,
            "fingerprint_version": "eligible-records-v2", **_selection(laws_path, as_of)}
    spec["fingerprint"] = _fingerprint(spec)
    return index_root / ("snapshot-" + spec["fingerprint"][:24]), spec


def _stored_fingerprint(manifest: dict) -> str:
    if manifest.get("fingerprint_version") == "eligible-records-v2":
        hashes = manifest.get("record_hashes")
        if not isinstance(hashes, dict) or hashlib.sha256(
                _json(sorted(hashes.items())).encode("utf-8")).hexdigest() != manifest.get("eligible_sha256"):
            raise ValueError("索引记录摘要与合格集合指纹不一致，拒绝增量复用。")
        return _fingerprint(manifest)
    legacy = {key: manifest[key] for key in ("laws_path", "source_sha256", "as_of",
              "vector_config", "filter_policy", "storage_policy")}
    return hashlib.sha256(_json(legacy).encode("utf-8")).hexdigest()


def _validate_snapshot(directory: Path, manifest: dict, expected: str) -> None:
    if manifest.get("fingerprint") != expected or _stored_fingerprint(manifest) != expected:
        raise ValueError("索引清单指纹不一致，拒绝使用旧索引。")
    if Path(manifest["index_directory"]).resolve() != directory.resolve():
        raise ValueError("索引清单目录与实际快照不一致。")
    if not (directory / "chroma/chroma.sqlite3").is_file() or any(
            not (directory / "chroma" / name).is_file()
            for name in manifest.get("native_index_files", [])):
        raise ValueError("索引持久化文件不完整，拒绝使用。")
    client = _client(directory / "chroma")
    try:
        collection = client.get_collection(COLLECTION_NAME, embedding_function=None)
        if collection.count() != manifest["indexed_count"]:
            raise ValueError("索引条数与完整清单不一致，拒绝使用不完整索引。")
    finally:
        client.close()


def _runtime_manifest(manifest: dict, spec: dict, *, mode: str = "reused") -> dict:
    # Physical snapshots remain immutable; audit fields describe both source views.
    return {**manifest, **spec,
            "index_directory": manifest["index_directory"],
            "built_as_of": manifest.get("built_as_of", manifest["as_of"]),
            "built_source_sha256": manifest.get("built_source_sha256", manifest["source_sha256"]),
            "stored_fingerprint": manifest["fingerprint"], "build_mode": mode,
            "updated_record_count": 0, "removed_record_count": 0}


def _previous_snapshots(index_root: Path, spec: dict):
    for path in sorted(index_root.glob("snapshot-*/manifest.json")):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            if all(manifest.get(key) == spec.get(key) for key in (
                    "laws_path", "vector_config", "filter_policy", "storage_policy")):
                yield path.parent, manifest
        except (OSError, ValueError, TypeError):
            # An incomplete unrelated snapshot cannot be a reuse/incremental base.
            continue


def _legacy_equivalent(index_root: Path, laws_path: Path, spec: dict) -> dict | None:
    selections = {}
    for directory, manifest in _previous_snapshots(index_root, spec):
        if manifest.get("fingerprint_version") or manifest.get("source_sha256") != spec["source_sha256"]:
            continue
        built_date = manifest.get("as_of")
        try:
            if built_date not in selections:
                selections[built_date] = _selection(laws_path, built_date)["eligible_sha256"]
            if selections[built_date] != spec["eligible_sha256"]:
                continue
            _validate_snapshot(directory, manifest, _stored_fingerprint(manifest))
            return _runtime_manifest(manifest, spec, mode="reused_legacy_snapshot")
        except (KeyError, OSError, TypeError, ValueError):
            # A bad exact target fails below; never adopt an invalid legacy base.
            continue
    return None


def _seed_incremental(directory: Path, index_root: Path, spec: dict) -> tuple[dict, str | None]:
    candidates = []
    for previous_directory, previous in _previous_snapshots(index_root, spec):
        hashes = previous.get("record_hashes")
        if previous_directory == directory or not isinstance(hashes, dict):
            continue
        changed = sum(hashes.get(key) != value for key, value in spec["record_hashes"].items())
        removed = len(set(hashes) - set(spec["record_hashes"]))
        candidates.append((changed + removed, previous_directory, previous))
    for _, previous_directory, previous in sorted(candidates, key=lambda item: item[0]):
        try:
            _validate_snapshot(previous_directory, previous, previous["fingerprint"])
        except (KeyError, OSError, TypeError, ValueError):
            continue
        # Keep the completed source snapshot immutable. Only delta rows are embedded.
        shutil.copytree(previous_directory / "chroma", directory / "chroma")
        return previous["record_hashes"], previous["fingerprint"]
    return {}, None


_prepared_snapshot = ContextVar("prepared_law_snapshot", default=None)
_ranking_policy = ContextVar("law_ranking_policy", default=None)


@contextmanager
def ranking_policy(mode="lexical", *, semantic_index=None, model_dir=None):
    """Select a local experimental backend without changing the active library or defaults."""
    if mode not in {"lexical", "prior", "prior_law", "rrf", "topic_calibrated"}:
        raise ValueError("未知检索排序方案")
    if mode == "rrf" and (semantic_index is None or model_dir is None):
        raise ValueError("RRF须显式提供本地语义索引与模型目录")
    observations = []
    token = _ranking_policy.set((mode, semantic_index, model_dir, observations))
    try:
        yield observations
    finally:
        _ranking_policy.reset(token)


@contextmanager
def prepared_snapshot(manifest: dict, laws_path: Path, index_root: Path):
    """Use a verified service snapshot inside the graph; never build in requests."""
    token = _prepared_snapshot.set((Path(laws_path).resolve(), Path(index_root).resolve(), manifest))
    try:
        yield
    finally:
        _prepared_snapshot.reset(token)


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


def build_index(laws_path: Path, index_root: Path, as_of: str, *, batch_size: int = 64,
                max_documents: int | None = 25_000) -> dict:
    """Reuse verified snapshots; bound new builds before any native writes.

    The cap counts the complete eligible target, including incremental/resumed
    builds. Existing verified indexes remain readable. Explicit programmatic
    max_documents=None disables this preflight cap; it does not raise batch size
    or establish that larger indexes are safe on the current machine.
    """
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= 64:
        raise ValueError("索引写入批量须为 1 到 64 的整数。")
    if max_documents is not None and (not isinstance(max_documents, int)
            or isinstance(max_documents, bool) or max_documents < 1):
        raise ValueError("索引总量上限须为正整数，或显式使用 None 关闭。")
    laws_path = Path(laws_path).resolve()
    directory, spec = _snapshot(laws_path, index_root, as_of)
    manifest_path = directory / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        _validate_snapshot(directory, manifest, spec["fingerprint"])
        return _runtime_manifest(manifest, spec)

    legacy = _legacy_equivalent(Path(index_root), laws_path, spec)
    if legacy is not None:
        return legacy

    eligible_count = len(spec["record_hashes"])
    if max_documents is not None and eligible_count > max_documents:
        raise ValueError(
            f"索引构建拒绝：合格记录 {eligible_count} 条超过总量上限 {max_documents} 条；"
            "请显式准备不超过上限的分片后分别构建。尚未创建快照或打开原生索引。"
        )
    directory.mkdir(parents=True, exist_ok=True)
    previous_hashes, incremental_from = ({}, None)
    resume_partial = (directory / "chroma").exists()
    if not resume_partial:
        previous_hashes, incremental_from = _seed_incremental(directory, Path(index_root), spec)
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
            metadata={"hnsw:space": "cosine", "hnsw:num_threads": 1,
                      "source_fingerprint": spec["fingerprint"]},
        )

        def flush() -> None:
            if not batch:
                return
            counts["max_embedding_batch_count"] = max(counts["max_embedding_batch_count"], len(batch))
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
            ids = [str(record["record_id"]) for record in batch]
            vectors = vectorizer.transform(documents).toarray()
            pending = list(range(len(batch)))
            if resume_partial:
                stored = collection.get(ids=ids, include=["documents", "metadatas", "embeddings"])
                positions = {ident: index for index, ident in enumerate(stored["ids"])}
                pending = []
                for index, ident in enumerate(ids):
                    old = positions.get(ident)
                    if (old is not None and stored["documents"][old] == documents[index]
                            and stored["metadatas"][old] == metadatas[index]
                            and np.array_equal(stored["embeddings"][old], vectors[index])):
                        counts["verified_resumed_record_count"] += 1
                    else:
                        pending.append(index)
            # Verify persisted content before reusing an interrupted write.
            if pending:
                collection.upsert(
                    ids=[ids[index] for index in pending],
                    documents=[documents[index] for index in pending],
                    metadatas=[metadatas[index] for index in pending],
                    embeddings=vectors[pending].tolist(),
                )
                counts["updated_record_count"] += len(pending)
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
                if previous_hashes.get(record_id) != spec["record_hashes"][record_id]:
                    batch.append(record)
                if len(batch) >= batch_size:
                    flush()
        flush()
        # Also recover an interrupted clone/build that has no complete manifest:
        # previous_hashes is unknown there, but its actual collection still has old IDs.
        removed_ids = list(set(collection.get(include=[])["ids"]) - accepted_ids)
        for offset in range(0, len(removed_ids), batch_size):
            collection.delete(ids=removed_ids[offset:offset + batch_size])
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
            "built_as_of": as_of, "built_source_sha256": spec["source_sha256"],
            "build_mode": "incremental" if incremental_from else "fresh",
            "incremental_from": incremental_from,
            "updated_record_count": counts["updated_record_count"],
            "embedding_batch_size": batch_size,
            "max_embedding_batch_count": counts["max_embedding_batch_count"],
            "record_read_mode": "jsonl_line_stream",
            "verified_resumed_record_count": counts["verified_resumed_record_count"],
            "removed_record_count": len(removed_ids),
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
        temporary_manifest = manifest_path.with_suffix(".tmp")
        temporary_manifest.write_text(_json(manifest) + "\n", encoding="utf-8")
        temporary_manifest.replace(manifest_path)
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
        prepared = _prepared_snapshot.get()
        if prepared is None:
            self.manifest = build_index(Path(laws_path), Path(index_root), as_of,
                                        max_documents=25_000)
        else:
            prepared_laws, prepared_root, manifest = prepared
            if (Path(laws_path).resolve(), Path(index_root).resolve(), as_of) != (
                    prepared_laws, prepared_root, manifest.get("as_of")):
                raise ValueError("请求法规快照与已准备的路径或审查日期不一致；禁止在请求中重建。")
            self.manifest = dict(manifest)
            directory = Path(manifest["index_directory"])
            stored = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            if (stored.get("fingerprint") != manifest.get("stored_fingerprint", manifest["fingerprint"])
                    or stored.get("indexed_count") != manifest["indexed_count"]):
                raise ValueError("已准备的索引清单变化；请重新准备，未启动同步构建。")
        self.client = _client(Path(self.manifest["index_directory"]) / "chroma")
        try:
            self.collection = self.client.get_collection(COLLECTION_NAME, embedding_function=None)
            if self.collection.count() != self.manifest["indexed_count"]:
                raise ValueError("索引条数与已准备清单不一致。")
        except Exception:
            self.client.close()
            raise
        self.vectorizer = _vectorizer()
        self._ranking = None
        self._calibrate_topics = False
        self._regulations_articles = None
        policy = _ranking_policy.get()
        self._ranking_audit = policy[3] if policy else None
        try:
            if policy and policy[0] in {"prior", "prior_law"}:
                from src.rag.ranking import PriorRanking
                self._ranking = PriorRanking(self, laws_path, law_priority=policy[0] == "prior_law")
            elif policy and policy[0] == "rrf":
                from src.rag.ranking import FusionRanking
                self._ranking = FusionRanking(self, policy[1], policy[2])
            elif policy and policy[0] == "topic_calibrated":
                self._calibrate_topics = True
        except Exception:
            self.close()
            raise

    def search(self, text: str, top_k: int = 3, *, calibrate: bool = False) -> list[dict]:
        if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
            raise ValueError("top_k 必须是正整数。")
        if not isinstance(text, str) or not text.strip() or self.collection.count() == 0:
            return []
        if self._ranking is not None:
            return self._ranking.search(self, text, top_k)
        if calibrate or self._calibrate_topics:
            from src.rag.reranker import load_regulation_articles, rerank_and_gate_candidates

            if self._regulations_articles is None:
                self._regulations_articles = load_regulation_articles()
            raw_candidates = self._lexical_search(text, max(top_k * 4, 12))
            gated = rerank_and_gate_candidates(
                text,
                raw_candidates,
                regulations_articles=self._regulations_articles,
                top_k=top_k,
            )
            return gated["candidates"]
        return self._lexical_search(text, top_k)

    def _lexical_search(self, text: str, top_k: int) -> list[dict]:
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
        if self._ranking is not None and self._ranking_audit is not None and hasattr(self._ranking, "metrics"):
            self._ranking_audit.append(self._ranking.metrics())
        if self._ranking is not None and hasattr(self._ranking, "close"):
            self._ranking.close()
        self._ranking = None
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
        manifest = build_index(arguments.laws, arguments.index_root, arguments.as_of,
                               max_documents=25_000)
        print(_json({key: value for key, value in manifest.items() if key != "excluded_records"}))


if __name__ == "__main__":
    main()
