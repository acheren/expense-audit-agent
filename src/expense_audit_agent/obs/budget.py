"""Local cumulative LLM spend tracking, secret redaction, and budget hard-stop guard.

Usage records are stored in a gitignored local file (default: `.local/llm-usage.json`).
Secrets (API keys, auth headers, cookies, `.env` values) MUST NEVER be written to this file.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

SCHEMA_VERSION = "llm-usage-v1"
MVP_BUDGET_LIMIT_USD = 10.00
WEEK2_BUDGET_LIMIT_USD = 2.00
WEEK2_SOFT_STOP_USD = 1.50
PRICING_REFERENCE_DATE = "2026-12-22"
DEFAULT_USAGE_PATH = Path(".local/llm-usage.json")
ALLOWED_STAGES = frozenset({"probe", "extract", "policy", "baseline", "eval", "other"})
ALLOWED_COST_SOURCES = frozenset(
    {"provider_bill", "provider_public_pricing", "estimated_unreconciled"}
)
FORBIDDEN_KEY_SUBSTRINGS = ("api_key", "secret", "token_auth", "authorization", "cookie", "password")

# Published conservative rates (USD per 1M tokens) used only when the endpoint does not
# return an explicit `usage.cost` field in the OpenAI-compatible response.
PUBLISHED_PRICING_PER_1M: Dict[str, Dict[str, float]] = {
    "deepseek-flash": {
        "input_cache_hit": 0.006,
        "input_cache_miss": 0.30,
        "output": 1.20,
    },
    "deepseek/deepseek-v4.1-flash-1214": {
        "input_cache_hit": 0.006,
        "input_cache_miss": 0.30,
        "output": 1.20,
    },
    "deepseek-chat": {
        "input_cache_hit": 0.07,
        "input_cache_miss": 0.27,
        "output": 1.10,
    },
}
FALLBACK_PRICING_PER_1M: Dict[str, float] = {
    "input_cache_hit": 1.00,
    "input_cache_miss": 1.00,
    "output": 3.00,
}

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+/=]{4,}", re.IGNORECASE)
_SK_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}\b")
_QUERY_SECRET_RE = re.compile(r"([?&](?:api_key|key|token|secret)=)[^&\s'\"]+", re.IGNORECASE)


class BudgetExceededError(RuntimeError):
    """Raised when cumulative LLM spend reaches or exceeds an active budget stop threshold."""


@dataclass(frozen=True)
class UsageEntry:
    """Single non-secret record of an LLM call."""

    timestamp: str
    claim_id: str
    stage: str
    model: str
    base_url_host: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    cost_source: str
    pricing_reference_date: str
    latency_ms: int
    retries: int
    success: bool

    def validate(self) -> None:
        if self.stage not in ALLOWED_STAGES:
            raise ValueError(f"Unsupported stage: {self.stage!r}")
        if self.cost_source not in ALLOWED_COST_SOURCES:
            raise ValueError(f"Unsupported cost_source: {self.cost_source!r}")
        if self.prompt_tokens < 0 or self.completion_tokens < 0:
            raise ValueError("Token counts must be non-negative.")
        if self.cost_usd < 0:
            raise ValueError("cost_usd must be non-negative.")
        if self.latency_ms < 0 or self.retries < 0:
            raise ValueError("latency_ms and retries must be non-negative.")
        if "://" in self.base_url_host or "?" in self.base_url_host or "@" in self.base_url_host:
            raise ValueError("base_url_host must contain only a sanitized hostname[:port].")


@dataclass(frozen=True)
class BudgetStatus:
    """Read-only summary of cumulative MVP budget usage."""

    schema_version: str
    currency: str
    budget_limit_usd: float
    total_cost_usd: float
    remaining_usd: float
    total_prompt_tokens: int
    total_completion_tokens: int
    total_calls: int
    stopped: bool
    usage_file: str
    usage_file_exists: bool
    updated_at: Optional[str]
    soft_stop_usd: Optional[float] = None
    soft_stopped: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub API keys, Bearer headers, and secret query parameters from text."""
    redacted = str(text)
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            redacted = redacted.replace(secret, "***REDACTED***")
    redacted = _BEARER_RE.sub(r"\1***REDACTED***", redacted)
    redacted = _SK_KEY_RE.sub("***REDACTED***", redacted)
    redacted = _QUERY_SECRET_RE.sub(r"\1***REDACTED***", redacted)
    return redacted


