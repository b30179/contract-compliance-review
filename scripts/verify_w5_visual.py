"""Read-only W5 product screenshots and measured layout/font/accessibility probe."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:17865"
OUT = ROOT / "docs/reports/evidence/W5/ui-visual"
ROUTES = ("01-dashboard", "02-upload", "03-review", "04-collaboration", "05-report",
          "06-version-diff", "07-analytics", "08-auth-library", "09-obligation")
READY = dict(zip(ROUTES, ('#dashboard-metrics', '#upload-identity', '#review-document',
                         '#workspace-specialist-extractor', '#workspace-report-summary',
                         '#version-diff-index-readiness', '#analytics-chart-1', '#library-rows', '#obligation-rows')))

MEASURE = """() => {
 const shell=document.querySelector('#od-shell'), side=document.querySelector('.sidebar');
 const rgb=s=>s.match(/[\\d.]+/g)?.slice(0,3).map(Number);
 const lum=c=>c.map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4}).reduce((a,x,i)=>a+x*[.2126,.7152,.0722][i],0);
 const contrasts=[];
 for(const el of document.querySelectorAll('.brand-title,.brand-subtitle,.nav-label,.sidebar-foot,.nav-link,#od-page .page-lead,#od-page h1,#od-page h2,#od-page .source-note,#od-page label,#od-page button:not(:disabled)')){
  if(!el.getClientRects().length||!el.textContent.trim())continue;
  let cur=el,bg;while(cur){let c=getComputedStyle(cur).backgroundColor;if(c!=='rgba(0, 0, 0, 0)'&&c!=='transparent'){bg=c;break}cur=cur.parentElement;}
  const s=getComputedStyle(el),fg=s.color;const a=lum(rgb(fg)),b=lum(rgb(bg||'rgb(255,255,255)'));
  const ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05),size=parseFloat(s.fontSize),bold=parseInt(s.fontWeight)>=700;
  const minimum=size>=24||(size>=18.66&&bold)?3:4.5;
  contrasts.push({selector:el.tagName+'.'+el.className,foreground:fg,background:bg,ratio,minimum,pass:ratio>=minimum,font_size:size});
 }
 const grids=[...document.querySelectorAll('.od-review-grid,.od-upload-grid')].map(e=>({class:e.className,columns:getComputedStyle(e).gridTemplateColumns,children:[...e.children].map(c=>({x:c.getBoundingClientRect().x,y:c.getBoundingClientRect().y,width:c.getBoundingClientRect().width}))}));
 return {sidebar_width:side.getBoundingClientRect().width,sidebar_background:getComputedStyle(side).backgroundColor,
  shell_columns:getComputedStyle(shell).gridTemplateColumns,nav_count:side.querySelectorAll('a.nav-link').length,
  group_count:side.querySelectorAll('.nav-label').length,svg_count:side.querySelectorAll('svg[aria-hidden="true"]').length,
  nav_index_count:side.querySelectorAll('.nav-index').length,nav_heights:[...side.querySelectorAll('a.nav-link')].map(e=>e.getBoundingClientRect().height),
  overflow:document.documentElement.scrollWidth>innerWidth,iframe_count:document.querySelectorAll('iframe').length,
  fonts:{inter:document.fonts.check('16px Inter'),regular:document.fonts.check('16px "Source Han Sans SC"'),bold:document.fonts.check('700 16px "Source Han Sans SC"')},
  body_font:getComputedStyle(document.querySelector('#od-page')).fontFamily,grids,contrasts};
}"""


def main():
    global OUT
    from playwright.sync_api import sync_playwright
    tag = os.environ.get("W5_PROBE_SNAPSHOT_TAG")
    if not tag or not tag.replace('-', '').isalnum():
        raise SystemExit('Require a safe, fresh snapshot tag')
    OUT = OUT / tag
    if OUT.exists():
        raise SystemExit("Require a fresh W5_PROBE_SNAPSHOT_TAG and a new output directory")
    from urllib.request import urlopen
    until = time.monotonic() + 60
    while True:
        try:
            with urlopen(BASE+'/api/health', timeout=2) as response:
                if response.status == 200:
                    break
        except OSError:
            if time.monotonic() >= until:
                raise SystemExit('Local product not listening after 60 seconds; no screenshots taken')
            time.sleep(.5)
    OUT.mkdir(parents=True)
    result = {"snapshot_tag": tag, "source": "real Gradio product, anonymous session; empty data is not fabricated", "pages": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe", headless=True,
                                    args=["--disable-background-networking"])
        for width, height in ((1280, 900), (1440, 1000)):
            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            context.route("**/*", lambda route: route.continue_() if route.request.url.startswith((BASE+'/', 'data:', 'blob:')) else route.abort())
            page = context.new_page()
            for route in ROUTES:
                errors = []
                page.on("pageerror", lambda error: errors.append(type(error).__name__))
                started = time.perf_counter()
                response = page.goto(BASE + "/ui/" + route + "/", wait_until="domcontentloaded", timeout=60000)
                page.locator("#od-shell .sidebar a.nav-link").first.wait_for(timeout=30000)
                page.wait_for_function("selector => {let e=document.querySelector(selector);return e && e.innerText.trim() && !e.innerText.includes('正在读取')}", arg=READY[route], timeout=60000)
                ready = time.perf_counter()
                page.evaluate("() => document.fonts.ready")
                loaded = time.perf_counter()
                measured = page.evaluate(MEASURE)
                measured['font_faces'] = page.evaluate('() => [...document.fonts].filter(f=>f.family.includes("Inter")||f.family.includes("Source Han Sans SC")).map(f=>({family:f.family,weight:f.weight,status:f.status}))')
                focus = []
                page.locator('.sidebar a.nav-link').first.focus()
                for index in range(9):
                    focus.append(page.evaluate("() => {let e=document.activeElement,s=getComputedStyle(e);return {href:e.getAttribute('href'),outline:s.outlineStyle,outline_width:s.outlineWidth,color:s.outlineColor}}"))
                    if index < 8:
                        page.keyboard.press("Tab")
                keyboard = len({v['href'] for v in focus}) == 9 and all(v['outline'] != 'none' and float(v['outline_width'].replace('px','')) > 0 for v in focus)
                screenshot = OUT / f"{width}-{route}.png"
                page.screenshot(path=str(screenshot), full_page=True)
                row = {"route":route,"viewport":[width,height],"http_status":response.status,"ready_seconds":round(ready-started,6),
                       "font_ready_extra_seconds":round(loaded-ready,6),"screenshot":screenshot.relative_to(ROOT).as_posix(),
                       "keyboard":focus,"keyboard_pass":keyboard,"page_errors":errors,"measured":measured}
                row['pass'] = (response.status==200 and measured['sidebar_width']==208 and measured['nav_count']==9
                    and measured['group_count']==3 and measured['svg_count']==9 and measured['nav_index_count']==0
                    and not measured['overflow'] and not measured['iframe_count'] and keyboard and not errors
                    and all(measured['fonts'].values()) and len(measured['font_faces'])==3 and all(f['status']=='loaded' for f in measured['font_faces']) and all(c['pass'] and c['font_size']>=14 for c in measured['contrasts'])
                    and all(len(g['columns'].split())==2 for g in measured['grids']))
                result['pages'].append(row)
                print(json.dumps({'route':route,'width':width,'pass':row['pass']},ensure_ascii=False),flush=True)
            context.close()
        browser.close()
    result['passed']=sum(row['pass'] for row in result['pages'])
    result['total']=len(result['pages'])
    (OUT/'probe.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed']==18 else 1


if __name__ == '__main__':
    raise SystemExit(main())
