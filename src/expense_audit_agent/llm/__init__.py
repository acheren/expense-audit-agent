"""OpenAI-compatible LLM client shell (Week 1)."""

from .client import (
    ENV_LLM_API_KEY,
    ENV_LLM_BASE_URL,
    ENV_LLM_MODEL,
    LLMConfig,
    LLMConfigError,
    OpenAICompatibleClient,
    Week1StubNotEnabledError,
)

__all__ = [
    "ENV_LLM_API_KEY",
    "ENV_LLM_BASE_URL",
    "ENV_LLM_MODEL",
    "LLMConfig",
    "LLMConfigError",
    "OpenAICompatibleClient",
    "Week1StubNotEnabledError",
]
