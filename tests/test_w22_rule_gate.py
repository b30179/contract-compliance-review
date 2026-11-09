"""Admission must not turn known baseline misses into a pass."""
from scripts.w22_rule_gate import CORPUS, ci_receipt_status, load_json, main


def test_saved_baseline_exposes_actual_failed_admission():
    saved = load_json(CORPUS / "checks.json")
    assert saved["counts"] == {"TP": 5, "FN": 8, "FP": 0, "TN": saved["controls"]}
    assert saved["new_controls"] >= 16
    assert saved["accepted"] is False
    assert ci_receipt_status(saved, saved)[0] == 0  # custody of unchanged baseline only


def test_an_unchanged_failure_cannot_be_used_to_admit_new_rule_source():
    saved = load_json(CORPUS / "checks.json")
    changed = dict(saved, rule_source_sha256="1" * 64)
    assert ci_receipt_status(changed, saved)[0] == 2
    assert ci_receipt_status(changed, changed)[0] == 1


def test_gate_emits_current_evidence_even_when_strict_admission_fails(tmp_path):
    evidence = tmp_path / "observed.json"
    code = main(["--out", str(evidence)])
    assert code == (0 if load_json(evidence)["accepted"] else 1)
    original = evidence.read_bytes()
    assert main(["--out", str(evidence)]) == 2
    assert evidence.read_bytes() == original
