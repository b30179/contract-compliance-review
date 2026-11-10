from hashlib import sha256
import json
from pathlib import Path
import tempfile

import pytest

from scripts import w28_regulation_ingest as ingest
from scripts import w28_retrieval_gate as gate
from src.data_loader.preprocess import load_regulations
from src.rag import index as rag


def collector_row(number="第十条", status="现行有效", effective="2025-01-01"):
    return {
        "law_title": "隔离测试用示例规定", "article_number": number,
        "document_kind": "部门规章", "text": "隔离测试样例仅用于验证规章正文与来源指纹。",
        "status": status, "publish_date": "2024-12-01", "effective_date": effective,
        "version_date": effective,
        "source": {"dataset": "synthetic-test-fixture", "upstream_url": "https://example.invalid/fixture",
                   "license": "test-fixture", "license_url": "https://example.invalid/license",
                   "fetched_at": "2026-11-10T00:00:00+08:00"},
    }


def write_batch(root, rows):
    path = root / "data/raw/regulations/batch.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8") for row in rows)
    path.write_bytes(data)
    return path, data


def test_source_absence_preserves_existing_preprocess_behavior(tmp_path):
    assert load_regulations(tmp_path) == ([], [])
    (tmp_path / "data/raw/regulations").mkdir(parents=True)
    with pytest.raises(ValueError, match="JSONL"):
        load_regulations(tmp_path)


def test_collector_rows_keep_exact_source_and_fingerprints(tmp_path):
    path, data = write_batch(tmp_path, [collector_row()])
    (row,), (receipt,) = load_regulations(tmp_path)
    assert row["source"]["dataset"] == "yuki-regulations"
    assert row["source"]["upstream_dataset"] == "synthetic-test-fixture"
    assert row["source"]["path"] == "data/raw/regulations/batch.jsonl"
    assert row["source"]["raw_sha256"] == row["source"]["raw_record_sha256"] == sha256(data).hexdigest()
    assert row["source"]["text_sha256"] == sha256(row["text"].encode()).hexdigest()
    assert receipt["sha256"] == sha256(data).hexdigest()
    assert row["law_ref"][0]["article_number"] == "第十条"
    assert row["record_kind"] == "law"
    assert path.read_bytes() == data


@pytest.mark.parametrize("mutation, message", [
    (lambda row: row["source"].pop("license"), "来源"),
    (lambda row: row["source"].update(upstream_url="file:///fixture"), "公开 HTTP"),
    (lambda row: row["source"].update(fetched_at="2026-11-10"), "时区"),
    (lambda row: row.update(article_number="序言"), "规范条号"),
    (lambda row: row.update(version_date="待核"), "Invalid isoformat"),
])
def test_invalid_records_reject_whole_batch(tmp_path, mutation, message):
    bad = collector_row("第十一条")
    mutation(bad)
    path, raw = write_batch(tmp_path, [collector_row(), bad])
    with pytest.raises(ValueError, match=message):
        load_regulations(tmp_path)
    assert path.read_bytes() == raw


def test_duplicate_version_is_rejected_before_writes(tmp_path):
    write_batch(tmp_path, [collector_row(), collector_row()])
    with pytest.raises(ValueError, match="重复"):
        load_regulations(tmp_path)
    assert not (tmp_path / "data/processed").exists()


def test_new_source_obeys_the_same_status_and_date_filters(tmp_path):
    write_batch(tmp_path, [collector_row(), collector_row("第十一条", "失效"),
                           collector_row("第十二条", effective="2026-11-02")])
    rows, _ = load_regulations(tmp_path)
    decisions = [rag.eligible_law(row, gate.AS_OF) for row in rows]
    assert decisions == [(True, "eligible_snapshot_only"), (False, "noncurrent_status:失效"),
                         (False, "future_date:effective_date")]


