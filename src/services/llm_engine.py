"""通用大模型 JSON 调用引擎（支持 DeepSeek / MiniMax / Qwen / OpenAI 兼容接口）。

本模块仅负责运行时配置解析、凭据脱敏、思考标签与代码围栏清理、
异步 OpenAI 兼容 JSON 请求与重试，以及安全协程包装。
绝不隐式开启外部请求，绝不在日志或错误详情中泄露 API Key 原文或完整凭据。
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import math
import os
import re
import time
from typing import Any, Coroutine, Mapping, TypeVar

import httpx


T = TypeVar("T")

PROVIDER_DEFAULTS: dict[str, tuple[str, str]] = {
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "minimax": ("https://api.minimaxi.com/v1", "MiniMax-M2.7"),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
}
_OPENAI_COMPATIBLE_FALLBACK: tuple[str, str] = ("https://api.openai.com/v1", "gpt-4o-mini")

_THINK_BLOCK_RE = re.compile(r"(?is)<think>.*?</think>")
_STRAY_THINK_RE = re.compile(r"(?is)</?think>")
_FENCE_OPEN_RE = re.compile(r"```[A-Za-z0-9_-]*[ \t]*\r?\n?")
_FENCE_CLOSE_RE = re.compile(r"```")

_SK_KEY_RE = re.compile(r"(?i)\bsk-[A-Za-z0-9._~+/-]+")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[^\s,;\"'<>\[\](){}]+")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){1,2}\b")
_CRED_URL_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)([^\s/@]+@)")
_QUERY_SECRET_RE = re.compile(r"(?i)([?&](?:api_key|token|key|secret|access_token)=)[^&\s\"']+")


def _safe_float(raw: Any, default: float, *, minimum: float | None = None, maximum: float | None = None) -> float:
    """安全转换浮点数；遇非法值、布尔值或非有限数时回落默认值。"""
    if raw is None or isinstance(raw, bool):
        return default
    text = str(raw).strip()
    if not text:
        return default
    try:
        value = float(text)
    except (ValueError, TypeError):
        return default
    if not math.isfinite(value):
        return default
    if minimum is not None and value < minimum:
        return default
    if maximum is not None and value > maximum:
        return default
    return value


def _safe_int(raw: Any, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    """安全转换整数；遇非法值或布尔值时回落默认值。"""
    if raw is None or isinstance(raw, bool):
        return default
    text = str(raw).strip()
    if not text:
        return default
    try:
        value = int(text)
    except (ValueError, TypeError):
        return default
    if minimum is not None and value < minimum:
        return default
    if maximum is not None and value > maximum:
        return default
    return value


def _empty_usage() -> dict[str, int | None]:
    return {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None}


def _normalize_usage(raw_usage: Any) -> dict[str, int | None]:
    if not isinstance(raw_usage, dict):
        return _empty_usage()
    result: dict[str, int | None] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        val = raw_usage.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            result[key] = val
        else:
            result[key] = None
    return result


@dataclass(frozen=True)
class LLMRuntimeConfig:
    """多 Agent 大模型运行时配置（默认关闭，确保既有离线测试不受影响）。"""

    enabled: bool = False
    provider: str = "deepseek"
    model: str = "deepseek-chat"
    base_url: str = "https://api.deepseek.com/v1"
    api_key: str | None = None
    timeout_seconds: float = 45.0
    max_tokens: int = 2000
    temperature: float = 0.1
    max_calls_per_review: int = 4
    max_retries: int = 1
    thinking: str = ""

    @classmethod
    def from_environment(cls, env: Mapping[str, str] | None = None) -> "LLMRuntimeConfig":
        """从环境变量解析运行配置；仅当 CONTRACT_REVIEW_AGENT_LLM_ENABLED=1 时启用。"""
        source = os.environ if env is None else env
        enabled = str(source.get("CONTRACT_REVIEW_AGENT_LLM_ENABLED") or "").strip() == "1"

        raw_provider = str(source.get("CONTRACT_REVIEW_AGENT_LLM_PROVIDER") or "").strip().lower()
        provider = raw_provider or "deepseek"

        default_base_url, default_model = PROVIDER_DEFAULTS.get(provider, _OPENAI_COMPATIBLE_FALLBACK)
        model = str(source.get("CONTRACT_REVIEW_AGENT_LLM_MODEL") or "").strip() or default_model
        base_url = str(source.get("CONTRACT_REVIEW_AGENT_LLM_BASE_URL") or "").strip() or default_base_url

        raw_key = str(source.get("CONTRACT_REVIEW_AGENT_LLM_API_KEY") or "").strip()
        if not raw_key:
            raw_key = str(source.get("CONTRACT_REVIEW_LLM_API_KEY") or "").strip()
        api_key = raw_key or None

        timeout_seconds = _safe_float(
            source.get("CONTRACT_REVIEW_AGENT_LLM_TIMEOUT"),
            45.0,
            minimum=0.1,
        )
        max_tokens = _safe_int(
            source.get("CONTRACT_REVIEW_AGENT_LLM_MAX_TOKENS"),
            2000,
            minimum=1,
        )
        temperature = _safe_float(
            source.get("CONTRACT_REVIEW_AGENT_LLM_TEMPERATURE"),
            0.1,
            minimum=0.0,
            maximum=2.0,
        )
        max_retries = _safe_int(
            source.get("CONTRACT_REVIEW_AGENT_LLM_MAX_RETRIES"),
            1,
            minimum=0,
        )
        max_calls_per_review = _safe_int(
            source.get("CONTRACT_REVIEW_AGENT_LLM_MAX_CALLS_PER_REVIEW"),
            4,
            minimum=1,
        )
        raw_thinking = str(source.get("CONTRACT_REVIEW_AGENT_LLM_THINKING") or "").strip().lower()
        thinking = raw_thinking if raw_thinking in {"disabled", "enabled"} else ""
        return cls(
            enabled=enabled,
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            max_tokens=max_tokens,
            temperature=temperature,
            max_calls_per_review=max_calls_per_review,
            max_retries=max_retries,
            thinking=thinking,
        )


def redact_secret(text: Any, api_key: str | None = None) -> str:
    """对文本中的 API Key、Bearer Token、JWT 与带凭据 URL 进行不可逆脱敏。"""
    if text is None:
        return ""
    cleaned = str(text)
    if not cleaned:
        return ""
    key_str = (api_key or "").strip()
    if key_str:
        cleaned = cleaned.replace(key_str, "[REDACTED_KEY]")
    cleaned = _BEARER_RE.sub("Bearer [REDACTED]", cleaned)
    cleaned = _CRED_URL_RE.sub(r"\1[REDACTED_CREDENTIALS]@", cleaned)
    cleaned = _QUERY_SECRET_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _SK_KEY_RE.sub("[REDACTED_KEY]", cleaned)
    cleaned = _JWT_RE.sub("[REDACTED_JWT]", cleaned)
    return cleaned


def strip_think_and_fences(raw: str) -> str:
    """去除模型输出中的 <think>...</think> 思考块与 Markdown 代码围栏。"""
    if not isinstance(raw, str):
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", raw)
    cleaned = _STRAY_THINK_RE.sub("", cleaned)
    cleaned = _FENCE_OPEN_RE.sub("", cleaned)
    cleaned = _FENCE_CLOSE_RE.sub("", cleaned)
    return cleaned.strip()


def extract_json_object(raw: str) -> dict[str, Any]:
    """清理思考标签与代码围栏后，提取最外层 JSON 对象并解析为 dict。"""
    cleaned = strip_think_and_fences(raw)
    if not cleaned:
        raise ValueError("模型返回为空，无法提取 JSON 对象。")
    try:
        direct = json.loads(cleaned)
        if isinstance(direct, dict):
            return direct
    except json.JSONDecodeError:
        pass

    depth = 0
    start_idx: int | None = None
    in_string = False
    escape = False
    for idx, ch in enumerate(cleaned):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            continue
        if ch == "{":
            if depth == 0:
                start_idx = idx
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start_idx is not None:
                candidate = cleaned[start_idx : idx + 1]
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    start_idx = None
    raise ValueError("未能从模型输出中提取合法的 JSON 对象。")


def _build_chat_completions_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise ValueError("base_url 不能为空。")
    if not (base.endswith("/v1") or base.endswith("/compatible-mode/v1")):
        base = f"{base}/v1"
    return f"{base}/chat/completions"


class LLMJsonClient:
    """异步 OpenAI 兼容 JSON 请求客户端，支持注入 httpx.AsyncBaseTransport。"""

    def __init__(
        self,
        config: LLMRuntimeConfig | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config or LLMRuntimeConfig.from_environment()
        self.transport = transport

    def _failure(
        self,
        *,
        error_code: str,
        error_detail: str,
        started: float,
        provider_response_calls: int = 0,
        external_requests: int = 0,
        model: str | None = None,
        usage: dict[str, int | None] | None = None,
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "data": None,
            "model": model,
            "usage": usage or _empty_usage(),
            "elapsed_seconds": round(time.perf_counter() - started, 6),
            "provider_response_calls": provider_response_calls,
            "external_requests": external_requests,
            "error_code": error_code,
            "error_detail": redact_secret(error_detail, self.config.api_key),
        }

    async def chat_json(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        *,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """向大模型发起非流式 JSON 对话请求并解析为字典。"""
        started = time.perf_counter()
        if not self.config.enabled:
            return self._failure(
                error_code="llm_disabled",
                error_detail="大模型能力未启用（CONTRACT_REVIEW_AGENT_LLM_ENABLED!=1）。",
                started=started,
            )
        api_key = (self.config.api_key or "").strip()
        if not api_key:
            return self._failure(
                error_code="missing_api_key",
                error_detail="未配置大模型 API Key。",
                started=started,
            )

        try:
            url = _build_chat_completions_url(self.config.base_url)
        except ValueError as err:
            return self._failure(
                error_code="invalid_base_url",
                error_detail=str(err),
                started=started,
            )

        effective_timeout = (
            float(timeout_seconds)
            if timeout_seconds is not None and timeout_seconds > 0
            else self.config.timeout_seconds
        )
        effective_max_tokens = (
            int(max_tokens)
            if max_tokens is not None and max_tokens > 0
            else self.config.max_tokens
        )

        request_body: dict[str, Any] = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            "stream": False,
            "temperature": self.config.temperature,
            "max_tokens": effective_max_tokens,
        }
        if self.config.provider in {"deepseek", "qwen"}:
            request_body["response_format"] = {"type": "json_object"}
        if self.config.provider == "deepseek":
            if self.config.thinking in {"disabled", "enabled"}:
                request_body["thinking"] = {"type": self.config.thinking}
            elif "flash" in self.config.model.lower():
                # DeepSeek-V4.1-Flash 默认思考模式会占用 completion_tokens 导致 JSON 截断，结构化输出默认关闭思考
                request_body["thinking"] = {"type": "disabled"}

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        max_attempts = 1 + max(0, self.config.max_retries)
        external_requests = 0
        provider_response_calls = 0
        last_error_code = "unknown_error"
        last_error_detail = "请求未成功。"

        async with httpx.AsyncClient(
            transport=self.transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(effective_timeout),
        ) as http_client:
            for attempt in range(max_attempts):
                external_requests += 1
                try:
                    response = await http_client.post(url, json=request_body, headers=headers)
                except httpx.TimeoutException as err:
                    last_error_code = "timeout"
                    last_error_detail = f"请求超时：{err}"
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(0.8)
                        continue
                    return self._failure(
                        error_code=last_error_code,
                        error_detail=last_error_detail,
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                    )
                except httpx.TransportError as err:
                    last_error_code = "network_error"
                    last_error_detail = f"网络传输异常：{err}"
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(0.8)
                        continue
                    return self._failure(
                        error_code=last_error_code,
                        error_detail=last_error_detail,
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                    )

                status = response.status_code
                if status == 429 or 500 <= status < 600:
                    last_error_code = f"http_{status}"
                    last_error_detail = f"服务端返回状态码 {status}：{response.text[:400]}"
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(0.8)
                        continue
                    return self._failure(
                        error_code=last_error_code,
                        error_detail=last_error_detail,
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                    )

                if status != 200:
                    return self._failure(
                        error_code=f"http_{status}",
                        error_detail=f"服务端拒绝请求（HTTP {status}）：{response.text[:400]}",
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                    )

                try:
                    payload = response.json()
                except Exception as err:
                    return self._failure(
                        error_code="invalid_provider_json",
                        error_detail=f"供应商响应不是合法 JSON：{err}",
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                    )

                if not isinstance(payload, dict):
                    return self._failure(
                        error_code="invalid_provider_schema",
                        error_detail="供应商响应顶层不是 JSON 对象。",
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                    )

                provider_response_calls += 1
                actual_model = payload.get("model")
                model_name = actual_model if isinstance(actual_model, str) and actual_model.strip() else self.config.model
                usage = _normalize_usage(payload.get("usage"))

                choices = payload.get("choices")
                if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                    return self._failure(
                        error_code="invalid_choices",
                        error_detail="供应商响应缺少有效的 choices[0]。",
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                        model=model_name,
                        usage=usage,
                    )

                message = choices[0].get("message")
                content = message.get("content") if isinstance(message, dict) else None
                if not isinstance(content, str) or not content.strip():
                    return self._failure(
                        error_code="empty_content",
                        error_detail="模型返回内容为空。",
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                        model=model_name,
                        usage=usage,
                    )

                try:
                    parsed_data = extract_json_object(content)
                except ValueError as err:
                    return self._failure(
                        error_code="invalid_json_output",
                        error_detail=f"模型文本无法提取 JSON 对象：{err}",
                        started=started,
                        provider_response_calls=provider_response_calls,
                        external_requests=external_requests,
                        model=model_name,
                        usage=usage,
                    )

                return {
                    "ok": True,
                    "data": parsed_data,
                    "model": model_name,
                    "usage": usage,
                    "elapsed_seconds": round(time.perf_counter() - started, 6),
                    "provider_response_calls": provider_response_calls,
                    "external_requests": external_requests,
                    "error_code": None,
                    "error_detail": None,
                }

        return self._failure(
            error_code=last_error_code,
            error_detail=last_error_detail,
            started=started,
            provider_response_calls=provider_response_calls,
            external_requests=external_requests,
        )


def run_coro_safely(coro: Coroutine[Any, Any, T]) -> T:
    """安全运行异步协程：若当前线程已有运行中事件循环，则在独立工作线程执行。"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(asyncio.run, coro)
        return future.result()
