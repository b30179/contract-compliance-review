"""Admission must not turn known baseline misses into a pass.

2026-11-10（W27 独立审稿 M6/M11）这里有两处**主动的语义变更**，不是把测试改松：

1. 红灯收据不再返回 0。以前「未变更的历史收据」允许以 0 通过，等于红门禁也能放行
   （审稿 M6 说的恒绿入口）；现在只有 accepted=true 才返回 0，历史收据在红状态下返回 1。
2. ``--out`` 改为原子覆盖（tmp + replace）。同一条命令连跑两次不再报「文件已存在」（exit 2），
   而是照常按门禁结论返回退出码、且收据内容逐字节一致（审稿 M11：排他创建导致第二次运行
   必然 exit 2，属于误报而不是防护）。

归档收据的字节与数字都没有改动，改的只是「怎么解释它」。
"""
from scripts.w22_rule_gate import CORPUS, ci_receipt_status, load_json, main


def test_saved_baseline_exposes_actual_failed_admission():
    saved = load_json(CORPUS / "checks.json")
    assert saved["counts"] == {"TP": 5, "FN": 8, "FP": 0, "TN": saved["controls"]}
    assert saved["new_controls"] >= 16
    assert saved["accepted"] is False
    # 红灯收据不得返回 0，否则 CI 会被一个明知失败的门禁放行。
    assert ci_receipt_status(saved, saved)[0] == 1


def test_an_unchanged_failure_cannot_be_used_to_admit_new_rule_source():
    saved = load_json(CORPUS / "checks.json")
    changed = dict(saved, rule_source_sha256="1" * 64)
    assert ci_receipt_status(changed, saved)[0] == 2
    assert ci_receipt_status(changed, changed)[0] == 1


def test_gate_emits_current_evidence_even_when_strict_admission_fails(tmp_path):
    evidence = tmp_path / "observed.json"
    code = main(["--legacy-strict", "--out", str(evidence)])
    assert code == (0 if load_json(evidence)["accepted"] else 1)
    original = evidence.read_bytes()
    # --out 原子覆盖：连跑两次都照常返回门禁结论（不是 2），收据内容逐字节一致。
    assert main(["--legacy-strict", "--out", str(evidence)]) == code
    assert evidence.read_bytes() == original
