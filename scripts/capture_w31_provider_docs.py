"""Archive public primary documentation; does not read keys or invoke a model."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.runtime import configure_runtime
configure_runtime()
import httpx

URLS = {
    "first_call": "https://api-docs.deepseek.com/",
    "pricing_cny": "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/",
    "chat_completion": "https://api-docs.deepseek.com/api/create-chat-completion/",
    "json_mode": "https://api-docs.deepseek.com/guides/json_mode/",
    "thinking_mode": "https://api-docs.deepseek.com/guides/thinking_mode/",
    "privacy_scope": "https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html",
}

def main():
    out = ROOT / "docs/reports/evidence/W3.1/provider_docs"
    out.mkdir(parents=True, exist_ok=True)
    if (out / "manifest.json").exists():
        raise SystemExit("Existing evidence is retained; no repeat capture.")
    manifest = {"captured_at_utc": datetime.now(timezone.utc).isoformat(), "sources": []}
    with httpx.Client(trust_env=False, timeout=20, follow_redirects=False) as client:
        for name, url in URLS.items():
            response = client.get(url)
            path = out / (name + ".html")
            with path.open("xb") as stream:
                stream.write(response.content)
            manifest["sources"].append({"url": url, "http_status": response.status_code,
                                         "saved_file": path.name, "bytes": len(response.content),
                                         "sha256": hashlib.sha256(response.content).hexdigest()})
    manifest["verified_facts"] = {
        "endpoint": "POST https://api.deepseek.com/chat/completions",
        "model_argument": "deepseek-flash",
        "documented_version_is_not_response_model": "DeepSeek-V4.1-Flash-1017",
        "thinking": {"type": "disabled"}, "response_format": {"type": "json_object"},
        "json_prompt_requires_example": True,
        "peak_cny_per_million": {"input_cache_miss": 2, "input_cache_hit": 0.04, "output": 8},
        "reservation_policy": "Peak all-cache-miss upper hold; not a supplier invoice.",
        "prompt_tokens_includes_hit_and_miss": True,
        "unknown_usage_remains_null": True,
        "privacy_limit": "Consumer policy excludes developers' downstream end-user data rules; API processing location and retention are not established by domain name.",
    }
    with (out / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if any(s["http_status"] != 200 for s in manifest["sources"]):
        raise SystemExit("Some primary documents were not retrieved successfully; inspect manifest.")

if __name__ == "__main__":
    main()
