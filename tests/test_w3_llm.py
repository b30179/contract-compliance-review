"""Offline transport fixtures only: these tests are never real LLM evidence."""

from __future__ import annotations

import asyncio
import copy
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import httpx

from src.services.llm import (
    DEFAULT_MODEL, MINIMAX_BASE_URL, MINIMAX_MODEL, MINIMAX_ANTHROPIC_MODEL,
    MINIMAX_ANTHROPIC_BASE_URL, LLMAdviser, LLMConfig, ROOT,
    render_advisory_markdown,
)


def fixture_result():
    return {"text": "甲方按约支付费用。", "extraction_result": {"status": "success"},
            "report_result": {"status": "success", "markdown": "真实规则报告测试夹具"},
            "errors": [], "compliance_result": {"status": "success", "findings": [
                {"clause_index": 0, "clause_type": "付款", "text": "甲方按约支付费用。", "candidates": [
                    {"record_id": "fixture-law-1", "law_title": "中华人民共和国民法典",
                     "article_number": "第五百零九条", "text": "当事人应当按照约定全面履行自己的义务。"}]}]}}


def fixture_suggestion(**updates):
    return {"clause_index": 0, "suggested_type": "付款", "risk_level": "未判定",
            "evidence": "按约支付费用", "opinion": "建议人工核对付款条件与履行安排。",
            "law_record_ids": ["fixture-law-1"], **updates}


def fixture_response(*, suggestions=None, usage=True, model="qwen-plus-fixture-actual", content=None):
    result = {"model": model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant",
                "content": content if content is not None else json.dumps(
                    {"suggestions": [fixture_suggestion()] if suggestions is None else suggestions}, ensure_ascii=False)}}]}
    if usage:
        result["usage"] = {"prompt_tokens": 142, "completion_tokens": 68, "total_tokens": 210}
    return result


class NoSecretLookup(dict):
    def get(self, name, default=None):
        if name.endswith("API_KEY"):
            raise AssertionError("key must not be read before independent authorization")
        return super().get(name, default)


