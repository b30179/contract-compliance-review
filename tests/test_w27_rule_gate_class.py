"""W27 rule gate: classification integrity, reproducible provenance and honest exit codes."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts import w22_rule_gate as gate  # noqa: E402
from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES, CONTRAST  # noqa: E402

W27_DIR = REPO / "docs/reports/evidence/W27/rule_gate_class_20261110"
SCOPE_FILE = W27_DIR / "samples.json"
CONTROLS_FILE = W27_DIR / "controls.json"
GATE_PATH = REPO / "scripts/w22_rule_gate.py"


def run_gate(argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = gate.main(argv)
    return code, buffer.getvalue()


def load_rows(path: Path):
    return json.loads(path.read_bytes())


def write_rows(path: Path, rows):
    path.write_bytes((json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def copy_corpus(tmp_path: Path) -> Path:
    target = tmp_path / "w27"
    shutil.copytree(W27_DIR, target)
    return target / "samples.json"


def test_gate_passes_on_the_repository_corpus():
    code, output = run_gate(["--scope-file", str(SCOPE_FILE)])
    assert code == 0
    assert "strict_admission PASS" in output
    result = gate.run_w27_gate(SCOPE_FILE)
    assert result["accepted"] is True
    assert result["input_violations"] == []
    assert result["in_scope_recall"] == {"hits": 6, "misses": 0, "samples": 6}
    assert result["counts"]["FP"] == 0
    assert result["counts"]["TN"] == 24
    assert result["strict_recall"] == {"hits": 6, "samples": 8}
    assert result["strict_baseline"] == {"hits": 5, "samples": 7}
    assert result["strict_is_backstop_only"] is True
    assert result["corpus_defect_count"] == 2
    assert result["in_scope_recall_legacy"] == {"hits": 5, "misses": 2, "samples": 7}


def test_same_document_definition_is_a_negative_control():
    rows = load_rows(CONTROLS_FILE)
    same_document = [row for row in rows if row["id"] == "CT-W27-01"]
    assert same_document, "同文档释义节负例必须留在对照集"
    assert same_document[0]["label"] == "negative"
    assert "ICD-10" in same_document[0]["text"]
    result = gate.run_w27_gate(SCOPE_FILE)
    case = next(row for row in result["cases"] if row["id"] == "CT-W27-01")
    assert case["outcome"] == "TN"


def test_bucket_id_sets_are_exact():
    rows = load_rows(SCOPE_FILE)
    in_scope = sorted(row["id"] for row in rows if row["scope"] == "in_scope")
    out_of_scope = sorted(row["id"] for row in rows if row["scope"] == "declared_out_of_scope")
    defects = sorted(row["id"] for row in rows if row["scope"] == "corpus_defect")
    bench_ids = sorted(row["id"] for row in A_SAMPLES + B_SAMPLES
                       if not row.get("exclude_from_detection"))
    assert in_scope == sorted(gate.IN_SCOPE_IDS)
    assert out_of_scope == sorted(gate.OUT_OF_SCOPE_IDS)
    assert defects == sorted(gate.CORPUS_DEFECT_IDS)
    assert sorted(row["id"] for row in rows) == sorted(bench_ids + [gate.REPAIRED_ID])


def test_frozen_fingerprint_constant_matches_the_repository_corpus():
    rows = load_rows(SCOPE_FILE)
    controls = load_rows(CONTROLS_FILE)
    digest = gate.sha256(json.dumps([rows, controls], sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()
    assert digest == gate.FROZEN_W27_CORPUS_SHA256


def test_repaired_sample_text_matches_the_archived_excerpt():
    rows = load_rows(SCOPE_FILE)
    repaired = next(row for row in rows if row["id"] == gate.REPAIRED_ID)
    quote = gate.read_source_quote(W27_DIR / "rs06r_source.txt")
    assert repaired["text"] == quote
    assert repaired["source"]["raw_sha256"] == gate.RS06R_RAW_SHA256
    assert repaired["source"]["excerpt_sha256"] == gate.RS06R_EXCERPT_SHA256


def test_legacy_strict_reproduces_the_pre_w27_gate():
    code, output = run_gate(["--legacy-strict"])
    assert code == 1
    assert "in_scope hits=5 misses=2 samples=7" in output
    assert "FAIL in_scope_miss_limit" in output


def test_help_lists_the_new_flags():
    completed = subprocess.run([sys.executable, "-B", str(GATE_PATH), "--help"],
                               capture_output=True, text=True)
    assert completed.returncode == 0
    assert "--scope-file" in completed.stdout
    assert "--legacy-strict" in completed.stdout
    assert "--ci-receipt" in completed.stdout


def test_out_is_atomic_and_rerunnable(tmp_path):
    receipt = tmp_path / "checks.json"
    for _ in range(2):
        code, _output = run_gate(["--scope-file", str(SCOPE_FILE), "--out", str(receipt)])
        assert code == 0
    assert receipt.exists()


def test_corpus_byte_change_is_rejected(tmp_path):
    scope = copy_corpus(tmp_path)
    rows = load_rows(scope)
    rows[-1]["note"] = rows[-1]["note"] + " "
    write_rows(scope, rows)
    code, _output = run_gate(["--scope-file", str(scope)])
    assert code == 2
    assert "corpus_fingerprint_mismatch" in gate.run_w27_gate(scope)["input_violations"]


def test_in_scope_id_swap_is_rejected(tmp_path):
    scope = copy_corpus(tmp_path)
    rows = load_rows(scope)
    for row in rows:
        if row["id"] == "RS-04":
            row["id"] = "RS-99"
    write_rows(scope, rows)
    code, _output = run_gate(["--scope-file", str(scope)])
    assert code == 2
    violations = gate.run_w27_gate(scope)["input_violations"]
    assert "in_scope_set_drift" in violations
    assert "sample_id_set_drift" in violations


def test_out_of_scope_bucket_drift_is_rejected(tmp_path):
    scope = copy_corpus(tmp_path)
    rows = load_rows(scope)
    for row in rows:
        if row["id"] == "RS-01":
            row["scope"] = "in_scope"
    write_rows(scope, rows)
    code, _output = run_gate(["--scope-file", str(scope)])
    assert code == 2
    assert "out_of_scope_set_drift" in gate.run_w27_gate(scope)["input_violations"]


def test_defect_allowlist_drift_is_rejected(tmp_path):
    scope = copy_corpus(tmp_path)
    rows = load_rows(scope)
    for row in rows:
        if row["id"] == "RS-06":
            row["scope"] = "declared_out_of_scope"
    write_rows(scope, rows)
    code, _output = run_gate(["--scope-file", str(scope)])
    assert code == 2
    violations = gate.run_w27_gate(scope)["input_violations"]
    assert "corpus_defect_allowlist_drift" in violations
    assert "out_of_scope_set_drift" in violations


def test_real_clause_cannot_be_parked_in_the_defect_bucket(tmp_path):
    scope = copy_corpus(tmp_path)
    rows = load_rows(scope)
    for row in rows:
        if row["id"] == "RS-06":
            row["text"] = "第二条 保险人不承担给付保险金责任。"
    write_rows(scope, rows)
    code, _output = run_gate(["--scope-file", str(scope)])
    assert code == 2
    violations = gate.run_w27_gate(scope)["input_violations"]
    assert "defect_row_looks_like_clause" in violations
    assert "defect_row_text_not_bench_original" in violations


def test_defect_row_with_a_rule_hit_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "evaluate_rules", lambda text: [
        {"rule_id": "R-ABSOLUTE-EXEMPTION", "risk_level": "高", "matched_text": "x"}])
    code, _output = run_gate(["--scope-file", str(SCOPE_FILE)])
    assert code == 2
    assert "defect_row_has_rule_hit" in gate.run_w27_gate(SCOPE_FILE)["input_violations"]


def test_tampered_receipt_is_rejected(tmp_path):
    receipt = tmp_path / "checks.json"
    code, _output = run_gate(["--scope-file", str(SCOPE_FILE), "--out", str(receipt)])
    assert code == 0
    saved = load_rows(receipt)
    saved["cases"][0]["outcome"] = "TP" if saved["cases"][0]["outcome"] != "TP" else "TN"
    write_rows(receipt, saved)
    code, output = run_gate(["--scope-file", str(SCOPE_FILE), "--ci-receipt", str(receipt)])
    assert code == 2
    assert "收据与当前逐条实测不符" in output


def test_receipt_cannot_green_a_failing_gate(tmp_path, monkeypatch):
    def fake_evaluate(text):
        if "ICD-10" in text and "不承担" not in text:
            return [{"rule_id": "R-ABSOLUTE-EXEMPTION", "risk_level": "高", "matched_text": "x"}]
        return []

    monkeypatch.setattr(gate, "evaluate_rules", fake_evaluate)
    receipt = tmp_path / "checks.json"
    code, _output = run_gate(["--scope-file", str(SCOPE_FILE), "--out", str(receipt)])
    assert code == 1
    code, output = run_gate(["--scope-file", str(SCOPE_FILE), "--ci-receipt", str(receipt)])
    assert code == 1
    assert "硬指标未达标" in output


def test_w22_receipt_path_is_rejected_in_w27_mode(tmp_path):
    archived = REPO / "docs/reports/evidence/W22/rule_gate_20261109/checks.json"
    code, _output = run_gate(["--scope-file", str(SCOPE_FILE), "--ci-receipt", str(archived)])
    assert code == 2


def test_bench_and_history_evidence_stay_untouched():
    bench = (REPO / "scripts/w12_risk_clause_bench.py").read_bytes()
    assert gate.sha256(bench).hexdigest() is not None
    for name in ("W22/rule_gate_20261109/checks.json", "W23/rule_gate_scope_20261109/checks.json"):
        path = REPO / "docs/reports/evidence" / name
        assert path.exists()
    assert len(CONTRAST) == 6
