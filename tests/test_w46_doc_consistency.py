import json

from scripts import w46_doc_consistency as gate


def repository(tmp_path, readme):
    repo = tmp_path / "project"
    evidence = repo / gate.EVIDENCE / "W45"
    evidence.mkdir(parents=True)
    (repo / "README.md").write_bytes(readme.encode("utf-8"))
    (evidence / "checks.json").write_text(json.dumps({
        "gates": {
            "G1": {"combined": {"passed": 1436, "subtests": 268}, "bare": {"passed": 1418, "subtests": 268}},
            "G2": {"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2},
        },
    }), encoding="utf-8")
    return repo


def test_archival_reports_and_explicit_historical_claims_are_exempt(tmp_path):
    repo = repository(tmp_path, "历史口径 1,100 passed，200 subtests。\n")
    old = repo / "docs/reports/W40_report.md"
    old.write_text("组合回归 1,101 passed。\n", encoding="utf-8")
    appendix = repo / "docs/appendix/历史.md"
    appendix.parent.mkdir()
    appendix.write_text("| W37/direction_human_eval.json | human_reviewed=0 |\n", encoding="utf-8")
    result = gate.scan(repo)
    assert result["archive_exempt"] == 4
    assert result["mismatch"] == 0
    assert {row["document"] for row in result["comparisons"]} == {
        "README.md", "docs/reports/W40_report.md", "docs/appendix/历史.md",
    }


def test_current_mismatch_causes_strict_exit_with_both_values_and_receipt(tmp_path):
    repo = repository(tmp_path, "当前组合回归 1,413 passed，268 subtests。\n数字门禁 43/41/0/2。\n")
    out = tmp_path / "gate"
    assert gate.main(["--repo", str(repo), "--out-dir", str(out), "--strict"]) == 1
    result = json.loads((out / "doc_consistency.json").read_bytes())
    mismatch = [row for row in result["comparisons"] if row["status"] == "mismatch"]
    assert result["match"] == 5
    assert [(row["document"], row["line"], row["document_value"], row["authority_value"]) for row in mismatch] == [
        ("README.md", 1, "1,413", 1436),
    ]
    assert (repo / mismatch[0]["source_receipt"]).is_file()


def test_unparsed_is_not_a_mismatch_and_missing_references_are_listed(tmp_path):
    repo = repository(tmp_path, "现役组合回归的 subtests 待验。\nMRR 无检索快照说明。\n")
    result = gate.scan(repo)
    assert (result["unparsed"], result["mismatch"]) == (2, 0)
    assert {"pytest.combined.passed", "numbers.matches"} <= {row["metric"] for row in result["missing_reference"]}
    assert gate.main(["--repo", str(repo), "--out-dir", str(tmp_path / "out"), "--strict"]) == 0


def test_cli_keeps_source_documents_byte_identical(tmp_path):
    repo = repository(tmp_path, "\ufeff组合回归 1，436 passed，268 subtests。\r\n")
    extra = repo / "docs/appendix/数据.md"
    extra.parent.mkdir()
    extra.write_bytes("数字门禁 43/41/0/2。\r\n".encode())
    originals = {p: p.read_bytes() for p in (repo / "README.md", extra)}
    assert gate.main(["--repo", str(repo), "--out-dir", str(tmp_path / "gate"), "--json"]) == 0
    assert all(path.read_bytes() == data for path, data in originals.items())


def test_retrieval_table_checks_snapshot_and_common_denominator(tmp_path):
    repo = repository(tmp_path, (
        "| 模式/集合 | 共同在库期望对 | default hit@3 / MRR | r5 hit@3 / MRR |\n"
        "| --- | --- | --- | --- |\n"
        "| lexical/gold | 4 | 2 / 50.00％ | 2 / 0.75 |\n"
    ))
    source = repo / gate.EVIDENCE / "W40/corpus_alignment.json"
    source.parent.mkdir()
    source.write_text(json.dumps({"retrieval_comparisons": {"lexical": {"gold": {
        "default": {"recall": {"hit_at_3": 3, "mrr": 0.9}},
        "r5": {"recall": {"hit_at_3": 4, "mrr": 0.9}},
        "common_denominator_default": {"hit_at_3": 2, "mrr": 0.5},
        "common_denominator_r5": {"hit_at_3": 2, "mrr": 0.75},
    }}}}), encoding="utf-8")
    result = gate.scan(repo)
    assert result["match"] == 4 and result["mismatch"] == 0
    assert {row["metric"].split(".")[-2] for row in result["comparisons"]} == {"common"}
