"""W78 真实线上大模型多 Agent E2E 验证脚本离线冒烟测试（0 外部网络请求）。"""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import tempfile
import zipfile

from docx import Document
import pytest

from scripts.w78_real_llm_multi_agent_e2e import (
    DEFAULT_CONTRACTS_DIR,
    LLMRuntimeConfig,
    create_review_service,
    discover_llm_candidates,
    parse_args,
    redact_secret,
    serialize_candidates_summary,
    summarize_ab_comparison,
    summarize_candidate,
    validate_docx_export_bytes,
)
from src.runtime import ROOT
from src.services.docx_export import build_annotated_docx


def test_discover_llm_candidates_priority_and_secret_safety(tmp_path: Path) -> None:
    """验证候选探测优先级、.env 只读不被修改，以及摘要/序列化绝不泄露 Key 原文与前缀。"""
    missing_env = tmp_path / "missing.env"
    assert discover_llm_candidates(dotenv_path=missing_env, environ={}) == []

    dotenv_file = tmp_path / ".env"
    dotenv_original = (
        "# 测试只读解析\n"
        'CONTRACT_REVIEW_LLM_API_KEY="sk-deepseek-dotenv-secret-999"\n'
        "HINDSIGHT_API_LLM_MODEL=MiniMax-M2.7\n"
    )
    dotenv_file.write_text(dotenv_original, encoding="utf-8")

    agent_key = "sk-agent-priority-one-888"
    deepseek_key = "sk-deepseek-dotenv-secret-999"
    minimax_key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payloadsecret123.signaturexyz"

    env = {
        "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
        "CONTRACT_REVIEW_AGENT_LLM_API_KEY": agent_key,
        "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "deepseek",
        "CONTRACT_REVIEW_AGENT_LLM_MODEL": "deepseek-reasoner",
        "CONTRACT_REVIEW_AGENT_LLM_BASE_URL": "https://api.deepseek.com/v1",
        "MINIMAX_CN_API_KEY": minimax_key,
        "HINDSIGHT_API_LLM_BASE_URL": "https://api.minimaxi.com/v1",
    }

    candidates = discover_llm_candidates(dotenv_path=dotenv_file, environ=env)
    # .env 保持只读不被改动
    assert dotenv_file.read_text(encoding="utf-8") == dotenv_original

    assert len(candidates) == 3
    assert (candidates[0].provider, candidates[0].model, candidates[0].api_key) == (
        "deepseek",
        "deepseek-reasoner",
        agent_key,
    )
    assert (candidates[1].provider, candidates[1].model, candidates[1].base_url, candidates[1].api_key) == (
        "deepseek",
        "deepseek-chat",
        "https://api.deepseek.com/v1",
        deepseek_key,
    )
    assert (candidates[2].provider, candidates[2].model, candidates[2].base_url, candidates[2].api_key) == (
        "minimax",
        "MiniMax-M2.7",
        "https://api.minimaxi.com/v1",
        minimax_key,
    )

    # HINDSIGHT_API_LLM_API_KEY 仅当 base_url 指向 minimaxi/minimax 时才作为 MiniMax 候选
    non_minimax = discover_llm_candidates(
        dotenv_path=missing_env,
        environ={
            "HINDSIGHT_API_LLM_API_KEY": minimax_key,
            "HINDSIGHT_API_LLM_BASE_URL": "https://api.openai.com/v1",
        },
    )
    assert non_minimax == []

    hindsight_minimax = discover_llm_candidates(
        dotenv_path=missing_env,
        environ={
            "HINDSIGHT_API_LLM_API_KEY": minimax_key,
            "HINDSIGHT_API_LLM_BASE_URL": "https://api.minimax.cn/v1",
        },
    )
    assert len(hindsight_minimax) == 1
    assert hindsight_minimax[0].provider == "minimax"
    assert hindsight_minimax[0].api_key == minimax_key

    # 摘要与 JSON 序列化绝不泄露任何 Key 原文或前 6 位前缀
    summary_json = serialize_candidates_summary(candidates)
    parsed_summary = json.loads(summary_json)
    assert len(parsed_summary) == 3
    for cand, item in zip(candidates, parsed_summary):
        assert item["has_api_key"] is True
        assert item["key_length"] == len(cand.api_key or "")
        assert len(item["key_sha256_prefix"]) == 8
        assert "api_key" not in item
        assert cand.api_key not in summary_json
        assert (cand.api_key or "")[:6] not in summary_json
        assert summarize_candidate(cand) == item
        redacted_repr = redact_secret(repr(cand), [cand.api_key or ""])
        assert cand.api_key not in redacted_repr

    # redact_secret 脱敏检验
    dirty = (
        f"Authorization: Bearer {minimax_key}; "
        f"x-api-key={agent_key}; sk-inline123456; raw={deepseek_key}"
    )
    cleaned = redact_secret(dirty, [agent_key, deepseek_key, minimax_key])
    for secret in (agent_key, deepseek_key, minimax_key, "sk-inline123456"):
        assert secret not in cleaned
        assert secret[:6] not in cleaned


