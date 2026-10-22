"""One authorized browser review; preserve the real provider outcome, even failure."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.runtime import configure_runtime
configure_runtime()

import httpx
from playwright.sync_api import sync_playwright


def main() -> None:
    out = ROOT / "docs/reports/evidence/W3/browser-llm"
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Evidence directory is not empty; do not repeat a billed review.")
    out.mkdir(parents=True, exist_ok=True)
    source = ROOT / "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt"
    base = "http://127.0.0.1:17860"
    with httpx.Client(trust_env=False, timeout=35) as client, sync_playwright() as pw:
        health = client.get(base + "/api/health").json()
        assert health["status"] == "ready", health
        before = set((ROOT / "data/reviews").glob("*/result.json"))
        browser = pw.chromium.launch(executable_path="C:/Program Files/Google/Chrome/Application/chrome.exe", headless=True,
                                     args=["--disable-background-networking", "--no-first-run"])
        context = browser.new_context(viewport={"width": 1440, "height": 1100}, locale="zh-CN", accept_downloads=True)
        # Browser stays local. The explicitly authorized backend may call MiniMax.
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith((base + "/", "data:", "blob:")) else route.abort())
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + "/", wait_until="domcontentloaded")
        page.locator("#contract-file input[type=file]").set_input_files(str(source))
        page.locator("#contract-file").get_by_text(source.name, exact=False).first.wait_for(timeout=20000)
        started = time.perf_counter()
        page.locator("#review-submit").click()
        page.wait_for_function("() => document.querySelector('#review-tabs [role=tab][aria-selected=true]')?.textContent.includes('合规报告')", timeout=45000)
        page.locator("#review-download a").first.wait_for()
        elapsed = round(time.perf_counter() - started, 6)
        created = set((ROOT / "data/reviews").glob("*/result.json")) - before
        assert len(created) == 1, [str(path) for path in created]
        saved = created.pop()
        result = json.loads(saved.read_text(encoding="utf-8"))
        identifier = result["review_id"]
        assert result["status"] == "success", result["rule_result"].get("errors")
        assert result["llm_result"]["attempted_calls"] == 1, result["llm_result"]
        assert client.get(base + "/api/review/" + identifier).json() == result
        with page.expect_download() as download_info:
            page.locator("#review-download a").first.click()
        download_path = out / "actual-report.md"
        download_info.value.save_as(str(download_path))
        assert download_path.read_bytes() == saved.with_name("report.md").read_bytes()
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(out / "01-report-mode.png"))
        page.locator(".metadata-card").first.scroll_into_view_if_needed()
        page.screenshot(path=str(out / "02-llm-usage.png"))
        evidence = {"source_path": str(source.relative_to(ROOT)), "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                    "review_id": identifier, "click_to_report_seconds": elapsed, "service_seconds": result["elapsed_seconds"],
                    "llm_result": result["llm_result"], "rule_status": result["rule_result"]["report_result"]["status"],
                    "report_download_sha256": hashlib.sha256(download_path.read_bytes()).hexdigest(), "page_errors": errors}
        with (out / "result.json").open("x", encoding="utf-8") as stream:
            json.dump(evidence, stream, ensure_ascii=False, indent=2)
        print(json.dumps(evidence, ensure_ascii=False, indent=2), flush=True)
        browser.close()
        assert not errors, errors
        assert elapsed < 30, elapsed


if __name__ == "__main__":
    main()
