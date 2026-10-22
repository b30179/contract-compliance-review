"""Open Design shell expressed with native Gradio layout components."""
from __future__ import annotations

from contextlib import contextmanager
from html import escape
from pathlib import Path

import gradio as gr

ROOT = Path(__file__).resolve().parents[2]
DESIGN_CSS = (ROOT / "docs/design/components/styles.css").read_text(encoding="utf-8")
NAVIGATION = (
    ("dashboard", "/ui/01-dashboard/", "首页／仪表板"),
    ("upload", "/ui/02-upload/", "合同上传与审阅"),
    ("review", "/ui/03-review/", "实时审查"),
    ("collaboration", "/ui/04-collaboration/", "协作审查"),
    ("report", "/ui/05-report/", "合规报告"),
    ("version-diff", "/ui/06-version-diff/", "版本对比"),
    ("analytics", "/ui/07-analytics/", "数据可视化"),
    ("auth-library", "/ui/08-auth-library/", "资料库"),
    ("obligation", "/ui/09-obligation/", "履约提醒"),
)

# Native Gradio wrappers need their default spacing removed. Design tokens and
# the sidebar/page/card geometry remain those of the delivered HTML design.
SHELL_CSS = DESIGN_CSS + """
.gradio-container { max-width: none !important; padding: 0 !important; margin: 0 !important; background: var(--background); }
.gradio-container .main { padding: 0 !important; }
#od-shell { display: grid !important; grid-template-columns: 224px minmax(0,1fr) !important; gap: 0 !important; width: 100%; align-items: start; }
#od-shell > .od-sidebar-container { position: sticky; top: 0; width: 224px; min-width: 224px; padding: 0 !important; margin: 0 !important; border: 0 !important; background: var(--brand-blue); }
#od-shell > #od-main { min-width: 0 !important; width: 100%; padding: 0 !important; gap: 0 !important; }
#od-shell .html-container, #od-shell .prose { padding: 0 !important; border-radius: 0; }
#od-main > .od-topbar { padding: 0 !important; border: 0 !important; }
#od-page { gap: 24px !important; width: 100%; max-width: 1440px; padding: 32px !important; }
#od-page > .od-heading { padding: 0 !important; border: 0 !important; }
#od-page .page-head { margin-bottom: 0; }
#od-page .panel, #od-page .specialist-card { padding: 24px !important; gap: 12px !important; }
#od-page .specialist-grid { display: grid !important; grid-template-columns: repeat(3,minmax(0,1fr)) !important; gap: 16px !important; align-items: stretch; }
#od-page .specialist-grid > .specialist-card { min-width: 0 !important; width: 100%; }
#od-page .specialist-card .prose, #od-page .panel .prose { font-size: 14px; }
#od-page .specialist-card h2 { font-size: 18px; }
#od-page .specialist-card .block { min-width: 0; }
#od-page .json-box { font-size: 14px; }
#od-page .event-list { margin: 0; }
#od-page .od-html { padding: 0 !important; border: 0 !important; background: transparent !important; }
#od-page .od-html .panel { margin: 0; }
#od-page .od-grid-2 { display: grid !important; grid-template-columns: repeat(2,minmax(0,1fr)) !important; gap: 24px !important; }
#od-page .od-grid-2 > *, #od-page .od-upload-grid > * { min-width: 0 !important; }
#od-page .od-upload-grid { display: grid !important; grid-template-columns: minmax(0,3fr) minmax(320px,2fr) !important; gap: 24px !important; }
#od-page .od-review-grid { display: grid !important; grid-template-columns: minmax(0,7fr) minmax(360px,5fr) !important; gap: 24px !important; }
#od-page .document-scroll { white-space: pre-wrap; }
#od-page .source-note { margin-top: 12px; }
#od-page .panel .panel { padding: 16px !important; }
#od-page .od-native-form { display: grid; gap: 12px; }
#od-page .od-native-form label { color: var(--ink); font-size: 14px; font-weight: 700; }
#od-page .od-native-form input { width: 100%; min-height: 42px; padding: 9px 12px; border: 1px solid var(--line-strong); border-radius: 8px; color: var(--ink); background: white; }
#od-page .od-native-form input[type=hidden] { display: none; }
#od-page .legend { padding: 0; }
#od-page .diff-add { color: var(--risk-low); background: var(--risk-low-soft); }
#od-page .diff-remove { color: var(--risk-high); background: var(--risk-high-soft); text-decoration: line-through; }
#od-page .diff-change { color: var(--risk-medium); background: var(--risk-medium-soft); }
.od-sidebar-container .sidebar { width: 224px; }
.od-sidebar-container .sidebar a { color: white; }
.od-sidebar-container .sidebar .nav-link span { color: white !important; }
.od-sidebar-container .sidebar a[aria-disabled=true] { cursor: default; }
footer { display: none !important; }
@media (max-width: 1360px) { #od-page { padding: 24px !important; } #od-page .od-upload-grid, #od-page .od-review-grid { grid-template-columns: minmax(0,1fr) !important; } }
"""


def sidebar_html(active: str, *, available: set[str] | None = None) -> str:
    links = []
    for index, (key, path, label) in enumerate(NAVIGATION, 1):
        enabled = available is None or key in available
        if available is not None:  # Keep the separately archived two-URL probe reproducible.
            path = "/" if key == "dashboard" else "/collaboration/" if key == "collaboration" else path
        attributes = ' aria-current="page"' if key == active else ""
        if not enabled:
            attributes += ' aria-disabled="true" title="本原型尚未挂载此页面"'
        links.append(f'<li><a class="nav-link" href="{path if enabled else "#"}"{attributes}>'
                     f'<span class="nav-index">{index:02d}</span><span>{label}</span></a></li>')
    return ('<aside class="sidebar" aria-label="主导航"><div class="brand">'
            '<div class="brand-mark" aria-hidden="true">CC</div><div>'
            '<span class="brand-title">合同合规审查</span>'
            '<span class="brand-subtitle">合同审查工作台</span></div></div>'
            '<nav><p class="nav-label">工作台</p><ul class="nav-list">'
            + "".join(links) + '</ul></nav><p class="sidebar-foot">'
            '规则信号与模型建议独立保留，所有结果均需人工复核。</p></aside>')


@contextmanager
def design_shell(active: str, title: str, lead: str, *,
                 status: str = "真实结果", available: set[str] | None = None):
    """Yield the main page container; all interactive children remain Gradio."""
    with gr.Row(elem_id="od-shell"):
        gr.HTML(sidebar_html(active, available=available), elem_classes="od-sidebar-container")
        with gr.Column(scale=1, min_width=0, elem_id="od-main"):
            gr.HTML('<header class="topbar"><span class="breadcrumb">工作台 / '
                    + escape(title) + '</span><div class="topbar-meta">'
                    '<span class="status-pill status-ready">' + escape(status)
                    + '</span></div></header>', elem_classes="od-topbar")
            with gr.Column(elem_id="od-page"):
                gr.HTML('<header class="page-head"><div><p class="eyebrow">结果边界</p>'
                        '<h1>' + escape(title) + '</h1><p class="page-lead">'
                        + escape(lead) + '</p></div></header>', elem_classes="od-heading")
                yield