def test_summarize_ab_comparison_and_secret_redaction() -> None:
    """测试 A/B 指标汇总计算准确性及诊断信息脱敏。"""
    baseline_result = {
        "filename": "采购合同_甲方强势版.docx",
        "stance": "party_b",
        "elapsed_seconds": 0.42,
        "display_rule_result": {
            "compliance_result": {
                "risk_score": 0.85,
                "findings": [
                    {
                        "clause_index": 0,
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}, {"rule_id": "R-UNILATERAL-DISCRETION"}],
                    },
                    {"clause_index": 1, "matched_rules": []},
                    {"clause_index": 2, "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}]},
                ],
            }
        },
    }

    secret_token = "sk-test-secret-do-not-leak"
    llm_result = {
        "filename": "采购合同_甲方强势版.docx",
        "stance": "party_b",
        "mode": "llm_assisted",
        "mode_label": "真实规则 + 多Agent大模型语义复核",
        "elapsed_seconds": 4.15,
        "display_rule_result": baseline_result["display_rule_result"],
        "critic_result": {
            "checked_count": 3,
            "quality_verdict": "通过核验",
            "flags": [{"kind": "rule_llm_divergence", "title": "分歧提示"}],
            "summary": "已完成 3 项质检核验。",
        },
        "guardrail_audit": {
            "checked_count": 3,
            "passed_count": 3,
            "rejected_count": 0,
            "downgraded_count": 0,
            "summary": "全部通过证据与法条护栏校验。",
        },
        "llm_semantic_findings": [
            {
                "clause_index": 1,
                "risk_level": "高",
                "opinion": "建议对单方解除条件增设书面催告宽限期。",
                "suggested_revision": "任一方严重违约经书面催告后15日内未纠正的，守约方可解除本合同。",
            },
            {
                "clause_index": 2,
                "risk_level": "中",
                "opinion": "建议设置违约金上限。",
                "suggested_revision": "违约金累计不超过合同总金额的20%。",
            },
            {
                "clause_index": 3,
                "risk_level": "中",
                "opinion": "建议补充验收异议期。",
            },
        ],
        "llm_result": {
            "status": "success",
            "external_requests": 2,
            "provider_response_calls": 2,
            "usage": {"prompt_tokens": 1200, "completion_tokens": 450, "total_tokens": 1650},
            "fallback_reason": f"诊断示例 Authorization: Bearer {secret_token}",
        },
    }

    docx_info = {"valid": True, "comment_count": 4, "has_table": True, "has_rewrite_comments": True}
    summary = summarize_ab_comparison(
        baseline_result,
        llm_result,
        docx_export=docx_info,
        known_secrets=[secret_token],
    )

    assert summary["contract_name"] == "采购合同_甲方强势版.docx"
    assert summary["stance"] == "party_b"
    assert summary["baseline_rule_hit_count"] == 2
    assert summary["baseline_rule_total_matches"] == 3
    assert summary["baseline_risk_score"] == 0.85
    assert summary["llm_semantic_findings_count"] == 3
    assert summary["llm_rewrites_count"] == 2
    assert summary["provider_response_calls"] == 2
    assert summary["external_requests"] == 2
    assert summary["usage"] == {"prompt_tokens": 1200, "completion_tokens": 450, "total_tokens": 1650}
    assert summary["guardrail_audit"]["checked_count"] == 3
    assert summary["guardrail_audit"]["passed_count"] == 3
    assert summary["guardrail_audit"]["critic_flag_count"] == 1
    assert summary["elapsed_seconds"] == {"baseline": 0.42, "llm_auto": 4.15}
    assert summary["ab_deltas"]["semantic_findings_gain"] == 3
    assert summary["ab_deltas"]["rewrites_gain"] == 2
    assert summary["ab_deltas"]["elapsed_delta_seconds"] == 3.73
    assert summary["docx_export"] == docx_info
    assert secret_token not in str(summary["llm_fallback_reason"])


