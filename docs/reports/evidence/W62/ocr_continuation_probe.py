"""将带有真实续表的公开公告原页制成图像 PDF，验收逐页 OCR 和报告留存。"""
from contextlib import closing
from pathlib import Path
import re
import sys

import pymupdf
from pypdf import PdfReader

from ocr_fallback_probe import OCR_FIELDS, REPORT, digest, run


def raster_excerpt(source, target, pages):
    with pymupdf.open(source) as original, pymupdf.open() as output:
        serials = []
        for number in pages:
            page = original[number - 1]
            table = next(table for table in page.find_tables().tables
                         if table.row_count == 4 and table.col_count == 4)
            serials.append([re.sub(r"\s+", "", row[0] or "") for row in table.extract()])
            raster = page.get_pixmap(dpi=180, alpha=False)
            new_page = output.new_page(width=page.rect.width, height=page.rect.height)
            new_page.insert_image(new_page.rect, stream=raster.tobytes("jpeg", jpg_quality=88))
        assert serials == [["序号", "1", "2", "3"], ["序号", "4", "5", "合计"]], serials
        output.save(target)
    assert not any(page.extract_text().strip() for page in PdfReader(target).pages)


def table_grids(page):
    return page.evaluate("""() => [...document.querySelectorAll('table')]
        .filter(t => t.caption?.textContent.includes('OCR'))
        .map(t => ({caption: t.caption.textContent.trim(), rows: [...t.rows].map(r =>
            [...r.cells].map(c => [c.textContent.trim(), c.rowSpan, c.colSpan]))}))""")


def continuation_flow(browser, url, pdf, runtime, output, state):
    with closing(browser.new_context(service_workers="block", locale="zh-CN")) as context:
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
        page = context.new_page()
        page.goto(url + "/ui/01-dashboard/", wait_until="domcontentloaded", timeout=60000)
        form = {"file": {"name": "public-announcement-continuation.pdf", "mimeType": "application/pdf",
                         "buffer": pdf.read_bytes()}, "mode": "rule_based"}
        api = context.request
        result = api.post(url + "/api/review", multipart=form, timeout=210000)
        state["upload_status"] = result.status
        assert result.ok and result.headers["x-persisted"] == "true", result.text()[:360]
        reviewed = result.json()
        identifier = reviewed["review_id"]
        rule = reviewed["rule_result"]
        fetched = api.get(url + "/api/review/" + identifier).json()["rule_result"]
        assert all(rule[key] == fetched[key] for key in OCR_FIELDS)
        pages = rule["input_ocr_pages"]
        state["page_engines"] = [entry["engine"] for entry in pages]
        state["page_structure_lost"] = [entry["structure_lost"] for entry in pages]
        assert state["page_engines"] == ["pp_structure_v3_mobile", "pp_structure_v3_mobile"]
        tables = rule["input_ocr_tables"]
        state["archive_tables"] = [{"page": entry["page"], "rows": len(entry["rows"]),
                                     "max_columns": max(map(len, entry["rows"]), default=0),
                                     "merged_cells": sum(cell.get("rowspan", 1) > 1 or cell.get("colspan", 1) > 1
                                                         for cell in entry.get("cells", []))}
                                    for entry in tables]
        state["both_source_pages_have_tables"] = {entry["page"] for entry in tables} == {1, 2}
        page.goto(url + REPORT + "?review_id=" + identifier, wait_until="domcontentloaded", timeout=60000)
        if tables:
            page.get_by_text("识别表格（待复核）", exact=False).first.wait_for(timeout=60000)
        online = table_grids(page)
        assert len(online) == len(tables)
        html = api.get(url + "/api/review/" + identifier + "/report.html")
        assert html.ok
        saved = output / "continuation.html"
        saved.write_bytes(html.body())
        with closing(browser.new_context(offline=True, service_workers="block")) as offline:
            reader = offline.new_page()
            reader.goto(saved.as_uri(), wait_until="domcontentloaded", timeout=30000)
            assert reader.evaluate("navigator.onLine") is False
            assert table_grids(reader) == online
        state["report"] = {"screen_tables": len(online), "offline_grids_equal": True,
                           "html_sha256": digest(html.body())}
        state["scope"] = "报告按原页保留模型重建的表格，跨页关系来自原件的连续序号，尚无自动续表拼接"


if __name__ == "__main__":
    run(*(Path(arg).resolve() for arg in sys.argv[1:]), sample={
        "sample": "112e6870770f5fef.pdf",
        "source_url": "http://static.cninfo.com.cn/finalpage/2025-12-10/1224861493.PDF",
        "source_pages": [2, 3],
        "original_shapes": [[4, 4], [4, 4]],
        "source_kind": "带文字层的公开核查意见，试验输入是其原页生成的无文字层图像 PDF",
    }, extract=raster_excerpt, flow=continuation_flow)
