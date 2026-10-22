"""Collect explicitly reviewed public Beijing business-contract templates.

This collector reads public HTML pages and their linked original attachments.
It does not use the list API (its 403 is not bypassed), execute remote code,
install packages, overwrite raw files, or infer a contract from fragments.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib import error, parse, request, robotparser

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/chinese_contracts/beijing-official-contracts"
LICENSE_URL = "https://www.beijing.gov.cn/shouye/zdxx/202512/t20251226_4365275.html"
DATASET = "beijing-official-contracts"
SOURCE_HOST = "www.beijing.gov.cn"
CONTENT_SELECTOR = ".text_box"
PUBLISHER = "北京市人民政府网站（首都之窗）；北京市市场监督管理局合作共建"
LICENSE_ID = "BeijingGov-NC-Attribution"
AGENT = "ContractComplianceResearch/0.1"
LICENSE_NOTE = (
    "非商业学术研究及资料性公共免费信息用途；保留来源：北京市人民政府网站"
    "（首都之窗）及页面注明的原制定机关；不曲解、修改合同原意；"
    "不得商业化、搭建镜像或冒充官方；不标注为 MIT、CC0 或其他开放许可证。"
)


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def append_log(name: str, item: dict) -> None:
    with (DATA / "logs" / name).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(item, ensure_ascii=False) + "\n")


class Collector:
    def __init__(self) -> None:
        self.robots = robotparser.RobotFileParser()
        robots_events = [json.loads(line) for line in (DATA / "logs/requests.jsonl").open(encoding="utf-8") if line.strip()]
        robots_status = next((item.get("status") for item in robots_events if item.get("path") == "evidence/robots.txt"), None)
        if robots_status == 404:
            # HTTP 404 means no published robots rules; retain the response as evidence.
            self.robots.parse([])
        elif robots_status == 200:
            self.robots.parse((DATA / "evidence/robots.txt").read_text(encoding="utf-8").splitlines())
        else:
            raise RuntimeError("robots.txt status was not reviewed: " + str(robots_status))
        self.last_request: dict[str, float] = {}
        self.consecutive_failures = 0
        (DATA / "records").mkdir(exist_ok=True)
        (DATA / "texts").mkdir(exist_ok=True)

    def fetch(self, url: str, relative: str) -> tuple[bytes, dict]:
        parts = parse.urlsplit(url)
        if parts.scheme != "https" or parts.netloc != SOURCE_HOST:
            raise RuntimeError("Unreviewed host or scheme: " + url)
        if "/quickQuery/" in parts.path:
            raise RuntimeError("The list API was forbidden; API access is disabled.")
        if not self.robots.can_fetch(AGENT, url):
            raise RuntimeError("robots.txt disallows: " + url)
        target = DATA / relative
        if target.exists():
            body = target.read_bytes()
            return body, {"url": url, "path": relative, "sha256": sha(body), "size_bytes": len(body), "cached": True}
        for attempt in range(1, 3):
            time.sleep(max(0, 2.1 - (time.monotonic() - self.last_request.get(parts.netloc, -100))))
            self.last_request[parts.netloc] = time.monotonic()
            observed_at = utc()
            try:
                with request.urlopen(request.Request(url, headers={"User-Agent": AGENT}), timeout=25) as response:
                    body = response.read(32_000_001)
                    status = response.status
                    final_url = response.geturl()
                    content_type = response.headers.get("Content-Type", "")
                    if len(body) > 32_000_000:
                        raise RuntimeError("Attachment exceeds the 32 MB per-file bound")
                if parse.urlsplit(final_url).netloc != parts.netloc:
                    raise RuntimeError("External redirect needs a separate license review")
            except error.HTTPError as exception:
                body = exception.read(500_000)
                status = exception.code
                final_url = exception.geturl()
                content_type = exception.headers.get("Content-Type", "")
            except Exception as exception:
                self.consecutive_failures += 1
                append_log("requests.jsonl", {"utc": observed_at, "url": url, "method": "GET", "attempt": attempt, "error": str(exception)})
                if self.consecutive_failures >= 3 or attempt == 2:
                    raise
                continue
            record = {"utc": observed_at, "url": url, "final_url": final_url, "method": "GET", "attempt": attempt, "status": status, "content_type": content_type, "size_bytes": len(body), "sha256": sha(body), "path": relative}
            append_log("requests.jsonl", record)
            if status == 200:
                with target.open("xb") as stream:
                    stream.write(body)
                self.consecutive_failures = 0
                return body, record
            self.consecutive_failures += 1
            if status in (401, 403):
                raise PermissionError(f"Access restricted (HTTP {status}); not bypassing: {url}")
            if self.consecutive_failures >= 3:
                raise RuntimeError("Three consecutive requests failed; collection stopped")
            if attempt == 2:
                raise RuntimeError(f"HTTP {status} after at most two attempts: {url}")
        raise AssertionError("unreachable")

    def collect(self, candidate: dict) -> dict:
        url = candidate["url"]
        official_id = Path(parse.urlsplit(url).path).stem
        if not re.fullmatch(r"(?:[a-f0-9]{24}|t[0-9]{8}_[0-9]+)", official_id):
            raise ValueError("Unexpected official contract identifier: " + url)
        if candidate["type"] not in {"采购", "销售", "劳务", "租赁", "其他"}:
            raise ValueError("Invalid source-reviewed type")
        record_path = DATA / "records" / (official_id + ".json")
        if record_path.exists():
            return json.loads(record_path.read_text(encoding="utf-8"))
        page_path = "pages/" + official_id + ".html"
        body, page_evidence = self.fetch(url, page_path)
        soup = BeautifulSoup(body, "html.parser")
        content = soup.select_one(CONTENT_SELECTOR)
        if content is None:
            raise ValueError("No complete contract body in " + CONTENT_SELECTOR + ": " + url)
        title_meta = soup.find("meta", attrs={"name": "ArticleTitle"}) or soup.find("meta", attrs={"name": "description"})
        title = title_meta.get("content", "").strip() if title_meta else ""
        if not title:
            title = soup.title.get_text().split("_")[0].strip()
        if candidate.get("expected_title") and candidate["expected_title"] != title:
            raise ValueError(f"Title mismatch: expected {candidate['expected_title']!r}, received {title!r}")
        text = content.get_text("\n", strip=True)
        clause_hits = re.findall(r"第[一二三四五六七八九十百0-9]+[条章节]|(?:^|\n)\s*[一二三四五六七八九十]+[、．.]|(?:^|\n)\s*\d+[．.、]", text)
        cjk_count = len(re.findall(r"[\u3400-\u9fff]", text))
        signatures = re.findall(r"盖章|盖单位章|签章|签字|签名|签约日期|签订日期|法定代表人|委托代理人", text)
        party_markers = sorted(set(re.findall(r"甲方|乙方|承租人|出租人|买受人|出卖人|买方|卖方|发包人|承包人|委托人|受托人|托运人|承运人|采购人|供货人|寄存人|保管人|存货人|仓储人|定作人|承揽人|居间人|行纪人|托修方|承修方|委托方|受托方|供热方|用热方|供气方|用气方|委托单位|鉴定单位|检测单位", text)))
        quality = {"text_characters": len(text), "cjk_characters": cjk_count, "clause_marker_count": len(clause_hits), "signature_label_count": len(signatures), "party_markers": party_markers, "extraction_selector": CONTENT_SELECTOR, "table_count": len(content.find_all("table")), "image_count": len(content.find_all("img")), "extraction": "BeautifulSoup " + CONTENT_SELECTOR + ".get_text(separator='\\n', strip=True); tags and boundary whitespace only; original HTML retained", "complete_body": len(text) >= 700 and cjk_count >= 350 and len(clause_hits) >= 3 and len(signatures) >= 2 and len(party_markers) >= 2 and not content.find_all("img")}
        if not quality["complete_body"]:
            append_log("rejected.jsonl", {"utc": utc(), "url": url, "title": title, "reason": "fulltext_quality", "quality": quality})
            raise ValueError("Full contract validation failed for " + title + ": " + json.dumps(quality, ensure_ascii=False))
        attachments = []
        seen = set()
        for anchor in soup.find_all("a", href=True):
            attachment_url = parse.urljoin(url, anchor["href"])
            extension = Path(parse.urlsplit(attachment_url).path).suffix.lower()
            if parse.urlsplit(attachment_url).netloc != SOURCE_HOST or extension not in {".doc", ".docx", ".pdf"} or attachment_url in seen:
                continue
            seen.add(attachment_url)
            original_name = Path(parse.urlsplit(attachment_url).path).name
            relative = "originals/" + original_name
            _, evidence = self.fetch(attachment_url, relative)
            evidence["link_title"] = anchor.get("title", anchor.get_text(" ", strip=True))
            attachments.append(evidence)
        downloaded_at = page_evidence.get("utc")
        if not downloaded_at:
            for line in (DATA / "logs/requests.jsonl").read_text(encoding="utf-8").splitlines():
                event = json.loads(line)
                if event.get("path") == page_path and event.get("status") == 200:
                    downloaded_at = event["utc"]
                    break
        extracted_path = "texts/" + official_id + ".txt"
        text_bytes = text.encode("utf-8")
        with (DATA / extracted_path).open("xb") as stream:
            stream.write(text_bytes)
        normalized = {"record_id": DATASET + "-" + official_id, "contract_id": DATASET + "-" + official_id, "record_kind": "contract", "title": title, "text": text, "type": candidate["type"], "original_type": title, "type_method": "source_title_review_v1", "type_reason": candidate["type_reason"], "clauses": [], "risk_score": None, "risk_score_scale": None, "law_ref": [], "language": "zh", "document_status": "public_template", "fulltext_quality": quality, "source": {"dataset": DATASET, "path": (DATA.relative_to(ROOT) / page_path).as_posix(), "record_id": official_id, "upstream_url": url, "original_url": url, "license": LICENSE_ID, "license_url": LICENSE_URL, "downloaded_at_utc": downloaded_at, "license_note": LICENSE_NOTE, "sha256": sha(body), "raw_sha256": sha(body), "extracted_text_path": (DATA.relative_to(ROOT) / extracted_path).as_posix(), "text_sha256": sha(text_bytes), "publisher": PUBLISHER, "attachments": attachments}}
        with record_path.open("x", encoding="utf-8") as stream:
            json.dump(normalized, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        append_log("accepted.jsonl", {"utc": utc(), "official_id": official_id, "title": title, "type": candidate["type"], "text_characters": len(text), "attachments": len(attachments)})
        return normalized


def finalize() -> None:
    records = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((DATA / "records").glob("*.json"))]
    def compact(value: str) -> str:
        return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))

    # An official page can use an alias title for the same model number.
    # Prefer the title actually printed in the body and retain both raw records.
    records.sort(key=lambda record: (compact(record["title"]) not in compact(record["text"]), record["record_id"]))
    text_hashes: set[str] = set()
    model_numbers: dict[str, str] = {}
    accepted = []
    excluded_duplicates = []
    excluded_scope = []
    for record in records:
        if record["title"] == "京津冀地区电子产品维修服务合同":
            exclusion = {"record_id": record["record_id"], "title": record["title"], "reason": "manual_fulltext_review_explicit_life_consumption_electronics_not_business_scope", "source": record["source"]}
            excluded_scope.append(exclusion)
            append_log("rejected.jsonl", {"utc": utc(), **exclusion})
            continue
        normalized_text = compact(record["text"])
        codes = re.findall(r"(?:BF|GF)[—–－-]+\d{4}[—–－-]+\d{4}", normalized_text)
        model_number = re.sub(r"[—–－-]+", "-", codes[0]) if codes else None
        if model_number and model_number in model_numbers:
            duplicate = {"record_id": record["record_id"], "title": record["title"], "model_number": model_number, "retained_record_id": model_numbers[model_number], "reason": "same_official_model_number", "source": record["source"]}
            excluded_duplicates.append(duplicate)
            append_log("rejected.jsonl", {"utc": utc(), **duplicate})
            continue
        digest = sha(normalized_text.encode("utf-8"))
        if digest in text_hashes:
            append_log("rejected.jsonl", {"utc": utc(), "record_id": record["record_id"], "reason": "duplicate_fulltext"})
            continue
        text_hashes.add(digest)
        if model_number:
            model_numbers[model_number] = record["record_id"]
        accepted.append(record)
    types = dict(Counter(record["type"] for record in accepted))
    if len(accepted) < 50 or any(types.get(kind, 0) < 3 for kind in ("采购", "销售", "劳务", "租赁", "其他")):
        raise ValueError("P0 count/type gates have not been met: " + json.dumps(types, ensure_ascii=False))
    target = DATA / "normalized_contracts.jsonl"
    with target.open("x", encoding="utf-8") as stream:
        for record in accepted:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    manifest = {"dataset": DATASET, "created_at_utc": utc(), "document_status": "public_template", "license": LICENSE_ID, "license_url": LICENSE_URL, "license_note": LICENSE_NOTE, "records_path": target.relative_to(ROOT).as_posix(), "raw_record_count": len(records), "count": len(accepted), "types": types, "excluded_duplicates": excluded_duplicates, "excluded_scope": excluded_scope, "fulltext_quality": {"all_complete": all(record["fulltext_quality"]["complete_body"] for record in accepted), "deduplicated_by_whitespace_insensitive_fulltext_sha256": True, "official_model_numbers_deduplicated": True}, "records": [{"record_id": record["record_id"], "title": record["title"], "type": record["type"], "type_reason": record["type_reason"], "source": record["source"], "fulltext_quality": record["fulltext_quality"]} for record in accepted]}
    with (DATA / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"count": len(accepted), "types": types, "records_path": str(target)}, ensure_ascii=False), flush=True)


def main() -> None:
    global DATASET, DATA, SOURCE_HOST, CONTENT_SELECTOR, LICENSE_URL, LICENSE_ID, LICENSE_NOTE, PUBLISHER
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["beijing-official-contracts", "beijing-market-contracts"], default=DATASET)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--finalize", action="store_true")
    args = parser.parse_args()
    if args.dataset == "beijing-market-contracts":
        DATASET = args.dataset
        DATA = ROOT / "data/raw/chinese_contracts" / DATASET
        SOURCE_HOST = "scjgj.beijing.gov.cn"
        CONTENT_SELECTOR = ".view"
        LICENSE_URL = "https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html"
        LICENSE_ID = "BeijingSAMR-NC-Attribution"
        PUBLISHER = "北京市市场监督管理局网站"
        LICENSE_NOTE = "非商业学术研究及资料性公共免费信息用途；保留来源：北京市市场监督管理局网站及原制定机关；不曲解、修改合同原意；不得商业化或建立全部、局部镜像；要求停止转载时应协助删除；不标注为MIT、CC0。"
    if args.candidates:
        candidates = json.loads(args.candidates.read_text(encoding="utf-8"))
        if isinstance(candidates, dict):
            candidates = candidates["candidates"]
        collector = Collector()
        for candidate in candidates[: args.limit]:
            record = collector.collect(candidate)
            print(json.dumps({"record_id": record["record_id"], "title": record["title"], "type": record["type"], "characters": len(record["text"]), "attachments": len(record["source"]["attachments"])}, ensure_ascii=False), flush=True)
    if args.finalize:
        finalize()


if __name__ == "__main__":
    main()
