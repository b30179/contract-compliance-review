"""Default offline protocol inspection; --call still requires operator approval.

Input must be an actual W2/W3 rule-result JSON, not a synthetic review. No
environment variable is modified and no key value is printed. This CLI never
resets the persistent <=3-request ledger.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.llm import LLMAdviser, LLMConfig


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="实际审查结果JSON；W3优先使用商务主题筛选后的display_rule_result，兼容W2状态。")
    parser.add_argument("--call", action="store_true", help="请求一次辅助建议；仍要求独立启用、审批、预算、次数和专用新key。")
    arguments = parser.parse_args()
    if arguments.call and arguments.input is None:
        parser.error("--call必须提供真实规则结果--input。")
    if arguments.input:
        try:
            content = json.loads(arguments.input.read_text(encoding="utf-8-sig"))
            if not isinstance(content, dict):
                raise ValueError("object required")
            rule_result = content.get("display_rule_result", content.get("rule_result", content))
        except (OSError, ValueError, TypeError):
            print(json.dumps({"dry_run": not arguments.call, "error": "无法读取有效的规则结果JSON；未发送请求。"}, ensure_ascii=False))
            raise SystemExit(2)
    else:
        rule_result = {}
    configuration = LLMConfig.from_environment(read_key=False)
    result = LLMAdviser(None if arguments.call else configuration).advise(
        rule_result, mode="auto" if arguments.call else "rule_based")
    print(json.dumps({"dry_run": not arguments.call, "result": result,
                      "configuration": {"enabled": configuration.enabled, "approved": configuration.approved,
                                        "configured_model": configuration.model,
                                        "configured_provider": configuration.provider,
                                        "configured_protocol": configuration.protocol,
                                        "base_url": configuration.base_url,
                                        "approval_problem": configuration.approval_problem(),
                                        "required_environment_names": ["CONTRACT_REVIEW_LLM_" + name for name in
                                            ("PROVIDER", "PROTOCOL", "ENABLED", "APPROVED", "BUDGET_CNY", "MAX_REQUESTS", "API_KEY")],
                                        "note": "上述配置必须由主人独立授权后设置；此命令不设置、不回显key。"}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
