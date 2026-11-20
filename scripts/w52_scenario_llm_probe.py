"""W52 probe: one real LLM scenario classification, with an honest receipt.

Usage
  python scripts/w52_scenario_llm_probe.py --dry-run      # offline, no quota
  python scripts/w52_scenario_llm_probe.py                 # real call, W3.1 ledger

The receipt lands in docs/reports/evidence/W52/scenario_llm.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agents.scenario import classify_scenario  # noqa: E402
from src.agents.scenario_llm import classify_scenario_with_llm  # noqa: E402
from src.services.llm import LLMConfig  # noqa: E402

DEFAULT_PDF = ROOT / "data/raw/chinese_contracts/beijing-official-contracts/originals/67e646e941ecec12898cad9e.pdf"
DEFAULT_OUT = ROOT / "docs/reports/evidence/W52/scenario_llm.json"
PRICE_INPUT_CNY_PER_TOKEN = 2.0 / 1_000_000
PRICE_OUTPUT_CNY_PER_TOKEN = 8.0 / 1_000_000


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def extract_text(pdf: Path, max_chars: int) -> tuple[str, int, str]:
    import pdfplumber
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    pages = 0
    chunks: list[str] = []
    with pdfplumber.open(str(pdf)) as document:
        pages = len(document.pages)
        for page in document.pages:
            chunks.append(page.extract_text() or "")
            if sum(len(c) for c in chunks) >= max_chars:
                break
    return ("".join(chunks)[:max_chars], pages, digest)


def fake_transport(url: str, body: dict, headers: dict, timeout_seconds: float) -> dict:
    text = body["messages"][1]["content"]
    label = "服务"
    for candidate in ("销售", "采购", "服务", "雇佣", "合作"):
        if candidate in text:
            label = candidate
            break
    return {"model": "deepseek-flash",
            "choices": [{"message": {"content": json.dumps(
                {"classification": {"label": label, "confidence": 0.5,
                                    "evidence": "合同", "reason": "离线假响应"}},
                ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", default=str(DEFAULT_PDF))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--labels", default="销售,采购,服务,雇佣,合作")
    parser.add_argument("--max-chars", type=int, default=6000)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.dry_run:
        for key, value in load_env(ROOT / ".env").items():
            os.environ.setdefault(key, value)
    pdf = Path(args.pdf)
    labels = tuple(part.strip() for part in args.labels.split(",") if part.strip())
    text, pages, sha = extract_text(pdf, args.max_chars)
    deterministic = classify_scenario(text, environment={"CONTRACT_REVIEW_SCENARIO_LABELS": ",".join(labels)})

    transport = fake_transport if args.dry_run else None
    config = None
    dry_ledger = None
    if args.dry_run:
        from decimal import Decimal
        from src.services.llm import DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
        dry_ledger = ROOT / ".runtime" / ("w52-dryrun-ledger-" + time.strftime("%H%M%S"))
        config = LLMConfig(enabled=True, approved=True, budget_cny=Decimal("2"), max_requests=5,
                           api_key="dry-run-not-a-real-key", provider="deepseek", protocol="openai",
                           model=DEEPSEEK_MODEL, base_url=DEEPSEEK_BASE_URL, ledger_dir=dry_ledger,
                           timeout_seconds=5.0, authorization_scope="W3.1")
    started = time.monotonic()
    decision = classify_scenario_with_llm(text, labels=labels, transport=transport, config=config)
    elapsed_ms = int((time.monotonic() - started) * 1000)

    receipt: dict[str, object] = {
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "mode": "dry_run" if args.dry_run else "real_call",
        "pdf": {"path": str(pdf), "sha256": sha, "pages": pages,
                "chars_used": len(text), "max_chars": args.max_chars},
        "labels": list(labels),
        "deterministic": {k: deterministic.get(k) for k in ("label", "method", "confidence", "reason")},
        "llm": {k: decision.get(k) for k in ("label", "method", "confidence", "reason", "fallback_reason")},
        "llm_evidence": decision.get("evidence"),
        "agreement": decision.get("label") == deterministic.get("label"),
        "elapsed_ms": elapsed_ms,
        "external_requests": 0 if args.dry_run else 1,
        "provider_response_calls": 0 if args.dry_run else 1,
    }
    meta = decision.get("llm") or {}
    receipt["llm_meta"] = {k: meta.get(k) for k in
                           ("attempted", "succeeded", "model", "usage", "latency_ms", "ledger_record",
                            "input_upper_bytes", "reserved_upper_cost_cny", "prompt_sha256", "failure_code")}
    usage = (meta.get("usage") or {}) if isinstance(meta.get("usage"), dict) else {}
    if usage:
        actual = (float(usage.get("prompt_tokens", 0)) * PRICE_INPUT_CNY_PER_TOKEN
                  + float(usage.get("completion_tokens", 0)) * PRICE_OUTPUT_CNY_PER_TOKEN)
        receipt["actual_cost_cny_from_usage"] = round(actual, 6)
    if dry_ledger is not None:
        import shutil
        receipt["dry_run_ledger"] = str(dry_ledger)
        shutil.rmtree(dry_ledger, ignore_errors=True)
        receipt["dry_run_ledger_cleaned"] = not dry_ledger.exists()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out), "mode": receipt["mode"], "label": decision.get("label"),
                      "method": decision.get("method"), "agreement": receipt["agreement"],
                      "fallback_reason": decision.get("fallback_reason")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
