"""One explicitly requested DeepSeek probe on one retained public clause.

The key is accepted only via a dedicated process environment or hidden input.
No source, command-line argument or evidence contains the credential.
This new authorization does not reset the previous MiniMax request ledger.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import getpass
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
from src.services.llm import LLMConfig, _SYSTEM, _prepare, _safe_provider_error, _strict_json, _usage, _validate


def main() -> None:
    out = ROOT / "docs/reports/evidence/W3/deepseek_probe.json"
    ledger = ROOT / ".runtime/llm/deepseek-probe-20261022"
    ledger.mkdir(parents=True, exist_ok=True)
    if out.exists() or (ledger / "request-1.json").exists():
        raise SystemExit("Probe evidence/request slot exists; this command does not retry or reset it.")
    saved = ROOT / "data/reviews/b4ea48c2-101b-44d5-ab71-5310b58d1407/result.json"
    document = json.loads(saved.read_text(encoding="utf-8"))
    rule = document["display_rule_result"]
    clauses, _ = _prepare(rule)
    selected = next((item for item in clauses if item.get("rule_type") == "付款"), clauses[1])
    body = {"model": "deepseek-flash", "messages": [
        {"role": "system", "content": _SYSTEM + '\n本次最多1条建议；只返回json，格式示例：{"suggestions":[]}。'},
        {"role": "user", "content": json.dumps({"untrusted_contract_data": [selected]}, ensure_ascii=False)}],
        "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"},
        "max_tokens": 500, "stream": False}
    input_upper = len(json.dumps(body, ensure_ascii=False).encode("utf-8")) + 1024
    upper_usd = (Decimal(input_upper) * Decimal("0.30") + Decimal(500) * Decimal("1.20")) / 1_000_000
    if upper_usd > Decimal("0.02"):
        raise SystemExit("Minimal probe exceeds its USD 0.02 conservative reservation; no key read/request.")
    credential = os.environ.get("CONTRACT_REVIEW_DEEPSEEK_API_KEY") or getpass.getpass("AUTHORIZED_DEEPSEEK_KEY (hidden): ")
    if not credential.strip():
        raise SystemExit("No credential; no request.")
    os.environ["CONTRACT_REVIEW_DEEPSEEK_API_KEY"] = credential
    del credential
    record = {"authorization": "User explicitly requested one DeepSeek test with this newly supplied key.",
              "created_at_utc": datetime.now(timezone.utc).isoformat(), "attempted_calls": 1,
              "configured_model": "deepseek-flash", "model": None, "status": "failed",
              "successful_calls": 0, "usage": {name: None for name in ("prompt_tokens", "completion_tokens", "total_tokens")},
              "scope": "Single public clause connectivity/schema/evidence test, not a complete contract LLM review or UI provider switch.",
              "source_review_id": document["review_id"], "source_input_sha256": document["input_sha256"],
              "provided_clause_indices": [selected["clause_index"]], "document_clause_count": len(clauses),
              "conservative_upper_usd": str(upper_usd), "reservation_is_actual_charge": False,
              "max_output_tokens": 500, "suggestions": []}
    with (ledger / "request-1.json").open("x", encoding="utf-8") as stream:
        json.dump({**record, "status": "reserved_before_send"}, stream, ensure_ascii=False, indent=2)

    async def request():
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(12, connect=3)) as client:
            async with client.stream("POST", "https://api.deepseek.com/chat/completions", json=body,
                                      headers={"Authorization": "Bearer " + os.environ["CONTRACT_REVIEW_DEEPSEEK_API_KEY"]}) as response:
                content = bytearray()
                async for part in response.aiter_bytes():
                    content.extend(part)
                    if len(content) > 200000:
                        raise ValueError("response_too_large")
                payload = _strict_json(content.decode("utf-8"))
                return response.status_code, payload

    started = time.perf_counter()
    try:
        status, payload = asyncio.run(asyncio.wait_for(request(), timeout=12))
        record["http_status"] = status
        if not isinstance(payload, dict):
            raise ValueError("invalid_provider_schema")
        if status != 200:
            config = LLMConfig(api_key=os.environ["CONTRACT_REVIEW_DEEPSEEK_API_KEY"])
            record["provider_error"] = _safe_provider_error(payload, config, status)
            raise ValueError("provider_http_error")
        actual_model = payload.get("model")
        if not isinstance(actual_model, str) or not actual_model:
            raise ValueError("missing_model")
        record["model"] = actual_model
        record["usage"] = _usage(payload.get("usage"))
        record["cache_usage"] = {name: payload["usage"][name] for name in ("prompt_cache_hit_tokens", "prompt_cache_miss_tokens")
                                 if isinstance(payload.get("usage"), dict) and isinstance(payload["usage"].get(name), int)}
        choices = payload.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or choices[0].get("finish_reason") != "stop":
            raise ValueError("incomplete_response")
        record["suggestions"] = _validate(choices[0]["message"]["content"], [selected])
        if len(record["suggestions"]) > 1:
            raise ValueError("too_many_suggestions")
        record.update(status="success", successful_calls=1)
    except Exception as error:
        record["failure_type"] = type(error).__name__  # Never persist exception text/headers/body.
        record["suggestions"] = []
    finally:
        os.environ.pop("CONTRACT_REVIEW_DEEPSEEK_API_KEY", None)
    record["elapsed_seconds"] = round(time.perf_counter() - started, 6)
    record["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    with (ledger / "completion-1.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    print(json.dumps(record, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