def test_validate_docx_export_bytes_memory_cases() -> None:
    """用构造的内存 docx 字节验证 word/comments.xml、表格与改写批注校验逻辑。"""
    sample_result = {
        "filename": "采购合同_甲方强势版.docx",
        "stance": "party_b",
        "rule_result": {
            "scenario": "采购",
            "text": "第一条 免责条款：在任何情况下，甲方不承担任何责任。",
            "extraction_result": {
                "clauses": [
                    {
                        "text": "第一条 免责条款：在任何情况下，甲方不承担任何责任。",
                        "start_offset": 0,
                        "end_offset": 27,
                    }
                ]
            },
            "compliance_result": {
                "risk_score": 0.9,
                "findings": [
                    {
                        "clause_index": 0,
                        "risk_level": "高",
                        "text": "第一条 免责条款：在任何情况下，甲方不承担任何责任。",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "建议删除绝对免责表述并替换为对等责任条款，待人工确认。",
                    }
                ],
            },
        },
        "completeness_result": {"missing_labels": ["争议解决"]},
        "stance_result": {
            "stance_label": "乙方立场",
            "asymmetry_alerts": [],
            "focused_findings": [
                {
                    "clause_index": 0,
                    "negotiation_tip": "建议修改为：因一方违约给对方造成直接损失的，应承担赔偿责任。",
                }
            ],
        },
        "custom_rules_result": {"matches": []},
        "critic_result": {"flags": []},
    }

    annotated_bytes = build_annotated_docx(sample_result, include_revision_appendix=True)
    report = validate_docx_export_bytes(annotated_bytes)
    assert report["valid"] is True
    assert report["has_comments_xml"] is True
    assert report["has_document_xml"] is True
    assert report["comment_count"] >= 2
    assert report["has_table"] is True
    assert report["has_revision_table"] is True
    assert report["has_rewrite_comments"] is True

    # 普通无批注内存 docx
    plain_doc = Document()
    plain_doc.add_paragraph("纯正文合同，无批注无表格")
    plain_buf = BytesIO()
    plain_doc.save(plain_buf)
    plain_report = validate_docx_export_bytes(plain_buf.getvalue())
    assert plain_report["valid"] is False
    assert plain_report["has_comments_xml"] is False
    assert plain_report["has_document_xml"] is True
    assert plain_report["comment_count"] == 0
    assert plain_report["has_table"] is False

    # 含空 comments.xml 的内存 zip
    empty_buf = BytesIO()
    with zipfile.ZipFile(empty_buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p/></w:body></w:document>',
        )
        zf.writestr(
            "word/comments.xml",
            '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>',
        )
    empty_report = validate_docx_export_bytes(empty_buf.getvalue())
    assert empty_report["valid"] is False
    assert empty_report["has_comments_xml"] is True
    assert empty_report["comment_count"] == 0

    # 非法字节流
    broken = validate_docx_export_bytes(b"invalid-docx-bytes")
    assert broken["valid"] is False
    assert broken["has_comments_xml"] is False
    assert broken["has_document_xml"] is False


def test_parse_args_and_create_review_service_signature() -> None:
    """验证 CLI 默认参数解析及 ReviewService.__init__ 签名兼容性检测。"""
    args = parse_args([])
    assert args.contracts_dir == DEFAULT_CONTRACTS_DIR
    assert args.sample_docx_dir is None
    assert args.out is None
    assert args.max_laws == 80
    assert args.dry_run_discovery is False

    tests_parent = (ROOT / ".runtime/tests").resolve()
    tests_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w78-smoke-svc-", dir=tests_parent) as tmp_dir:
        svc = create_review_service(Path(tmp_dir), llm_runtime_config=None)
        assert svc.root == Path(tmp_dir).resolve()

        import inspect
        from src.services.review import ReviewService

        if "llm_runtime_config" not in inspect.signature(ReviewService.__init__).parameters:
            with pytest.raises(RuntimeError, match="llm_runtime_config"):
                create_review_service(
                    Path(tmp_dir),
                    llm_runtime_config=LLMRuntimeConfig(
                        enabled=True,
                        provider="deepseek",
                        model="deepseek-chat",
                        base_url="https://api.deepseek.com/v1",
                        api_key="sk-dummy",
                    ),
                )