def build_fixture():
    root = ingest.WORK_ROOT.resolve()
    assert root.is_relative_to(ingest.ROOT)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ingest-fixture-", dir=root) as temporary:
        work = Path(temporary)
        first = collector_row("第一条")
        first["text"] = "隔离测试使用基础资料验证法规索引备份和只读校验。"
        write_batch(work / "existing", [first])
        base_rows, _ = load_regulations(work / "existing")
        base_rows[0]["source"]["dataset"] = "china-law-mcp"
        laws = work / "laws.jsonl"
        base_bytes = (json.dumps(base_rows[0], ensure_ascii=False) + "\n").encode()
        laws.write_bytes(base_bytes)
        base_index = work / "existing-index"
        baseline = rag.build_index(laws, base_index, gate.AS_OF)
        write_batch(work / "collector", [collector_row(), collector_row("第十一条", "失效")])
        additions, _ = load_regulations(work / "collector")
        candidate, index, evidence = ingest.stage_candidate(
            additions, laws, base_index, gate.AS_OF, work / "staged")
        before_manifest = Path(baseline["index_directory"]) / "manifest.json"
        copied = ingest.ROOT / evidence["backup_directory"] / "manifest.json"
        assert before_manifest.read_bytes() == copied.read_bytes()
        assert evidence["old_fingerprint"] == baseline["fingerprint"]
        assert evidence["new_fingerprint"] != baseline["fingerprint"]
        assert evidence["build_mode"] == "rebuilt"
        assert evidence["rows_added"] == 2
        assert evidence["newly_indexed_collector_rows"] == 1
        assert (evidence["old_indexed_count"], evidence["new_indexed_count"]) == (1, 2)
        assert laws.read_bytes() == base_bytes
        with gate.read_only_retriever(candidate, index, gate.AS_OF) as (retriever, manifest):
            matches = retriever.search(additions[0]["text"])
        assert manifest["fingerprint"] == evidence["new_fingerprint"]
        assert matches[0]["record_id"] == additions[0]["record_id"]
        assert matches[0]["candidate_only"] is True
        assert all(row["record_id"] != additions[1]["record_id"] for row in matches)
        return {key: value for key, value in evidence.items() if key != "backup_directory"} | {
            "scope": "synthetic_fixture", "first_candidate": matches[0]["record_id"],
            "candidate_only": matches[0]["candidate_only"], "old_manifest_backup_identical": True,
        }


def test_backup_then_build_and_reuse_isolated_snapshot():
    assert build_fixture()["scope"] == "synthetic_fixture"


def test_flk_batch_rejoins_embedded_article_references_and_drops_signed_query(tmp_path):
    ident, origin_sha = "a" * 32, "b" * 64
    meta = {"bbbs": ident, "title": "隔离测试司法解释", "flxz": "司法解释",
            "gbrq": "2025-01-01", "sxrq": "2025-01-02", "sxx": 3, "zdjg": "测试来源",
            "articles": 4, "sha256": origin_sha}
    template = {"law_title": meta["title"], "law_kind": meta["flxz"], "publish_date": meta["gbrq"],
                "effective_date": meta["sxrq"], "status_code": meta["sxx"], "issuing_body": meta["zdjg"],
                "source_file_sha256": origin_sha, "source": "flk.npc.gov.cn", "source_id": ident,
                "source_url": "https://example.invalid/test?X-Amz-Signature=fixture-placeholder"}
    rows = [dict(template, article_number=number, text=text) for number, text in (
        (None, "测试前言"), ("第一条", "第一条　本规定参照《示例法》"),
        ("第十条", "第十条规定。"), ("第二条", "第二条　测试条文。"))]
    path = tmp_path / "data/raw/regulations/flk/articles.jsonl"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode() for row in rows))
    manifest = {"source": "国家法律法规数据库 flk.npc.gov.cn", "finished_at": "2026-11-10T08:30:00",
                "titles": [meta], "documents": 1, "articles": 4, "errors": []}
    gate.atomic_json(path.with_name("manifest.json"), manifest)
    (first, second), (source,) = load_regulations(tmp_path)
    assert first["text"] == "第一条　本规定参照《示例法》第十条规定。"
    assert first["source"]["line_start"] == 2 and first["source"]["line_end"] == 3
    assert "X-Amz" not in json.dumps((first, second), ensure_ascii=False)
    assert first["source"]["source_file_sha256"] == origin_sha
    assert first["source"]["license_url"] is None
    assert first["law_metadata"]["version_date"] == meta["gbrq"]
    assert source["accepted_documents"][0]["preamble_fragments"] == 1

    # A later genuine heading missing from this feed must not be silently renumbered.
    rows[-1].update(article_number="第三条", text="第三条　测试条文。")
    path.write_bytes(b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode() for row in rows))
    with pytest.raises(ValueError, match="没有可入库"):
        load_regulations(tmp_path)

    manifest["articles"] = 3
    gate.atomic_json(path.with_name("manifest.json"), manifest)
    with pytest.raises(ValueError, match="行数不一致"):
        load_regulations(tmp_path)
