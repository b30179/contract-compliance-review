"""W74 交付包运行依赖、统计口径展示与归档文案回归测试（全离线）。"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from scripts import package_release as packager
from src.runtime import ROOT
from src.services.analytics import build_analytics
from src.ui.workspace import chart_html


SCAFFOLD_NAMES = {"AGENTS.md", "PROJECT.md", "TASKS.md", "DECISIONS.md", "口径快照.md"}
REQUIRED_RUNTIME_PATHS = {
    "docs/design/components/styles.css",
    "docs/design/components/fonts/InterVariable.woff2",
    "docs/design/components/fonts/SourceHanSansSC-Regular.otf",
    "docs/design/components/fonts/SourceHanSansSC-Bold.otf",
    "一键启动.cmd",
    "start.bat",
    "env.example",
    "requirements.txt",
    "requirements-ocr.txt",
    "docs/runtime.md",
    "scripts/launch_project.py",
    "scripts/preflight_env.py",
    "scripts/prepare_database.py",
    "scripts/bootstrap.py",
    "scripts/w28_html_report.py",
    "docs/reports/evidence/W29/citation_map_20261110/citation_map.json",
    "docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json",
    "docs/reports/evidence/W36/rule_basis_map.json",
}


def test_release_targets_include_runtime_dependencies_and_exclude_scaffolds():
    """三种交付包均补齐运行启动依赖，同时严格排除协作脚手架文件且控制体积上限。"""
    for target in ("github", "school", "defense"):
        items, _ = packager.collect(target)
        paths = {rel for rel, _ in items}
        names = {Path(rel).name for rel in paths}
        assert not (names & SCAFFOLD_NAMES)
        missing = REQUIRED_RUNTIME_PATHS - paths
        assert not missing, f"{target} missing runtime files: {sorted(missing)}"
        total_mb = sum(size for _, size in items) / (1024 * 1024)
        if target in {"school", "defense"}:
            assert total_mb <= packager.TARGETS[target]["max_mb"]


def test_unpacked_school_package_imports_ui_layout_and_startup_scripts():
    """在独立临时目录按 school 收集清单解包，验证无仓库根下可正常导入界面布局与启动模块。"""
    items, _ = packager.collect("school")
    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w74-school-", dir=runtime_tests) as folder:
        unpacked = Path(folder)
        for rel, _ in items:
            # 跳过超大字体与纯资料附件以保持单测轻量，其余样式与代码完整拷贝
            if rel.endswith(".otf") or rel.startswith("docs/答辩材料/") or rel.startswith("项目文件/"):
                continue
            dst = unpacked / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dst)

        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import src.ui.layout, src.api.workspace, scripts.preflight_env, scripts.launch_project; "
                "assert len(src.ui.layout.SHELL_CSS) > 100",
            ],
            cwd=unpacked,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr + proc.stdout


def test_daily_contracts_chart_html_distinguishes_contracts_and_reviews():
    """同合同两次审查时，每日统计图同时展示去重合同数与对应审查次数。"""
    reviews = [
        {
            "review_id": "rev-1",
            "db_contract_id": "contract-a",
            "status": "success",
            "mode": "rule_based",
            "created_at_utc": "2026-11-27T01:00:00+00:00",
            "rule_result": {"scenario": "采购", "compliance_result": {"findings": []}},
        },
        {
            "review_id": "rev-2",
            "db_contract_id": "contract-a",
            "status": "success",
            "mode": "rule_based",
            "created_at_utc": "2026-11-27T02:00:00+00:00",
            "rule_result": {"scenario": "采购", "compliance_result": {"findings": []}},
        },
    ]
    analytics = build_analytics(reviews)
    daily_chart = next(c for c in analytics["charts"] if c["id"] == "daily_contracts")
    html = chart_html(daily_chart)
    assert "份合同/日" in html
    assert "1 份合同 / 2 次审查" in html


def test_archive_checkbox_explains_existing_notifications_are_retained():
    """软归档确认复选框明确说明已有通知记录保留、仅停止生成新提醒。"""
    source = (ROOT / "src/ui/workspace.py").read_text(encoding="utf-8")
    assert "确认归档。原文件、历史审查与已有通知记录保留，未完成事项停止生成新提醒。" in source
