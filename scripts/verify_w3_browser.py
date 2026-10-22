"""Exercise real W3 uploads through a local desktop browser; save evidence."""
from __future__ import annotations

import hashlib
import json
import os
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

BASE_URL = "http://127.0.0.1:" + os.environ.get("CONTRACT_REVIEW_PORT", "17860")


def main() -> None:
    out = ROOT / "docs/reports/evidence/W3" / (sys.argv[1] if len(sys.argv) > 1 else "browser")
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Evidence directory is not empty; select a new name before another run.")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "results.json").exists():
        raise SystemExit("Evidence exists; select a new evidence folder before another run.")
    inputs = [
        ROOT / "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt",
        ROOT / "data/raw/chinese_contracts/beijing-market-contracts/originals/P020221017541265260286.docx",
        ROOT / "data/raw/chinese_contracts/beijing-official-contracts/originals/67e646e941ecec12898cad9e.pdf",
    ]
    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.exists():
        chrome = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    external, errors, rows = [], [], []
    with httpx.Client(trust_env=False, timeout=40) as client, sync_playwright() as pw:
        health = client.get(BASE_URL + "/api/health").json()
        assert health["status"] == "ready", health
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True,
                                     args=["--disable-background-networking", "--no-first-run"])
        context = browser.new_context(viewport={"width": 1440, "height": 1100}, locale="zh-CN", accept_downloads=True)
        def local_only(route):
            url = route.request.url
            if url.startswith((BASE_URL + "/", "data:", "blob:")):
                route.continue_()
            else:
                external.append(url.split("?")[0])
                route.abort()
        context.route("**/*", local_only)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(BASE_URL + "/", wait_until="domcontentloaded")
        page.locator("#review-readiness").get_by_text("审查服务：已就绪", exact=False).wait_for(timeout=20000)
        page.screenshot(path=str(out / "01-upload-empty.png"), full_page=True)
        for number, path in enumerate(inputs, 1):
            page.get_by_role("tab", name="上传审查", exact=True).click()
            if not page.locator("#contract-file input[type=file]").count():
                page.locator('#contract-file button[aria-label="清除"], #contract-file button[aria-label="Clear"]').first.click()
                page.locator("#contract-file input[type=file]").wait_for(state="attached")
            page.locator("#contract-file input[type=file]").set_input_files(str(path))
            page.locator("#contract-file").get_by_text(path.name, exact=False).first.wait_for(timeout=20000)
            page.wait_for_function("() => !document.querySelector('#contract-file .uploading')")
            old_paths = set((ROOT / "data/reviews").glob("*/result.json"))
            started = time.perf_counter()
            page.locator("#review-submit").click()
            page.get_by_role("tab", name="合规报告", exact=True).wait_for(timeout=45000)
            page.wait_for_function("() => document.querySelector('#review-tabs [role=tab][aria-selected=true]')?.textContent.includes('合规报告')", timeout=45000)
            page.locator("#review-download a").first.wait_for(timeout=15000)
            elapsed = round(time.perf_counter() - started, 6)
            created = set((ROOT / "data/reviews").glob("*/result.json")) - old_paths
            assert len(created) == 1, [str(x) for x in created]
            saved_path = created.pop()
            result = json.loads(saved_path.read_text(encoding="utf-8"))
            identifier = result["review_id"]
            assert result["status"] == "success", result.get("rule_result", {}).get("errors")
            assert result["filename"] == path.name
            assert result["llm_result"]["attempted_calls"] == 0
            assert client.get(BASE_URL + "/api/review/" + identifier).json() == result
            assert path.read_bytes() == saved_path.with_name("input" + path.suffix).read_bytes()
            with page.expect_download() as download_info:
                page.locator("#review-download a").first.click()
            download = download_info.value
            download_path = out / (f"{number:02d}-download.md")
            download.save_as(str(download_path))
            assert download_path.read_bytes() == saved_path.with_name("report.md").read_bytes()
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=str(out / f"{number+1:02d}-report-{path.suffix[1:]}.png"), full_page=False)
            # Keep one screenshot of the actual execution log and parsed original.
            page.get_by_role("tab", name="上传审查", exact=True).click()
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=str(out / f"{number+4:02d}-progress-{path.suffix[1:]}.png"), full_page=False)
            row = {"input_path": str(path.relative_to(ROOT)), "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                   "review_id": identifier, "click_to_report_seconds": elapsed,
                   "service_seconds": result["elapsed_seconds"], "clauses": len(result["rule_result"]["clauses"]),
                   "risk_distribution": result["rule_result"]["compliance_result"]["risk_distribution"],
                   "rule_score": result["rule_result"]["compliance_result"]["risk_score"],
                   "candidate_filter": result["candidate_filter"], "llm_result": result["llm_result"],
                   "download_sha256": hashlib.sha256(download_path.read_bytes()).hexdigest(),
                   "progress": page.locator("#review-progress textarea").input_value()}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
        browser.close()
    evidence = {"browser": str(chrome), "network_policy": "block all non-local browser requests", "initial_health": health,
                "external_browser_requests_blocked": sorted(set(external)), "page_errors": errors, "uploads": rows}
    with (out / "results.json").open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, ensure_ascii=False, indent=2)
    assert not errors, errors
    assert all(row["click_to_report_seconds"] < 30 for row in rows), "One or more measured reviews exceeded 30 seconds."


if __name__ == "__main__":
    main()
