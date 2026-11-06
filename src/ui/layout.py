"""Open Design shell expressed with native Gradio layout components."""
from __future__ import annotations

from contextlib import contextmanager
from html import escape
from pathlib import Path

import gradio as gr

ROOT = Path(__file__).resolve().parents[2]
DESIGN_CSS = (ROOT / "docs/design/components/styles.css").read_text(encoding="utf-8")
NAVIGATION = (
    ("dashboard", "/ui/01-dashboard/", "工作台总览"),
    ("upload", "/ui/02-upload/", "上传审查"),
    ("review", "/ui/03-review/", "审查原文"),
    ("collaboration", "/ui/04-collaboration/", "协作审查"),
    ("report", "/ui/05-report/", "合规报告"),
    ("version-diff", "/ui/06-version-diff/", "版本对比"),
    ("analytics", "/ui/07-analytics/", "审查统计"),
    ("auth-library", "/ui/08-auth-library/", "合同资料库"),
    ("obligation", "/ui/09-obligation/", "履约提醒"),
    ("human-review", "/ui/10-human-review/", "人工复核"),
)

# Keep the archived prototype styles intact. The live overrides are scoped to
# the native Gradio shell and use the same locally served fonts and palette.
SHELL_CSS = (DESIGN_CSS.replace('url("fonts/', 'url("/assets/design/fonts/')
             + "\n" + Path(__file__).with_name("workbench.css").read_text(encoding="utf-8"))

NAVIGATION_GROUPS = (
    ("工作台", ("dashboard", "upload")),
    ("审查与证据", ("review", "report", "collaboration", "version-diff")),
    ("合同管理", ("auth-library", "obligation", "analytics")),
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
    return ('<a class="od-skip-link" href="#workspace-heading">跳到页面内容</a>'
            '<aside class="sidebar" aria-label="工作台侧栏"><div class="brand">'
            '<div class="brand-mark" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" '
            'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M12 3 4.5 6v5.5c0 4.5 3 7.7 7.5 9.5 4.5-1.8 7.5-5 7.5-9.5V6zM8.8 11.7l2.2 2.2 4.3-4.4"/>'
            '</svg></div><div>'
            '<span class="brand-title">合同合规审查</span>'
            '<span class="brand-subtitle">审查与履约</span></div></div>'
            '<nav aria-label="主导航">' + "".join(groups) + '</nav><p class="sidebar-foot">'
            '审查结果需人工复核。</p></aside>')


@contextmanager
def design_shell(active: str, title: str, lead: str, *,
                 status: str | None = None, available: set[str] | None = None,
                 actions: tuple[tuple[str, str], ...] = ()):
    """Yield the main page container; all interactive children remain Gradio."""
    section = next(heading for heading, keys in NAVIGATION_GROUPS if active in keys)
    entries = {key: (path, label) for key, path, label in NAVIGATION}
    links = []
    for index, (key, label) in enumerate(actions):
        if available is None or key in available:
            variant = "primary" if index == 0 else "secondary"
            links.append(f'<a class="btn btn-{variant}" href="{entries[key][0]}">{escape(label)}</a>')
    page_actions = '<div class="od-actions">' + "".join(links) + '</div>' if links else ""
    topbar_extra = '<span class="tag">' + escape(status) + '</span>' if status else ""
    if active not in {"dashboard", "upload"} and available is None:
        topbar_extra += f'<a class="btn btn-quiet" href="{entries["upload"][0]}">新建审查</a>'
    with gr.Row(elem_id="od-shell"):
        gr.HTML(sidebar_html(active, available=available), elem_classes="od-sidebar-container")
        with gr.Column(scale=1, min_width=0, elem_id="od-main"):
            gr.HTML('<header class="topbar"><nav class="breadcrumb" aria-label="当前位置">'
                    + '<span>' + escape(section) + '</span><span aria-hidden="true">/</span>'
                    + '<strong aria-current="page">' + escape(entries[active][1]) + '</strong></nav>'
                    + '<div class="topbar-meta">' + topbar_extra + '</div></header>', elem_classes="od-topbar")
            with gr.Column(elem_id="od-page"):
                gr.HTML('<header class="page-head"><div><h1 id="workspace-heading" tabindex="-1">'
                        + escape(title) + '</h1><p class="page-lead">' + escape(lead)
                        + '</p></div>' + page_actions + '</header>', elem_classes="od-heading")
                yield
