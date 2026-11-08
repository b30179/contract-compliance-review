"""只读 LLM 接缝体检：不读取 key 值、不联网、不写配置或账本。"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.llm import LLMConfig

PREFIX = 'CONTRACT_REVIEW_LLM_'


def inspect_configuration(environment=None):
    env = os.environ if environment is None else environment
    config = LLMConfig.from_environment(env, read_key=False)
    checks = []

    def check(name, status, value, missing, advice):
        checks.append(dict(name=name, status=status, value=value, missing=missing, advice=advice))

    provider_ok = config.provider in {'deepseek', 'qwen', 'minimax'}
    check('provider', ('configured' if PREFIX + 'PROVIDER' in env else 'default') if provider_ok else 'invalid',
          config.provider if provider_ok else '不支持的值（不回显）', '' if provider_ok else '受支持的提供商',
          '按作者另行授权选择提供商；默认deepseek，不自动换供应商。')
    try:
        budget = Decimal(env.get(PREFIX + 'BUDGET_CNY', '0'))
    except (InvalidOperation, TypeError, ValueError):
        budget = Decimal('0')
    try:
        maximum = int(env.get(PREFIX + 'MAX_REQUESTS', '0'))
    except (TypeError, ValueError):
        maximum = 0
    budget_cap, request_cap = (Decimal('2'), 5) if config.provider == 'deepseek' else (Decimal('5'), 3)
    budget_ok = provider_ok and budget.is_finite() and Decimal('0') < budget <= budget_cap
    requests_ok = provider_ok and 1 <= maximum <= request_cap
    # Probe existing policy with harmless in-memory values, without key lookup or calls.
    probe = replace(config, enabled=True, approved=True, budget_cny=Decimal('1'), max_requests=1)
    policy_problem = probe.approval_problem()
    endpoint_ok = replace(probe, authorization_scope='W3.1' if config.provider == 'deepseek' else 'W3').approval_problem() is None
    for name, setting, value in (('base_url', 'BASE_URL', config.base_url), ('model', 'MODEL', config.model)):
        check(name, ('configured' if PREFIX + setting in env else 'default') if endpoint_ok else 'needs_review',
              value if endpoint_ok else '配置组合尚未满足既有策略（不回显未核准值）',
              '' if endpoint_ok else '模型／协议／官方地址／授权范围需成套匹配',
              '沿用src/services/llm.py的既有白名单；DeepSeek还需AUTHORIZATION_SCOPE=W3.1。')
    key_present = PREFIX + 'API_KEY' in env
    check('key_placeholder', 'present_not_read' if key_present else 'missing',
          '变量名存在，未读取或验证其值' if key_present else '变量名不存在',
          '' if key_present else '作者另行配置专用key',
          '不要把key发到聊天或写入证据；本体检不会配key或核验有效性。')
    check('budget_cny', 'configured' if budget_ok else 'missing_or_invalid',
          str(budget) if budget_ok else None, '' if budget_ok else '有效且单独授权的金额上限',
          f'既有上限为{budget_cap}元；先取得作者授权，不因体检而启用。')
    check('max_requests', 'configured' if requests_ok else 'missing_or_invalid',
          maximum if requests_ok else None, '' if requests_ok else '有效且单独授权的次数上限',
          f'既有范围1至{request_cap}次；不得重置历史账本以续额度。')
    runtime = (ROOT / '.runtime').resolve()
    ledger = config.ledger_dir.resolve()
    contained = ledger != runtime and ledger.is_relative_to(runtime)
    check('ledger_directory', 'ok' if contained else 'invalid',
          {'relative_path': ledger.relative_to(ROOT).as_posix() if contained else '项目.runtime之外',
           'exists': ledger.is_dir(), 'content_read': False},
          '' if contained else '项目.runtime内的独立账本目录',
          '仅检查位置和存在性，不创建目录，不读写账本；实际目录由既有LLMConfig决定。')
    scope_matches = config.authorization_scope == ('W3.1' if config.provider == 'deepseek' else 'W3')
    authorization_status = ('closed' if not config.enabled else 'unapproved' if not config.approved
                            else 'approved' if scope_matches else 'invalid_scope')
    missing_authorization = []
    if not (config.enabled and config.approved):
        missing_authorization.append('尚无本轮启用授权')
    if not scope_matches:
        missing_authorization.append('授权范围不匹配；DeepSeek须AUTHORIZATION_SCOPE=W3.1')
    check('authorization', authorization_status,
          {'enabled': config.enabled, 'approved': config.approved,
           'scope_matches': scope_matches},
          '；'.join(missing_authorization),
          '由作者另行决定；本脚本不变更ENABLED/APPROVED/授权范围。')
    return {'recorded_at': datetime.now().astimezone().isoformat(),
            'checks': checks, 'network_requests': 0, 'key_value_read': False,
            'ledger_writes': 0, 'configuration_writes': 0, 'enabled': config.enabled,
            'approved': config.approved, 'policy_satisfied': policy_problem is None and budget_ok and requests_ok,
            'message': '未启用（作者未开启）' if not config.enabled else '只读体检未调用模型；是否可调用仍由既有门禁判定。',
            'scope': '只检查当前进程环境，不加载.env、不验证凭据或额度余额、不保证供应商可用。'}


def main():
    print(json.dumps(inspect_configuration(), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
