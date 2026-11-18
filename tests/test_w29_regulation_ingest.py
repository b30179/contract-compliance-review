import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import time

import pytest

from scripts import w28_retrieval_gate as gate
from scripts.w29_regulation_ingest import choose_versions, isolated_build
from src.data_loader.preprocess import FLK_LAW_MANIFEST_ALLOWLIST, load_regulations
from src.rag import index as rag


def write_law_batch(tmp_path, *, malformed_digest=False):
    folder = tmp_path / "data/raw/regulations" / FLK_LAW_MANIFEST_ALLOWLIST
    folder.mkdir(parents=True)
    source_id, extra_id = "a" * 32, "c" * 32
    title = "测试法律"
    meta = {"title": title, "bbbs": source_id, "sha256": "b" * 64, "sxx": 3, "flxz": "法律",
            "gbrq": "2025-01-01", "sxrq": "2025-02-01", "zdjg": "测试来源", "articles": 6}
    provenance = {"law_title": title, "source_id": source_id, "law_kind": meta["flxz"],
                  "source_file_sha256": "e" * 64 if malformed_digest else meta["sha256"],
                  "publish_date": meta["gbrq"], "effective_date": meta["sxrq"], "status_code": 3,
                  "issuing_body": meta["zdjg"], "source": "flk.npc.gov.cn"}
    rows = [{**provenance, "article_number": number, "text": text} for number, text in (
        (None, "文书前言"), ("第一条", "第一条\n依照本法"),
        ("第二条", "第二条、"), ("第三条", "第三条的规定执行。"),
        ("第二条", "第二条　残片"), ("第二条", "第二条　完整正文及条文内容。"),
    )]
    rows.insert(0, {**rows[1], "source_id": extra_id, "text": "第一条　清单外文书。"})
    gate.atomic_json(folder / "manifest.json", {"titles": [meta], "source": "国家法律法规数据库 flk.npc.gov.cn",
                     "documents": 1, "articles": 6, "finished_at": "2026-11-11T00:00:00", "errors": []})
    (folder / "articles.jsonl").write_bytes(b"".join(
        (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8") for row in rows))


def test_manifest_allowlist_keeps_body_and_inline_article_reference(tmp_path):
    write_law_batch(tmp_path)
    rows, (batch,) = load_regulations(tmp_path)
    assert batch["manifest_policy"] == "bbbs_allowlist"
    assert batch["unlisted_documents"] == 1 and batch["unlisted_rows"] == 1
    assert batch["duplicate_number_documents"] == 1
    assert [row["text"] for row in rows] == ["第一条\n依照本法第二条、第三条的规定执行。", "第二条　完整正文及条文内容。"]
    assert [row["source"]["line_start"] for row in rows] == [3, 7]


def test_manifest_allowlist_does_not_bypass_source_digest(tmp_path):
    write_law_batch(tmp_path, malformed_digest=True)
    with pytest.raises(ValueError, match="原件摘要"):
        load_regulations(tmp_path)


def record(ident, publish, effective, *, status="现行有效", batch=None):
    return {"record_id": ident, "text": "第一条　测试条文", "law_ref": [{"law_title": "示例法", "article_number": "第一条"}],
            "source": {"dataset": "yuki-regulations" if batch else "china-law-mcp",
                       "path": f"data/raw/regulations/{batch}/articles.jsonl" if batch else "data/laws.db",
                       "source_id": ident if batch else None},
            "law_metadata": {"law_name": "示例法", "status": status, "publish_date": publish,
                             "effective_date": effective, "version_date": publish},
            "raw_fields": {"status": status}}


def test_selects_latest_allowed_version_by_title_and_preserves_excluded_history():
    base = record("formal", "2020-01-01", "2020-01-01")
    previous = record("old", "2023-01-01", "2023-06-01", batch="one")
    winner = record("win", "2025-01-01", "2025-06-01", batch="one")
    superseded = record("modified", "2026-10-20", "2026-10-20", batch="two", status="已修改")
    future_effective = record("effect", "2026-10-20", "2027-01-01", batch="two")
    future_publish = record("publish", "2026-11-02", "2026-11-01", batch="two")
    kept, removed, titles, counts = choose_versions(
        [base], [previous, winner, superseded, future_effective, future_publish])
    assert removed == {"formal"}
    assert [row["record_id"] for row in kept] == ["win", "modified", "effect", "publish"]
    assert [v["source_id"] for v in titles["示例法"] if v["selected_for_index"]] == ["win"]
    assert counts["one"]["indexed"] == {"现行有效": 1}
    assert not counts["two"]["indexed"]


def test_self_probe_source_must_be_frozen(tmp_path):
    probe = tmp_path / "replaced.jsonl"
    probe.write_bytes(b"{}\n")
    out = tmp_path / "checks.json"
    assert gate.main(["--probe-laws", str(probe), "--out", str(out)]) == 2
    assert "不是冻结" in gate.json_file(out)["reason"]


def _resume_verified_rows(work, corruption):
    laws, index = work / "laws.jsonl", work / "index"
    first = record("first", "2025-01-01", "2025-02-01")
    second = record("second", "2025-01-01", "2025-02-01")
    second["text"] = "第二条　另一条有来源的测试内容。"
    second["law_ref"][0]["article_number"] = "第二条"
    laws.write_bytes(b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
                             for row in (first, second)))
    original = rag.build_index(laws, index, gate.AS_OF)
    directory = Path(original["index_directory"])
    with rag._client(directory / "chroma") as client:
        collection = client.get_collection(rag.COLLECTION_NAME, embedding_function=None)
        row = collection.get(ids=["second"], include=["documents", "metadatas", "embeddings"])
        document, metadata, vector = row["documents"][0], row["metadatas"][0], row["embeddings"][0].tolist()
        if corruption == "document":
            document = "中断前残留的旧条文"
        elif corruption == "metadata":
            metadata["provenance_json"] = "{}"
        else:
            vector[0] += 0.25
        collection.upsert(ids=["second"], documents=[document], metadatas=[metadata], embeddings=[vector])
    (directory / "manifest.json").unlink()
    resumed = rag.build_index(laws, index, gate.AS_OF)
    assert resumed["fingerprint"] == original["fingerprint"]
    assert resumed["indexed_count"] == 2
    assert resumed["verified_resumed_record_count"] == 1
    assert resumed["updated_record_count"] == 1


@pytest.mark.parametrize("corruption", ["document", "metadata", "embedding"])
def test_interrupted_index_reuses_only_verified_rows(corruption):
    scratch = gate.ROOT / ".runtime"
    scratch.mkdir(exist_ok=True)
    work = Path(mkdtemp(dir=scratch, prefix="w29-resume-"))
    code = ("from pathlib import Path; import sys; "
            "from tests.test_w29_regulation_ingest import _resume_verified_rows; "
            "_resume_verified_rows(Path(sys.argv[1]), sys.argv[2])")
    try:
        # Keep native Chroma handles in the child. subprocess.run waits for its
        # exit, including after killing a child that exceeded the timeout.
        child = subprocess.run([sys.executable, "-B", "-c", code, str(work), corruption],
                               cwd=gate.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               encoding="utf-8", errors="replace", timeout=120)
        assert child.returncode == 0, child.stdout
    finally:
        for attempt in range(5):
            try:
                shutil.rmtree(work)
                break
            except OSError as error:
                if getattr(error, "winerror", None) not in (32, 33) or attempt == 4:
                    raise
                time.sleep(0.05 * 2 ** attempt)


def test_native_crash_is_preserved_as_an_execution_receipt(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import scripts.w29_regulation_ingest as ingest

    laws = tmp_path / "laws.jsonl"
    laws.write_bytes((json.dumps(record("fixture", "2025-01-01", "2025-02-01")) + "\n").encode())
    monkeypatch.setattr(ingest, "ROOT", tmp_path)
    monkeypatch.setattr(rag, "ROOT", tmp_path)
    monkeypatch.setattr(ingest, "source", lambda path: {"path": str(path), "sha256": "fixture"})

    def native_crash(*args, stdout, **kwargs):
        stdout.write(b"synthetic native worker failure\n")
        return SimpleNamespace(returncode=3221225477)

    monkeypatch.setattr(ingest.subprocess, "run", native_crash)
    log = tmp_path / "native-build.log"
    with pytest.raises(RuntimeError, match="3221225477"):
        isolated_build(laws, tmp_path / "index", gate.AS_OF, log_path=log)
    assert gate.json_file(log.with_suffix(".json"))["exit_code"] == 3221225477
    assert log.read_bytes() == b"synthetic native worker failure\n"


def test_isolated_worker_writes_a_verified_snapshot():
    scratch = gate.ROOT / ".runtime"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="w29-worker-") as temporary:
        work = Path(temporary)
        laws = work / "laws.jsonl"
        laws.write_bytes((json.dumps(record("worker", "2025-01-01", "2025-02-01")) + "\n").encode())
        log = work / "native-build.log"
        manifest = isolated_build(laws, work / "index", gate.AS_OF, log_path=log)
        assert manifest["indexed_count"] == 1 and manifest["as_of"] == gate.AS_OF
        assert gate.json_file(log.with_suffix(".json"))["exit_code"] == 0
