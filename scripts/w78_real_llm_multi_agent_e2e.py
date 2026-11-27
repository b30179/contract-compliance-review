"""W78 真实线上大模型多 Agent 协作 E2E A/B 对比验证脚本。

职责：
1. 在当前进程内只读解析仓库根目录 .env（若存在）与 os.environ，按优先级自动探测可用线上 LLM 候选；
2. 在 .runtime/tests 隔离沙箱目录中复用只读法规子集建临时索引，严禁连接 3306 正式库或写入正式索引/数据目录；
3. 对典型对抗测试合同执行 A/B 实测对比（rule_based 纯离线基线 vs mode="auto" 大模型多 Agent + 规则/RAG 护栏）；
4. 导出带原生 Word 批注与谈判修改建议对照表的 .docx 审查稿并用 zipfile/ElementTree 核验结构；
5. 若首个线上候选因 401/402/额度耗尽或超时失败，记录脱敏诊断并自动切换下一候选；全失败则如实落盘 status="all_providers_failed"。
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import hashlib
import importlib
import inspect
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from typing import Any, Iterable, Mapping, Sequence
from xml.etree import ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag.index import eligible_law  # noqa: E402
from src.services.docx_export import build_annotated_docx  # noqa: E402
from src.services.review import ReviewService  # noqa: E402

DEFAULT_CONTRACTS_DIR = Path(r"D:\Yuki\毕设工作区\测试数据包\01-规则与13类场景合同")
DEFAULT_SAMPLE_DOCX_DIR = DEFAULT_CONTRACTS_DIR
SAMPLE_EXPORT_FILENAME = "示例LLM多Agent产出_销售合同_乙方立场_带批注改写.docx"

CONTRACT_SPECS: tuple[dict[str, Any], ...] = (
    {
        "filename": "01_综合五规则触发_销售合同.docx",
        "stance": "party_b",
        "orchestration": "multi_specialist",
        "export_sample": True,
    },
    {
        "filename": "03_服务合同.docx",
        "stance": "party_a",
        "orchestration": "multi_specialist",
        "export_sample": False,
    },
)

_BUSINESS_LAW_SAMPLE_KEYWORDS = (
    "民法典",
    "合同",
    "违约",
    "采购",
    "服务",
    "仲裁",
    "民事诉讼",
    "担保",
)
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_REWRITE_HINT_KEYWORDS = ("改写", "替换", "修改建议", "建议修改", "建议调整", "立场建议")


def _load_runtime_primitives() -> tuple[Any, Any]:
    """安全探测仓库内已有的 LLMRuntimeConfig 与 redact_secret；未集成时提供兼容兜底实现。"""
    for mod_name in ("src.services.llm_engine", "src.services.llm_runtime", "src.services.llm"):
        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        cfg_cls = getattr(mod, "LLMRuntimeConfig", None)
        redact_fn = getattr(mod, "redact_secret", None)
        if cfg_cls is not None and callable(redact_fn):
            return cfg_cls, redact_fn
    return None, None


_IMPORTED_CONFIG_CLS, _IMPORTED_REDACT_FN = _load_runtime_primitives()


if _IMPORTED_CONFIG_CLS is not None:
    LLMRuntimeConfig = _IMPORTED_CONFIG_CLS
else:

    @dataclass(frozen=True)
    class LLMRuntimeConfig:  # type: ignore[no-redef]
        """线上大模型运行时配置（api_key 不参与 repr 输出以防日志泄露）。"""

        enabled: bool = False
        provider: str = ""
        model: str = ""
        base_url: str = ""
        api_key: str | None = field(default=None, repr=False)
        protocol: str = "openai"
        timeout_seconds: float = 45.0


def redact_secret(text: Any, known_secrets: Iterable[str] = ()) -> str:
    """对任意文本或异常信息执行凭据脱敏，绝不输出 Key 原文、前缀、Bearer Token 或 Authorization 头。"""
    if _IMPORTED_REDACT_FN is not None:
        try:
            cleaned = str(_IMPORTED_REDACT_FN(text))
        except TypeError:
            cleaned = str(text or "")
    else:
        cleaned = "" if text is None else str(text)

    if not cleaned:
        return ""

    for secret in known_secrets:
        token = str(secret or "").strip()
        if len(token) >= 4 and token in cleaned:
            cleaned = cleaned.replace(token, "[REDACTED_KEY]")

    cleaned = re.sub(
        r"(?i)(authorization\s*[:=]\s*)(?:bearer\s+)?[^\s,;\"'\r\n]+",
        r"\1[REDACTED]",
        cleaned,
    )
    cleaned = re.sub(
        r"(?i)\bbearer\s+[^\s,;\"'<>\[\](){}]+",
        "Bearer [REDACTED]",
        cleaned,
    )
    cleaned = re.sub(
        r"(?i)\bsk-[A-Za-z0-9._~+/-]{4,}",
        "[REDACTED_KEY]",
        cleaned,
    )
    cleaned = re.sub(
        r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}",
        "[REDACTED_TOKEN]",
        cleaned,
    )
    cleaned = re.sub(
        r"(?i)((?:api[-_]?key|access[-_]?token|secret)\s*[:=]\s*[\"']?)[^\s,;\"'&]+",
        r"\1[REDACTED_KEY]",
        cleaned,
    )
    return cleaned


def parse_dotenv(dotenv_path: Path | None) -> dict[str, str]:
    """只读解析 .env 文件中的键值对，绝不修改或回写文件。"""
    if dotenv_path is None:
        return {}
    path = Path(dotenv_path)
    if not path.is_file():
        return {}

    parsed: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        val = val.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        parsed[key] = val
    return parsed


def _merged_env(dotenv_path: Path | None, environ: Mapping[str, str] | None) -> dict[str, str]:
    """合并 .env 与进程环境变量（进程环境变量优先，绝不修改 os.environ）。"""
    env_map = parse_dotenv(dotenv_path)
    source_env = os.environ if environ is None else environ
    for k, v in source_env.items():
        if v is not None:
            env_map[str(k)] = str(v)
    return env_map


def _collect_known_secrets(
    merged_env: Mapping[str, str],
    candidates: Sequence[LLMRuntimeConfig] = (),
) -> list[str]:
    """收集内存中所有已知密钥字符串，仅供 redact_secret 脱敏替换。"""
    secrets: list[str] = []
    for cand in candidates:
        key = getattr(cand, "api_key", None)
        if key:
            secrets.append(str(key))
    for k, v in merged_env.items():
        upper_k = k.upper()
        if v and any(tag in upper_k for tag in ("KEY", "TOKEN", "SECRET", "PASSWORD")):
            secrets.append(str(v))
    return secrets


def discover_llm_candidates(
    dotenv_path: Path | None = ROOT / ".env",
    environ: Mapping[str, str] | None = None,
) -> list[LLMRuntimeConfig]:
    """按优先级探测非空 Key 的真实线上大模型候选列表（无 Key 跳过）。

    优先级：
    1. CONTRACT_REVIEW_AGENT_LLM_ENABLED == "1" 且存在 CONTRACT_REVIEW_AGENT_LLM_API_KEY 或 CONTRACT_REVIEW_LLM_API_KEY；
    2. 存在 CONTRACT_REVIEW_LLM_API_KEY（DeepSeek 候选）；
    3. 存在 MINIMAX_CN_API_KEY，或存在 HINDSIGHT_API_LLM_API_KEY 且 HINDSIGHT_API_LLM_BASE_URL 指向 minimaxi/minimax（MiniMax 候选）。
    """
    merged = _merged_env(dotenv_path, environ)
    candidates: list[LLMRuntimeConfig] = []
    seen: set[tuple[str, str, str, str]] = set()

    def _add(cfg: LLMRuntimeConfig) -> None:
        key = str(getattr(cfg, "api_key", "") or "").strip()
        if not key:
            return
        fingerprint = (
            str(getattr(cfg, "provider", "") or "").strip().lower(),
            str(getattr(cfg, "model", "") or "").strip(),
            str(getattr(cfg, "base_url", "") or "").strip().rstrip("/"),
            key,
        )
        if fingerprint in seen:
            return
        seen.add(fingerprint)
        candidates.append(cfg)

    # 优先级 1：显式启用的 Agent LLM 配置
    if merged.get("CONTRACT_REVIEW_AGENT_LLM_ENABLED", "").strip() == "1":
        agent_key = (
            merged.get("CONTRACT_REVIEW_AGENT_LLM_API_KEY", "").strip()
            or merged.get("CONTRACT_REVIEW_LLM_API_KEY", "").strip()
        )
        if agent_key:
            provider = (
                merged.get("CONTRACT_REVIEW_AGENT_LLM_PROVIDER", "").strip()
                or merged.get("CONTRACT_REVIEW_LLM_PROVIDER", "").strip()
                or "deepseek"
            )
            default_model = "deepseek-chat" if provider == "deepseek" else "MiniMax-M2.7"
            default_url = (
                "https://api.deepseek.com/v1"
                if provider == "deepseek"
                else "https://api.minimaxi.com/v1"
            )
            model = (
                merged.get("CONTRACT_REVIEW_AGENT_LLM_MODEL", "").strip()
                or merged.get("CONTRACT_REVIEW_LLM_MODEL", "").strip()
                or default_model
            )
            base_url = (
                merged.get("CONTRACT_REVIEW_AGENT_LLM_BASE_URL", "").strip()
                or merged.get("CONTRACT_REVIEW_LLM_BASE_URL", "").strip()
                or default_url
            ).rstrip("/")
            _add(
                LLMRuntimeConfig(
                    enabled=True,
                    provider=provider,
                    model=model,
                    base_url=base_url,
                    api_key=agent_key,
                )
            )

    # 优先级 2：DeepSeek 候选
    deepseek_key = merged.get("CONTRACT_REVIEW_LLM_API_KEY", "").strip()
    if deepseek_key:
        _add(
            LLMRuntimeConfig(
                enabled=True,
                provider="deepseek",
                model="deepseek-chat",
                base_url="https://api.deepseek.com/v1",
                api_key=deepseek_key,
            )
        )

    # 优先级 3：MiniMax 候选
    minimax_cn_key = merged.get("MINIMAX_CN_API_KEY", "").strip()
    hindsight_key = merged.get("HINDSIGHT_API_LLM_API_KEY", "").strip()
    hindsight_url = merged.get("HINDSIGHT_API_LLM_BASE_URL", "").strip()
    minimax_key = ""
    if minimax_cn_key:
        minimax_key = minimax_cn_key
    elif hindsight_key and any(host in hindsight_url.lower() for host in ("minimaxi", "minimax")):
        minimax_key = hindsight_key

    if minimax_key:
        minimax_model = merged.get("HINDSIGHT_API_LLM_MODEL", "").strip() or "MiniMax-M2.7"
        minimax_base_url = (hindsight_url or "https://api.minimaxi.com/v1").rstrip("/")
        _add(
            LLMRuntimeConfig(
                enabled=True,
                provider="minimax",
                model=minimax_model,
                base_url=minimax_base_url,
                api_key=minimax_key,
            )
        )

    return candidates


def summarize_candidate(candidate: LLMRuntimeConfig) -> dict[str, Any]:
    """生成绝对脱敏的候选配置摘要（不含 API Key 原文或任何明文前缀）。"""
    key = str(getattr(candidate, "api_key", "") or "")
    sha_prefix = hashlib.sha256(key.encode("utf-8")).hexdigest()[:8] if key else None
    return {
        "enabled": bool(getattr(candidate, "enabled", False)),
        "provider": str(getattr(candidate, "provider", "") or ""),
        "model": str(getattr(candidate, "model", "") or ""),
        "base_url": str(getattr(candidate, "base_url", "") or ""),
        "has_api_key": bool(key),
        "key_length": len(key),
        "key_sha256_prefix": sha_prefix,
    }


def serialize_candidates_summary(candidates: Sequence[LLMRuntimeConfig]) -> str:
    """将候选列表序列化为完全脱敏的 JSON 文本。"""
    return json.dumps([summarize_candidate(c) for c in candidates], ensure_ascii=False, indent=2)


def validate_docx_export_bytes(data: bytes) -> dict[str, Any]:
    """使用 zipfile + ElementTree 校验导出 .docx 的原生批注与谈判修改建议对照表结构。"""
    report: dict[str, Any] = {
        "valid": False,
        "has_comments_xml": False,
        "has_document_xml": False,
        "comment_count": 0,
        "has_table": False,
        "has_revision_table": False,
        "has_rewrite_comments": False,
    }
    if not isinstance(data, (bytes, bytearray)) or not data:
        return report

    try:
        with zipfile.ZipFile(BytesIO(data), "r") as zf:
            names = set(zf.namelist())
            if "word/comments.xml" in names:
                comments_root = ET.fromstring(zf.read("word/comments.xml"))
                comment_nodes = comments_root.findall(f"{{{_W_NS}}}comment")
                report["has_comments_xml"] = True
                report["comment_count"] = len(comment_nodes)
                comment_texts: list[str] = []
                for node in comment_nodes:
                    text = "".join(t.text or "" for t in node.iter(f"{{{_W_NS}}}t"))
                    if text:
                        comment_texts.append(text)
                joined_comments = "\n".join(comment_texts)
                report["has_rewrite_comments"] = any(
                    kw in joined_comments for kw in _REWRITE_HINT_KEYWORDS
                )

            if "word/document.xml" in names:
                doc_root = ET.fromstring(zf.read("word/document.xml"))
                report["has_document_xml"] = True
                has_tbl = doc_root.find(f".//{{{_W_NS}}}tbl") is not None
                report["has_table"] = has_tbl
                doc_text = "".join(t.text or "" for t in doc_root.iter(f"{{{_W_NS}}}t"))
                report["has_revision_table"] = bool(has_tbl and ("谈判修改建议对照表" in doc_text))
                if not report["has_rewrite_comments"] and report["has_revision_table"]:
                    report["has_rewrite_comments"] = any(
                        kw in doc_text for kw in ("建议改写", "建议替换")
                    )
    except (zipfile.BadZipFile, OSError, ET.ParseError, KeyError, ValueError):
        return report

    report["valid"] = bool(
        report["has_comments_xml"]
        and report["has_document_xml"]
        and report["comment_count"] > 0
    )
    return report


def _extract_rule_hit_stats(result: Mapping[str, Any]) -> tuple[int, int, Any]:
    """统计基线或输出中的规则命中条款数、总命中规则数和风险分值。"""
    rule_block = result.get("display_rule_result") or result.get("rule_result") or {}
    compliance = rule_block.get("compliance_result") or {}
    findings = compliance.get("findings") or []
    hit_clauses = 0
    total_matches = 0
    for item in findings:
        if not isinstance(item, dict):
            continue
        matched = item.get("matched_rules") or []
        if matched:
            hit_clauses += 1
            total_matches += len(matched)
    return hit_clauses, total_matches, compliance.get("risk_score")


def _extract_llm_payload(result: Mapping[str, Any]) -> Mapping[str, Any]:
    """兼容提取大模型多 Agent 主结果字典（支持 llm_multi_agent / llm_agent_result / llm_result）。"""
    for key in ("llm_multi_agent", "llm_agent_result", "llm_result"):
        block = result.get(key)
        if isinstance(block, Mapping):
            return block
    return {}


def _extract_llm_telemetry(result: Mapping[str, Any]) -> dict[str, Any]:
    """统一提取 LLM 调用计数、外部请求数与 token 用量（兼容多种结果字段布局）。"""
    llm_payload = _extract_llm_payload(result)
    telemetry = (
        result.get("llm_telemetry")
        if isinstance(result.get("llm_telemetry"), Mapping)
        else result.get("agent_llm_telemetry")
        if isinstance(result.get("agent_llm_telemetry"), Mapping)
        else {}
    )

    def _to_int(val: Any) -> int:
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return 0
        return max(0, int(val))

    external_requests = _to_int(
        telemetry.get("external_requests")
        if "external_requests" in telemetry
        else llm_payload.get("external_requests", llm_payload.get("attempted_calls"))
    )
    provider_response_calls = _to_int(
        telemetry.get("provider_response_calls")
        if "provider_response_calls" in telemetry
        else llm_payload.get("provider_response_calls")
    )

    raw_usage = (
        telemetry.get("usage")
        if isinstance(telemetry.get("usage"), Mapping)
        else llm_payload.get("usage")
        if isinstance(llm_payload.get("usage"), Mapping)
        else {}
    )
    usage = {
        "prompt_tokens": raw_usage.get("prompt_tokens"),
        "completion_tokens": raw_usage.get("completion_tokens"),
        "total_tokens": raw_usage.get("total_tokens"),
    }
    return {
        "external_requests": external_requests,
        "provider_response_calls": provider_response_calls,
        "usage": usage,
        "status": str(llm_payload.get("status") or telemetry.get("status") or "unknown"),
        "failure_code": llm_payload.get("failure_code") or telemetry.get("failure_code"),
        "fallback_reason": llm_payload.get("fallback_reason") or telemetry.get("fallback_reason"),
    }


def _extract_semantic_and_rewrites(result: Mapping[str, Any]) -> tuple[int, int]:
    """提取大模型语义发现数（llm_semantic_findings_count）与可替换改写条款数（llm_rewrites_count）。"""
    llm_payload = _extract_llm_payload(result)

    # 1. 语义发现计数（按优先级取最权威来源，避免重复计数）
    semantic_items: list[Any] = []
    for candidate_list in (
        result.get("llm_semantic_findings"),
        result.get("semantic_findings"),
        llm_payload.get("semantic_findings"),
        llm_payload.get("suggestions"),
    ):
        if isinstance(candidate_list, list) and candidate_list:
            semantic_items = candidate_list
            break

    if not semantic_items:
        rule_block = result.get("display_rule_result") or result.get("rule_result") or {}
        findings = (rule_block.get("compliance_result") or {}).get("findings") or []
        semantic_items = [
            f
            for f in findings
            if isinstance(f, Mapping) and str(f.get("source") or "").lower().startswith("llm")
        ]

    # 2. 改写条款计数
    rewrite_items: list[Any] = []
    for candidate_list in (
        result.get("llm_rewrites"),
        result.get("clause_rewrites"),
        llm_payload.get("rewrites"),
        llm_payload.get("rewrite_suggestions"),
        llm_payload.get("clause_rewrites"),
    ):
        if isinstance(candidate_list, list) and candidate_list:
            rewrite_items = candidate_list
            break

    if not rewrite_items and semantic_items:
        rewrite_items = [
            item
            for item in semantic_items
            if isinstance(item, Mapping)
            and any(
                str(item.get(k) or "").strip()
                for k in ("rewrite", "rewritten_clause", "suggested_revision", "replacement_text")
            )
        ]

    return len(semantic_items), len(rewrite_items)


def _extract_guardrail_audit(result: Mapping[str, Any], known_secrets: Iterable[str]) -> dict[str, Any]:
    """汇总规则/RAG 护栏审计结果。"""
    llm_payload = _extract_llm_payload(result)
    raw_audit = (
        result.get("guardrail_audit")
        if isinstance(result.get("guardrail_audit"), Mapping)
        else llm_payload.get("guardrail_audit")
        if isinstance(llm_payload.get("guardrail_audit"), Mapping)
        else {}
    )
    critic = result.get("critic_result") if isinstance(result.get("critic_result"), Mapping) else {}
    flags = critic.get("flags") or []
    summary_text = str(
        raw_audit.get("summary")
        or critic.get("summary")
        or "已执行规则/RAG 护栏与质检核验。"
    )
    return {
        "has_explicit_guardrail_audit": bool(raw_audit),
        "total_raw_items": raw_audit.get("total_raw_items", raw_audit.get("checked_count", 0)),
        "verified_items": raw_audit.get("verified_items", raw_audit.get("passed_count", 0)),
        "checked_count": raw_audit.get("checked_count", raw_audit.get("total_raw_items", critic.get("checked_count", 0))),
        "passed_count": raw_audit.get("passed_count", raw_audit.get("verified_items")),
        "rejected_count": raw_audit.get("rejected_count", 0),
        "stripped_citations_count": raw_audit.get("stripped_citations_count", 0),
        "softened_overreaches_count": raw_audit.get("softened_overreaches_count", 0),
        "grounding_pass_rate": raw_audit.get("grounding_pass_rate"),
        "downgraded_count": raw_audit.get("downgraded_count", 0),
        "critic_verdict": critic.get("quality_verdict"),
        "critic_flag_count": len(flags) if isinstance(flags, list) else 0,
        "summary": redact_secret(summary_text, known_secrets),
    }


def summarize_ab_comparison(
    baseline_result: Mapping[str, Any],
    llm_result: Mapping[str, Any],
    *,
    contract_name: str = "",
    stance: str = "",
    orchestration: str = "multi_specialist",
    docx_export: Mapping[str, Any] | None = None,
    known_secrets: Iterable[str] = (),
) -> dict[str, Any]:
    """汇总 A/B 实测对比指标（rule_based 基线 vs mode='auto' 多 Agent）。"""
    base_hits, base_total_matches, base_score = _extract_rule_hit_stats(baseline_result)
    llm_rule_hits, llm_rule_total_matches, llm_score = _extract_rule_hit_stats(llm_result)
    telemetry = _extract_llm_telemetry(llm_result)
    semantic_count, rewrites_count = _extract_semantic_and_rewrites(llm_result)
    guardrail_audit = _extract_guardrail_audit(llm_result, known_secrets)

    base_elapsed = baseline_result.get("elapsed_seconds")
    llm_elapsed = llm_result.get("elapsed_seconds")

    return {
        "contract_name": contract_name or str(llm_result.get("filename") or baseline_result.get("filename") or ""),
        "stance": stance or str(llm_result.get("stance") or baseline_result.get("stance") or ""),
        "orchestration": orchestration,
        "baseline_rule_hit_count": base_hits,
        "baseline_rule_total_matches": base_total_matches,
        "baseline_risk_score": base_score,
        "baseline_elapsed_seconds": base_elapsed,
        "llm_rule_hit_count": llm_rule_hits,
        "llm_rule_total_matches": llm_rule_total_matches,
        "llm_risk_score": llm_score,
        "llm_mode": llm_result.get("mode"),
        "llm_mode_label": redact_secret(llm_result.get("mode_label"), known_secrets),
        "llm_status": telemetry["status"],
        "llm_failure_code": redact_secret(telemetry["failure_code"], known_secrets) or None,
        "llm_fallback_reason": redact_secret(telemetry["fallback_reason"], known_secrets) or None,
        "llm_semantic_findings_count": semantic_count,
        "llm_rewrites_count": rewrites_count,
        "guardrail_audit": guardrail_audit,
        "provider_response_calls": telemetry["provider_response_calls"],
        "external_requests": telemetry["external_requests"],
        "usage": telemetry["usage"],
        "elapsed_seconds": {
            "baseline": base_elapsed,
            "llm_auto": llm_elapsed,
        },
        "ab_deltas": {
            "semantic_findings_gain": semantic_count,
            "rewrites_gain": rewrites_count,
            "elapsed_delta_seconds": (
                round(float(llm_elapsed) - float(base_elapsed), 6)
                if isinstance(base_elapsed, (int, float)) and isinstance(llm_elapsed, (int, float))
                else None
            ),
        },
        "docx_export": dict(docx_export) if docx_export is not None else None,
    }


def create_review_service(
    root: Path,
    llm_runtime_config: LLMRuntimeConfig | None = None,
) -> ReviewService:
    """使用 inspect.signature 检测 ReviewService.__init__ 参数并构造隔离实例。"""
    sig = inspect.signature(ReviewService.__init__)
    supports_runtime_cfg = "llm_runtime_config" in sig.parameters
    if llm_runtime_config is not None:
        if not supports_runtime_cfg:
            raise RuntimeError(
                "ReviewService.__init__ 尚未支持 llm_runtime_config 参数，无法注入真实线上大模型配置。"
            )
        return ReviewService(root=root, llm_runtime_config=llm_runtime_config)
    return ReviewService(root=root)


def _seed_isolated_laws(target_laws_path: Path, *, max_records: int = 80) -> int:
    """从只读 data/processed/laws.jsonl 抽取前若干商务相关现行有效法规写入隔离目录。"""
    target_laws_path.parent.mkdir(parents=True, exist_ok=True)
    source_path = ROOT / "data/processed/laws.jsonl"
    today_iso = date.today().isoformat()
    selected: list[dict[str, Any]] = []
    fallback: list[dict[str, Any]] = []

    if source_path.is_file():
        with source_path.open("r", encoding="utf-8", errors="ignore") as stream:
            for idx, line in enumerate(stream):
                if idx >= 4000 or len(selected) >= max_records:
                    break
                raw = line.strip()
                if not raw:
                    continue
                try:
                    record = json.loads(raw)
                except ValueError:
                    continue
                ok, _ = eligible_law(record, today_iso)
                if not ok:
                    continue
                title = str((record.get("law_metadata") or {}).get("law_name") or "")
                text = str(record.get("text") or "")
                if any(kw in title or kw in text for kw in _BUSINESS_LAW_SAMPLE_KEYWORDS):
                    selected.append(record)
                elif len(fallback) < max_records:
                    fallback.append(record)

    records = selected if len(selected) >= min(20, max_records) else (selected + fallback)[:max_records]
    if not records:
        records = [
            {
                "record_id": "w78-fixture-civil-code-465",
                "record_kind": "law",
                "text": "依法成立的合同，受法律保护。依法成立的合同，仅对当事人具有法律约束力，但是法律另有规定的除外。",
                "source": {"dataset": "china-law-mcp", "path": "W78-isolated-fixture", "record_id": "w78-fixture-civil-code-465"},
                "raw_fields": {"status": "现行有效"},
                "law_metadata": {
                    "law_name": "中华人民共和国民法典",
                    "status": "现行有效",
                    "publish_date": "2020-05-28",
                    "effective_date": "2021-01-01",
                    "version_date": "2021-01-01",
                },
                "law_ref": [{"law_title": "中华人民共和国民法典", "article_number": "第465条"}],
            }
        ]

    target_laws_path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records),
        encoding="utf-8",
    )
    return len(records)


def _prepare_sandbox_service(
    sandbox_root: Path,
    *,
    llm_runtime_config: LLMRuntimeConfig | None = None,
    max_laws: int = 80,
) -> tuple[ReviewService, int]:
    """在 .runtime/tests 隔离目录中构造 ReviewService 并建立临时索引。"""
    service = create_review_service(sandbox_root, llm_runtime_config=llm_runtime_config)
    law_count = _seed_isolated_laws(service.laws_path, max_records=max_laws)
    readiness = service.prepare_index()
    if readiness.get("status") != "ready":
        raise RuntimeError(f"隔离索引初始化失败：{readiness.get('message')}")
    return service, law_count


def _candidate_failed(comparisons: Sequence[Mapping[str, Any]]) -> tuple[bool, str]:
    """判断单个候选模型在本轮全部合同上是否实质失败（需切换下一候选）。"""
    if not comparisons:
        return True, "无有效合同对比记录"
    total_external = sum(int(item.get("external_requests") or 0) for item in comparisons)
    total_responses = sum(int(item.get("provider_response_calls") or 0) for item in comparisons)
    statuses = [str(item.get("llm_status") or "unknown") for item in comparisons]

    if total_external > 0 and total_responses == 0:
        return True, "已发起外部请求但未收到任何有效模型响应（可能 401/402/额度耗尽或超时）"
    if all(status in {"failed", "error"} for status in statuses):
        return True, "全部合同的大模型调用状态均为 failed/error"
    if total_responses == 0 and all(status != "success" for status in statuses):
        return True, "未获得任何成功模型响应"
    return False, ""


def _resolve_sample_export_dir(sample_docx_dir: Path | None) -> Path | None:
    """确定样本 .docx 导出目录：显式指定优先，否则默认指向 01-合成对照与立场对抗（仅存在时写入）。"""
    if sample_docx_dir is not None:
        return Path(sample_docx_dir)
    if DEFAULT_SAMPLE_DOCX_DIR.is_dir():
        return DEFAULT_SAMPLE_DOCX_DIR
    return None


def run_e2e_ab_suite(
    *,
    contracts_dir: Path = DEFAULT_CONTRACTS_DIR,
    sample_docx_dir: Path | None = None,
    dotenv_path: Path | None = ROOT / ".env",
    environ: Mapping[str, str] | None = None,
    max_laws: int = 80,
    dry_run_discovery: bool = False,
) -> dict[str, Any]:
    """执行 W78 真实线上大模型多 Agent E2E A/B 实测对比并返回完全脱敏的 JSON 结构化收据。"""
    started = time.perf_counter()
    merged = _merged_env(dotenv_path, environ)
    candidates = discover_llm_candidates(dotenv_path=dotenv_path, environ=environ)
    known_secrets = _collect_known_secrets(merged, candidates)

    contract_entries: list[dict[str, Any]] = []
    missing_contracts: list[str] = []
    for spec in CONTRACT_SPECS:
        file_path = Path(contracts_dir) / spec["filename"]
        if not file_path.is_file():
            missing_contracts.append(str(file_path))
            continue
        contract_entries.append({**spec, "path": file_path, "bytes": file_path.read_bytes()})

    receipt: dict[str, Any] = {
        "task": "W78-real-llm-multi-agent-e2e",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "contracts_dir": str(contracts_dir),
        "missing_contracts": missing_contracts,
        "candidates_discovered": [summarize_candidate(c) for c in candidates],
        "selected_candidate": None,
        "candidate_attempts": [],
        "ab_comparisons": [],
        "exported_sample_docx": None,
        "official_db_access": 0,
        "formal_index_writes": 0,
        "status": "pending",
        "elapsed_seconds": 0.0,
    }

    if dry_run_discovery:
        receipt["status"] = "dry_run_discovery"
        receipt["elapsed_seconds"] = round(time.perf_counter() - started, 6)
        return receipt

    if missing_contracts:
        receipt["status"] = "missing_test_contracts"
        receipt["elapsed_seconds"] = round(time.perf_counter() - started, 6)
        return receipt

    if not candidates:
        receipt["status"] = "all_providers_failed"
        receipt["failure_reason"] = "未探测到任何可用的线上大模型 API Key 候选。"
        receipt["elapsed_seconds"] = round(time.perf_counter() - started, 6)
        return receipt

    tests_runtime_parent = (ROOT / ".runtime/tests").resolve()
    tests_runtime_parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="w78-e2e-", dir=tests_runtime_parent) as tmp_dir:
        sandbox_root = Path(tmp_dir)
        baseline_root = sandbox_root / "baseline"
        baseline_root.mkdir(parents=True, exist_ok=True)
        baseline_service, seeded_laws = _prepare_sandbox_service(
            baseline_root, llm_runtime_config=None, max_laws=max_laws
        )
        receipt["sandbox_laws_seeded"] = seeded_laws

        baseline_results: dict[str, dict[str, Any]] = {}
        try:
            for item in contract_entries:
                baseline_results[item["filename"]] = baseline_service.review_bytes(
                    item["bytes"],
                    item["filename"],
                    mode="rule_based",
                    stance=item["stance"],
                    orchestration=item["orchestration"],
                )
        finally:
            baseline_service.stop_preparation()

        export_dir = _resolve_sample_export_dir(sample_docx_dir)

        for cand_idx, candidate in enumerate(candidates):
            cand_summary = summarize_candidate(candidate)
            cand_root = sandbox_root / f"candidate-{cand_idx}"
            cand_root.mkdir(parents=True, exist_ok=True)
            attempt_diag: dict[str, Any] = {
                "candidate": cand_summary,
                "status": "pending",
                "error": None,
                "comparisons": [],
            }
            llm_service: ReviewService | None = None
            try:
                llm_service, _ = _prepare_sandbox_service(
                    cand_root, llm_runtime_config=candidate, max_laws=max_laws
                )
                cand_comparisons: list[dict[str, Any]] = []
                exported_info: dict[str, Any] | None = None

                for item in contract_entries:
                    fname = item["filename"]
                    llm_res = llm_service.review_bytes(
                        item["bytes"],
                        fname,
                        mode="auto",
                        stance=item["stance"],
                        orchestration=item["orchestration"],
                    )
                    docx_validation: dict[str, Any] | None = None
                    if item.get("export_sample"):
                        annotated_bytes = build_annotated_docx(
                            llm_res,
                            source_docx_bytes=item["bytes"],
                            include_revision_appendix=True,
                        )
                        docx_validation = validate_docx_export_bytes(annotated_bytes)
                        if export_dir is not None:
                            export_dir.mkdir(parents=True, exist_ok=True)
                            out_docx_path = export_dir / SAMPLE_EXPORT_FILENAME
                            out_docx_path.write_bytes(annotated_bytes)
                            exported_info = {
                                "path": str(out_docx_path),
                                "bytes": len(annotated_bytes),
                                "validation": docx_validation,
                            }
                        else:
                            exported_info = {
                                "path": None,
                                "bytes": len(annotated_bytes),
                                "validation": docx_validation,
                            }

                    ab_item = summarize_ab_comparison(
                        baseline_results[fname],
                        llm_res,
                        contract_name=fname,
                        stance=item["stance"],
                        orchestration=item["orchestration"],
                        docx_export=docx_validation,
                        known_secrets=known_secrets,
                    )
                    cand_comparisons.append(ab_item)

                failed, fail_reason = _candidate_failed(cand_comparisons)
                attempt_diag["comparisons"] = cand_comparisons
                if failed:
                    attempt_diag["status"] = "failed"
                    attempt_diag["error"] = redact_secret(fail_reason, known_secrets)
                    receipt["candidate_attempts"].append(attempt_diag)
                    continue

                attempt_diag["status"] = "success"
                receipt["candidate_attempts"].append(attempt_diag)
                receipt["selected_candidate"] = cand_summary
                receipt["ab_comparisons"] = cand_comparisons
                receipt["exported_sample_docx"] = exported_info
                receipt["status"] = "success"
                receipt["elapsed_seconds"] = round(time.perf_counter() - started, 6)
                return receipt
            except Exception as error:
                attempt_diag["status"] = "error"
                attempt_diag["error"] = redact_secret(
                    f"{type(error).__name__}: {error}", known_secrets
                )
                receipt["candidate_attempts"].append(attempt_diag)
            finally:
                if llm_service is not None:
                    llm_service.stop_preparation()

    receipt["status"] = "all_providers_failed"
    receipt["elapsed_seconds"] = round(time.perf_counter() - started, 6)
    return receipt


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """解析 W78 真实线上大模型多 Agent E2E 验证脚本参数。"""
    parser = argparse.ArgumentParser(
        description="W78 真实线上大模型多 Agent 协作 E2E A/B 对比验证脚本"
    )
    parser.add_argument(
        "--contracts-dir",
        type=Path,
        default=DEFAULT_CONTRACTS_DIR,
        help="对抗测试合同目录（默认：01-规则与13类场景合同）",
    )
    parser.add_argument(
        "--sample-docx-dir",
        type=Path,
        default=None,
        help="导出带原生批注与改写对照表 Word 样本的目录（默认指向 01-规则与13类场景合同）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="脱敏 JSON 收据输出路径",
    )
    parser.add_argument(
        "--max-laws",
        type=int,
        default=80,
        help="临时沙箱索引加载的只读法规条数上限（默认：80）",
    )
    parser.add_argument(
        "--dry-run-discovery",
        action="store_true",
        help="仅执行脱敏候选模型探测，不发起外部请求",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """脚本主入口：运行 E2E 验证、写脱敏收据并向 stdout 输出摘要。"""
    args = parse_args(argv)
    receipt = run_e2e_ab_suite(
        contracts_dir=args.contracts_dir,
        sample_docx_dir=args.sample_docx_dir,
        max_laws=max(1, int(args.max_laws)),
        dry_run_discovery=bool(args.dry_run_discovery),
    )
    merged = _merged_env(ROOT / ".env", os.environ)
    candidates = discover_llm_candidates(dotenv_path=ROOT / ".env", environ=os.environ)
    known_secrets = _collect_known_secrets(merged, candidates)
    serialized = redact_secret(json.dumps(receipt, ensure_ascii=False, indent=2), known_secrets)

    if args.out is not None:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")

    print(serialized)
    return 0 if receipt.get("status") in {"success", "dry_run_discovery"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
