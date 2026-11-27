"""W78 大模型多 Agent 协同审查与确定性护栏全离线单元测试（httpx.MockTransport）。"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from src.agents.llm_specialists import (
    AGENT_LLM_DISCLAIMER,
    build_compatible_llm_result,
    prepare_llm_review_context,
    render_llm_multi_agent_markdown,
    run_llm_multi_agent_pipeline,
    verify_llm_multi_agent_outputs,
)
from src.services.advisory_policy import guard_advice
from src.services.llm_engine import (
    PROVIDER_DEFAULTS,
    LLMJsonClient,
    LLMRuntimeConfig,
    extract_json_object,
    redact_secret,
    run_coro_safely,
    strip_think_and_fences,
)


def _sample_review_results() -> tuple[dict, dict, dict, dict, dict]:
    """构造带规则命中、候选法条、完备性缺失与立场数据的离线审查基线样本。"""
    clause_0 = (
        "第一条 付款与验收：乙方完成全部交付后，须待甲方最终客户付款后十日内支付合同款项；"
        "甲方有权随时单方调整验收标准并暂扣尾款，乙方不得提出异议。"
    )
    clause_1 = (
        "第二条 违约与赔偿：若乙方违约，乙方须承担甲方一切直接和间接损失，赔偿金额不设上限，"
        "且甲方享有本合同的最终解释权。"
    )
    clause_2 = "第三条 保密义务：双方应对合作期间获知的商业秘密予以保密，保密期限为三年。"

    raw_result = {
        "text": "\n".join([clause_0, clause_1, clause_2]),
        "compliance_result": {
            "status": "success",
            "findings": [
                {
                    "clause_index": 0,
                    "text": clause_0,
                    "clause_type": "付款",
                    "matched_rules": [],
                    "candidates": [
                        {
                            "record_id": "LAW-CIVIL-509",
                            "law_title": "中华人民共和国民法典",
                            "article_number": "第五百零九条",
                            "text": "当事人应当按照约定全面履行自己的义务。",
                        }
                    ],
                },
                {
                    "clause_index": 1,
                    "text": clause_1,
                    "clause_type": "违约责任",
                    "matched_rules": [
                        {
                            "rule_id": "R-UNILATERAL-DISCRETION",
                            "risk_level": "中",
                            "description": "单方最终解释或随时任意解除/变更权",
                        }
                    ],
                    "candidates": [
                        {
                            "record_id": "LAW-CIVIL-496",
                            "law_title": "中华人民共和国民法典",
                            "article_number": "第四百九十六条",
                            "text": "采用格式条款订立合同的，提供格式条款的一方应当遵循公平原则确定当事人之间的权利和义务。",
                        }
                    ],
                },
                {
                    "clause_index": 2,
                    "text": clause_2,
                    "clause_type": "保密",
                    "matched_rules": [],
                    "candidates": [],
                },
            ],
        },
    }
    displayed_result = raw_result
    completeness_result = {
        "status": "success",
        "scenario": "委托开发",
        "missing_labels": ["知识产权与既有成果归属", "争议解决与管辖法院/仲裁"],
        "items": [
            {
                "key": "ip_ownership",
                "label": "知识产权与既有成果归属",
                "status": "missing",
                "risk_hint": "未明确成果与源码归属边界。",
                "suggestion": "区分背景知识产权与新产生工作成果归属。",
            }
        ],
        "summary": "缺失 2 项必备条款。",
    }
    stance_result = {
        "status": "success",
        "stance": "party_b",
        "stance_label": "我方为乙方",
        "parties": {"party_a_name": "某科技公司", "party_b_name": "某研发团队"},
        "high_priority_count": 1,
        "asymmetry_alerts": [{"title": "单方解约/解释权不对等", "suggestion": "建议改为双方书面协商。"}],
        "summary": "当前视角「我方为乙方」：直指我方不利 1 处。",
    }
    custom_rules_result = {
        "status": "success",
        "total_rules": 1,
        "matched_count": 1,
        "matches": [
            {
                "rule_id": "preset-uncapped-penalty",
                "name": "违约金无封顶预警",
                "risk_level": "高",
                "matched_keyword": "不设上限",
                "excerpt": "赔偿金额不设上限",
            }
        ],
        "summary": "命中 1 项自定义红线。",
    }
    return raw_result, displayed_result, completeness_result, stance_result, custom_rules_result


def _openai_json_response(body_dict: dict, *, model: str = "deepseek-chat") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-mock",
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": json.dumps(body_dict, ensure_ascii=False)},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200},
        },
    )


def _route_agent_kind(request: httpx.Request) -> str:
    payload = json.loads(request.content.decode("utf-8"))
    system_text = payload["messages"][0]["content"]
    if "llm_semantic_risk" in system_text:
        return "semantic"
    if "llm_stance_redline" in system_text:
        return "redline"
    return "critic"


def test_runtime_config_defaults_and_presets() -> None:
    """验证 LLMRuntimeConfig 默认关闭、各预设填充、key 回落与未知 provider 兼容。"""
    default_cfg = LLMRuntimeConfig.from_environment({})
    assert default_cfg.enabled is False
    assert default_cfg.provider == "deepseek"
    assert (default_cfg.base_url, default_cfg.model) == PROVIDER_DEFAULTS["deepseek"]
    assert default_cfg.api_key is None
    assert default_cfg.max_calls_per_review == 4

    minimax_cfg = LLMRuntimeConfig.from_environment(
        {
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
            "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "MiniMax",
            "CONTRACT_REVIEW_LLM_API_KEY": "sk-fallback-key-123",
            "CONTRACT_REVIEW_AGENT_LLM_TIMEOUT": "not-a-float",
            "CONTRACT_REVIEW_AGENT_LLM_MAX_TOKENS": "-5",
        }
    )
    assert minimax_cfg.enabled is True
    assert minimax_cfg.provider == "minimax"
    assert (minimax_cfg.base_url, minimax_cfg.model) == PROVIDER_DEFAULTS["minimax"]
    assert minimax_cfg.api_key == "sk-fallback-key-123"
    assert minimax_cfg.timeout_seconds == 45.0
    assert minimax_cfg.max_tokens == 2000

    qwen_cfg = LLMRuntimeConfig.from_environment(
        {
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
            "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "qwen",
            "CONTRACT_REVIEW_AGENT_LLM_API_KEY": "sk-qwen-primary",
        }
    )
    assert (qwen_cfg.base_url, qwen_cfg.model) == PROVIDER_DEFAULTS["qwen"]
    assert qwen_cfg.api_key == "sk-qwen-primary"

    compat_cfg = LLMRuntimeConfig.from_environment(
        {
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
            "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "vllm_local",
            "CONTRACT_REVIEW_AGENT_LLM_BASE_URL": "http://localhost:8000",
            "CONTRACT_REVIEW_AGENT_LLM_MODEL": "qwen2.5-72b",
            "CONTRACT_REVIEW_AGENT_LLM_MAX_RETRIES": "2",
        }
    )
    assert compat_cfg.provider == "vllm_local"
    assert compat_cfg.base_url == "http://localhost:8000"
    assert compat_cfg.model == "qwen2.5-72b"
    assert compat_cfg.max_retries == 2


def test_strip_think_and_extract_json_object() -> None:
    """验证 <think> 标签清理、代码围栏剥离与前后缀混杂文本中的最外层 JSON 提取。"""
    raw_output = (
        "<think>\n先分析付款条款与{伪造括号}干扰\n</think>\n"
        "下面是分析结果：\n"
        "```json\n"
        '{"semantic_findings": [{"clause_index": 0, "note": "包含{花括号}文本"}], "ok": true}\n'
        "```\n"
        "以上仅供参考。"
    )
    stripped = strip_think_and_fences(raw_output)
    assert "<think>" not in stripped
    assert "```" not in stripped

    parsed = extract_json_object(raw_output)
    assert parsed["ok"] is True
    assert parsed["semantic_findings"][0]["note"] == "包含{花括号}文本"

    with pytest.raises(ValueError):
        extract_json_object("<think>只有思考没有JSON</think> 普通文本")


def test_redact_secret_masks_all_sensitive_patterns() -> None:
    """验证 redact_secret 对显式 api_key、sk-、Bearer、JWT 与带凭据 URL 脱敏。"""
    explicit_key = "custom-secret-token-xyz987"
    sample = (
        f"key={explicit_key} sk_header=Bearer sk-proj-abc123XYZ "
        "raw=sk-demo998877 jwt=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.sig123 "
        "url=https://admin:s3cr3tPass@api.example.com/v1/chat?api_key=abc999"
    )
    masked = redact_secret(sample, api_key=explicit_key)
    assert explicit_key not in masked
    assert "sk-proj-abc123XYZ" not in masked
    assert "sk-demo998877" not in masked
    assert "eyJhbGciOiJIUzI1NiJ9" not in masked
    assert "s3cr3tPass" not in masked
    assert "abc999" not in masked
    assert "Bearer [REDACTED]" in masked
    assert "[REDACTED_JWT]" in masked
    assert "[REDACTED_CREDENTIALS]@" in masked


def test_llm_json_client_provider_payload_retry_and_coro_safety() -> None:
    """验证 deepseek/minimax 载荷差异、URL /v1 补全、429 重试成功与事件循环内运行协程。"""
    seen_urls: list[str] = []
    seen_bodies: list[dict] = []
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        seen_urls.append(str(request.url))
        seen_bodies.append(json.loads(request.content.decode("utf-8")))
        if attempts["count"] == 1:
            return httpx.Response(429, text="rate limit Bearer sk-leak-test")
        return _openai_json_response({"hello": "world"}, model="MiniMax-M2.7")

    transport = httpx.MockTransport(handler)

    # 1. minimax 不附带 response_format，且不以 /v1 结尾时自动补 /v1
    minimax_cfg = LLMRuntimeConfig(
        enabled=True,
        provider="minimax",
        model="MiniMax-M2.7",
        base_url="https://api.minimaxi.com",
        api_key="sk-mm-test-key",
        max_retries=1,
    )
    client_mm = LLMJsonClient(minimax_cfg, transport=transport)

    async def run_inside_loop() -> dict:
        # 测试在运行中事件循环内调用 run_coro_safely 不报 RuntimeError
        return run_coro_safely(client_mm.chat_json("sys", {"k": "v"}))

    res_mm = asyncio.run(run_inside_loop())
    assert res_mm["ok"] is True
    assert res_mm["data"] == {"hello": "world"}
    assert res_mm["external_requests"] == 2
    assert res_mm["provider_response_calls"] == 1
    assert seen_urls[0] == "https://api.minimaxi.com/v1/chat/completions"
    assert "response_format" not in seen_bodies[0]

    # 2. deepseek 附带 response_format={"type": "json_object"}
    ds_bodies: list[dict] = []

    def ds_handler(request: httpx.Request) -> httpx.Response:
        ds_bodies.append(json.loads(request.content.decode("utf-8")))
        return _openai_json_response({"ok": 1}, model="deepseek-chat")

    ds_cfg = LLMRuntimeConfig(
        enabled=True,
        provider="deepseek",
        model="deepseek-chat",
        base_url="https://api.deepseek.com/v1",
        api_key="sk-ds-test-key",
    )
    res_ds = run_coro_safely(
        LLMJsonClient(ds_cfg, transport=httpx.MockTransport(ds_handler)).chat_json("sys", {"x": 1})
    )
    assert res_ds["ok"] is True
    assert ds_bodies[0]["response_format"] == {"type": "json_object"}


def test_disabled_or_missing_key_returns_disabled_without_http() -> None:
    """验证未启用或缺少 API Key 时直接返回 disabled 且零外部请求。"""
    called = {"count": 0}

    def fail_if_called(request: httpx.Request) -> httpx.Response:
        called["count"] += 1
        return httpx.Response(500)

    transport = httpx.MockTransport(fail_if_called)
    raw_result, displayed_result, comp_res, stance_res, custom_res = _sample_review_results()

    disabled_res = run_llm_multi_agent_pipeline(
        raw_result,
        displayed_result=displayed_result,
        completeness_result=comp_res,
        stance_result=stance_res,
        custom_rules_result=custom_res,
        config=LLMRuntimeConfig(enabled=False, api_key="sk-unused"),
        transport=transport,
    )
    assert disabled_res["enabled"] is False
    assert disabled_res["status"] == "disabled"
    assert disabled_res["external_requests"] == 0

    no_key_res = run_llm_multi_agent_pipeline(
        raw_result,
        config=LLMRuntimeConfig(enabled=True, api_key=None),
        transport=transport,
    )
    assert no_key_res["enabled"] is False
    assert no_key_res["status"] == "disabled"
    assert no_key_res["external_requests"] == 0
    assert called["count"] == 0


def test_multi_agent_pipeline_concurrent_success_and_budget_slicing() -> None:
    """验证并发双专家 + 仲裁官正常链路及 18000 字符优先级切片。"""
    raw_result, displayed_result, comp_res, stance_res, custom_res = _sample_review_results()
    called_agents: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        kind = _route_agent_kind(request)
        called_agents.append(kind)
        if kind == "semantic":
            return _openai_json_response(
                {
                    "semantic_findings": [
                        {
                            "clause_index": 0,
                            "risk_title": "背靠背付款与单方验收风险",
                            "risk_level": "高",
                            "category": "付款",
                            "evidence": "须待甲方最终客户付款后十日内支付合同款项",
                            "analysis": "将下游回款风险转嫁给乙方，建议设定最长付款封顶期限。",
                            "law_record_ids": ["LAW-CIVIL-509"],
                            "negotiation_note": "要求删除待最终客户付款前提。",
                        }
                    ]
                }
            )
        if kind == "redline":
            return _openai_json_response(
                {
                    "rewrites": [
                        {
                            "clause_index": 1,
                            "target_label": "赔偿上限与对等解释权",
                            "original_excerpt": "赔偿金额不设上限，且甲方享有本合同的最终解释权。",
                            "proposed_clause": "违约方赔偿责任以合同总价款为上限，本合同解释权由双方共同协商。",
                            "rationale": "平衡双方责任边界，防范无限赔付敞口。",
                            "fallback_compromise": "赔偿上限可放宽至合同总价款的 120%。",
                        }
                    ]
                }
            )
        return _openai_json_response(
            {
                "executive_summary": "合同存在背靠背付款及赔偿无上限两项核心失衡点。",
                "top_priorities": ["取消待最终客户付款前置条件", "增设违约赔偿上限"],
                "disagreements": [
                    {
                        "topic": "付款条款",
                        "rule_view": "规则未直接命中背靠背付款风险",
                        "llm_view": "语义深审识别出回款转嫁风险",
                        "resolution": "采纳语义补充并补充固定付款节点",
                    }
                ],
                "negotiation_strategy": "先锁定赔偿封顶红线，再就付款账期与甲方交换条件。",
            }
        )

    cfg = LLMRuntimeConfig(enabled=True, provider="deepseek", api_key="sk-test-123")
    res = run_llm_multi_agent_pipeline(
        raw_result,
        displayed_result=displayed_result,
        stance="party_b",
        completeness_result=comp_res,
        stance_result=stance_res,
        custom_rules_result=custom_res,
        config=cfg,
        transport=httpx.MockTransport(handler),
    )

    assert res["enabled"] is True
    assert res["status"] == "success"
    assert res["attempted_calls"] == 3
    assert res["successful_calls"] == 3
    assert res["provider_response_calls"] == 3
    assert res["external_requests"] == 3
    assert set(called_agents) == {"semantic", "redline", "critic"}
    assert res["usage"] == {"prompt_tokens": 360, "completion_tokens": 240, "total_tokens": 600}
    assert len(res["semantic_findings"]) == 1
    assert len(res["rewrites"]) == 1
    assert res["critic"]["executive_summary"].startswith("合同存在")
    assert res["guardrail_audit"]["grounding_pass_rate"] == 1.0

    # 验证长合同切片优先保留规则命中条，且总提供字符 <= 18000
    long_raw = {
        "compliance_result": {
            "status": "success",
            "findings": [
                {"clause_index": 0, "text": "前序条款甲" * 1200, "clause_type": "付款", "matched_rules": [], "candidates": []},
                {"clause_index": 1, "text": "前序条款乙" * 1200, "clause_type": "保密", "matched_rules": [], "candidates": []},
                {"clause_index": 2, "text": "后置非命中" * 1500, "clause_type": "其他", "matched_rules": [], "candidates": []},
                {
                    "clause_index": 3,
                    "text": "最后规则命中条款：不承担任何责任",
                    "clause_type": "违约责任",
                    "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION", "risk_level": "高"}],
                    "candidates": [],
                },
            ],
        }
    }
    sliced = prepare_llm_review_context(long_raw)
    assert sliced["coverage"]["provided_clause_characters"] <= 18000
    assert 3 in sliced["coverage"]["provided_clause_indices"]


def test_guardrail_rejects_ungrounded_strips_fake_ids_and_softens_overreach() -> None:
    """验证护栏拦截编造原文、剥离伪造法条 ID、柔化越权定性词，并支持空白规范化对齐。"""
    clause_map = {
        0: "第一条 付款方式：\n甲方应在验收合格后   三十日内付款。",
        1: "第二条 责任承担：乙方对一切损失承担无限连带责任。",
    }
    valid_ids = {"LAW-REAL-01"}

    semantic_findings = [
        {
            "clause_index": 0,
            "risk_title": "正常对齐但含越权词和伪造法条",
            "risk_level": "高",
            "category": "付款",
            "evidence": "甲方应在验收合格后 三十日内付款。",
            "analysis": "该条款必然违法且100%败诉，请立即修改。",
            "law_record_ids": ["LAW-REAL-01", "FAKE-LAW-999"],
            "negotiation_note": "明确逾期利息。",
        },
        {
            "clause_index": 1,
            "risk_title": "编造原文应拦截",
            "risk_level": "高",
            "category": "违约责任",
            "evidence": "合同里根本不存在的虚假原文片段",
            "analysis": "属于绝对违法行为。",
            "law_record_ids": ["FAKE-LAW-888"],
            "negotiation_note": "",
        },
    ]
    rewrites = [
        {
            "clause_index": 1,
            "target_label": "增加赔付上限",
            "original_excerpt": "乙方对一切损失承担无限连带责任。",
            "proposed_clause": "乙方承担的赔偿责任以合同总金额为上限。",
            "rationale": "否则肯定无效且构成犯罪。",
            "fallback_compromise": "上限设为合同总额 150%。",
        },
        {
            "clause_index": 1,
            "target_label": "未对齐原句的改写应拦截",
            "original_excerpt": "不存在的被改写原句",
            "proposed_clause": "新条款",
            "rationale": "理由",
            "fallback_compromise": "底线",
        },
        {
            "clause_index": None,
            "target_label": "缺失知识产权条款补充",
            "original_excerpt": "",
            "proposed_clause": "双方各自保留背景知识产权。",
            "rationale": "补全完备性缺失。",
            "fallback_compromise": "双方共有衍生改进。",
        },
    ]
    critic = {
        "executive_summary": "本合同存在必定败诉风险，属于绝对违法安排。",
        "top_priorities": ["设定赔偿上限"],
        "disagreements": [],
        "negotiation_strategy": "若对方拒绝修改则100%构成犯罪风险。",
    }

    verified = verify_llm_multi_agent_outputs(
        semantic_findings,
        rewrites,
        critic,
        clause_text_map=clause_map,
        valid_record_ids=valid_ids,
    )
    audit = verified["guardrail_audit"]

    assert len(verified["semantic_findings"]) == 1
    assert verified["semantic_findings"][0]["law_record_ids"] == ["LAW-REAL-01"]
    assert verified["semantic_findings"][0]["verified_citations"] == ["LAW-REAL-01"]
    assert "必然违法" not in verified["semantic_findings"][0]["analysis"]
    assert "100%" not in verified["semantic_findings"][0]["analysis"]

    assert len(verified["rewrites"]) == 2  # clause_index=1 的合法条 + clause_index=None 补充条
    assert "肯定无效" not in verified["rewrites"][0]["rationale"]
    assert "构成犯罪" not in verified["rewrites"][0]["rationale"]

    assert "必定败诉" not in verified["critic"]["executive_summary"]
    assert "绝对违法" not in verified["critic"]["executive_summary"]
    assert "100%" not in verified["critic"]["negotiation_strategy"]
    assert "构成犯罪" not in verified["critic"]["negotiation_strategy"]

    assert audit["total_raw_items"] == 5
    assert audit["verified_items"] == 3
    assert audit["rejected_count"] == 2
    assert all(item["reason"] == "ungrounded_evidence" for item in audit["rejected_items"])
    assert audit["stripped_citations_count"] == 1
    assert audit["stripped_citations"][0]["record_id"] == "FAKE-LAW-999"
    # analysis(2) + rationale(2) + executive_summary(2) + negotiation_strategy(2) = 8
    assert audit["softened_overreaches_count"] == 8
    assert audit["grounding_pass_rate"] == 0.6


def test_partial_degradation_on_single_agent_timeout() -> None:
    """验证单 Agent 超时时降级为 partial，其余 Agent 结果完整保留。"""
    raw_result, displayed_result, comp_res, stance_res, custom_res = _sample_review_results()

    def handler(request: httpx.Request) -> httpx.Response:
        kind = _route_agent_kind(request)
        if kind == "redline":
            raise httpx.ReadTimeout("mock read timeout on redline", request=request)
        if kind == "semantic":
            return _openai_json_response(
                {
                    "semantic_findings": [
                        {
                            "clause_index": 0,
                            "risk_title": "付款条件不确定",
                            "risk_level": "中",
                            "category": "付款",
                            "evidence": "须待甲方最终客户付款后十日内支付合同款项",
                            "analysis": "收款周期受第三方影响较大。",
                            "law_record_ids": ["LAW-CIVIL-509"],
                            "negotiation_note": "设定最晚付款日。",
                        }
                    ]
                }
            )
        return _openai_json_response(
            {
                "executive_summary": "语义专家已识别付款转嫁风险，改写专家本次超时降级。",
                "top_priorities": ["明确付款最后期限"],
                "disagreements": [],
                "negotiation_strategy": "人工补充修订付款条款。",
            }
        )

    cfg = LLMRuntimeConfig(enabled=True, api_key="sk-partial-test", max_retries=0)
    res = run_llm_multi_agent_pipeline(
        raw_result,
        displayed_result=displayed_result,
        completeness_result=comp_res,
        stance_result=stance_res,
        custom_rules_result=custom_res,
        config=cfg,
        transport=httpx.MockTransport(handler),
    )

    assert res["status"] == "partial"
    assert res["attempted_calls"] == 3
    assert res["successful_calls"] == 2
    assert res["agents"]["llm_semantic_risk"]["status"] == "success"
    assert res["agents"]["llm_stance_redline"]["status"] == "failed"
    assert res["agents"]["llm_stance_redline"]["error_code"] == "timeout"
    assert res["agents"]["llm_critic_judge"]["status"] == "success"
    assert len(res["semantic_findings"]) == 1
    assert res["rewrites"] == []
    assert res["critic"] is not None


def test_full_failure_degradation_returns_failed() -> None:
    """验证全部 Agent 调用失败时不抛异常、安全降级为 failed 且凭据已脱敏。"""
    raw_result, displayed_result, comp_res, stance_res, custom_res = _sample_review_results()
    secret_key = "sk-very-secret-key-999"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text=f"upstream unavailable with token {secret_key}")

    cfg = LLMRuntimeConfig(enabled=True, api_key=secret_key, max_retries=0)
    res = run_llm_multi_agent_pipeline(
        raw_result,
        displayed_result=displayed_result,
        completeness_result=comp_res,
        stance_result=stance_res,
        custom_rules_result=custom_res,
        config=cfg,
        transport=httpx.MockTransport(handler),
    )

    assert res["status"] == "failed"
    assert res["successful_calls"] == 0
    assert res["attempted_calls"] == 2  # 双专家均失败后跳过仲裁官
    assert res["agents"]["llm_critic_judge"]["status"] == "skipped"
    assert secret_key not in (res["agents"]["llm_semantic_risk"]["error_detail"] or "")
    assert "[REDACTED_KEY]" in (res["agents"]["llm_semantic_risk"]["error_detail"] or "")


def test_build_compatible_llm_result_and_render_markdown() -> None:
    """验证兼容映射结构通过 advisory_policy 关卡，且 Markdown 渲染含完整章节与审计。"""
    ma_result = {
        "enabled": True,
        "status": "success",
        "provider": "deepseek",
        "configured_model": "deepseek-chat",
        "model": "deepseek-chat",
        "stance": "party_b",
        "attempted_calls": 3,
        "successful_calls": 3,
        "provider_response_calls": 3,
        "external_requests": 3,
        "usage": {"prompt_tokens": 300, "completion_tokens": 200, "total_tokens": 500},
        "coverage": {"total_clauses": 3, "provided_clauses": 3},
        "semantic_findings": [
            {
                "clause_index": 1,
                "risk_title": "赔偿无上限敞口",
                "risk_level": "高",
                "category": "违约责任",
                "evidence": "赔偿金额不设上限",
                "analysis": "缺少违约赔偿上限会放大履约风险。",
                "law_record_ids": ["LAW-CIVIL-496"],
                "negotiation_note": "要求按合同总额封顶。",
            }
        ],
        "rewrites": [
            {
                "clause_index": 1,
                "target_label": "赔偿封顶条款",
                "original_excerpt": "赔偿金额不设上限",
                "proposed_clause": "双方违约赔偿累计不超过合同总价款。",
                "rationale": "控制商业敞口。",
                "fallback_compromise": "可放宽至合同总价款 120%。",
            }
        ],
        "critic": {
            "executive_summary": "重点关注赔偿封顶与付款节点。",
            "top_priorities": ["设定违约赔偿封顶"],
            "disagreements": [
                {
                    "topic": "违约责任",
                    "rule_view": "命中单方解释权",
                    "llm_view": "补充指出赔偿无上限风险",
                    "resolution": "合并修改第 2 条",
                }
            ],
            "negotiation_strategy": "以交付里程碑换取赔偿封顶。",
        },
        "guardrail_audit": {
            "total_raw_items": 2,
            "verified_items": 2,
            "rejected_count": 0,
            "stripped_citations_count": 0,
            "softened_overreaches_count": 0,
            "grounding_pass_rate": 1.0,
            "rejected_items": [],
            "stripped_citations": [],
        },
        "disclaimer": AGENT_LLM_DISCLAIMER,
        "fallback_reason": None,
    }

    compat = build_compatible_llm_result(ma_result)
    required_keys = {
        "status",
        "mode_label",
        "model",
        "usage",
        "suggestions",
        "coverage",
        "disclaimer",
        "attempted_calls",
        "successful_calls",
        "provider_response_calls",
    }
    assert required_keys.issubset(compat.keys())
    assert compat["status"] == "success"
    assert len(compat["suggestions"]) == 1
    assert compat["suggestions"][0]["suggested_type"] == "违约责任"
    assert compat["suggestions"][0]["law_record_ids"] == ["LAW-CIVIL-496"]

    # 确保兼容映射结果可通过既有的下游定性词关卡
    guarded = guard_advice(compat)
    assert guarded["status"] == "success"

    md = render_llm_multi_agent_markdown(ma_result)
    assert "## 大模型多 Agent 深度复核与谈判辅助" in md
    assert "### 交叉仲裁与执行摘要（Agent 3）" in md
    assert "### 语义风险深审发现（Agent 1）" in md
    assert "### 立场改写与谈判退让底线（Agent 2）" in md
    assert "### 确定性护栏核验审计" in md
    assert "赔偿封顶条款" in md
    assert "原文对齐通过率：1.0" in md


def test_review_service_auto_llm_multi_agent_e2e_integration(monkeypatch: pytest.MonkeyPatch) -> None:
    """端到端集成测试：ReviewService(mode='auto') -> llm_multi_agent -> DOCX 批注 -> UI 面板。"""
    import tempfile
    from pathlib import Path
    from src.services.docx_export import build_annotated_docx
    from src.services.llm_engine import LLMRuntimeConfig
    from src.services.review import ReviewService
    from src.ui.collaboration_viz import render_llm_multi_agent_panel
    from tests.test_w40_index_guard import fixture_law

    root = Path(__file__).resolve().parents[1]
    parent = root / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)

    seen_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        kind = _route_agent_kind(request)
        seen_calls.append(kind)
        if kind == "semantic":
            return _openai_json_response(
                {
                    "semantic_findings": [
                        {
                            "clause_index": 0,
                            "risk_title": "绝对免责与风险单方转嫁",
                            "risk_level": "高",
                            "category": "违约责任",
                            "evidence": "在任何情况下，甲方不承担任何责任。",
                            "analysis": "条款免除全部赔偿责任，建议改为仅对不可抗力免责。",
                            "law_record_ids": [],
                            "negotiation_note": "删去绝对免责，明确故意或重大过失仍担责。",
                        }
                    ]
                }
            )
        if kind == "redline":
            return _openai_json_response(
                {
                    "rewrites": [
                        {
                            "clause_index": 0,
                            "target_label": "免责条款对等修订",
                            "original_excerpt": "在任何情况下，甲方不承担任何责任。",
                            "proposed_clause": "除法定不可抗力外，任一方违约均应赔偿守约方直接损失。",
                            "rationale": "符合民法典权责对等原则，待人工确认。",
                            "fallback_compromise": "赔偿总额以合同金额为限。",
                        }
                    ]
                }
            )
        return _openai_json_response(
            {
                "executive_summary": "规则与语义共同识别第 1 条免责失衡，建议优先修改。",
                "top_priorities": ["取消甲方绝对免责条款"],
                "disagreements": [],
                "negotiation_strategy": "以直接损失封顶换取删除全免责条款。",
            }
        )

    transport = httpx.MockTransport(handler)
    real_init = LLMJsonClient.__init__

    def _patched_init(self, config=None, *, transport=None):  # type: ignore[no-untyped-def]
        real_init(self, config, transport=httpx.MockTransport(handler))

    monkeypatch.setattr("src.services.llm_engine.LLMJsonClient.__init__", _patched_init)

    with tempfile.TemporaryDirectory(prefix="w78-svc-int-", dir=parent) as tmp_dir:
        svc = ReviewService(
            root=Path(tmp_dir),
            llm_runtime_config=LLMRuntimeConfig(
                enabled=True,
                provider="deepseek",
                model="deepseek-chat",
                base_url="https://api.deepseek.com/v1",
                api_key="sk-w78-integration-test",
            ),
        )
        svc.laws_path.parent.mkdir(parents=True, exist_ok=True)
        svc.laws_path.write_text(json.dumps(fixture_law("w78-law"), ensure_ascii=False) + "\n", encoding="utf-8")
        assert svc.prepare_index()["status"] == "ready"

        res = svc.review_bytes(
            "第一条 责任限制：在任何情况下，甲方不承担任何责任。".encode("utf-8"),
            "w78_int.txt",
            mode="auto",
            stance="party_b",
            orchestration="multi_specialist",
        )

    assert res["mode"] == "llm_assisted"
    assert res["llm_multi_agent"]["status"] == "success"
    assert len(res["llm_multi_agent"]["semantic_findings"]) == 1
    assert len(res["llm_multi_agent"]["rewrites"]) == 1
    assert res["llm_multi_agent"]["judge_summary"] is not None
    stages = {item["stage"] for item in res["collaboration_summary"]["specialists"]}
    assert {"llm_semantic_risk", "llm_stance_redline", "llm_critic_judge", "rag_evidence_guardrail"}.issubset(stages)
    assert set(seen_calls) == {"semantic", "redline", "critic"}

    panel_html = render_llm_multi_agent_panel(res)
    assert "绝对免责与风险单方转嫁" in panel_html
    assert "任一方违约均应赔偿守约方直接损失" in panel_html

    docx_bytes = build_annotated_docx(res, include_revision_appendix=True)
    import zipfile
    from io import BytesIO

    with zipfile.ZipFile(BytesIO(docx_bytes), "r") as zf:
        comments_xml = zf.read("word/comments.xml").decode("utf-8")
        doc_xml = zf.read("word/document.xml").decode("utf-8")
    assert "建议改写条款" in comments_xml
    assert "退让底线" in comments_xml
    assert "任一方违约均应赔偿守约方直接损失" in doc_xml
