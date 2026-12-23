"""OpenAI-compatible LLM client (stdlib HTTP, timeout, bounded retries, secret redaction).

Configuration strictly reads ONLY three environment variables:
  - LLM_BASE_URL
  - LLM_API_KEY
  - LLM_MODEL

No vendor is hardcoded in code, OpenRouter is not bound, and ai-service-gateway
is not required. Every live request is guarded by BudgetTracker and logged to
`.local/llm-usage.json` with zero secrets.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence
from urllib.parse import urlsplit

from expense_audit_agent.obs.budget import (
    PRICING_REFERENCE_DATE,
    BudgetTracker,
    UsageEntry,
    estimate_cost_usd,
    extract_safe_host,
    redact_secrets,
)

ENV_LLM_BASE_URL = "LLM_BASE_URL"
ENV_LLM_API_KEY = "LLM_API_KEY"
ENV_LLM_MODEL = "LLM_MODEL"
ALLOWED_LLM_ENV_VARS = (ENV_LLM_BASE_URL, ENV_LLM_API_KEY, ENV_LLM_MODEL)
RETRYABLE_HTTP_STATUS = frozenset({429, 500, 502, 503, 504})

logger = logging.getLogger(__name__)


class LLMConfigError(ValueError):
    """Raised when required LLM_* environment variables are missing or invalid."""


class EmptyContentError(ValueError):
    """Internal retryable marker when provider returns HTTP 200 with null/blank message.content."""


class LLMRequestError(RuntimeError):
    """Raised when an OpenAI-compatible HTTP call fails after bounded retries."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        response_body: str = "",
        retries: int = 0,
        latency_ms: int = 0,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body
        self.retries = retries
        self.latency_ms = latency_ms


