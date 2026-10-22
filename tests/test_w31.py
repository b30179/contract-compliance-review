"""W3.1 isolated synthetic tests; no real provider requests or business claims."""
import asyncio
import copy
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from src.services.llm import LLMAdviser, LLMConfig, DEEPSEEK_MODEL, DEEPSEEK_BASE_URL, ROOT
from src.services.review import ReviewService, _today
from src.ui.app import collaboration_view, report_layers, report_view, _extra_values
from tests.test_w3_llm import fixture_result, fixture_response, NoSecretLookup
from tests.test_w3_service import FixtureGraph, TEXT


class W31Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="w31-fixture-", dir=ROOT / ".runtime/tests")
        self.directory = Path(self.temp.name)
        self.config = LLMConfig(enabled=True, approved=True, budget_cny=Decimal("2"), max_requests=5,
            provider="deepseek", protocol="openai", model=DEEPSEEK_MODEL, base_url=DEEPSEEK_BASE_URL,
            authorization_scope="W3.1", timeout_seconds=24, api_key="fictional-test-value",
            ledger_dir=self.directory / "ledger")
        self.calls = []

    def tearDown(self):
        self.temp.cleanup()

    def adviser(self, response=None, status=200):
        def send(request):
            self.calls.append(request)
            return httpx.Response(status, json=response or fixture_response(model="deepseek-fixture-actual"))
        return LLMAdviser(self.config, transport=httpx.MockTransport(send))

    def test_default_provider_and_gates_do_not_read_old_keys(self):
        config = LLMConfig.from_environment(NoSecretLookup({}))
        self.assertEqual(config.provider, "deepseek")
        self.assertEqual(config.model, "deepseek-flash")
        result = LLMAdviser(config).advise(fixture_result())
        self.assertEqual(result["attempted_calls"], 0)
        self.assertTrue(all(v is None for v in result["usage"].values()))
        with patch('src.services.llm.LLMConfig.from_environment',side_effect=AssertionError('no key/config read')):
            offline=LLMAdviser().advise(fixture_result(), 'rule_based')
        self.assertTrue(all(v is None for v in offline['usage'].values()))
        prefix = "CONTRACT_REVIEW_LLM_"
        env = NoSecretLookup({prefix+"ENABLED":"1", prefix+"APPROVED":"1", prefix+"BUDGET_CNY":"2",
                              prefix+"MAX_REQUESTS":"5"})
        self.assertIsNotNone(LLMConfig.from_environment(env).approval_problem())

    def test_full_input_exceeds_old_limits_without_silent_omission(self):
        rule = fixture_result()
        findings = rule["compliance_result"]["findings"]
        template = findings[0]
        rule["compliance_result"]["findings"] = [dict(copy.deepcopy(template), clause_index=i,
            text=template["text"] + "完整原文"*400) for i in range(25)]
        rule["text"] = "\n".join(item["text"] for item in rule["compliance_result"]["findings"])
        result = self.adviser().advise(rule)
        self.assertEqual(result["status"], "success")
        body = json.loads(self.calls[0].content)
        data = json.loads(body["messages"][1]["content"])
        self.assertEqual(data["document_text"], rule["text"])
        self.assertEqual(len(data["untrusted_contract_data"]), 25)
        self.assertEqual(data["untrusted_contract_data"][-1]["text"], rule["compliance_result"]["findings"][-1]["text"])
        self.assertEqual(result["coverage"]["truncated_clause_indices"], [])
        self.assertEqual(result["coverage"]["omitted_clause_indices"], [])
        self.assertEqual(body["thinking"], {"type":"disabled"})
        self.assertNotIn("enable_thinking", body)
        self.assertNotIn(self.config.api_key, json.dumps(result))

    def test_actual_cache_usage_is_separate_and_missing_remains_null(self):
        payload = fixture_response(model="deepseek-fixture-actual")
        payload["usage"].update(prompt_cache_hit_tokens=100, prompt_cache_miss_tokens=42)
        result = self.adviser(payload).advise(fixture_result())
        self.assertEqual(result["usage"]["prompt_tokens"], 142)
        self.assertEqual(result["cache_usage"], {"prompt_cache_hit_tokens":100,"prompt_cache_miss_tokens":42})
        self.assertIn("validated_response_content", result)

    def test_five_failed_requests_exhaust_new_scope_without_retry(self):
        for _ in range(5):
            self.assertEqual(self.adviser(status=401).advise(fixture_result())["attempted_calls"], 1)
        result = self.adviser().advise(fixture_result())
        self.assertEqual(result["attempted_calls"], 0)
        self.assertEqual(result["failure_code"], "approved_request_limit_reached")
        self.assertEqual(len(self.calls), 5)
        self.assertIsNotNone(replace(self.config, ledger_dir=ROOT/".runtime/llm").approval_problem())

    def test_timeout_budget_cancels_without_automatic_retry(self):
        async def send(request):
            self.calls.append(request)
            await asyncio.sleep(.15)
            return httpx.Response(200, json=fixture_response())
        adviser=LLMAdviser(self.config, transport=httpx.MockTransport(send))
        result=adviser.advise(fixture_result(), timeout_seconds=.01)
        self.assertEqual(result["failure_code"], "TimeoutError")
        self.assertEqual(len(self.calls),1)

    def test_service_deepseek_uses_remaining_time_after_nineteen_seconds(self):
        adviser=self.adviser()
        service=ReviewService(self.directory,adviser=adviser)
        service._state={"status":"ready","message":"fixture","as_of":_today()}
        with patch('src.services.review.build_graph',return_value=FixtureGraph()), \
             patch('src.services.review.time.perf_counter',side_effect=[100,120,121]), \
             patch.object(adviser,'advise',return_value={"status":"skipped","fallback_reason":"fixture","usage":{},"suggestions":[]}) as call:
            result=service.review_bytes(TEXT.encode(), 'fixture.txt')
        self.assertEqual(call.call_args.kwargs['timeout_seconds'],8)
        self.assertIn('timing_breakdown',result)
        self.assertEqual(service.get(result['review_id']),result)

    def test_service_deepseek_no_time_does_not_read_key_or_call(self):
        adviser=self.adviser();service=ReviewService(self.directory,adviser=adviser)
        service._state={"status":"ready","message":"fixture","as_of":_today()}
        with patch('src.services.review.build_graph',return_value=FixtureGraph()), \
             patch('src.services.review.time.perf_counter',side_effect=[100,127.5,128]), \
             patch.object(adviser,'advise',side_effect=AssertionError('no request')) as call:
            result=service.review_bytes(TEXT.encode(), 'fixture.txt')
        call.assert_not_called()
        self.assertEqual(result['llm_result']['attempted_calls'],0)
        self.assertIsNone(result['llm_result']['usage']['total_tokens'])

    def test_collaboration_real_status_failure_and_no_stale_result(self):
        r=fixture_result();r['rule_result']=copy.deepcopy(r)
        rule=r['rule_result'];rule['extraction_result']={'status':'success','clauses':[{'text':'原文'}]}
        rule['report_result']={'status':'error','markdown':'故障报告'};rule['events']=['supervisor','clause_extractor']
        r['llm_result']={'status':'failed','attempted_calls':1,'usage':{},'failure_code':'TimeoutError'}
        card=collaboration_view(r)
        self.assertIn('success',card.extractor)
        self.assertIn('故障报告',card.reporter)
        self.assertEqual(card.events,'supervisor\nclause_extractor')
        self.assertIn('TimeoutError',card.llm_summary)
        empty=collaboration_view()
        self.assertEqual(empty.extractor_json,{})
        self.assertIn('未返回',empty.extractor)
        self.assertEqual(len(_extra_values()),16)

    def test_unknown_rule_and_model_level_are_independent(self):
        r={'rule_result':fixture_result(),'llm_result':{'suggestions':[{'clause_index':0,'risk_level':'中'}]}}
        r['rule_result']['compliance_result']['findings'][0]['risk_level']='未判定'
        original=copy.deepcopy(r)
        layers=report_layers(r)
        self.assertIn('不是规则已判安全',layers.differences[0][-1])
        self.assertEqual(r,original)
        r['llm_result']={'attempted_calls':0,'usage':{'total_tokens':None}}
        self.assertIn('总计 未知',report_view(r).llm_metadata)

if __name__=='__main__':unittest.main()
