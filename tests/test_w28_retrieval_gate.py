from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts import w28_retrieval_gate as gate
from src.rag import index as rag


def test_aliases_use_only_explicit_title_and_article_identity(tmp_path):
    path = tmp_path / "aliases.json"
    gate.atomic_json(path, {"version": "test", "entities": {
        "中华人民共和国保险法": ["保险法", "中华人民共和国保险法(2015修正)"]}})
    aliases, info = gate.load_aliases(path)
    same = {"law_title": "中华人民共和国保险法（2015修正）", "article_number": "第17条"}
    subarticle = {**same, "article_number": "第十七条之一"}
    unknown = {**same, "law_title": "中华人民共和国保险法(2009修正)"}
    expected = {"law_title": "保险法", "article_number": "第十七条"}
    assert gate.find_rank(expected, [subarticle, unknown, same], aliases) == 3
    assert info["version"] == "test"
    assert len(info["sha256"]) == 64


def test_conflicting_aliases_fail_closed(tmp_path):
    path = tmp_path / "aliases.json"
    gate.atomic_json(path, {"version": "test", "entities": {"甲": ["别名"], "乙": ["别名"]}})
    with pytest.raises(ValueError, match="别名冲突"):
        gate.load_aliases(path)


def test_case_gold_keeps_offsets_without_archiving_case_text(tmp_path):
    path = tmp_path / "cases.jsonl"
    raw = "争议事实。\n引用《条例》第三条，再引用《关于执行《中华人民共和国行政诉讼法》若干问题的解释》第44条。\n其他段落。"
    source = {"record_id": "case:fixture", "text": raw, "source": {"dataset": "fixture"}}
    path.write_bytes((json.dumps(source, ensure_ascii=False) + "\n").encode())
    rows, queries, titles, inventory = gate.case_gold(path, 1)
    row, = rows
    locator = row["source"]
    assert queries[row["id"]] == raw[locator["start"]:locator["end"]]
    assert raw[locator["citation_start"]:locator["citation_end"]].endswith("第44条")
    assert row["expected"] == [{"law_title": "关于执行《中华人民共和国行政诉讼法》若干问题的解释",
                                "article_number": "第44条"}]
    assert "争议事实" not in json.dumps(rows, ensure_ascii=False)
    assert inventory["ambiguous_occurrences"] == 1
    assert len(titles) == 2


def test_uncovered_pairs_do_not_dilute_recall_and_default_k_is_independent():
    found = {"law_title": "示例法", "article_number": "第二条"}
    missing = {"law_title": "另一示例法", "article_number": "第三条"}
    miss = {"law_title": "示例法", "article_number": "第四条"}
    rows = [gate.expectation(found, ["示例法"], [found], [], {}),
            gate.expectation(missing, [], [found], [], {}),
            gate.expectation(miss, ["示例法"], [], [], {})]
    coverage, recall = gate.summarize([{"expected": rows}])
    assert [row["status"] for row in rows] == ["hit", "not_in_corpus", "miss"]
    assert coverage["expected_articles_missing"] == 1
    assert coverage["coverage_rate"] == 2 / 3
    assert recall["judged_pairs"] == 2
    assert recall["recall_at_3"] == 0.5
    assert recall["production_recall_at_3"] == 0


def test_a_single_regression_fails_even_when_other_metrics_hold():
    result = {
        "coverage": {"coverage_rate": 0.8},
        "recall": {"recall_at_1": 0.1, "recall_at_3": 0.2, "recall_at_5": 0.3,
                   "recall_at_10": 0.4, "mrr": 0.2, "production_recall_at_3": 0.2},
        "self_retrieval": {"self_hit_at_1": 5, "probes": 6},
    }
    identity = {"gold_sha256": "frozen"}
    baseline = {"identity": identity, "metrics": gate.rates(result)}
    observed = deepcopy(result)
    observed["recall"]["mrr"] = 0.199999
    check = gate.compare(observed, baseline, identity, "sha")
    assert not check["passed"]
    assert [key for key, row in check["comparison"].items() if not row["passed"]] == ["mrr"]
    with pytest.raises(ValueError, match="冻结基线"):
        gate.compare(result, baseline, {"gold_sha256": "changed"}, "sha")


def test_missing_snapshot_cannot_trigger_build(monkeypatch, tmp_path):
    monkeypatch.setattr(rag, "_snapshot", lambda *_: (tmp_path / "absent", {}))
    monkeypatch.setattr(rag, "build_index", lambda *_: pytest.fail("must never build"))
    with pytest.raises(FileNotFoundError), gate.read_only_retriever(Path("laws.jsonl"), tmp_path, gate.AS_OF):
        pytest.fail("must not open a retriever")
    assert not list(tmp_path.iterdir())


def test_out_overwrite_is_atomic_and_protects_inputs(tmp_path):
    dest = tmp_path / "checks.json"
    gate.atomic_json(dest, {"previous": True})
    gate.atomic_json(dest, {"current": True})
    assert gate.json_file(dest) == {"current": True}
    assert list(tmp_path.iterdir()) == [dest]
    with pytest.raises(SystemExit) as error:
        gate.main(["--gold", str(dest), "--out", str(dest)])
    assert error.value.code == 2
    assert gate.json_file(dest) == {"current": True}


def test_missing_gold_is_an_input_error_with_a_receipt(tmp_path):
    target = tmp_path / "checks.json"
    assert gate.main(["--gold", str(tmp_path / "missing-gold.json"), "--out", str(target)]) == 2
    assert gate.json_file(target)["status"] == "input_error"
    assert "missing-gold.json" in gate.json_file(target)["reason"]
