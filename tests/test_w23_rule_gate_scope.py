"""Scoped admission uses the frozen W12 text and all W22 controls.

2026-11-10（W27 独立审稿）本文件的语义变更两处，均为主动变更：

1. 凡是走 ``gate.main`` 复现**旧口径**（W23 分域门禁）的用例，一律加 ``--legacy-strict``。
   W27 之后默认口径是 W27 语料（语料已修复、加了一条真条款样本），默认跑出来的不再是
   旧口径，断言里的 in_scope 条数与 open_gaps 自然对不上。
2. 收据校验的退出码：红灯收据不再返回 0（旧语义是「未变更历史收据的保管」），
   现在返回 1；CI 实际使用的 W27 收据路径见 tests/test_w27_rule_gate_class.py。

归档的 W22/W23 收据与证据字节没有被改动。
"""
from scripts import w22_rule_gate as gate


def _simulate_hits(monkeypatch, texts):
    def evaluate(text):
        return [{"rule_id": "R-ABSOLUTE-EXEMPTION"}] if text in texts else []

    monkeypatch.setattr(gate, "evaluate_rules", evaluate)


def test_scope_copy_only_adds_scope_and_reason():
    samples, _ = gate.load_corpus()
    original = gate.load_json(gate.CORPUS / "samples.json")
    assert [{key: value for key, value in row.items() if key not in {"scope", "scope_reason"}}
            for row in samples] == original
    assert all(row["scope_reason"].strip() for row in samples)
    assert {row["id"] for row in samples if row["scope"] == gate.IN_SCOPE} == {
        "RS-03", "RS-04", "RS-06", "RS-07", "RS-09", "RS-10", "RS-12",
    }
    assert {row["id"] for row in samples if row["scope"] == gate.OUT_OF_SCOPE} == {
        "RS-01", "RS-02", "RS-11", "RS-13", "RS-14", "RS-15",
    }
    assert all(row["id"] != "RS-08" for row in samples)


def test_out_of_scope_misses_do_not_fail_strict_admission(monkeypatch, tmp_path):
    samples, _ = gate.load_corpus()
    _simulate_hits(monkeypatch, {row["text"] for row in samples if row["scope"] == gate.IN_SCOPE})
    out = tmp_path / "strict.json"
    assert gate.main(["--legacy-strict", "--out", str(out)]) == 0
    result = gate.load_json(out)
    assert result["accepted"]
    assert result["in_scope_recall"] == {"hits": 7, "misses": 0, "samples": 7}
    assert len(result["out_of_scope_misses"]) == 6
    assert result["open_gaps"] == []


def test_one_in_scope_miss_fails_even_when_all_other_positives_hit(monkeypatch, tmp_path):
    samples, _ = gate.load_corpus()
    _simulate_hits(monkeypatch, {row["text"] for row in samples if row["id"] != "RS-06"})
    out = tmp_path / "strict.json"
    assert gate.main(["--legacy-strict", "--out", str(out)]) == 1
    result = gate.load_json(out)
    assert result["open_gaps"] == ["RS-06"]
    assert result["out_of_scope_misses"] == []
    assert result["violations"] == ["in_scope_miss_limit"]


def test_control_false_positive_fails_even_with_full_in_scope_recall(monkeypatch, tmp_path):
    samples, controls = gate.load_corpus()
    hits = {row["text"] for row in samples if row["scope"] == gate.IN_SCOPE}
    hits.add(controls[-1]["text"])
    _simulate_hits(monkeypatch, hits)
    out = tmp_path / "strict.json"
    assert gate.main(["--legacy-strict", "--out", str(out)]) == 1
    result = gate.load_json(out)
    assert result["counts"]["FP"] == 1
    assert result["open_gaps"] == []
    assert result["violations"] == ["false_positive_limit"]


def test_current_scoped_receipt_records_two_gaps_and_all_controls():
    result = gate.run_gate()
    archived = gate.load_json(gate.SCOPE_CORPUS / "checks.json")
    assert dict(result, rule_source_sha256=archived["rule_source_sha256"]) == archived
    assert result["scope_counts"] == {gate.IN_SCOPE: 7, gate.OUT_OF_SCOPE: 6}
    assert result["in_scope_recall"] == {"hits": 5, "misses": 2, "samples": 7}
    assert result["open_gaps"] == ["RS-06", "RS-10"]
    assert result["counts"]["FP"] == 0
    assert result["controls"] == 23
    assert result["new_controls"] == 17
    assert result["violations"] == ["in_scope_miss_limit"]


def test_report_opens_with_scope_and_sample_limit():
    report = (gate.SCOPE_CORPUS / "report.md").read_text(encoding="utf-8")
    assert report.startswith(
        "本门禁的硬指标只覆盖开题报告承诺的五类检查项；超范围的 6 条认定样本本期被显式记为未覆盖，"
        "不作通过/失败判定。控制集按章节选取，样本有限，结论不作一般化推断。"
    )
    assert "本轮唯一未闭合项：RS-06、RS-10 两处范围内召回缺口，规格见任务 B" in report


def test_archived_ci_path_verifies_scoped_receipt_but_does_not_admit_it(monkeypatch, capsys):
    archived = gate.load_json(gate.SCOPE_CORPUS / "checks.json")
    monkeypatch.setattr(gate, "run_gate", lambda: archived)
    # 收据与实测一致，但门禁是红的 ⇒ 退出码 1，不再是 0（审稿 M6：恒绿入口）。
    assert gate.main(["--legacy-strict", "--ci-receipt", str(gate.CORPUS / "checks.json")]) == 1
    output = capsys.readouterr().out
    assert "strict_admission FAIL in_scope_miss_limit" in output
    assert "硬指标未达标" in output


def test_scoped_receipt_cannot_admit_changed_rule_source_with_open_gaps():
    result = gate.load_json(gate.SCOPE_CORPUS / "checks.json")
    changed = dict(result, rule_source_sha256="1" * 64)
    assert gate.ci_receipt_status(changed, result)[0] == 2
    assert gate.ci_receipt_status(changed, changed)[0] == 1
