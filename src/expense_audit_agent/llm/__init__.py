"""OpenAI-compatible LLM client with budget guard, retries, timeout, and log redaction."""

from .client import (
    ENV_LLM_API_KEY,
    ENV_LLM_BASE_URL,
    ENV_LLM_MODEL,
    ChatCompletionResult,
    LLMConfig,
    LLMConfigError,
    LLMRequestError,
    OpenAICompatibleClient,
    sanitize_messages_for_log,
)

__all__ = [
    "ENV_LLM_API_KEY",
    "ENV_LLM_BASE_URL",
    "ENV_LLM_MODEL",
    "ChatCompletionResult",
    "LLMConfig",
    "LLMConfigError",
    "LLMRequestError",
    "OpenAICompatibleClient",
    "sanitize_messages_for_log",
]
