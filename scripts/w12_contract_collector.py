# -*- coding: utf-8 -*-
"""W12 合同语料采集与规则评测流水线（每日可跑）。

做三件事：
1. 采集：从公开来源抓候选合同文件（巨潮资讯网上市公司公告附件、保险公司官网条款 PDF、法院与监管文书）。
   - 只把「图像页（无文字层）」的 PDF 当作真实扫描合同语料候选；有文字层的公告不算扫描件。
2. 评测：对新增的扫描件跑本仓库同链路的 OCR 结构路（PPStructureV3），再用现行规则集打分，
   记录命中与误报。只记录指标与来源指纹，不把第三方 PDF 原文写进仓库。
3. 归档：把指标写入 docs/reports/evidence/W12/collector/<日期>/，有新发现时生成一份可读报告，
   并通过 QQ 通知一句。

口径（写死，勿改）：
- 命中的含义是「规则命中文本」，不等于「该条款违法」；法律定性仍需人工复核。
- 参考标签一律来自第三方（法院认定、律师核查、监管处罚），不使用模型自评标签。
- 不碰 data/indexes，不改产品规则集，不自动 git commit。

用法：
    .venv\\Scripts\\python.exe -B scripts/w12_contract_collector.py --max-new 12 --ocr-pages 20
    .venv\\Scripts\\python.exe -B scripts/w12_contract_collector.py --dry-run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLLECTOR_PAUSED = True
WORK = Path(r"D:\Yuki\logs\contract_collector")
POOL = WORK / "pool"
STATE = WORK / "state.json"
EVIDENCE = ROOT / "docs/reports/evidence/W12/collector"
REPORTS = ROOT / "docs/reports"
QQ_API = Path(r"D:\Yuki\scripts\qq_api.py")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
CNINFO_API = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
CNINFO_HEADERS = [
    "-H", "Content-Type: application/x-www-form-urlencoded; charset=UTF-8",
    "-H", "User-Agent: " + UA,
    "-H", "Referer: http://www.cninfo.com.cn/new/commonUrl?url=disclosure/list/notice",
    "-H", "X-Requested-With: XMLHttpRequest",
]
DEFAULT_KEYWORDS = [
    "法律意见书", "担保", "承包合同", "采购合同", "重大合同", "服务合同",
    "框架协议", "补充协议", "销售合同", "租赁合同", "劳务合同", "承揽合同",
    "咨询合同", "技术开发", "设备采购", "物资采购", "运维服务", "建设工程",
    "借款合同",
]
DEFAULT_PAGES_PER_KEY = 3
DEFAULT_WINDOW_DAYS = 14
DEFAULT_MAX_DOWNLOADS = 150
# 深翻关键词：实测只有「法律意见书」在第 3 页以后仍有命中（90 天窗口探到第 13 页），
# 其余关键词第 2~3 页即空 ⇒ 统一 pages-per-key 会把请求预算浪费在空页上。
DEFAULT_KEYWORD_PAGES = {"法律意见书": 13}
POLICY_TERMS_URLS = Path(r"D:\Yuki\logs\policyterms\urls.txt")
PUBLIC_SOURCES = (
    {"source": "cpic_official_terms", "category": "insurance_terms", "document_kind": "public_policy_terms",
     "title": "太平洋人寿官网公开保险条款", "method": "GET public PDF; no login or cookies",
     "url": "https://life.cpic.com.cn/upload/resources/file/2025/07/31/88371.pdf"},
    {"source": "futian_government_public_contract", "category": "government_procurement", "document_kind": "public_disclosed_contract_existing_W12_source",
     "title": "福田街道政府购买服务公开合同（W12 已有来源，非新增独立评测样本）",
     "method": "GET government HTTPS public attachment; existing W12 source, no WAF bypass",
     "entry_url": "https://www.szft.gov.cn/bmxx/qftjdbsc/tzgg/post_9039847.html",
     "url": "https://www.szft.gov.cn/attachment/0/811/811307/9039847.pdf"},
)


# ---------------------------------------------------------------- 基础工具


def curl(args: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["curl", "-skSL", "--max-time", str(timeout), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_state(path: Path | None = None) -> dict:
    path = path or STATE
    if path.exists():
        try:
            return json.loads(path.read_bytes().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {"known": {}, "runs": []}


def save_state(state: dict, path: Path | None = None) -> None:
    path = path or STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(state, ensure_ascii=False, indent=1).encode("utf-8"))


def new_evidence_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=False)
    return path


def public_candidates() -> list[dict]:
    return [dict(source) for source in PUBLIC_SOURCES]


def has_image_pages(path: Path) -> bool:
    import fitz
    with fitz.open(path) as document:
        return any(page.get_images(full=True) for page in document)


def pdf_profile(path: Path, max_pages: int = 30) -> tuple[int, int]:
    """返回 (页数, 文字层字符数)。字符数很少即视为图像页扫描件。"""
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(str(path))
        total = 0
        for index in range(min(len(document), max_pages)):
            page = document[index]
            total += len((page.get_textpage().get_text_range() or "").strip())
        pages = len(document)
        document.close()
        return pages, total
    except Exception:  # noqa: BLE001
        return -1, -1


# ---------------------------------------------------------------- 采集


def rolling_se_date(today: date | None = None, window_days: int = DEFAULT_WINDOW_DAYS) -> str:
    """生成巨潮接口滚动日期窗口（YYYY-MM-DD~YYYY-MM-DD）；<=0 时留空。"""
    if window_days <= 0:
        return ""
    end = today or date.today()
    start = end - timedelta(days=window_days)
    return f"{start.isoformat()}~{end.isoformat()}"


def cninfo_candidates(keywords: list[str], pages_per_key: int = DEFAULT_PAGES_PER_KEY, *,
                      window_days: int = DEFAULT_WINDOW_DAYS, today: date | None = None,
                      errors: list[dict] | None = None, request_counter: list[int] | None = None,
                      keyword_pages: dict[str, int] | None = None, search_retries: int = 1,
                      retry_counter: list[int] | None = None) -> list[dict]:
    found: list[dict] = []
    se_date = rolling_se_date(today=today, window_days=window_days)
    for key in keywords:
        depth = (keyword_pages or {}).get(key, pages_per_key)
        for page in range(1, depth + 1):
            body = "&".join([
                "pageNum=%d" % page, "pageSize=30", "column=szse", "tabName=fulltext",
                "searchkey=%s" % key, "seDate=%s" % se_date, "sortName=", "sortType=", "isHLtitle=true",
            ])
            announcements = None
            last_exc: Exception | None = None
            for attempt in range(max(0, search_retries) + 1):
                try:
                    if request_counter is not None:
                        request_counter[0] += 1
                    proc = curl([*CNINFO_HEADERS, "-X", "POST", CNINFO_API, "--data-raw", body], timeout=40)
                    data = json.loads(proc.stdout)
                    if proc.returncode != 0:
                        raise ValueError("curl returncode=%s" % proc.returncode)
                    announcements = data.get("announcements")
                    if announcements is not None and not isinstance(announcements, list):
                        raise ValueError("announcements 字段格式异常")
                    last_exc = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt < max(0, search_retries):
                        if retry_counter is not None:
                            retry_counter[0] += 1
                        time.sleep(2 + attempt * 3)
            if last_exc is not None:
                if errors is not None:
                    errors.append({"stage": "search", "keyword": key, "page": page,
                                   "error": "%s: %s" % (type(last_exc).__name__, last_exc)})
                continue
            for item in announcements or []:
                try:
                    title = (item.get("announcementTitle") or "").replace("<em>", "").replace("</em>", "")
                    adjunct = item.get("adjunctUrl") or ""
                    is_contract = any(token in title for token in ("合同", "协议"))
                    is_legal_opinion = key == "法律意见书" and "法律意见书" in title
                    if not (is_contract or is_legal_opinion) or not adjunct.lower().endswith(".pdf"):
                        continue
                    found.append({
                        "source": "cninfo",
                        "keyword": key,
                        "title": title,
                        "document_kind": "legal_opinion" if is_legal_opinion else "contract",
                        "company": item.get("secName") or item.get("secCode") or "",
                        "url": "http://static.cninfo.com.cn/" + adjunct.lstrip("/"),
                        "published": item.get("announcementTime") or "",
                    })
                except Exception as exc:  # noqa: BLE001
                    if errors is not None:
                        errors.append({"stage": "search", "keyword": key, "page": page,
                                       "error": "%s: %s" % (type(exc).__name__, exc)})
    return found


def download(url: str, dest: Path, timeout: int = 90) -> bool:
    proc = curl(["-A", UA, "-o", str(dest), url], timeout=timeout)
    if not (dest.exists() and dest.stat().st_size > 2000 and proc.returncode == 0):
        return False
    with dest.open("rb") as stream:
        return stream.read(5) == b"%PDF-"


def historical_scored_documents(evidence_root: Path = EVIDENCE) -> dict[str, str]:
    """读取已归档扫描件的完整 URL 与 SHA，用于下载前排除已评分文件。"""
    documents = {}
    for receipt in evidence_root.rglob("run.json"):
        try:
            run = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for item in run.get("scanned_new", []):
            if item.get("url") and item.get("sha256"):
                documents[item["url"]] = item["sha256"]
    return documents


def historical_documents(evidence_root: Path = EVIDENCE) -> dict[str, str]:
    """读取历史收据里的 URL 与 SHA 索引，用于下载前跳过已处理过的文件。"""
    documents = {}
    for receipt in evidence_root.rglob("run.json"):
        try:
            run = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for bucket in ("scanned_new", "text_docs", "duplicate_docs"):
            for item in run.get(bucket) or []:
                if item.get("url") and item.get("sha256"):
                    documents[item["url"]] = item["sha256"]
    return documents


def recent_scanned_summary(runs: list[dict], limit: int = 20) -> tuple[int, int]:
    recent = runs[-limit:]
    return len(recent), sum(int(item.get("scanned_new", 0)) for item in recent)


# ---------------------------------------------------------------- OCR 与评测


def ocr_and_evaluate(pdf: Path, max_pages: int) -> dict:
    """对扫描件跑本仓库结构路 OCR，再用现行规则打分。返回可序列化结果。"""
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    from scripts.verify_w4_round3 import guard_indexes

    guard_indexes()
    from src.agents.compliance_checker import evaluate_rules
    from src.data_loader.ocr_deskew import preprocess_for_structure_ocr
    from src.data_loader.ocr_worker import make_engine, structure_result
    import fitz
    import numpy as np
    from PIL import Image

    document = fitz.open(pdf)
    pages = min(len(document), max_pages)
    renders = []
    for index in range(pages):
        target = WORK / "pages" / f"{pdf.stem}_p{index + 1:02d}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            document[index].get_pixmap(dpi=200).save(str(target))
        renders.append(target)
    document.close()

    os.environ.update(
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
        PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True", HF_HUB_OFFLINE="1",
        PADDLE_PDX_CACHE_HOME=str(ROOT / ".runtime/ocr-workers/cache"),
    )
    config = {"model_root": str(ROOT / ".runtime/ocr-models"),
              "extra_libs": str(ROOT / ".runtime/ocr-extras"), "cpu_threads": 4}
    engine = make_engine("structure", config)
    if hasattr(engine, "start_table_warmup"):
        events = []
        engine.start_table_warmup(events.append)
        engine._thread.join(300)
        if getattr(engine, "table_state", None) != "ready":
            engine.close()
            raise SystemExit("表格模型未就绪，放弃本轮 OCR")

    rows = []
    for path in renders:
        image = Image.open(path).convert("RGB")
        array = np.asarray(image)[:, :, ::-1].copy()
        array, _ = preprocess_for_structure_ocr(array)
        before = time.perf_counter()
        try:
            pages_out = list(engine.predict(array, use_table_orientation_classify=False, markdown_ignore_labels=[]))
            current = structure_result(pages_out)
            text = current.get("text", "")
            rows.append({
                "page": path.name, "seconds": round(time.perf_counter() - before, 3),
                "chars": len(text), "crash": None,
                "structure_lost": bool(current.get("structure_lost")),
                "tables": len(current.get("tables", []) or []),
            })
            rows[-1]["_text"] = text
        except Exception as exc:  # noqa: BLE001
            rows.append({"page": path.name, "seconds": round(time.perf_counter() - before, 3),
                         "chars": 0, "crash": "%s: %s" % (type(exc).__name__, exc),
                         "crash_tail": traceback.format_exc()[-800:], "_text": ""})
    try:
        engine.close()
    except Exception:  # noqa: BLE001
        pass

    joined = "\n".join(row.pop("_text") for row in rows)
    findings = evaluate_rules(joined)
    hits = []
    for finding in findings:
        hits.append({key: finding.get(key) for key in ("rule_id", "risk_level", "weight", "matched_text")})
    return {"pages": len(rows), "chars": len(joined), "rows": rows, "hits": hits,
            "crashes": sum(1 for row in rows if row["crash"])}


# ---------------------------------------------------------------- 主流程


def notify(text: str) -> None:
    if not QQ_API.exists():
        return
    proc = subprocess.run([sys.executable, str(QQ_API), "send", "2394252752", text],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(json.dumps({"stage": "notify", "returncode": proc.returncode,
                      "stdout": proc.stdout.strip()[:200]}, ensure_ascii=False), flush=True)


def main() -> int:
    global WORK, POOL
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-new", type=int, default=12, help="单轮最多处理的新扫描件数量")
    parser.add_argument("--max-downloads", type=int, default=DEFAULT_MAX_DOWNLOADS, help="单轮最多尝试下载的 PDF 数量")
    parser.add_argument("--ocr-pages", type=int, default=20, help="每份文件最多 OCR 页数")
    parser.add_argument("--keywords", default=",".join(DEFAULT_KEYWORDS))
    parser.add_argument("--pages-per-key", type=int, default=DEFAULT_PAGES_PER_KEY, help="每个关键词抓取页数")
    parser.add_argument("--keyword-pages", default="", help="按关键词单独指定页数，形如 法律意见书:13（覆盖 pages-per-key）")
    parser.add_argument("--search-retries", type=int, default=1, help="检索失败重试次数（退避 2s/5s）")
    parser.add_argument("--window-days", type=int, default=DEFAULT_WINDOW_DAYS, help="巨潮检索滚动天数窗口（<=0表示不限）")
    parser.add_argument("--dry-run", action="store_true", help="只采集不 OCR")
    parser.add_argument("--sources", choices=("all", "legacy", "extensions"), default="all")
    parser.add_argument("--work-dir", type=Path, help="新的仓库外本机工作目录；沿用既有 SHA 去重")
    parser.add_argument("--state-file", type=Path, default=STATE, help="读取的 SHA 去重状态；新工作目录写自己的状态副本")
    parser.add_argument("--evidence-dir", type=Path, help="新的指标目录；存在即拒绝")
    parser.add_argument("--no-notify", action="store_true", help="禁止运行通知分支")
    parser.add_argument("--force", action="store_true", help="强制执行一次采集（忽略暂停开关）")
    args = parser.parse_args()

    if COLLECTOR_PAUSED and not args.dry_run and not args.force and os.environ.get("CONTRACT_COLLECTOR_ENABLE") != "1":
        print(json.dumps({
            "stage": "paused",
            "status": "PAUSED",
            "reason": "采集器已按主人指示（2026-11-28）暂停每日自动采集；如需手工临时执行请加 --force 或设置 CONTRACT_COLLECTOR_ENABLE=1。",
        }, ensure_ascii=False), flush=True)
        return 0

    label = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    if args.work_dir:
        if args.work_dir.resolve().is_relative_to(ROOT.resolve()) or args.work_dir.exists():
            parser.error("采集工作目录须为新的仓库外目录。")
        WORK = args.work_dir.resolve()
        POOL = WORK / "pool"
    target = new_evidence_directory(args.evidence_dir or EVIDENCE / date.today().isoformat() / label)

    WORK.mkdir(parents=True, exist_ok=True)
    POOL.mkdir(parents=True, exist_ok=True)
    state = load_state(args.state_file)
    known = state.setdefault("known", {})
    today = date.today().isoformat()
    keywords = [k for k in args.keywords.split(",") if k]
    keyword_pages: dict[str, int] = {}
    for item in args.keyword_pages.split(","):
        name, _, pages = item.partition(":")
        if name.strip() and pages.strip().isdigit():
            keyword_pages[name.strip()] = max(1, int(pages.strip()))
    for name, pages in DEFAULT_KEYWORD_PAGES.items():
        keyword_pages.setdefault(name, pages)
    se_date = rolling_se_date(window_days=args.window_days)
    run = {"date": today, "started": datetime.now().isoformat(timespec="seconds"),
           "keywords": keywords, "pages_per_key": args.pages_per_key,
           "keyword_pages": keyword_pages, "search_retries": args.search_retries,
           "search_retries_used": 0,
           "window_days": args.window_days, "se_date": se_date,
           "scanned_new": [], "text_docs": [], "errors": [],
           "duplicate_docs": [], "sources": args.sources,
           "legal_opinions": [], "contract_docs": [], "download_attempts": 0,
           "state_seed_sha256": sha256(args.state_file) if args.state_file.is_file() else None,
           "notify_enabled": not args.no_notify and not args.dry_run}

    search_request_counter = [0]
    search_retry_counter = [0]
    candidates = (cninfo_candidates(keywords, pages_per_key=args.pages_per_key, window_days=args.window_days,
                                    errors=run["errors"], request_counter=search_request_counter,
                                    keyword_pages=keyword_pages, search_retries=args.search_retries,
                                    retry_counter=search_retry_counter)
                  if args.sources != "extensions" else [])
    run["search_retries_used"] = search_retry_counter[0]
    if args.sources != "legacy":
        candidates.extend(public_candidates())
    unique_candidates = []
    seen_urls = set()
    for item in candidates:
        if item["url"] in seen_urls:
            continue
        seen_urls.add(item["url"])
        unique_candidates.append(item)
    unique_url_count = len(seen_urls)
    scored_documents = historical_scored_documents()
    seen_documents = historical_documents()
    known_urls = {meta.get("url") for meta in known.values() if isinstance(meta, dict) and meta.get("url")}
    stop_reason = "candidates_exhausted"
    for item in unique_candidates:
        if len(run["scanned_new"]) >= args.max_new:
            stop_reason = "max_new_reached"
            break
        if run["download_attempts"] >= args.max_downloads:
            stop_reason = "max_downloads_reached"
            break
        if scored_documents.get(item["url"]):
            run["duplicate_docs"].append({"url": item["url"], "sha256": scored_documents[item["url"]],
                                           "source": item["source"], "reason": "historically_scored"})
            continue
        if item["url"] in seen_documents or item["url"] in known_urls:
            digest = seen_documents.get(item["url"])
            run["duplicate_docs"].append({"url": item["url"], "sha256": digest,
                                           "source": item["source"], "reason": "historically_seen"})
            continue
        dest = POOL / (hashlib.sha256(item["url"].encode()).hexdigest()[:16] + "_" + label + ".pdf")
        try:
            run["download_attempts"] += 1
            if not download(item["url"], dest):
                run["errors"].append({"url": item["url"], "error": "download failed"})
                continue
            digest = sha256(dest)
            if digest in known:
                run["duplicate_docs"].append({"url": item["url"], "sha256": digest, "source": item["source"],
                                               "reason": "duplicate_sha"})
                if isinstance(known[digest], dict):
                    known[digest].setdefault("url", item["url"])
                known_urls.add(item["url"])
                continue
            pages, chars = pdf_profile(dest)
            item.update({"sha256": digest, "pages": pages, "text_chars": chars,
                         "local": str(dest), "collected": today})
            if pages < 0:
                run["errors"].append({"url": item["url"], "error": "pdf open failed"})
                continue
            if chars < 50:
                if not has_image_pages(dest):
                    run["errors"].append({"url": item["url"], "error": "少文字但没有图像页，不认作扫描件"})
                    continue
                # 图像页扫描件：新增扫描文档候选
                run["scanned_new"].append(item)
                (run["legal_opinions"] if item.get("document_kind") == "legal_opinion"
                 else run["contract_docs"]).append(item)
                known[digest] = {"title": item["title"], "source": item["source"], "date": today,
                                 "pages": pages, "kind": "scanned", "url": item["url"]}
                known_urls.add(item["url"])
            else:
                item["kind"] = "text"
                run["text_docs"].append(item)
                (run["legal_opinions"] if item.get("document_kind") == "legal_opinion"
                 else run["contract_docs"]).append(item)
                known[digest] = {"title": item["title"], "source": item["source"], "date": today,
                                 "pages": pages, "kind": "text", "url": item["url"]}
                known_urls.add(item["url"])
        except Exception as exc:  # noqa: BLE001
            run["errors"].append({"url": item.get("url", ""), "error": "%s: %s" % (type(exc).__name__, exc)})

    # 保险条款全文（版权原因：只存本机、只记指纹）
    policy = []
    if args.sources != "extensions" and POLICY_TERMS_URLS.exists():
        for line in POLICY_TERMS_URLS.read_text(encoding="utf-8", errors="replace").splitlines():
            if "|" not in line:
                continue
            name, url = line.split("|", 1)
            dest = POOL / ("policy_" + hashlib.sha256(url.strip().encode()).hexdigest()[:16] + "_" + label + ".pdf")
            try:
                if run["download_attempts"] >= args.max_downloads:
                    stop_reason = "max_downloads_reached"
                    break
                run["download_attempts"] += 1
                if not download(url.strip(), dest, timeout=90):
                    run["errors"].append({"url": url.strip(), "error": "download failed"})
                    continue
                digest = sha256(dest)
                policy.append({"name": name.strip(), "url": url.strip(), "sha256": digest,
                               "changed": digest not in known})
                known.setdefault(digest, {"title": name.strip(), "source": "policy_terms", "date": today,
                                          "kind": "policy_terms"})
            except Exception as exc:  # noqa: BLE001
                run["errors"].append({"url": url.strip(), "error": "%s: %s" % (type(exc).__name__, exc)})
    run["policy_terms"] = policy
    run["stop_reason"] = stop_reason
    run["external_requests"] = search_request_counter[0] + run["download_attempts"]
    run["provider_response_calls"] = 0

    if not args.dry_run:
        for item in run["scanned_new"]:
            try:
                item["ocr"] = ocr_and_evaluate(Path(item["local"]), args.ocr_pages)
            except SystemExit as exc:
                item["ocr"] = {"error": str(exc)}
            except Exception as exc:  # noqa: BLE001
                item["ocr"] = {"error": "%s: %s" % (type(exc).__name__, exc)}
            time.sleep(1)

    run["finished"] = datetime.now().isoformat(timespec="seconds")
    state.setdefault("runs", []).append({"date": today, "finished": run["finished"],
                                         "scanned_new": len(run["scanned_new"]),
                                         "text_docs": len(run["text_docs"])})
    history_runs, history_scanned = recent_scanned_summary(state["runs"])
    save_state(state, WORK / "state.json" if args.work_dir else STATE)

    # --- 仓库只留指标：任何正文一律剥离，命中片段超过 80 字截断并留哈希 ---
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / ("run_full_%s_%s.json" % (today, label))).write_bytes(
        json.dumps(run, ensure_ascii=False, indent=1).encode("utf-8"))
    body_keys = ("text", "content", "markdown", "html", "raw", "body", "ocr_text")
    for item in run["scanned_new"]:
        ocr = item.get("ocr")
        if not isinstance(ocr, dict):
            continue
        for row in ocr.get("rows") or []:
            if not isinstance(row, dict):
                continue
            for key in body_keys:
                if key in row:
                    row[key] = "[omitted: body not stored in repository]"
        for hit in ocr.get("hits") or []:
            if not isinstance(hit, dict):
                continue
            snippet = str(hit.get("matched_text") or "")
            if len(snippet) > 80:
                hit["matched_text_sha256"] = hashlib.sha256(snippet.encode("utf-8")).hexdigest()
                hit["matched_text"] = snippet[:80] + "..."
    # --- 补丁结束 ---

    scanned_count = len(run["scanned_new"])
    text_count = len(run["text_docs"])
    dup_count = len(run["duplicate_docs"])
    err_count = len(run["errors"])
    stalled = scanned_count == 0
    if stalled:
        history_message = f"本轮无新扫描件（近 {history_runs} 轮共 {history_scanned} 份）"
        if not unique_url_count:
            stalled_reason = (f"{history_message}；未获取任何候选 PDF（keywords={len(keywords)}, "
                              f"se_date={se_date or '空'}, errors={err_count}）")
        else:
            stalled_reason = (f"{history_message}；本轮未发现新增图像型扫描件（unique_urls={unique_url_count}, "
                              f"duplicates={dup_count}, text_docs={text_count}, errors={err_count}）")
    else:
        stalled_reason = None
    low_yield_reason = None
    if 0 < scanned_count < 3:
        low_yield_reason = (f"本轮新增扫描件 {scanned_count} 份（<3），其余候选中 text_docs={text_count}, "
                            f"duplicates={dup_count}, errors={err_count}")
    classified_pdf_count = len(run["text_docs"]) + len(run["scanned_new"])
    density = (scanned_count / classified_pdf_count) if classified_pdf_count else None
    params_info = {
        "keywords_count": len(keywords),
        "pages_per_key": args.pages_per_key,
        "window_days": args.window_days,
        "se_date": se_date,
        "candidates_fetched": len(candidates),
        "unique_urls": unique_url_count,
        "max_new": args.max_new,
        "max_downloads": args.max_downloads,
        "download_attempts": run["download_attempts"],
        "stop_reason": stop_reason,
    }
    checks_payload = {
        "date": today, "status": "STALLED" if stalled else "OK", "stalled": stalled,
        "external_requests": run["external_requests"], "provider_response_calls": run["provider_response_calls"],
        "stalled_reason": stalled_reason, "low_yield_reason": low_yield_reason,
        "params": params_info, "keywords": run["keywords"], "scanned_new": scanned_count,
        "text_docs": text_count, "policy_terms": len(policy),
        "legal_opinions": len(run["legal_opinions"]), "contract_docs": len(run["contract_docs"]),
        "classified_new_pdfs": classified_pdf_count,
        "scanned_density": {"numerator": scanned_count, "denominator": classified_pdf_count,
                            "ratio": density, "status": "pending" if density is None else "measured"},
        "recent_scanned_history": {"runs": history_runs, "scanned_new": history_scanned},
        "errors": err_count, "dry_run": args.dry_run,
        "duplicates": dup_count, "sources": args.sources,
        "notification_sent": False if args.no_notify or args.dry_run else None,
        "caveats": ["命中不等于条款违法，法律定性仍需人工复核",
                    "标签一律来自法院认定、律师核查或监管处罚，未使用模型自评标签",
                    "第三方 PDF 原文不入仓库，只保存指标与来源指纹",
                    "仓库不存档任何正文，命中片段超过 80 字截断并留哈希"],
    }
    (target / "run.json").write_bytes(json.dumps(run, ensure_ascii=False, indent=1).encode("utf-8"))
    (target / "checks.json").write_bytes(json.dumps(checks_payload, ensure_ascii=False, indent=1).encode("utf-8"))
    if stalled:
        (target / "STALLED").write_bytes(json.dumps({
            "status": "STALLED", "date": today, "stalled_reason": stalled_reason, "params": params_info,
        }, ensure_ascii=False, indent=1).encode("utf-8"))
        print(json.dumps({"stage": "stalled", "status": "STALLED", "stalled_reason": stalled_reason,
                          "params": params_info}, ensure_ascii=False), flush=True)

    hits_total = 0
    for item in run["scanned_new"]:
        ocr = item.get("ocr") or {}
        hits_total += len(ocr.get("hits") or [])
    if run["scanned_new"] and not args.dry_run:
        report = ["# 合同语料采集日报 %s" % today, "",
                  "- 新增扫描件：%d 份" % len(run["scanned_new"]),
                  "- 带文字层文件：%d 份（不是扫描件，仅登记指纹）" % len(run["text_docs"]),
                  "- 现行规则命中合计：%d 处（命中不等于违法）" % hits_total,
                  "- 采集错误：%d" % len(run["errors"]), "",
                  "| 来源 | 标题 | 页 | OCR 页 | 规则命中 |",
                  "| --- | --- | --- | --- | --- |"]
        for item in run["scanned_new"]:
            ocr = item.get("ocr") or {}
            report.append("| %s | %s | %s | %s | %d |" % (
                item["source"], item["title"][:48], item.get("pages"),
                (ocr.get("pages") or 0), len(ocr.get("hits") or [])))
        (REPORTS / ("collector_%s_%s.md" % (today, label))).write_bytes("\n".join(report).encode("utf-8"))
        if not args.no_notify:
            notify("合同语料采集：新增 %d 份扫描件，OCR 完成，现行规则命中 %d 处。细节在本轮采集报告。"
                   % (len(run["scanned_new"]), hits_total))
    print(json.dumps({"stage": "done", "status": "STALLED" if stalled else "OK", "stalled": stalled,
                      "scanned_new": scanned_count, "text_docs": text_count, "hits": hits_total,
                      "errors": err_count}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
