"""Run and verify the W4 native-Gradio design-shell prototype, without LLM calls."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.runtime import configure_runtime
configure_runtime()

import gradio as gr
from fastapi import FastAPI
import uvicorn

from src.ui.app import THEME, collaboration_view
from src.ui.layout import SHELL_CSS, design_shell

REVIEW_ID = "b4e4e772-a739-4168-bffc-5c80c01086ac"
SOURCE = ROOT / "data/reviews" / REVIEW_ID / "result.json"
EVIDENCE = ROOT / "docs/reports/evidence/W4/ui-prototype"
BASE = "http://127.0.0.1:17861"


def current_result():
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def input_html(result):
    rule = result.get("rule_result") or {}
    source = rule.get("source") or {}
    return ('<section class="panel"><div class="panel-head"><div><h2>本次审查输入摘要</h2>'
            '<p class="panel-subtitle">读取真实已保存审查；未重新请求模型。</p></div>'
            '<span class="tag">实际结果</span></div><div class="grid-3"><div>'
            '<p class="metric-label">合同标识</p><p class="numeric">'
            + escape(str(rule.get("contract_id", "未提供"))) + '</p></div><div>'
            '<p class="metric-label">来源</p><p>' + escape(str(source.get("dataset", "未提供")))
            + '</p></div><div><p class="metric-label">文件</p><p>'
            + escape(str(result.get("filename", "未提供"))) + '</p></div></div>'
            '<p class="source-note">审查标识：' + escape(str(result.get("review_id", "未提供")))
            + '；来源 result.json SHA256：<span class="numeric">'
            + sha256(SOURCE.read_bytes()).hexdigest() + '</span></p></section>')


def events_html(result):
    events = (result.get("rule_result") or {}).get("events") or []
    return ('<section class="panel"><div class="panel-head"><div><h2>实际运行事件</h2>'
            '<p class="panel-subtitle">按返回数组原顺序展示，不虚构时间轴或并行执行。</p>'
            '</div></div><ul class="event-list">' + "".join('<li>' + escape(str(item))
            + '</li>' for item in events) + '</ul></section>')


def build_collaboration():
    with gr.Blocks(analytics_enabled=False, title="协作审查｜合同合规审查系统", fill_width=True) as blocks:
        with design_shell("collaboration", "Multi-Agent 协作审查",
                          "三个 Specialist 独立展示本次实际状态与返回值；模型建议单独呈现。",
                          available={"dashboard", "collaboration"}):
            summary = gr.HTML(elem_id="prototype-input", elem_classes="od-html")
            with gr.Row(elem_classes="specialist-grid"):
                cards, payloads = [], []
                for key, heading in (("extractor", "条款抽取 Specialist"),
                                     ("compliance", "合规校验 Specialist"),
                                     ("reporter", "报告生成 Specialist")):
                    with gr.Column(scale=1, min_width=0, elem_id="prototype-" + key,
                                   elem_classes="specialist-card"):
                        gr.Markdown("## " + heading)
                        cards.append(gr.Markdown(elem_id="prototype-" + key + "-status"))
                        with gr.Accordion("实际返回 JSON", open=False):
                            payloads.append(gr.JSON(value={}))
            events = gr.HTML(elem_id="prototype-events", elem_classes="od-html")
            with gr.Column(elem_classes="panel"):
                gr.Markdown("## 图后 LLM 独立结果")
                llm = gr.Markdown(elem_id="prototype-llm")
                gr.Markdown("以上为原始已保存结果的真实模型和用量，规则节点未分摊模型 token。")

            def load():
                result = current_result()
                view = collaboration_view(result)
                return (input_html(result), view.extractor, view.compliance, view.reporter,
                        view.extractor_json, view.compliance_json, view.reporter_json,
                        events_html(result), view.llm_summary)

            blocks.load(load, inputs=None, outputs=[summary, *cards, *payloads, events, llm],
                        api_name=False, show_progress="hidden")
    return blocks


def build_home():
    with gr.Blocks(analytics_enabled=False, title="W4 路线原型入口", fill_width=True) as blocks:
        with design_shell("dashboard", "W4 路线原型入口",
                          "本页仅验证两个真实 Gradio URL 的导航，仪表板功能尚未上线。",
                          status="原型验证", available={"dashboard", "collaboration"}):
            gr.HTML('<section class="panel"><h2>04 协作审查版式验证</h2>'
                    '<p>原型只读取已有审查结果，不调用模型、不读静态 data.js。</p>'
                    '<a class="btn btn-primary" href="/collaboration/">打开真实 Gradio 协作审查页</a>'
                    '</section>', elem_classes="od-html")
    return blocks


def serve():
    app = FastAPI(docs_url=None, redoc_url=None)

    @app.get("/api/prototype/result")
    def result():
        return current_result()

    for path, blocks in (("/collaboration", build_collaboration()), ("/", build_home())):
        blocks.queue(default_concurrency_limit=1, max_size=4)
        app = gr.mount_gradio_app(app, blocks, path=path, server_name="127.0.0.1",
                                  server_port=17861, css=SHELL_CSS, theme=THEME,
                                  footer_links=[], show_error=False, enable_monitoring=False,
                                  blocked_paths=[str(ROOT / "data"), str(ROOT / ".venv"),
                                                 str(ROOT / "src")])
    uvicorn.run(app, host="127.0.0.1", port=17861, access_log=False, log_level="info")


async def verify():
    from playwright.async_api import async_playwright
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    results = {"verified_at": datetime.now(timezone.utc).isoformat(), "route": "A candidate, not yet selected",
               "source": str(SOURCE.relative_to(ROOT)), "review_id": REVIEW_ID,
               "source_sha256": sha256(SOURCE.read_bytes()).hexdigest(), "viewports": []}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            headless=True, args=["--disable-background-networking"])
        for width, height in ((1440, 1000), (1280, 900)):
            context = await browser.new_context(viewport={"width": width, "height": height},
                                                device_scale_factor=1)
            page = await context.new_page()
            errors, external = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda request: external.append(request.url)
                    if not request.url.startswith((BASE, "data:", "blob:")) else None)
            response = await page.goto(BASE + "/", wait_until="networkidle")
            home_status = response.status
            await page.get_by_role("link", name="打开真实 Gradio 协作审查页").click()
            await page.wait_for_url(BASE + "/collaboration/")
            try:
                await page.locator("#prototype-input").get_by_text(REVIEW_ID, exact=False).wait_for()
            except Exception:
                await page.screenshot(path=str(EVIDENCE / f"failure-{width}x{height}.png"), full_page=True)
                (EVIDENCE / f"failure-{width}x{height}.json").write_text(json.dumps({
                    "url": page.url, "body": await page.locator("body").inner_text(),
                    "errors": errors, "external_requests": external,
                    "config": await page.evaluate("() => window.gradio_config || null")},
                    ensure_ascii=False, indent=2), encoding="utf-8")
                raise
            await page.get_by_text("实际抽取：", exact=False).wait_for()
            await page.wait_for_timeout(300)
            api = await page.request.get(BASE + "/api/prototype/result")
            api_result = await api.json()
            geometry = await page.evaluate("""() => {
              const rect = selector => {const r=document.querySelector(selector).getBoundingClientRect();
                return {x:r.x,y:r.y,width:r.width,height:r.height,right:r.right,bottom:r.bottom};};
              const cards=['#prototype-extractor','#prototype-compliance','#prototype-reporter'].map(rect);
              return {shell:rect('#od-shell'),sidebar:rect('.sidebar'),topbar:rect('.topbar'),
                page:rect('#od-page'),cards,documentWidth:document.documentElement.scrollWidth,
                viewportWidth:window.innerWidth,iframes:document.querySelectorAll('iframe').length,
                dataJsLoaded:performance.getEntriesByType('resource').some(r=>r.name.includes('/data.js')),
                navigation:[...document.querySelectorAll('.sidebar a')].map(a=>({href:a.getAttribute('href'),text:a.innerText}))};
            }""")
            path = EVIDENCE / f"04-gradio-{width}x{height}.png"
            await page.screenshot(path=str(path), full_page=True)
            body = await page.locator("body").inner_text()
            record = {"viewport": {"width": width, "height": height}, "url": page.url,
                      "home_http_status": home_status, "source_api_http_status": api.status,
                      "source_api_review_id": api_result.get("review_id"), "geometry": geometry,
                      "screenshot": str(path.relative_to(ROOT)), "page_errors": errors,
                      "external_requests": external,
                      "actual_model_present": str(api_result.get("llm_result", {}).get("model")) in body,
                      "actual_total_tokens_present": str(api_result.get("llm_result", {}).get("usage", {}).get("total_tokens")) in body}
            widths = [card["width"] for card in geometry["cards"]]
            record["checks"] = {"real_review_id": api_result.get("review_id") == REVIEW_ID,
                                 "sidebar_224": abs(geometry["sidebar"]["width"] - 224) < 1,
                                 "topbar_76": abs(geometry["topbar"]["height"] - 76) < 1,
                                 "three_equal_cards": max(widths) - min(widths) < 1,
                                 "same_card_row": max(c["y"] for c in geometry["cards"]) - min(c["y"] for c in geometry["cards"]) < 1,
                                 "no_horizontal_overflow": geometry["documentWidth"] <= width,
                                 "no_iframe": geometry["iframes"] == 0,
                                 "no_snapshot": not geometry["dataJsLoaded"],
                                 "no_page_errors": not errors,
                                 "no_external_requests": not external}
            results["viewports"].append(record)
            await context.close()
        await browser.close()
    results["all_checks_passed"] = all(all(v["checks"].values()) and v["actual_model_present"]
                                        and v["actual_total_tokens_present"] for v in results["viewports"])
    (EVIDENCE / "result.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not results["all_checks_passed"]:
        raise SystemExit(1)


async def diagnose():
    from playwright.async_api import async_playwright
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe", headless=True)
        page = await browser.new_page(viewport={"width": 1440, "height": 1000})
        console = []
        page.on("console", lambda message: console.append({"type": message.type, "text": message.text}))
        page.on("pageerror", lambda error: console.append({"type": "pageerror", "text": str(error)}))
        await page.goto(BASE + "/collaboration/", wait_until="networkidle")
        await page.wait_for_timeout(3000)
        await page.screenshot(path=str(EVIDENCE / "diagnostic.png"), full_page=True)
        geometry = await page.evaluate("""() => {const list=[]; let el=document.querySelector('#od-shell');
          while(el) {const r=el.getBoundingClientRect(),c=getComputedStyle(el);list.push({tag:el.tagName,cls:el.className,
           x:r.x,y:r.y,width:r.width,padding:c.padding,margin:c.margin,display:c.display});el=el.parentElement;}
          return {ancestors:list,links:[...document.querySelectorAll('.sidebar a')].slice(0,1).map(a=>({color:getComputedStyle(a).color,
            children:[...a.children].map(c=>({tag:c.tagName,color:getComputedStyle(c).color}))})),
            cards:[...document.querySelectorAll('.specialist-card')].map(c=>({x:c.getBoundingClientRect().x,y:c.getBoundingClientRect().y,width:c.getBoundingClientRect().width,margin:getComputedStyle(c).margin}))};}""")
        data = {"url": page.url, "body": await page.locator("body").inner_text(), "console": console,"geometry":geometry,
                "config": await page.evaluate("() => window.gradio_config || null")}
        (EVIDENCE / "diagnostic.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"url":data["url"], "geometry":geometry, "console":console}, ensure_ascii=False, indent=2))
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("serve", "verify", "diagnose"))
    args = parser.parse_args()
    serve() if args.operation == "serve" else asyncio.run(diagnose() if args.operation == "diagnose" else verify())
