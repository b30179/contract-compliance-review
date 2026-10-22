"""Run the bounded W3.1 trial without credentials in arguments or files."""
from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.runtime import configure_runtime

configure_runtime()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-w31-five-requests-two-cny", required=True, action="store_true")
    parser.add_argument("--state", choices=["live", "no-key", "invalid-key"], default="live")
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    log_path = args.log.resolve()
    if not log_path.is_relative_to(ROOT / "docs/reports/evidence/W3.1") or log_path.exists():
        parser.error("log must be a new W3.1 evidence file")
    # No system/user environment changes. This scope cannot reset legacy ledgers.
    os.environ.update(CONTRACT_REVIEW_LLM_PROVIDER="deepseek", CONTRACT_REVIEW_LLM_PROTOCOL="openai",
                      CONTRACT_REVIEW_LLM_MODEL="deepseek-flash", CONTRACT_REVIEW_LLM_BASE_URL="https://api.deepseek.com",
                      CONTRACT_REVIEW_LLM_ENABLED="1", CONTRACT_REVIEW_LLM_APPROVED="1",
                      CONTRACT_REVIEW_LLM_BUDGET_CNY="2", CONTRACT_REVIEW_LLM_MAX_REQUESTS="5",
                      CONTRACT_REVIEW_LLM_AUTHORIZATION_SCOPE="W3.1", CONTRACT_REVIEW_PORT="17860")
    if args.state == "live":
        credential = getpass.getpass("W3.1 DEEPSEEK KEY (hidden, process only): ")
        if not credential.strip():
            raise SystemExit("No credential; no server/request started.")
        os.environ["CONTRACT_REVIEW_LLM_API_KEY"] = credential
        del credential
    elif args.state == "invalid-key":
        # Deliberately invalid credential for a real HTTP authentication failure.
        os.environ["CONTRACT_REVIEW_LLM_API_KEY"] = "w31-deliberately-invalid-credential"
    else:
        os.environ.pop("CONTRACT_REVIEW_LLM_API_KEY", None)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("x", encoding="utf-8", buffering=1) as log:
        sys.stdout = log
        sys.stderr = log
        print("W3.1 server state:", args.state, flush=True)
        from src.api.app import main as serve
        serve()


if __name__ == "__main__":
    main()
