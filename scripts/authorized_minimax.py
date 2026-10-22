"""Explicit W3 trial: credential via non-echoing stdin, only in process env.

Never pass the credential on the command line or save it in an evidence file.
The operator must authorize this bounded trial; a subscription is not treated
as proof that a particular API request is free.
"""
from __future__ import annotations

import argparse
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["probe", "serve"])
    parser.add_argument("--authorize-five-cny-three-calls", action="store_true", required=True)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--protocol", choices=["openai", "anthropic"], default="anthropic")
    parser.add_argument("--model", default="MiniMax-M3.1-Flash")
    parser.add_argument("--base-url", default="https://api.minimaxi.com/anthropic/v1")
    args = parser.parse_args()
    if args.action == "probe" and (not args.input or not args.evidence):
        parser.error("probe requires an actual review input and a new evidence path")
    if args.evidence:
        path = args.evidence.resolve()
        if not path.is_relative_to(ROOT / "docs/reports/evidence/W3") or path.exists():
            parser.error("evidence must be a new file in docs/reports/evidence/W3")
    credential = os.environ.get("CONTRACT_REVIEW_LLM_API_KEY") or getpass.getpass("AUTHORIZED_MINIMAX_KEY (hidden): ")
    if not credential.strip():
        raise SystemExit("No credential supplied; no request sent.")
    os.environ.update(CONTRACT_REVIEW_LLM_PROVIDER="minimax", CONTRACT_REVIEW_LLM_PROTOCOL=args.protocol,
                      CONTRACT_REVIEW_LLM_MODEL=args.model, CONTRACT_REVIEW_LLM_BASE_URL=args.base_url,
                      CONTRACT_REVIEW_LLM_ENABLED="1", CONTRACT_REVIEW_LLM_APPROVED="1",
                      CONTRACT_REVIEW_LLM_BUDGET_CNY="5", CONTRACT_REVIEW_LLM_MAX_REQUESTS="3",
                      CONTRACT_REVIEW_LLM_API_KEY=credential)
    del credential
    if args.action == "serve":
        if args.evidence:
            log = args.evidence.open("x", encoding="utf-8", buffering=1)
            sys.stdout = log
            sys.stderr = log
        from src.api.app import main as serve
        serve()
        return
    from src.services.llm import LLMAdviser
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    rule = payload.get("display_rule_result", payload.get("rule_result", payload))
    started = time.perf_counter()
    result = LLMAdviser().advise(rule)
    evidence = {"source_review_id": payload.get("review_id"), "actual_call_elapsed_seconds": round(time.perf_counter() - started, 6),
                "authorization": "User authorized MiniMax trial; at most 3 requests, budget at most CNY 5.",
                "credential_handling": "non-echoing stdin to process-only environment; never saved", "result": result}
    with args.evidence.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(evidence, stream, ensure_ascii=False, indent=2)
    print(json.dumps(evidence, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