class LLMTests(unittest.TestCase):
    def setUp(self):
        (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="w3-llm-fixture-", dir=ROOT / ".runtime/tests")
        self.directory = Path(self.temporary.name)
        self.config = LLMConfig(enabled=True, approved=True, budget_cny=Decimal("5"), max_requests=3,
                                api_key="fictional-unit-test-secret", ledger_dir=self.directory / "ledger")
        self.requests = []

    def tearDown(self):
        self.temporary.cleanup()

    def adviser(self, response=None, *, config=None, status=200):
        def handler(request):
            self.requests.append(request)
            return httpx.Response(status, json=fixture_response() if response is None else response)
        return LLMAdviser(config or self.config, transport=httpx.MockTransport(handler))

    def assert_no_calls(self, result):
        self.assertEqual(result["attempted_calls"], 0)
        self.assertEqual(result["successful_calls"], 0)
        self.assertEqual(result["usage"], {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
        self.assertEqual(self.requests, [])

    def test_rule_mode_never_reads_environment_or_network(self):
        with patch("src.services.llm.LLMConfig.from_environment", side_effect=AssertionError("no config read")):
            self.assert_no_calls(LLMAdviser(self.config).advise(fixture_result(), "rule_based"))

    def test_missing_enable_or_approval_never_looks_up_key(self):
        prefix = "CONTRACT_REVIEW_LLM_"
        for env in ({}, {prefix + "ENABLED": "1"}, {prefix + "APPROVED": "1"}):
            with self.subTest(env=env):
                config = LLMConfig.from_environment(NoSecretLookup({prefix + "PROVIDER": "qwen", **env}))
                self.assert_no_calls(self.adviser(config=config).advise(fixture_result()))

    def test_invalid_budget_or_model_never_looks_up_key(self):
        prefix = "CONTRACT_REVIEW_LLM_"
        baseline = {prefix + "PROVIDER": "qwen", prefix + "ENABLED": "1", prefix + "APPROVED": "1",
                    prefix + "BUDGET_CNY": "5", prefix + "MAX_REQUESTS": "3"}
        for change in ({"BUDGET_CNY": "NaN"}, {"BUDGET_CNY": "6"}, {"MAX_REQUESTS": "4"},
                       {"MODEL": "unpriced-model"}, {"BASE_URL": "https://example.com/steal"}):
            with self.subTest(change=change):
                env = NoSecretLookup({**baseline, **{prefix + key: value for key, value in change.items()}})
                config = LLMConfig.from_environment(env)
                self.assert_no_calls(self.adviser(config=config).advise(fixture_result()))

    def test_missing_new_key_does_not_reuse_old_provider_key(self):
        prefix = "CONTRACT_REVIEW_LLM_"
        env = {prefix + "PROVIDER": "qwen", prefix + "ENABLED": "1", prefix + "APPROVED": "1", prefix + "BUDGET_CNY": "5",
               prefix + "MAX_REQUESTS": "3", "OPENAI_API_KEY": "old-not-authorized",
               "DASHSCOPE_API_KEY": "old-not-authorized"}
        config = LLMConfig.from_environment(env)
        self.assertIsNone(config.api_key)
        self.assert_no_calls(self.adviser(config=config).advise(fixture_result()))

    def test_success_uses_actual_model_and_usage_without_mutating_rules(self):
        original = fixture_result()
        before = copy.deepcopy(original)
        result = self.adviser().advise(original)
        self.assertEqual(original, before)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["model"], "qwen-plus-fixture-actual")
        self.assertEqual(result["configured_model"], DEFAULT_MODEL)
        self.assertEqual(result["attempted_calls"], 1)
        self.assertEqual(result["successful_calls"], 1)
        self.assertEqual(result["usage"]["total_tokens"], 210)
        sent = json.loads(self.requests[0].content)
        self.assertFalse(sent["enable_thinking"])
        self.assertEqual(sent["max_tokens"], 1500)
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        self.assertIn("不可信", sent["messages"][0]["content"])
        self.assertNotIn(self.config.api_key, json.dumps(sent))
        self.assertIn("待人工确认", render_advisory_markdown(result))

    def test_missing_usage_stays_unknown_and_is_not_inferred(self):
        payload = fixture_response(usage=False)
        result = self.adviser(payload).advise(fixture_result())
        self.assertEqual(result["status"], "success")
        self.assertTrue(all(value is None for value in result["usage"].values()))
        self.assertIn("未知", render_advisory_markdown(result))

    def test_partial_usage_does_not_sum_missing_total(self):
        payload = fixture_response()
        payload["usage"] = {"prompt_tokens": 142, "completion_tokens": 68}
        result = self.adviser(payload).advise(fixture_result())
        self.assertIsNone(result["usage"]["total_tokens"])
        self.assertEqual(result["usage"]["prompt_tokens"], 142)

    def test_empty_suggestions_are_valid_but_not_a_clean_bill(self):
        result = self.adviser(fixture_response(suggestions=[])).advise(fixture_result())
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["suggestions"], [])
        self.assertIn("不是法律事实", result["disclaimer"])

    def test_invalid_evidence_unknown_clause_and_law_are_rejected(self):
        for update in ({"evidence": "不存在于原文"}, {"evidence": ""}, {"clause_index": 88},
                       {"law_record_ids": ["fabricated-law"]}, {"risk_level": "安全"},
                       {"suggested_type": "41类全部实现"}):
            with self.subTest(update=update):
                config = replace(self.config, ledger_dir=self.directory / ("ledger-" + str(len(self.requests))))
                result = self.adviser(fixture_response(suggestions=[fixture_suggestion(**update)]), config=config).advise(fixture_result())
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["suggestions"], [])
                self.assertEqual(result["attempted_calls"], 1)
                self.assertEqual(result["usage"]["total_tokens"], 210)
                self.assertEqual(result["model"], "qwen-plus-fixture-actual")
                self.assertEqual(result["provider_response_calls"], 1)

    def test_invented_numbers_dates_titles_and_html_are_rejected(self):
        for opinion in ("建议改为2027年付款。", "建议支付百分之五十。", "建议按《虚构法》复核。",
                        "建议按照第六条复核。", "建议<script>偷取秘密</script>", "建议认定该合同无效。"):
            with self.subTest(opinion=opinion):
                config = replace(self.config, ledger_dir=self.directory / ("ledger-" + str(len(self.requests))))
                result = self.adviser(fixture_response(suggestions=[fixture_suggestion(opinion=opinion)]), config=config).advise(fixture_result())
                self.assertEqual(result["status"], "failed")

    def test_bad_json_duplicate_keys_and_extra_fields_are_rejected(self):
        for content in ("not JSON", '{"suggestions":[],"suggestions":[]}', '{"suggestions":[],"fact":"invented"}'):
            with self.subTest(content=content):
                config = replace(self.config, ledger_dir=self.directory / ("ledger-" + str(len(self.requests))))
                result = self.adviser(fixture_response(content=content), config=config).advise(fixture_result())
                self.assertEqual(result["status"], "failed")

    def test_http_failure_body_is_never_exposed_and_no_retry(self):
        result = self.adviser({"error": self.config.api_key}, status=401).advise(fixture_result())
        self.assertEqual(result["failure_code"], "provider_http_401")
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(result["attempted_calls"], 1)
        self.assertTrue(all(value is None for value in result["usage"].values()))
        self.assertNotIn(self.config.api_key, json.dumps(result))

    def test_transport_exception_never_exposes_secret_and_no_retry(self):
        def handler(_request):
            self.requests.append(_request)
            raise httpx.ConnectError("provider included " + self.config.api_key)
        result = LLMAdviser(self.config, transport=httpx.MockTransport(handler)).advise(fixture_result())
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failure_code"], "ConnectError")
        self.assertEqual(len(self.requests), 1)
        self.assertNotIn(self.config.api_key, json.dumps(result))

    def test_total_timeout_cancels_single_request(self):
        async def handler(request):
            self.requests.append(request)
            await asyncio.sleep(0.2)
            return httpx.Response(200, json=fixture_response())
        config = replace(self.config, timeout_seconds=0.01)
        result = LLMAdviser(config, transport=httpx.MockTransport(handler)).advise(fixture_result())
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failure_code"], "TimeoutError")
        self.assertEqual(len(self.requests), 1)

    def test_request_quota_survives_new_instances_and_failures(self):
        for _ in range(3):
            self.assertEqual(self.adviser(status=503).advise(fixture_result())["attempted_calls"], 1)
        result = self.adviser().advise(fixture_result())
        self.assertEqual(result["attempted_calls"], 0)
        self.assertEqual(result["failure_code"], "approved_request_limit_reached")
        self.assertEqual(len(self.requests), 3)
        records = [json.loads(path.read_text(encoding="utf-8")) for path in self.config.ledger_dir.glob("request-*.json")]
        self.assertEqual(len(records), 3)
        self.assertNotIn(self.config.api_key, json.dumps(records))

    def test_tiny_budget_fails_before_request(self):
        result = self.adviser(config=replace(self.config, budget_cny=Decimal("0.000001"))).advise(fixture_result())
        self.assert_no_calls(result)
        self.assertEqual(result["failure_code"], "approved_budget_too_small_for_conservative_reservation")

    def test_failed_rule_stages_skip_network(self):
        for stage in ("extraction_result", "compliance_result", "report_result"):
            with self.subTest(stage=stage):
                rule = fixture_result()
                rule[stage]["status"] = "error"
                self.assert_no_calls(self.adviser().advise(rule))

    def test_coverage_and_payload_truncation_are_disclosed(self):
        rule = fixture_result()
        findings = rule["compliance_result"]["findings"]
        findings[0]["text"] = "甲" * 1300
        findings.extend({"clause_index": index, "text": "甲方按约支付费用。", "clause_type": "付款", "candidates": []}
                        for index in range(1, 26))
        result = self.adviser(fixture_response(suggestions=[])).advise(rule)
        self.assertEqual(result["coverage"]["provided_clauses"], 24)
        self.assertEqual(result["coverage"]["omitted_clause_indices"], [24, 25])
        self.assertEqual(result["coverage"]["truncated_clause_indices"], [0])
        body = json.loads(self.requests[0].content)
        data = json.loads(body["messages"][1]["content"])
        self.assertEqual(len(data["untrusted_contract_data"][0]["text"]), 1200)

    def test_oversized_input_has_zero_requests(self):
        rule = fixture_result()
        rule["text"] = "甲" * 60001
        self.assert_no_calls(self.adviser().advise(rule))

    def test_rule_mode_cli_default_is_offline_and_no_keys_in_output(self):
        completed = subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "-B", "scripts/probe_llm.py"],
                                   cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["result"]["attempted_calls"], 0)

    def minimax_config(self, **updates):
        return replace(self.config, provider="minimax", model=MINIMAX_MODEL,
                       base_url=MINIMAX_BASE_URL, **updates)

    def test_minimax_provider_defaults_are_public_without_key_lookup(self):
        config = LLMConfig.from_environment(NoSecretLookup({"CONTRACT_REVIEW_LLM_PROVIDER": "minimax"}))
        self.assertEqual(config.provider, "minimax")
        self.assertEqual(config.model, MINIMAX_MODEL)
        self.assertEqual(config.base_url, MINIMAX_BASE_URL)
        self.assert_no_calls(self.adviser(config=config).advise(fixture_result()))

    def test_minimax_m3_protocol_uses_only_verified_parameters(self):
        result = self.adviser(fixture_response(model="MiniMax-M3-fixture-actual"),
                             config=self.minimax_config()).advise(fixture_result())
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["model"], "MiniMax-M3-fixture-actual")
        self.assertEqual(result["configured_provider"], "minimax")
        self.assertEqual(str(self.requests[0].url), "https://api.minimax.cn/v1/chat/completions")
        sent = json.loads(self.requests[0].content)
        self.assertEqual(sent["model"], "MiniMax-M3")
        self.assertEqual(sent["thinking"], {"type": "disabled"})
        self.assertTrue(sent["reasoning_split"])
        self.assertEqual(sent["max_completion_tokens"], 1500)
        self.assertEqual(sent["service_tier"], "standard")
        for key in ("response_format", "enable_thinking", "max_tokens", "temperature"):
            self.assertNotIn(key, sent)

    def test_provider_model_url_mismatch_blocks_before_key_lookup(self):
        prefix = "CONTRACT_REVIEW_LLM_"
        baseline = {prefix + "ENABLED": "1", prefix + "APPROVED": "1",
                    prefix + "BUDGET_CNY": "5", prefix + "MAX_REQUESTS": "3"}
        for settings in ({"PROVIDER": "minimax", "MODEL": "MiniMax-M2.7"},
                         {"PROVIDER": "minimax", "BASE_URL": "https://api.minimax.io/v1"},
                         {"PROVIDER": "minimax", "BASE_URL": "https://example.com/v1"},
                         {"PROVIDER": "qwen", "MODEL": MINIMAX_MODEL},
                         {"PROVIDER": "qwen", "BASE_URL": MINIMAX_BASE_URL},
                         {"PROVIDER": "unknown"}):
            with self.subTest(settings=settings):
                env = NoSecretLookup({**baseline, **{prefix + key: value for key, value in settings.items()}})
                config = LLMConfig.from_environment(env)
                self.assert_no_calls(self.adviser(config=config).advise(fixture_result()))

    def test_minimax_does_not_extract_json_from_thinking_or_markdown(self):
        for content in ('<think>hidden</think>{"suggestions":[]}', '```json\n{"suggestions":[]}\n```'):
            with self.subTest(content=content):
                config = self.minimax_config(ledger_dir=self.directory / ("minimax-" + str(len(self.requests))))
                result = self.adviser(fixture_response(content=content, model="MiniMax-M3"),
                                     config=config).advise(fixture_result())
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["failure_code"], "invalid_json")
                self.assertEqual(result["model"], "MiniMax-M3")

    def test_minimax_reasoning_field_is_not_stored_or_rendered(self):
        payload = fixture_response(model="MiniMax-M3")
        payload["choices"][0]["message"]["reasoning_content"] = "fixture-private-reasoning-not-output"
        result = self.adviser(payload, config=self.minimax_config()).advise(fixture_result())
        self.assertEqual(result["status"], "success")
        self.assertNotIn("fixture-private-reasoning", json.dumps(result))
        self.assertNotIn("fixture-private-reasoning", render_advisory_markdown(result))

    def test_minimax_cn_standard_reservation_is_not_actual_cost(self):
        config = self.minimax_config()
        result = self.adviser(fixture_response(model="MiniMax-M3"), config=config).advise(fixture_result())
        self.assertEqual(result["status"], "success")
        record = json.loads((config.ledger_dir / "request-1.json").read_text(encoding="utf-8"))
        self.assertEqual(record["configured_provider"], "minimax")
        self.assertFalse(record["reservation_is_actual_charge"])
        self.assertGreater(Decimal(record["reserved_upper_cost_cny"]), Decimal("0.0126"))
        self.assertIn("2.10元", record["pricing_basis"])
        self.assertIn("8.40元", record["pricing_basis"])
        self.assertIn("不是实际账单", record["pricing_basis"])

    def test_provider_switch_does_not_reset_persistent_request_limit(self):
        self.adviser().advise(fixture_result())
        self.adviser().advise(fixture_result())
        self.adviser(fixture_response(model="MiniMax-M3"), config=self.minimax_config()).advise(fixture_result())
        result = self.adviser(fixture_response(model="MiniMax-M3"), config=self.minimax_config()).advise(fixture_result())
        self.assertEqual(result["attempted_calls"], 0)
        self.assertEqual(result["failure_code"], "approved_request_limit_reached")
        self.assertEqual(len(self.requests), 3)

    def anthropic_config(self, **updates):
        return replace(self.config, provider="minimax", protocol="anthropic",
                       model=MINIMAX_ANTHROPIC_MODEL, base_url=MINIMAX_ANTHROPIC_BASE_URL, **updates)

    def anthropic_response(self, **updates):
        return {"type": "message", "role": "assistant", "model": "MiniMax-M3.1-Flash-fixture",
                "stop_reason": "end_turn", "content": [
                    {"type": "thinking", "thinking": "fixture-private-thought-never-store", "signature": "private-signature"},
                    {"type": "text", "text": json.dumps({"suggestions": [fixture_suggestion()]}, ensure_ascii=False)}],
                "usage": {"input_tokens": 123, "output_tokens": 456,
                          "cache_read_input_tokens": 200, "cache_creation_input_tokens": 0}, **updates}

    def test_anthropic_flash_protocol_matches_user_endpoint_and_headers(self):
        result = self.adviser(self.anthropic_response(), config=self.anthropic_config()).advise(fixture_result())
        self.assertEqual(result["status"], "success")
        request = self.requests[0]
        self.assertEqual(str(request.url), "https://api.minimaxi.com/anthropic/v1/messages")
        self.assertEqual(request.headers["anthropic-version"], "2023-06-01")
        self.assertEqual(request.headers["Authorization"], "Bearer " + self.config.api_key)
        self.assertEqual(request.headers["content-type"], "application/json")
        body = json.loads(request.content)
        self.assertIsInstance(body["system"], str)
        self.assertEqual([message["role"] for message in body["messages"]], ["user"])
        self.assertEqual(body["thinking"], {"type": "adaptive"})
        self.assertEqual(body["output_config"], {"effort": "low"})
        self.assertEqual(body["max_tokens"], 2500)
        for name in ("reasoning_split", "enable_thinking", "service_tier", "response_format", "max_completion_tokens"):
            self.assertNotIn(name, body)

    def test_anthropic_usage_preserves_actual_counts_and_unknown_total(self):
        config = self.anthropic_config()
        result = self.adviser(self.anthropic_response(), config=config).advise(fixture_result())
        self.assertEqual(result["usage"], {"prompt_tokens": 123, "completion_tokens": 456, "total_tokens": None})
        self.assertEqual(result["provider_usage"]["cache_read_input_tokens"], 200)
        self.assertIn("新增输入", result["usage_scope"])
        self.assertNotIn("fixture-private-thought", json.dumps(result))
        self.assertNotIn("private-signature", render_advisory_markdown(result))
        record = json.loads((config.ledger_dir / "request-1.json").read_text(encoding="utf-8"))
        self.assertEqual(record["configured_protocol"], "anthropic")
        self.assertEqual(record["provider_usage"]["output_tokens"], 456)
        self.assertNotIn("fixture-private-thought", json.dumps(record))
        self.assertIn("输入1.00元", record["pricing_basis"])
        self.assertIn("输出4.00元", record["pricing_basis"])

    def test_anthropic_max_tokens_stop_is_not_accepted_as_complete(self):
        result = self.adviser(self.anthropic_response(stop_reason="max_tokens"),
                             config=self.anthropic_config()).advise(fixture_result())
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failure_code"], "incomplete_model_response")
        self.assertEqual(result["model"], "MiniMax-M3.1-Flash-fixture")
        self.assertEqual(result["usage"]["completion_tokens"], 456)

    def test_anthropic_thinking_only_and_tool_output_do_not_become_advice(self):
        for blocks in ([{"type": "thinking", "thinking": "private"}],
                       [{"type": "tool_use", "name": "run_code", "input": {}}],
                       [{"type": "text", "text": '<think>private</think>{"suggestions":[]}'}]):
            with self.subTest(blocks=blocks):
                config = self.anthropic_config(ledger_dir=self.directory / ("anthropic-" + str(len(self.requests))))
                result = self.adviser(self.anthropic_response(content=blocks), config=config).advise(fixture_result())
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["suggestions"], [])

    def test_anthropic_defaults_and_mismatched_protocol_fail_before_key_read(self):
        prefix = "CONTRACT_REVIEW_LLM_"
        config = LLMConfig.from_environment(NoSecretLookup({prefix + "PROVIDER": "minimax", prefix + "PROTOCOL": "anthropic"}))
        self.assertEqual(config.model, MINIMAX_ANTHROPIC_MODEL)
        self.assertEqual(config.base_url, MINIMAX_ANTHROPIC_BASE_URL)
        baseline = {prefix + "ENABLED": "1", prefix + "APPROVED": "1",
                    prefix + "BUDGET_CNY": "5", prefix + "MAX_REQUESTS": "3",
                    prefix + "PROVIDER": "minimax", prefix + "PROTOCOL": "anthropic"}
        for changes in ({"MODEL": "MiniMax-M3"}, {"BASE_URL": MINIMAX_BASE_URL},
                        {"BASE_URL": "https://api.minimaxi.com/anthropic/v1/v1"},
                        {"PROVIDER": "qwen"}, {"PROTOCOL": "unknown"}):
            with self.subTest(changes=changes):
                env = NoSecretLookup({**baseline, **{prefix + key: value for key, value in changes.items()}})
                self.assert_no_calls(self.adviser(config=LLMConfig.from_environment(env)).advise(fixture_result()))

    def test_anthropic_http_diagnostic_uses_only_safe_numeric_code_and_type(self):
        response = {"base_resp": {"status_code": 2013, "status_msg": self.config.api_key},
                    "error": {"type": "invalid_request_error", "message": self.config.api_key}}
        result = self.adviser(response, config=self.anthropic_config(), status=400).advise(fixture_result())
        self.assertEqual(result["failure_code"], "provider_http_400")
        self.assertEqual(result["provider_error"]["code"], 2013)
        self.assertEqual(result["provider_error"]["type"], "invalid_request_error")
        self.assertNotIn(self.config.api_key, json.dumps(result))

    def test_anthropic_and_openai_share_the_same_three_request_ledger(self):
        self.adviser().advise(fixture_result())
        self.adviser(self.anthropic_response(), config=self.anthropic_config()).advise(fixture_result())
        self.adviser(self.anthropic_response(), config=self.anthropic_config()).advise(fixture_result())
        result = self.adviser(self.anthropic_response(), config=self.anthropic_config()).advise(fixture_result())
        self.assertEqual(result["attempted_calls"], 0)
        self.assertEqual(result["failure_code"], "approved_request_limit_reached")
        self.assertEqual(len(self.requests), 3)

    def test_http_402_keeps_sanitized_message_without_key_bearer_or_url(self):
        response = {"error": {"type": "billing_error", "code": "subscription_restricted",
                    "message": "套餐调用受限；key=" + self.config.api_key
                               + "; other=sk-other-fictional-secret; Bearer another-fictional-token; "
                                 "see https://example.com/private?token=fictional-query-secret"}}
        config = self.anthropic_config()
        result = self.adviser(response, config=config, status=402).advise(fixture_result())
        self.assertEqual(result["failure_code"], "provider_http_402")
        self.assertEqual(result["provider_error"]["code"], "subscription_restricted")
        self.assertIn("套餐调用受限", result["provider_error"]["message"])
        self.assertEqual(result["attempted_calls"], 1)
        self.assertEqual(result["successful_calls"], 0)
        self.assertEqual(result["provider_response_calls"], 0)
        self.assertIsNone(result["model"])
        self.assertTrue(all(value is None for value in result["usage"].values()))
        self.assertEqual(len(self.requests), 1)
        record = json.loads((config.ledger_dir / "request-1.json").read_text(encoding="utf-8"))
        self.assertEqual(record["provider_error"], result["provider_error"])
        text = json.dumps({"result": result, "ledger": record})
        rendered = render_advisory_markdown(result)
        self.assertIn("失败代码", rendered)
        self.assertIn("服务端诊断（已脱敏）", rendered)
        self.assertIn("套餐调用受限", rendered)
        for secret in (self.config.api_key, "sk-other-fictional-secret", "another-fictional-token",
                       "fictional-query-secret", "https://example.com/private"):
            self.assertNotIn(secret, text)
            self.assertNotIn(secret, rendered)

    def test_http_error_non_json_does_not_store_raw_html(self):
        def handler(request):
            self.requests.append(request)
            return httpx.Response(402, text="<html>private-raw-html " + self.config.api_key + "</html>")
        result = LLMAdviser(self.anthropic_config(), transport=httpx.MockTransport(handler)).advise(fixture_result())
        self.assertEqual(result["failure_code"], "provider_http_402")
        self.assertEqual(result["provider_error"], {"http_status": 402})
        self.assertNotIn("private-raw-html", json.dumps(result))
        self.assertNotIn(self.config.api_key, json.dumps(result))
        self.assertEqual(len(self.requests), 1)

    def test_http_error_scalar_fallback_and_diagnostic_string_budget(self):
        payload = {"base_resp": {"status_code": 1008, "status_msg": "余额信息需要人工核对。" + "长" * 800},
                   "message": "ignored fallback", "private": self.config.api_key}
        result = self.adviser(payload, config=self.anthropic_config(), status=402).advise(fixture_result())
        diagnostic = result["provider_error"]
        self.assertEqual(diagnostic["code"], 1008)
        self.assertTrue(diagnostic["message"].startswith("余额信息需要人工核对"))
        self.assertLessEqual(sum(len(value) for value in diagnostic.values() if isinstance(value, str)), 400)
        self.assertNotIn("private", diagnostic)
        self.assertNotIn(self.config.api_key, json.dumps(result))


if __name__ == "__main__":
    unittest.main()
