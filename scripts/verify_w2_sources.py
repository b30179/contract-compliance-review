"""Audit W2 downloads against preserved originals and the pre-W2 inventory."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/reports/evidence/W2"
SOURCES = {
    "beijing-official-contracts": ("www.beijing.gov.cn", ".text_box", "BeijingGov-NC-Attribution"),
    "beijing-market-contracts": ("scjgj.beijing.gov.cn", ".view", "BeijingSAMR-NC-Attribution"),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    baseline = json.loads((EVIDENCE / "raw_inventory_before.json").read_text(encoding="utf-8"))
    entries = baseline if isinstance(baseline, list) else baseline.get("files", baseline.get("inventory", []))
    if not entries:
        raise ValueError("Missing nonempty pre-W2 inventory")
    for entry in entries:
        path = ROOT / entry["path"]
        if not path.is_file() or digest(path) != entry["sha256"]:
            raise ValueError("An existing raw file changed: " + entry["path"])
    records = []
    requests = []
    for dataset in SOURCES:
        folder = ROOT / "data/raw/chinese_contracts" / dataset
        normalized_file = folder / "normalized_contracts.jsonl"
        if not normalized_file.is_file():
            continue
        with normalized_file.open(encoding="utf-8") as stream:
            records.extend(json.loads(line) for line in stream if line.strip())
        with (folder / "logs/requests.jsonl").open(encoding="utf-8") as stream:
            requests.extend(json.loads(line) for line in stream if line.strip())
    ids: set[str] = set()
    texts: set[str] = set()
    for row in records:
        source = row["source"]
        host, selector, license_id = SOURCES[source["dataset"]]
        data = ROOT / "data/raw/chinese_contracts" / source["dataset"]
        assert row["record_kind"] == "contract" and row["document_status"] == "public_template"
        assert row["language"] == "zh" and row["risk_score"] is None
        assert row["record_id"] not in ids
        ids.add(row["record_id"])
        original = (ROOT / source["path"]).resolve()
        assert original.is_relative_to(data.resolve()) and original.is_file()
        assert digest(original) == source["raw_sha256"]
        soup = BeautifulSoup(original.read_bytes(), "html.parser")
        body = soup.select_one(selector)
        assert body is not None and body.get_text("\n", strip=True) == row["text"]
        extracted = ROOT / source["extracted_text_path"]
        assert extracted.read_text(encoding="utf-8") == row["text"]
        assert digest(extracted) == source["text_sha256"]
        normalized = "".join(row["text"].split())
        text_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        texts.add(text_hash)
        assert source["license"] == license_id
        assert source["license_url"] and source["license_note"] and source["downloaded_at_utc"]
        assert urlsplit(source["upstream_url"]).hostname == host
        assert row["fulltext_quality"]["complete_body"]
        for attachment in source["attachments"]:
            path = data / attachment["path"]
            assert path.is_file() and digest(path) == attachment["sha256"]
    sys.path.insert(0, str(ROOT))
    from src.data_loader.chinese_contracts import load_chinese_contracts
    retained, diagnostics = load_chinese_contracts(ROOT)
    counts = Counter(row["type"] for row in retained)
    assert len(retained) >= 50 and set(counts) == {"采购", "销售", "劳务", "租赁", "其他"}, counts
    previous: dict[str, datetime] = {}
    intervals = []
    short_intervals = []
    for event in sorted(requests, key=lambda event: event["utc"]):
        host = urlsplit(event["url"]).netloc
        when = datetime.fromisoformat(event["utc"])
        if host in previous:
            elapsed = (when - previous[host]).total_seconds()
            intervals.append(elapsed)
            if elapsed < 2:
                short_intervals.append({"url": event["url"], "seconds": elapsed,
                                        "method": event.get("method"), "utc": event["utc"]})
        previous[host] = when
    result = {"verified_at": datetime.now().astimezone().isoformat(),
              "baseline_raw_files_unchanged": len(entries), "complete_chinese_templates": len(retained),
              "raw_source_records": len(records), "source_counts": dict(Counter(r["source"]["dataset"] for r in records)),
              "source_type_counts": dict(counts), "unique_raw_complete_texts": len(texts),
              "deduplicated_aliases": diagnostics["deduplicated_aliases"],
              "original_html_and_derived_text_equal": True,
              "attachment_hashes_match": True, "logged_requests": len(requests),
              "minimum_logged_request_interval_seconds": min(intervals) if intervals else None,
              "intervals_under_two_seconds": short_intervals,
              "interval_note": "Report historical discovery-probe exceptions honestly; do not rewrite request logs to make a throttle claim pass."}
    processed_manifest = ROOT / "data/processed/manifest.json"
    if processed_manifest.is_file():
        manifest = json.loads(processed_manifest.read_text(encoding="utf-8"))
        result["processed_type_counts"] = manifest["derived_outputs"]["chinese_classification"]["type_counts"]
    (EVIDENCE / "source_verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "deduplicated_aliases"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
