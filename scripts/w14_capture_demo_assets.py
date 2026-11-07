"""Capture an isolated workspace; optionally accept genuine native-window captures.

The Computer Use companion exports real window PNGs while this script waits.
Without that companion, outputs are honestly marked page-level screenshots.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import faulthandler
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import w13_capture_screenshots as capture

NATIVE_PAGES = {"review", "report", "human-review"}


def native_capture(page, key, scratch, timeout):
    title = page.title() + " | W14-" + key + "-" + scratch.name
    page.evaluate("title => document.title = title", title)
    target = scratch / (key + ".native.png")
    provenance = scratch / (key + ".native.json")
    request = {"page": key, "expected_title": title, "url": page.url,
               "png": target.as_posix(), "provenance": provenance.as_posix(),
               "required_source": "Computer Use @oai/sky.get_window_state"}
    (scratch / "native_request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
    print("NATIVE_REQUEST " + (scratch / "native_request.json").as_posix(), flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if target.is_file() and provenance.is_file():
            value = json.loads(provenance.read_text(encoding="utf-8"))
            if (value.get("source") != request["required_source"] or value.get("expected_title") != title
                    or title not in value.get("window_title", "")
                    or value.get("sha256") != hashlib.sha256(target.read_bytes()).hexdigest()):
                raise RuntimeError("原生窗口截图来源或摘要不匹配。")
            return target, value
        time.sleep(.3)
    return None, {"limitation": "Computer Use 伴随采集未在时限内返回原生窗口截图；保留真实页面截图，未绘制地址栏。"}


def capture_pages(scratch, chrome, companion, timeout):
    from playwright.sync_api import sync_playwright
    from src.ui.layout import NAVIGATION
    rows = []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=str(chrome), headless=not companion, args=[
            "--disable-background-networking", "--disable-gpu", "--renderer-process-limit=1",
            "--window-size=1400,1000",
        ])
        context = browser.new_context(viewport=capture.VIEWPORT, device_scale_factor=1, service_workers="block")
        context.route("**/*", lambda request: request.continue_()
                      if request.request.url.startswith((capture.ORIGIN + "/", "data:", "blob:")) else request.abort())
        page = context.new_page()
        page.set_default_timeout(20000)
        try:
            capture._seed_reviews(context)
            health = context.request.get(capture.ORIGIN + "/api/health").json()
            if health["database"]["backend"] != "sqlite_fixture":
                raise RuntimeError("演示夹具不是隔离 SQLite，采集拒绝继续。")
            for entry in NAVIGATION:
                row = capture._page_capture(page, *entry, scratch)
                row.update(address_bar=False, capture_kind="page_screenshot")
                if row["status"] == "PASS" and companion and row["page"] in NATIVE_PAGES:
                    target, native = native_capture(page, row["page"], scratch, timeout)
                    if target:
                        shutil.copyfile(target, scratch / row["file"])
                        row.update(address_bar=True, capture_kind="native_browser_window", native_provenance=native,
                                   sha256=hashlib.sha256(target.read_bytes()).hexdigest())
                    else:
                        row.update(address_bar_limitation=native["limitation"])
                print(row["page"] + " " + row["status"] + " native=" + str(row["address_bar"]), flush=True)
                rows.append(row)
        finally:
            context.close()
            browser.close()
    return rows


def scan_images(rows, scratch):
    import numpy as np
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    from scripts.w13_desensitize import find_sensitive

    engine = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)

    def ocr(image):
        result, _ = engine(np.asarray(image.convert("RGB")))
        text = "\n".join(row[1] for row in result or [])
        return text, sorted({kind for _, _, kind in find_sensitive(text)}), len(find_sensitive(text))

    for row in rows:
        if row["status"] != "PASS":
            continue
        with Image.open(scratch / row["file"]) as image:
            text, kinds, count = ocr(image)
            token_count = len(capture.TOKEN.findall(text))
            row.update(resolution={"width": image.width, "height": image.height},
                       pixel_pii_count=count, pixel_pii_types=kinds, pixel_token_count=token_count,
                       pii_scan="RapidOCR pixel text + find_sensitive + token patterns")
            if kinds or token_count or not text.strip():
                row.update(status="FAIL", stage="pixel_privacy_scan")
            if row["page"] in NATIVE_PAGES:
                # A second in-memory scale checks the actual exported image again.
                larger = image.resize((image.width * 3 // 2, image.height * 3 // 2))
                repeated, repeated_types, repeated_count = ocr(larger)
                repeated_tokens = len(capture.TOKEN.findall(repeated))
                row["ocr_recheck"] = {"scale": 1.5, "pii_count": repeated_count,
                                      "pii_types": repeated_types, "token_count": repeated_tokens,
                                      "same_engine": "RapidOCR; scale changed, not an independent human review"}
                if repeated_types or repeated_tokens or not repeated.strip():
                    row.update(status="FAIL", stage="ocr_recheck")
                if row["address_bar"]:
                    row["address_bar_url_seen_by_ocr"] = (str(capture.PORT) in text.replace(" ", "")
                                                          or str(capture.PORT) in repeated.replace(" ", ""))
        print("PII " + row["page"] + " " + row["status"], flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "docs/reports/evidence/W14/demo_assets_20261107")
    parser.add_argument("--scratch", type=Path, default=ROOT / ".runtime/w14" / ("demo_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
    parser.add_argument("--chrome", type=Path, default=capture.CHROME)
    parser.add_argument("--port", type=int, default=17866)
    parser.add_argument("--native-companion", action="store_true", help="等待 Computer Use 实际窗口截图；不制造地址栏")
    parser.add_argument("--native-timeout", type=int, default=120)
    args = parser.parse_args(argv)
    args.out_dir = args.out_dir.resolve()
    args.scratch = args.scratch.resolve()
    if args.out_dir.exists() or args.scratch.exists():
        parser.error("输出或临时目录已存在，请用新标签。")
    if not 1024 <= args.port <= 65535 or not args.chrome.is_file():
        parser.error("端口或本机 Chrome 配置无效。")
    capture.PORT, capture.ORIGIN = args.port, f"http://127.0.0.1:{args.port}"
    capture.VIEWPORT = {"width": 1360, "height": 820}
    with capture.reserve_port() as listener:
        load = round(capture.cpu_percent(), 2)
        if load > capture.CPU_LIMIT_PCT:
            parser.exit(2, f"CPU {load}% 超过 {capture.CPU_LIMIT_PCT}%：未启动采集。\n")
        args.scratch.mkdir(parents=True)
        print("SCRATCH " + args.scratch.as_posix(), flush=True)
        capture._configure_fixture(args.scratch)
        faulthandler.dump_traceback_later(90, repeat=True)
        with capture._serve(args.scratch, listener):
            rows = capture_pages(args.scratch, args.chrome, args.native_companion, args.native_timeout)
        faulthandler.cancel_dump_traceback_later()
    scan_images(rows, args.scratch)
    native_count = sum(row["address_bar"] for row in rows)
    safe = len(rows) == 10 and all(row["status"] == "PASS" for row in rows)
    result = {"status": "PASS" if safe and native_count >= 3 else "PARTIAL" if safe else "FAIL",
              "cpu_before_pct": load, "port": args.port, "pages": rows, "address_bar_pages": native_count,
              "seed_data": "两个无个人信息的合成合同版本；人工版本语料为逐字符遮蔽副本，无人工标签",
              "database_backend": "sqlite_fixture", "production_database_connected": False,
              "data_indexes_modified": False, "index_directory": (args.scratch / "verification-index").as_posix(),
              "llm_attempted_calls": 0, "browser_requests": "loopback/data/blob only",
              "limits": ["未带原生截图时为页面级截屏，不含地址栏；没有绘制假地址栏",
                         "原生地址栏由 Computer Use 伴随采集；脚本独立运行不冒称具有该工具接口",
                         "OCR 复检不是人审，自动模式扫描不保证识别所有敏感信息"]}
    (args.scratch / "checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if not safe:
        print("未发布图片；检查 " + (args.scratch / "checks.json").as_posix(), flush=True)
        return 1
    args.out_dir.mkdir(parents=True)
    for row in rows:
        with (args.out_dir / row["file"]).open("xb") as stream:
            stream.write((args.scratch / row["file"]).read_bytes())
    with (args.out_dir / "checks.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print("OUTPUT " + args.out_dir.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
