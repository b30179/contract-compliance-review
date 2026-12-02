"""W98 切页 SSE 中止修复、7 处次级云按钮二次确认及 GitHub 交付包体积收敛验证（全离线）。"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import gradio as gr
import pytest

from scripts import package_release as packager
from src.runtime import ROOT
from src.ui.batch_review import PACKAGE_HTML, PACKAGE_JS
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w4_readiness_ui import FixtureFacade


def test_all_page_load_callbacks_disable_sse_queue():
    """全站所有工作台页面及子页的 page.load 回调均设置 queue=False，避免快速切页中止 SSE 报错。"""
    pages = build_workspace(FixtureFacade())
    non_queued = []
    for path, page in pages.items():
        for dep in page.fns.values():
            targets = getattr(dep, "targets", [])
            if any(t[1] == "load" for t in targets) and getattr(dep, "queue", None) is not False:
                non_queued.append((path, getattr(dep.fn, "__name__", repr(dep.fn)), getattr(dep, "queue", None)))
    assert non_queued == [], f"存在未设置 queue=False 的 page.load 回调: {non_queued}"

    # 人工复核子页中 selected.change 也关闭 queue，防止 update_queue 首屏更新触发 SSE
    hr_src = (ROOT / "src/ui/human_review.py").read_text(encoding="utf-8")
    assert "page.load(load_record,selected,outputs,queue=False,api_name=False)" in hr_src
    assert "page.load(update_queue,queue_inputs,queue_outputs,queue=False,api_name=False)" in hr_src
    assert "selected.change(load_record,selected,outputs,queue=False,api_name=False)" in hr_src


def test_secondary_cloud_buttons_require_explicit_confirmation():
    """6 处 Gradio 次级云按钮在未勾选确认前拒绝触发任何 facade 调用，勾选后正常放行；第 7 处批量控件含前端勾选门禁。"""

    class _TrackingFacade(FixtureFacade):
        def __init__(self):
            super().__init__()
            self.tracked: list[str] = []

        def ask_review_question(self, request, review_id, question, **kwargs):
            self.tracked.append("qa")
            return {"status": "success", "question": question, "answer": "ok", "html": "<p>ok</p>"}

        def draft_missing_clauses(self, request, review_id, **kwargs):
            self.tracked.append("draft")
            return {"status": "success", "drafted_clauses": [], "html": "<p>ok</p>"}

        def generate_negotiation_letter(self, request, review_id, **kwargs):
            self.tracked.append("neg")
            return {"status": "success", "html": "<p>ok</p>", "full_email_text": "dear"}

        def analyze_comparison_llm(self, request, **kwargs):
            self.tracked.append("diff")
            return {"status": "success", "summary": "ok"}

        def generate_executive_brief(self, request):
            self.tracked.append("brief")
            return {"status": "success", "html": "<p>ok</p>"}

        def extract_contract_obligations_llm(self, request, contract_id):
            self.tracked.append("obligation")
            return {"review_id": "rev-1", "contract_id": contract_id, "items": [], "html": "<p>ok</p>"}

    facade = _TrackingFacade()
    pages = build_workspace(facade)
    request = SimpleNamespace(query_params={})

    expected_confirm_ids = {
        "report": {"qa-cloud-confirm", "draft-cloud-confirm", "neg-cloud-confirm"},
        "version-diff": {"diff-llm-cloud-confirm"},
        "analytics": {"analytics-brief-cloud-confirm"},
        "obligation": {"obligation-llm-cloud-confirm"},
    }
    for key, ids in expected_confirm_ids.items():
        page = pages[PAGE_PATHS[key]]
        comp_ids = {
            c["props"].get("elem_id")
            for c in page.config["components"]
            if isinstance(c.get("props"), dict)
        }
        assert ids.issubset(comp_ids), f"{key} 缺少确认复选框 elem_id: {ids - comp_ids}"

    def _fn(page_key: str, fn_name: str):
        page = pages[PAGE_PATHS[page_key]]
        return next(dep.fn for dep in page.fns.values() if getattr(dep.fn, "__name__", "") == fn_name)

    cases = [
        ("report", "run_qa_turn", ("rev-1", "__all__", "neutral", "违约责任怎么改？", [], request)),
        ("report", "run_draft_missing", ("rev-1", ["违约责任"], "neutral", request)),
        ("report", "run_generate_negotiation_letter", ("rev-1", "neutral", "balanced", "", [], [], request)),
        ("version-diff", "run_diff_llm", ("rev-a", "rev-b", None, None, "neutral", request)),
        ("analytics", "generate_brief_ui", (request,)),
        ("obligation", "run_obligation_llm", ("contract-1", request)),
    ]

    for page_key, fn_name, args in cases:
        cb = _fn(page_key, fn_name)
        with pytest.raises(gr.Error, match="确认本次发送范围"):
            cb(*args)
        with pytest.raises(gr.Error, match="确认本次发送范围"):
            cb(*args, confirmed_cloud=False)

    assert facade.tracked == [], f"未勾选确认前不应该产生任何云端调用: {facade.tracked}"

    for page_key, fn_name, args in cases:
        cb = _fn(page_key, fn_name)
        cb(*args, confirmed_cloud=True)

    assert facade.tracked == ["qa", "draft", "neg", "diff", "brief", "obligation"]

    # 批量跨文档冲突深审控件也具备显式确认复选框、未勾选拦截与自动复位逻辑
    assert "data-batch-conflict-confirm" in PACKAGE_HTML
    assert "conflictConfirm" in PACKAGE_JS
    assert "请先勾选确认本次发送范围" in PACKAGE_JS
    assert "conflictConfirm.checked = false" in PACKAGE_JS


def test_github_release_package_converges_under_500mb_without_breaking_runtime_or_tests():
    """github 交付包体积收敛至 <= 500 MB，且保留 W34 回归脚本与全部运行时依赖、无脚手架泄漏。"""
    items, _ = packager.collect("github")
    paths = {rel for rel, _ in items}
    names = {Path(rel).name for rel in paths}

    assert not (names & {"AGENTS.md", "PROJECT.md", "TASKS.md", "DECISIONS.md", "口径快照.md"})
    assert "docs/reports/evidence/W34/verification.py" in paths
    assert "docs/reports/evidence/W29/citation_map_20261110/citation_map.json" in paths
    assert "docs/reports/evidence/W36/rule_basis_map.json" in paths
    assert not any(p.startswith("docs/reports/evidence/W34b/") for p in paths)
    assert not any(p.startswith("docs/reports/evidence/W34c/") for p in paths)
    assert not any(p.startswith("docs/reports/evidence/W35/") for p in paths)
    assert "docs/reports/evidence/W34/selection.json" not in paths

    total_mb = sum(size for _, size in items) / (1024 * 1024)
    assert total_mb <= packager.TARGETS["github"]["max_mb"], f"github 仍超出上限: {total_mb:.1f} MB"
    oversized = [(rel, sz) for rel, sz in items if sz > 100 * 1024 * 1024]
    assert oversized == [], f"存在超 GitHub 单文件 100MB 限制文件: {oversized}"