@dataclass(frozen=True)
class ChatCompletionResult:
    """Sanitized result from one OpenAI-compatible chat completion call."""

    content: str
    model: str
    finish_reason: Optional[str]
    prompt_tokens: int
    completion_tokens: int
    cache_hit_tokens: int
    cost_usd: float
    cost_source: str
    pricing_reference_date: str
    latency_ms: int
    retries: int
    base_url_host: str
    raw_usage: Dict[str, Any]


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
        self.chat_completions_url()

    def safe_summary(self) -> Dict[str, Any]:
        """Return non-secret configuration status safe for /health and logs."""
        return {
            "mode": "openai-compatible-live",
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


def sanitize_messages_for_log(
    messages: Sequence[Mapping[str, Any]],
    *,
    extra_secrets: Sequence[str] = (),
    max_text_chars: int = 240,
) -> List[Dict[str, Any]]:
    """Return log-safe message summaries with secrets scrubbed and base64 images truncated."""
    sanitized: List[Dict[str, Any]] = []
    for msg in messages:
        role = str(msg.get("role", ""))
        content = msg.get("content")
        if isinstance(content, str):
            clean = redact_secrets(content, extra_secrets)
            if len(clean) > max_text_chars:
                clean = clean[:max_text_chars] + f"...<truncated len={len(content)}>"
            sanitized.append({"role": role, "content": clean})
        elif isinstance(content, list):
            parts: List[Dict[str, Any]] = []
            for part in content:
                if not isinstance(part, Mapping):
                    continue
                part_type = str(part.get("type", "unknown"))
                if part_type == "text":
                    txt = redact_secrets(str(part.get("text", "")), extra_secrets)
                    if len(txt) > max_text_chars:
                        txt = txt[:max_text_chars] + f"...<truncated len={len(txt)}>"
                    parts.append({"type": "text", "text": txt})
                elif part_type == "image_url":
                    image_obj = part.get("image_url", {})
                    url_val = str(image_obj.get("url", "")) if isinstance(image_obj, Mapping) else ""
                    if url_val.startswith("data:"):
                        prefix = url_val.split(",", 1)[0]
                        parts.append(
                            {
                                "type": "image_url",
                                "image_url": f"{prefix},<base64 len={len(url_val)}>",
                            }
                        )
                    else:
                        parts.append(
                            {
                                "type": "image_url",
                                "image_url": redact_secrets(url_val, extra_secrets),
                            }
                        )
                else:
                    parts.append({"type": part_type})
            sanitized.append({"role": role, "content": parts})
        else:
            sanitized.append({"role": role, "content": "<non-text>"})
    return sanitized


def _extract_content_text(response_json: Mapping[str, Any]) -> tuple[str, Optional[str]]:
    choices = response_json.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("OpenAI-compatible response missing non-empty 'choices'.")
    first = choices[0]
    if not isinstance(first, Mapping):
        raise ValueError("Invalid choice entry in LLM response.")
    finish_reason = first.get("finish_reason")
    message = first.get("message")
    if not isinstance(message, Mapping):
        raise ValueError("Invalid choice.message in LLM response.")
    content = message.get("content")
    if content is None:
        raise EmptyContentError(
            f"Empty/null message.content in LLM response (finish_reason={finish_reason!r})."
        )
    if isinstance(content, str):
        if not content.strip():
            raise EmptyContentError(
                f"Blank message.content in LLM response (finish_reason={finish_reason!r})."
            )
        return content, str(finish_reason) if finish_reason is not None else None
    if isinstance(content, list):
        chunks = [
            str(part.get("text", ""))
            for part in content
            if isinstance(part, Mapping) and part.get("type") == "text"
        ]
        joined = "".join(chunks)
        if not joined.strip():
            raise EmptyContentError(
                f"Blank list message.content in LLM response (finish_reason={finish_reason!r})."
            )
        return joined, str(finish_reason) if finish_reason is not None else None
    raise ValueError("Unsupported message.content format in LLM response.")


def _extract_usage_tokens(response_json: Mapping[str, Any]) -> tuple[int, int, int, Dict[str, Any]]:
    raw_usage = response_json.get("usage")
    if not isinstance(raw_usage, Mapping):
        return 0, 0, 0, {}
    prompt_tokens = int(raw_usage.get("prompt_tokens", 0) or 0)
    completion_tokens = int(raw_usage.get("completion_tokens", 0) or 0)
    cache_hit = int(raw_usage.get("prompt_cache_hit_tokens", 0) or 0)
    if cache_hit == 0:
        details = raw_usage.get("prompt_tokens_details")
        if isinstance(details, Mapping):
            cache_hit = int(details.get("cached_tokens", 0) or 0)
    return prompt_tokens, completion_tokens, cache_hit, dict(raw_usage)


class OpenAICompatibleClient:
    """OpenAI-compatible chat completions client with budget guard, retries, and redaction."""

    def __init__(
        self,
        config: Optional[LLMConfig] = None,
        budget_tracker: Optional[BudgetTracker] = None,
        *,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 1.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative.")
        self.config = config if config is not None else LLMConfig.from_env()
        self.budget_tracker = budget_tracker if budget_tracker is not None else BudgetTracker()
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = int(max_retries)
        self.retry_backoff_seconds = float(retry_backoff_seconds)
        self.last_sanitized_log: Optional[Dict[str, Any]] = None

    @classmethod
    def from_env(
        cls,
        environ: Optional[Mapping[str, str]] = None,
        budget_tracker: Optional[BudgetTracker] = None,
        *,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 1.0,
    ) -> "OpenAICompatibleClient":
        return cls(
            config=LLMConfig.from_env(environ=environ),
            budget_tracker=budget_tracker,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            retry_backoff_seconds=retry_backoff_seconds,
        )

    def build_chat_completions_request(
        self,
        messages: Sequence[Mapping[str, Any]],
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        response_format: Optional[Mapping[str, Any]] = None,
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
        if response_format is not None:
            body["response_format"] = dict(response_format)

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
        response_format: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Validate config and budget guard offline without making any network call."""
        budget_status = self.budget_tracker.assert_within_budget()
        request_preview = self.build_chat_completions_request(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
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
        *,
        claim_id: str = "UNSPECIFIED",
        stage: str = "other",
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        response_format: Optional[Mapping[str, Any]] = None,
    ) -> ChatCompletionResult:
        """Issue an OpenAI-compatible chat completion with budget guard, retries, and logging."""
        self.budget_tracker.assert_within_budget()
        envelope = self.build_chat_completions_request(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
        )

        url = envelope["url"]
        safe_host = extract_safe_host(self.config.base_url)
        secrets = (self.config.api_key,)
        payload_bytes = json.dumps(envelope["body"], ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
            "User-Agent": "expense-audit-agent/0.2.0",
        }

        sanitized_req_log = {
            "claim_id": claim_id,
            "stage": stage,
            "url_host": safe_host,
            "model": self.config.model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": dict(response_format) if response_format is not None else None,
            "messages": sanitize_messages_for_log(messages, extra_secrets=secrets),
        }

        started = time.monotonic()
        retries = 0
        last_error: Optional[LLMRequestError] = None

        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(url, data=payload_bytes, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                    raw_body = resp.read().decode("utf-8", errors="replace")
                    latency_ms = max(0, int((time.monotonic() - started) * 1000))
                    parsed_json = json.loads(raw_body)
                    content, finish_reason = _extract_content_text(parsed_json)
                    prompt_tokens, completion_tokens, cache_hit, raw_usage = _extract_usage_tokens(
                        parsed_json
                    )
                    returned_model = str(parsed_json.get("model") or self.config.model)
                    reported_cost = raw_usage.get("cost")
                    if isinstance(reported_cost, (int, float)) and not isinstance(reported_cost, bool) and reported_cost >= 0:
                        cost_usd = round(float(reported_cost), 8)
                        cost_source = "provider_bill"
                        pricing_date = PRICING_REFERENCE_DATE
                    else:
                        cost_usd, cost_source, pricing_date = estimate_cost_usd(
                            self.config.model,
                            prompt_tokens,
                            completion_tokens,
                            cache_hit_tokens=cache_hit,
                        )

                    self.budget_tracker.record_entry(
                        UsageEntry(
                            timestamp=datetime.now(timezone.utc).isoformat(),
                            claim_id=claim_id or "UNSPECIFIED",
                            stage=stage,
                            model=self.config.model,
                            base_url_host=safe_host,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            cost_usd=cost_usd,
                            cost_source=cost_source,
                            pricing_reference_date=pricing_date,
                            latency_ms=latency_ms,
                            retries=retries,
                            success=True,
                        )
                    )

                    self.last_sanitized_log = {
                        "request": sanitized_req_log,
                        "response": {
                            "status_code": getattr(resp, "status", 200),
                            "model": returned_model,
                            "finish_reason": finish_reason,
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "cache_hit_tokens": cache_hit,
                            "cost_usd": cost_usd,
                            "latency_ms": latency_ms,
                            "retries": retries,
                            "content_preview": redact_secrets(content[:300], secrets),
                        },
                    }
                    logger.debug("LLM call succeeded: %s", self.last_sanitized_log)
                    return ChatCompletionResult(
                        content=content,
                        model=returned_model,
                        finish_reason=finish_reason,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        cache_hit_tokens=cache_hit,
                        cost_usd=cost_usd,
                        cost_source=cost_source,
                        pricing_reference_date=pricing_date,
                        latency_ms=latency_ms,
                        retries=retries,
                        base_url_host=safe_host,
                        raw_usage=raw_usage,
                    )

            except urllib.error.HTTPError as exc:
                status_code = exc.code
                raw_err = ""
                try:
                    raw_err = exc.read().decode("utf-8", errors="replace")
                except Exception:
                    raw_err = ""
                safe_err = redact_secrets(raw_err, secrets)
                latency_ms = max(0, int((time.monotonic() - started) * 1000))
                last_error = LLMRequestError(
                    redact_secrets(
                        f"HTTP {status_code} from {safe_host}: {safe_err[:800]}",
                        secrets,
                    ),
                    status_code=status_code,
                    response_body=safe_err,
                    retries=retries,
                    latency_ms=latency_ms,
                )
                if status_code in RETRYABLE_HTTP_STATUS and attempt < self.max_retries:
                    retries += 1
                    time.sleep(self.retry_backoff_seconds * (2 ** attempt))
                    continue
                break

            except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
                latency_ms = max(0, int((time.monotonic() - started) * 1000))
                safe_reason = redact_secrets(str(exc), secrets)
                last_error = LLMRequestError(
                    f"Network/timeout error calling {safe_host}: {safe_reason}",
                    status_code=None,
                    response_body=safe_reason,
                    retries=retries,
                    latency_ms=latency_ms,
                )
                if attempt < self.max_retries:
                    retries += 1
                    time.sleep(self.retry_backoff_seconds * (2 ** attempt))
                    continue
                break

            except EmptyContentError as exc:
                latency_ms = max(0, int((time.monotonic() - started) * 1000))
                safe_reason = redact_secrets(str(exc), secrets)
                last_error = LLMRequestError(
                    f"Empty response content from {safe_host}: {safe_reason}",
                    status_code=200,
                    response_body=safe_reason,
                    retries=retries,
                    latency_ms=latency_ms,
                )
                if attempt < self.max_retries:
                    retries += 1
                    time.sleep(self.retry_backoff_seconds * (2 ** attempt))
                    continue
                break

            except (json.JSONDecodeError, ValueError) as exc:
                latency_ms = max(0, int((time.monotonic() - started) * 1000))
                safe_reason = redact_secrets(str(exc), secrets)
                last_error = LLMRequestError(
                    f"Invalid JSON/schema response from {safe_host}: {safe_reason}",
                    status_code=200,
                    response_body=safe_reason,
                    retries=retries,
                    latency_ms=latency_ms,
                )
                break

        assert last_error is not None
        self.budget_tracker.record_entry(
            UsageEntry(
                timestamp=datetime.now(timezone.utc).isoformat(),
                claim_id=claim_id or "UNSPECIFIED",
                stage=stage,
                model=self.config.model,
                base_url_host=safe_host,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                cost_source="estimated_unreconciled",
                pricing_reference_date=PRICING_REFERENCE_DATE,
                latency_ms=last_error.latency_ms,
                retries=last_error.retries,
                success=False,
            )
        )
        self.last_sanitized_log = {
            "request": sanitized_req_log,
            "error": {
                "status_code": last_error.status_code,
                "message": str(last_error),
                "retries": last_error.retries,
                "latency_ms": last_error.latency_ms,
            },
        }
        logger.warning("LLM call failed: %s", self.last_sanitized_log)
        raise last_error