def extract_safe_host(base_url: str) -> str:
    """Return only hostname[:port] from a URL, stripping credentials, paths, and queries."""
    parsed = urlsplit(base_url.strip())
    host = parsed.hostname or ""
    if not host:
        return "unconfigured"
    if parsed.port is not None:
        return f"{host}:{parsed.port}"
    return host


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    *,
    cache_hit_tokens: int = 0,
) -> Tuple[float, str, str]:
    """Estimate call cost in USD using conservative Peak published rates or fallback.

    Returns (cost_usd, cost_source, pricing_reference_date).
    """
    prompt_tokens = max(0, int(prompt_tokens))
    completion_tokens = max(0, int(completion_tokens))
    cache_hit_tokens = max(0, min(prompt_tokens, int(cache_hit_tokens)))
    cache_miss_tokens = prompt_tokens - cache_hit_tokens

    normalized_model = model.strip().lower()
    rates = PUBLISHED_PRICING_PER_1M.get(normalized_model)
    if rates is not None:
        source = "provider_public_pricing"
    else:
        rates = FALLBACK_PRICING_PER_1M
        source = "estimated_unreconciled"

    cost = (
        (cache_hit_tokens / 1_000_000.0) * rates["input_cache_hit"]
        + (cache_miss_tokens / 1_000_000.0) * rates["input_cache_miss"]
        + (completion_tokens / 1_000_000.0) * rates["output"]
    )
    return round(cost, 8), source, PRICING_REFERENCE_DATE


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _assert_no_secret_keys(payload: Dict[str, Any]) -> None:
    for key in payload:
        lowered = str(key).lower()
        for bad in FORBIDDEN_KEY_SUBSTRINGS:
            if bad in lowered:
                raise ValueError(f"Refusing to read/write potential secret key in usage file: {key!r}")


