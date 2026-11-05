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
    ("human-review", "/ui/10-human-review/", "人工复核"),
)

# Native Gradio wrappers need their default spacing removed. Design tokens and
# the sidebar/page/card geometry remain those of the delivered HTML design.
SHELL_CSS = DESIGN_CSS.replace('url("fonts/', 'url("/assets/design/fonts/') + """
.gradio-container { max-width: none !important; padding: 0 !important; margin: 0 !important; background: var(--background); }
.gradio-container .main { padding: 0 !important; }
#od-shell { display: grid !important; grid-template-columns: 208px minmax(0,1fr) !important; gap: 0 !important; width: 100%; align-items: start; }
#od-shell > .od-sidebar-container { position: sticky; top: 0; width: 208px; min-width: 208px; padding: 0 !important; margin: 0 !important; border: 0 !important; border-right: 1px solid var(--line) !important; background: var(--surface); }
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
#od-page .od-upload-grid, #od-page .od-review-grid { display: grid !important; grid-template-columns: minmax(0,1fr) 300px !important; gap: 24px !important; }
#od-page .od-upload-grid > *, #od-page .od-review-grid > * { min-width: 0 !important; width: 100% !important; }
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
.gradio-container, #od-shell { font-family: var(--font-body) !important; font-size: 16px; }
#od-page h1 { font-size: 28px; } #od-page h2 { font-size: 18px; }
#od-page label { font-size: 14px !important; }
#od-page button.primary { background: var(--brand-blue) !important; border-color: var(--brand-blue) !important; color: var(--surface) !important; }
#od-page button.primary:hover { background: var(--brand-blue-strong) !important; }
#od-page button.stop { background: var(--risk-high) !important; border-color: var(--risk-high) !important; color: var(--surface) !important; }
#od-page .numeric, #od-page code, #od-page pre { font-feature-settings: "tnum"; font-variant-numeric: tabular-nums; }
.od-sidebar-container .sidebar { width: 208px; color: var(--body); background: var(--surface); }
.od-sidebar-container .brand { border-color: var(--line); }
.od-sidebar-container .brand-mark, .od-sidebar-container .brand-title { color: var(--ink); border-color: var(--line); }
.od-sidebar-container .brand-subtitle, .od-sidebar-container .nav-label { color: var(--muted); }
.od-sidebar-container .nav-list { margin: 0 0 12px; padding: 8px 0; }
.od-sidebar-container .nav-link { min-height: 44px; grid-template-columns: 20px minmax(0,1fr); border-radius: 8px; color: var(--body); }
.od-sidebar-container .nav-link:hover { color: var(--ink); background: var(--surface-subtle); }
.od-sidebar-container .nav-link[aria-current="page"] { color: var(--brand-blue); border-left-color: var(--brand-blue); background: var(--brand-blue-soft); }
.od-sidebar-container .sidebar-foot { color: var(--muted); border-color: var(--line); }
.od-sidebar-container .sidebar :focus-visible { outline: 3px solid var(--brand-blue) !important; outline-offset: 3px; }
.od-sidebar-container .sidebar a[aria-disabled=true] { cursor: default; }
footer { display: none !important; }
@media (max-width: 1360px) { #od-page { padding: 24px !important; } }
"""

NAVIGATION_GROUPS = (
    ("工作台", ("dashboard", "upload", "auth-library")),
    ("审查与证据", ("review", "collaboration", "report", "version-diff")),
    ("分析与履约", ("analytics", "obligation")),
    ("评测复核", ("human-review",)),
)
ICONS = {
    "human-review": '<path d="M4 3h16v18H4ZM8 9l2 2 5-5M8 16h8"/>',
    "dashboard": '<path d="m3 10 9-7 9 7v10H3Z"/><path d="M9 20v-7h6v7"/>',
    "upload": '<path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/>',
    "auth-library": '<path d="M3 6h7l2 3h9v11H3Z"/>',
    "review": '<path d="M14 3H4v18h12V7Z"/><path d="M14 3v4h4M7 10h4M7 14h3"/><circle cx="16" cy="14" r="4"/><path d="m19 17 3 3"/>',
    "collaboration": '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="15" y="15" width="6" height="6" rx="1"/><path d="M9 6h9v9M6 9v9h9"/>',
    "report": '<path d="M14 3H4v18h16V9Z"/><path d="M14 3v6h6M8 13h8M8 17h8"/>',
    "version-diff": '<path d="M9 3H3v14h6M15 7h6v14h-6M8 9h8m-3-3 3 3-3 3M16 16H8m3-3-3 3 3 3"/>',
    "analytics": '<path d="M3 3v18h18M7 17v-5m5 5V8m5 9V5"/>',
    "obligation": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 11h18m-14 5h4m3 0h3"/>',
}


def register_font_assets(app):
    """Expose three public design font files only; private Gradio caches stay blocked."""
    from fastapi.responses import FileResponse, JSONResponse
    directory = (ROOT / "docs/design/components/fonts").resolve()
    names = {"InterVariable.woff2": "font/woff2", "SourceHanSansSC-Regular.otf": "font/otf",
             "SourceHanSansSC-Bold.otf": "font/otf"}

    @app.get("/assets/design/fonts/{filename}", include_in_schema=False)
    def font_asset(filename: str):
        if filename not in names:
            return JSONResponse({"detail": "Unknown public font asset"}, status_code=404)
        path = (directory / filename).resolve()
        if path.parent != directory or not path.is_file():
            return JSONResponse({"detail": "Public font asset unavailable"}, status_code=404)
        return FileResponse(path, media_type=names[filename], headers={
            "Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"})


def sidebar_html(active: str, *, available: set[str] | None = None) -> str:
    groups = []
    entries = {key: (path, label) for key, path, label in NAVIGATION}
    for heading, keys in NAVIGATION_GROUPS:
        links = []
        for key in keys:
            path, label = entries[key]
            enabled = available is None or key in available
            if available is not None:  # Preserve the archived two-URL probe.
                path = "/" if key == "dashboard" else "/collaboration/" if key == "collaboration" else path
            attributes = ' aria-current="page"' if key == active else ""
            if not enabled:
                attributes += ' aria-disabled="true" title="本原型尚未挂载此页面"'
            icon = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[key] + '</svg>'
            links.append(f'<li><a class="nav-link" href="{path if enabled else "#"}"{attributes}>' + icon + f'<span>{label}</span></a></li>')
        groups.append('<p class="nav-label">' + heading + '</p><ul class="nav-list">' + "".join(links) + '</ul>')
    return ('<aside class="sidebar" aria-label="主导航"><div class="brand">'
            '<div class="brand-mark" aria-hidden="true">CC</div><div>'
            '<span class="brand-title">合同合规审查</span>'
            '<span class="brand-subtitle">合同审查工作台</span></div></div>'
            '<nav>' + "".join(groups) + '</nav><p class="sidebar-foot">'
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
