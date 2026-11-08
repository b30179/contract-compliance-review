from collections import UserDict
from dataclasses import replace
import json
from pathlib import Path
import socket

import pytest

from scripts import w16_llm_preflight as preflight
from src.services.llm import LLMConfig

P = preflight.PREFIX


def checks(environment):
    return {row['name']: row for row in preflight.inspect_configuration(environment)['checks']}


def authorized_settings():
    return {P + 'ENABLED': '1', P + 'APPROVED': '1', P + 'PROVIDER': 'deepseek',
            P + 'AUTHORIZATION_SCOPE': 'W3.1', P + 'BUDGET_CNY': '1', P + 'MAX_REQUESTS': '1'}


def test_closed_defaults_report_every_missing_item_without_loading_dotenv():
    result = preflight.inspect_configuration({})
    rows = {row['name']: row for row in result['checks']}
    assert len(rows) == 8
    assert rows['provider']['value'] == 'deepseek'
    assert rows['base_url']['value'] == 'https://api.deepseek.com'
    assert rows['model']['value'] == 'deepseek-flash'
    assert rows['key_placeholder']['status'] == 'missing'
    assert rows['budget_cny']['missing'] and rows['max_requests']['missing']
    assert rows['authorization']['status'] == 'closed'
    assert rows['ledger_directory']['status'] == 'ok'
    assert result['message'] == '未启用（作者未开启）'
    assert result['network_requests'] == result['ledger_writes'] == result['configuration_writes'] == 0


def test_no_key_value_lookup_even_when_other_gates_are_complete():
    class Guarded(UserDict):
        def __contains__(self, key):
            return key in self.data

        def __getitem__(self, key):
            assert key != P + 'API_KEY', '不许读取key值'
            return super().__getitem__(key)

    environment = Guarded({**authorized_settings(), P + 'API_KEY': 'fixture-unread-secret'})
    result = preflight.inspect_configuration(environment)
    assert result['key_value_read'] is False
    assert next(row for row in result['checks'] if row['name'] == 'key_placeholder')['status'] == 'present_not_read'
    assert 'fixture-unread-secret' not in json.dumps(result)


@pytest.mark.parametrize('name,value', [('BUDGET_CNY', 'NaN'), ('BUDGET_CNY', 'Infinity'),
                                      ('BUDGET_CNY', '0'), ('BUDGET_CNY', '2.01'),
                                      ('MAX_REQUESTS', '0'), ('MAX_REQUESTS', '6'), ('MAX_REQUESTS', 'bad')])
def test_existing_budget_and_request_caps_are_not_relaxed(name, value):
    environment = {**authorized_settings(), P + name: value}
    row = checks(environment)['budget_cny' if name == 'BUDGET_CNY' else 'max_requests']
    assert row['status'] == 'missing_or_invalid'
    assert preflight.inspect_configuration(environment)['policy_satisfied'] is False


def test_unknown_endpoint_and_model_are_not_echoed():
    environment = {**authorized_settings(), P + 'BASE_URL': 'https://private.invalid/private-secret',
                   P + 'MODEL': 'private-model-secret'}
    output = json.dumps(preflight.inspect_configuration(environment), ensure_ascii=False)
    assert 'private-secret' not in output and 'private-model-secret' not in output
    assert checks(environment)['base_url']['status'] == 'needs_review'


def test_ledger_outside_runtime_is_rejected(monkeypatch, tmp_path):
    config = replace(LLMConfig(), ledger_dir=tmp_path / 'outside')
    monkeypatch.setattr(preflight, 'ROOT', tmp_path / 'project')
    monkeypatch.setattr(preflight.LLMConfig, 'from_environment', lambda *a, **k: config)
    assert checks({})['ledger_directory']['status'] == 'invalid'


def test_inspection_never_contacts_network_or_writes_files(monkeypatch, tmp_path):
    environment = authorized_settings()
    before = dict(environment)
    config = LLMConfig.from_environment(environment, read_key=False)
    config = replace(config, ledger_dir=tmp_path / '.runtime/new-ledger')
    monkeypatch.setattr(preflight, 'ROOT', tmp_path)
    monkeypatch.setattr(preflight.LLMConfig, 'from_environment', lambda *a, **k: config)
    def forbidden(*args, **kwargs):
        pytest.fail('只读体检不许联网或写文件')
    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(Path, 'mkdir', forbidden)
    monkeypatch.setattr(Path, 'write_text', forbidden)
    monkeypatch.setattr(Path, 'write_bytes', forbidden)
    result = preflight.inspect_configuration(environment)
    assert environment == before
    assert checks(environment)['ledger_directory']['value']['exists'] is False
    assert result['network_requests'] == result['ledger_writes'] == 0


def test_unapproved_switch_is_reported_without_automatic_authorization():
    rows = checks({P + 'ENABLED': '1'})
    assert rows['authorization']['status'] == 'unapproved'
    assert rows['authorization']['value']['approved'] is False


def test_enabled_flags_cannot_hide_wrong_authorization_scope():
    environment = authorized_settings()
    environment.pop(P + 'AUTHORIZATION_SCOPE')
    assert checks(environment)['authorization']['status'] == 'invalid_scope'
    assert checks(environment)['authorization']['missing']