class BudgetTracker:
    """Tracks cumulative LLM spend in `.local/llm-usage.json` and enforces USD caps."""

    def __init__(
        self,
        usage_path: Path = DEFAULT_USAGE_PATH,
        budget_limit_usd: float = MVP_BUDGET_LIMIT_USD,
        soft_stop_usd: Optional[float] = None,
    ) -> None:
        if budget_limit_usd <= 0:
            raise ValueError("budget_limit_usd must be positive.")
        if soft_stop_usd is not None and soft_stop_usd <= 0:
            raise ValueError("soft_stop_usd must be positive when set.")
        self.usage_path = Path(usage_path)
        self.budget_limit_usd = round(float(budget_limit_usd), 6)
        self.soft_stop_usd = round(float(soft_stop_usd), 6) if soft_stop_usd is not None else None

    def _empty_document(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "currency": "USD",
            "budget_limit_usd": self.budget_limit_usd,
            "total_cost_usd": 0.0,
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "total_calls": 0,
            "pricing_note": (
                "Cumulative MVP spend across dev, tuning, eval, and demo. "
                "Hard stop at USD 10.00; Week 2 stop at USD 1.50 (Week 2 cap USD 2.00)."
            ),
            "updated_at": None,
            "entries": [],
        }

    def load_document(self) -> Dict[str, Any]:
        """Load usage JSON if present; otherwise return an in-memory zero-spend document."""
        if not self.usage_path.exists():
            return self._empty_document()
        raw = json.loads(self.usage_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Usage file root must be a JSON object.")
        _assert_no_secret_keys(raw)
        if raw.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(
                f"Unexpected usage schema_version: {raw.get('schema_version')!r} "
                f"(expected {SCHEMA_VERSION!r})"
            )
        entries = raw.get("entries", [])
        if not isinstance(entries, list):
            raise ValueError("Usage file 'entries' must be a list.")
        for entry in entries:
            if isinstance(entry, dict):
                _assert_no_secret_keys(entry)
        return raw

    def get_status(self) -> BudgetStatus:
        """Return a sanitized status summary without modifying disk."""
        exists = self.usage_path.exists()
        doc = self.load_document()
        total_cost = round(float(doc.get("total_cost_usd", 0.0)), 6)
        effective_limit = min(
            self.budget_limit_usd,
            float(doc.get("budget_limit_usd", self.budget_limit_usd)),
        )
        remaining = round(max(0.0, effective_limit - total_cost), 6)
        stopped = total_cost >= effective_limit
        soft_stopped = self.soft_stop_usd is not None and total_cost >= self.soft_stop_usd
        return BudgetStatus(
            schema_version=SCHEMA_VERSION,
            currency="USD",
            budget_limit_usd=effective_limit,
            total_cost_usd=total_cost,
            remaining_usd=remaining,
            total_prompt_tokens=int(doc.get("total_prompt_tokens", 0)),
            total_completion_tokens=int(doc.get("total_completion_tokens", 0)),
            total_calls=int(doc.get("total_calls", 0)),
            stopped=stopped,
            usage_file=str(self.usage_path),
            usage_file_exists=exists,
            updated_at=doc.get("updated_at"),
            soft_stop_usd=self.soft_stop_usd,
            soft_stopped=soft_stopped,
        )

    def assert_within_budget(self, projected_cost_usd: float = 0.0) -> BudgetStatus:
        """Raise BudgetExceededError if cumulative spend reached MVP cap or active stop cap."""
        if projected_cost_usd < 0:
            raise ValueError("projected_cost_usd must be non-negative.")
        status = self.get_status()
        projected_total = status.total_cost_usd + projected_cost_usd
        if status.stopped or projected_total >= status.budget_limit_usd:
            raise BudgetExceededError(
                f"MVP LLM budget limit reached: spent ${status.total_cost_usd:.4f} USD "
                f"(cap ${status.budget_limit_usd:.2f} USD). "
                "Stop new billable calls and ask the user before proceeding."
            )
        if self.soft_stop_usd is not None and (status.soft_stopped or projected_total >= self.soft_stop_usd):
            raise BudgetExceededError(
                f"Active budget stop reached: spent ${status.total_cost_usd:.4f} USD "
                f"(stop threshold ${self.soft_stop_usd:.2f} USD). "
                "Stop new billable calls and report to the user before proceeding."
            )
        return status

    def record_entry(self, entry: UsageEntry) -> BudgetStatus:
        """Append a validated usage entry atomically to the local usage file."""
        entry.validate()
        doc = self.load_document()
        entries: List[Dict[str, Any]] = list(doc.get("entries", []))
        entries.append(asdict(entry))

        doc["schema_version"] = SCHEMA_VERSION
        doc["currency"] = "USD"
        doc["budget_limit_usd"] = min(
            self.budget_limit_usd,
            float(doc.get("budget_limit_usd", self.budget_limit_usd)),
        )
        doc["total_cost_usd"] = round(sum(float(item["cost_usd"]) for item in entries), 8)
        doc["total_prompt_tokens"] = sum(int(item["prompt_tokens"]) for item in entries)
        doc["total_completion_tokens"] = sum(int(item["completion_tokens"]) for item in entries)
        doc["total_calls"] = len(entries)
        doc["updated_at"] = _utc_now_iso()
        doc["entries"] = entries

        self.usage_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.usage_path.parent),
            prefix=".llm-usage-",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(doc, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(tmp_name, self.usage_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

        return self.get_status()
