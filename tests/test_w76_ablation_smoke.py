"""W76 消融对比脚本烟雾测试（仅离线沙箱执行，不启动浏览器）。"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

from scripts.w76_ablation_and_browser_audit import run_ablation
from src.runtime import ROOT


def test_w76_ablation_smoke_and_sandbox_cleanup():
    parent = (ROOT / ".runtime/tests").resolve()
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w76-smoke-parent-", dir=parent) as smoke_root:
        smoke_dir = Path(smoke_root)
        report = run_ablation(runtime_root=smoke_dir)

        # 确认临时消融沙箱目录已被彻底清理，无残留
        assert list(smoke_dir.iterdir()) == []

    # 确认结果可安全序列化为 JSON
    encoded = json.dumps(report, ensure_ascii=False)
    assert len(encoded) > 0

    assert report["external_requests"] == 0
    assert report["provider_response_calls"] == 0
    assert report["official_db_access"] == 0

    seq = report["sequential"]
    multi = report["multi_specialist"]
    assert seq["orchestration"] == "sequential"
    assert multi["orchestration"] == "multi_specialist"
    assert seq["elapsed_seconds"] > 0
    assert multi["elapsed_seconds"] > 0
    assert seq["event_count"] >= 6
    assert multi["event_count"] > seq["event_count"]
    assert seq["parallel_branches"] == []
    assert multi["parallel_branches"] == ["clause_extractor", "scenario_router", "completeness_auditor"]

    coverage = report["coverage_comparison"]
    baseline = coverage["baseline_rules_only"]
    full = coverage["multi_specialist_full"]
    delta = coverage["delta"]

    assert baseline["rule_hit_count"] >= 5
    assert set(baseline["matched_rule_ids"]) == {
        "R-OLD-CONTRACT-LAW",
        "R-ABSOLUTE-EXEMPTION",
        "R-UNILATERAL-DISCRETION",
        "R-DAILY-PENALTY",
        "R-TEMPLATE-BLANK",
    }
    assert full["completeness_missing_count"] >= 1
    assert full["stance_high_priority_count"] >= 1
    assert full["asymmetry_alert_count"] >= 1
    assert full["custom_rules"]["status"] in {"available", "unavailable", "available_no_default_evaluator"}
    assert full["critic_auditor"]["status"] in {"available", "unavailable", "available_no_default_auditor"}
    assert delta["incremental_signals"] > 0
    assert delta["dimension_increment"] >= 2
