"""OpenAI-compatible LLM client shell (Week 1: no live model calls).

Configuration strictly reads ONLY three environment variables:
  - LLM_BASE_URL
  - LLM_API_KEY
  - LLM_MODEL

No vendor is hardcoded in code, OpenRouter is not bound, and ai-service-gateway
is not required. Live HTTP transport is intentionally disabled in Week 1.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Sequence
from urllib.parse import urlsplit

from expense_audit_agent.obs.budget import BudgetTracker, extract_safe_host

ENV_LLM_BASE_URL = "LLM_BASE_URL"
ENV_LLM_API_KEY = "LLM_API_KEY"
ENV_LLM_MODEL = "LLM_MODEL"
ALLOWED_LLM_ENV_VARS = (ENV_LLM_BASE_URL, ENV_LLM_API_KEY, ENV_LLM_MODEL)


class LLMConfigError(ValueError):
    """Raised when required LLM_* environment variables are missing or invalid."""


class Week1StubNotEnabledError(NotImplementedError):
    """Raised when live model invocation is attempted in the Week 1 shell."""


@dataclass(frozen=True)
class LLMConfig:
    """Sanitized container for the three OpenAI-compatible environment variables."""

    base_url: str
    api_key: str
    model: str

    @classmethod
    def from_env(cls, environ: Optional[Mapping[str, str]] = None) -> "LLMConfig":
        """Read ONLY LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL from process env."""
        env = os.environ if environ is None else environ
        return cls(
            base_url=env.get(ENV_LLM_BASE_URL, "").strip(),
            api_key=env.get(ENV_LLM_API_KEY, "").strip(),
            model=env.get(ENV_LLM_MODEL, "").strip(),
        )

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def chat_completions_url(self) -> str:
        """Build the OpenAI-compatible chat completions endpoint URL."""
        if not self.base_url:
            raise LLMConfigError(f"Missing required environment variable: {ENV_LLM_BASE_URL}")
        parsed = urlsplit(self.base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise LLMConfigError(
                f"{ENV_LLM_BASE_URL} must be an http(s) URL (got invalid format)."
            )
        normalized = self.base_url.rstrip("/")
        if normalized.endswith("/v1/chat/completions"):
            return normalized
        if normalized.endswith("/v1"):
            return f"{normalized}/chat/completions"
        return f"{normalized}/v1/chat/completions"

    def validate_for_call(self) -> None:
        """Verify all three required environment variables are populated."""
        missing = []
        if not self.base_url:
            missing.append(ENV_LLM_BASE_URL)
        if not self.api_key:
            missing.append(ENV_LLM_API_KEY)
        if not self.model:
            missing.append(ENV_LLM_MODEL)
        if missing:
            raise LLMConfigError(
                f"Missing required LLM environment variable(s): {', '.join(missing)}"
            )
        # Validate URL format as well.
        self.chat_completions_url()

    def safe_summary(self) -> Dict[str, Any]:
        """Return non-secret configuration status safe for /health and logs."""
        return {
            "mode": "week1-stub-no-live-calls",
            "env_vars": list(ALLOWED_LLM_ENV_VARS),
            "base_url_configured": bool(self.base_url),
            "base_url_host": extract_safe_host(self.base_url) if self.base_url else None,
            "model_configured": bool(self.model),
            "model": self.model or None,
            "api_key_configured": bool(self.api_key),
            "ready_for_future_calls": self.is_configured,
        }

    def __repr__(self) -> str:
        redacted_key = "***REDACTED***" if self.api_key else "<empty>"
        safe_host = extract_safe_host(self.base_url) if self.base_url else "<empty>"
        return (
            f"LLMConfig(base_url_host={safe_host!r}, "
            f"model={self.model!r}, api_key={redacted_key!r})"
        )


class OpenAICompatibleClient:
    """Week 1 shell for OpenAI-compatible chat completions with budget guard.

    No real network request is issued in Week 1. Live HTTP calls will be wired
    in Week 2 after user confirmation.
    """

    def __init__(
        self,
        config: Optional[LLMConfig] = None,
        budget_tracker: Optional[BudgetTracker] = None,
    ) -> None:
        self.config = config if config is not None else LLMConfig.from_env()
        self.budget_tracker = budget_tracker if budget_tracker is not None else BudgetTracker()

    @classmethod
    def from_env(
        cls,
        environ: Optional[Mapping[str, str]] = None,
        budget_tracker: Optional[BudgetTracker] = None,
    ) -> "OpenAICompatibleClient":
        return cls(
            config=LLMConfig.from_env(environ=environ),
            budget_tracker=budget_tracker,
        )

    def build_chat_completions_request(
        self,
        messages: Sequence[Mapping[str, Any]],
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Construct a sanitized OpenAI-compatible request envelope without sending it."""
        self.config.validate_for_call()
        if not messages:
            raise ValueError("messages must be a non-empty sequence.")

        body: Dict[str, Any] = {
            "model": self.config.model,
            "messages": [dict(msg) for msg in messages],
            "temperature": temperature,
        }
        if max_tokens is not None:
            body["max_tokens"] = int(max_tokens)

        return {
            "method": "POST",
            "url": self.config.chat_completions_url(),
            "headers": {
                "Content-Type": "application/json",
                "Authorization": "Bearer ***REDACTED***",
            },
            "body": body,
        }

    def dry_run_chat_completions(
        self,
        messages: Sequence[Mapping[str, Any]],
        claim_id: str = "DRY-RUN",
        stage: str = "other",
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Validate config and USD 10 budget guard offline without making any network call."""
        budget_status = self.budget_tracker.assert_within_budget()
        request_preview = self.build_chat_completions_request(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return {
            "dry_run": True,
            "network_called": False,
            "claim_id": claim_id,
            "stage": stage,
            "budget_remaining_usd": budget_status.remaining_usd,
            "request": request_preview,
        }

    def chat_completions(
        self,
        messages: Sequence[Mapping[str, Any]],
        claim_id: str = "",
        stage: str = "other",
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Disabled in Week 1 after verifying budget guard and configuration."""
        self.budget_tracker.assert_within_budget()
        self.build_chat_completions_request(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        raise Week1StubNotEnabledError(
            "Week 1 LLM client shell does not issue live HTTP calls. "
            "Live calls are scheduled for Week 2 after user confirmation."
        )
