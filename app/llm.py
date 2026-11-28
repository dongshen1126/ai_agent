"""模型调用层：默认接 DeepSeek（OpenAI 兼容协议）。

以后要换 Claude、内部网关或其他模型，只需要改这个文件。
"""

import logging

import openai
from openai import OpenAI

from .config import settings

logger = logging.getLogger(__name__)

_client: OpenAI | None = None


class LLMError(Exception):
    """模型调用失败（统一异常，路由层不直接依赖 openai 的异常类型）。"""


class LLMRateLimitError(LLMError):
    """被模型服务限流。"""


class LLMTimeoutError(LLMError):
    """模型响应超时。"""


def ensure_configured() -> None:
    """启动时校验配置，尽早暴露问题。"""
    if settings.mock_llm:
        logger.warning("MOCK_LLM=true，将返回固定回复，不会调用真实模型")
        return
    if not settings.deepseek_api_key:
        raise RuntimeError(
            "DEEPSEEK_API_KEY 未配置：请在 .env 中填写，"
            "或设置 MOCK_LLM=true 以 mock 模式启动"
        )
    _get_client()


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            timeout=settings.request_timeout,
            max_retries=2,
        )
    return _client


def chat(messages: list[dict[str, str]]) -> str:
    """调用模型，返回助手回复文本（已 strip）。"""
    # demo / 联调模式：不碰网络，直接返回固定回复
    if settings.mock_llm:
        user_text = next(
            (m["content"] for m in reversed(messages) if m["role"] == "user"), ""
        )
        return f"[mock] 已收到：{user_text[:50]}（MOCK_LLM=true，未调用真实模型）"

    client = _get_client()
    try:
        resp = client.chat.completions.create(
            model=settings.model,
            messages=messages,
            max_tokens=settings.max_tokens,
        )
    except openai.RateLimitError as exc:
        raise LLMRateLimitError(str(exc)) from exc
    except openai.APITimeoutError as exc:
        raise LLMTimeoutError(str(exc)) from exc
    except openai.OpenAIError as exc:
        raise LLMError(str(exc)) from exc

    usage = resp.usage
    if usage:
        logger.info(
            "llm ok model=%s prompt_tokens=%s completion_tokens=%s",
            settings.model,
            usage.prompt_tokens,
            usage.completion_tokens,
        )

    return (resp.choices[0].message.content or "").strip()
