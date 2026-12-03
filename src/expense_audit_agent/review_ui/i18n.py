"""Bilingual i18n catalog loader for `en` and `zh-CN`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, Set, Tuple

SUPPORTED_LOCALES: Tuple[str, ...] = ("en", "zh-CN")
DEFAULT_LOCALE = "en"


def default_i18n_dir() -> Path:
    """Resolve the repository's top-level `i18n/` directory."""
    # src/expense_audit_agent/review_ui/i18n.py -> parents[3] is repo root
    return Path(__file__).resolve().parents[3] / "i18n"


def resolve_locale(requested: str | None, fallback: str = DEFAULT_LOCALE) -> str:
    """Normalize a locale code to a supported locale (`en` or `zh-CN`)."""
    if not requested:
        return fallback if fallback in SUPPORTED_LOCALES else DEFAULT_LOCALE
    cleaned = requested.strip()
    if cleaned in SUPPORTED_LOCALES:
        return cleaned
    lowered = cleaned.lower()
    if lowered in ("zh", "zh-cn", "zh_cn", "zh-hans"):
        return "zh-CN"
    if lowered.startswith("en"):
        return "en"
    return fallback if fallback in SUPPORTED_LOCALES else DEFAULT_LOCALE


def load_catalog(locale: str, i18n_dir: Path | None = None) -> Dict[str, Any]:
    """Load one translation JSON catalog for a supported locale."""
    if locale not in SUPPORTED_LOCALES:
        raise ValueError(f"Unsupported locale: {locale!r} (expected one of {SUPPORTED_LOCALES})")
    base_dir = default_i18n_dir() if i18n_dir is None else Path(i18n_dir)
    path = base_dir / f"{locale}.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing i18n catalog file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"i18n catalog must be a JSON object: {path}")
    return data


def flatten_keys(catalog: Dict[str, Any], prefix: str = "") -> Dict[str, str]:
    """Flatten nested translation dicts into dotted keys (`app.title` -> text)."""
    flat: Dict[str, str] = {}
    for key, value in catalog.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            flat.update(flatten_keys(value, prefix=full_key))
        elif isinstance(value, str):
            flat[full_key] = value
        else:
            raise ValueError(f"Non-string translation leaf at {full_key!r}: {type(value).__name__}")
    return flat


def validate_catalog_parity(
    locales: Iterable[str] = SUPPORTED_LOCALES,
    i18n_dir: Path | None = None,
) -> Set[str]:
    """Verify every supported locale defines the exact same non-empty key set."""
    locale_list = tuple(locales)
    if not locale_list:
        raise ValueError("At least one locale is required.")
    reference_locale = locale_list[0]
    reference_flat = flatten_keys(load_catalog(reference_locale, i18n_dir=i18n_dir))
    reference_keys = set(reference_flat.keys())

    for key, value in reference_flat.items():
        if not value.strip():
            raise ValueError(f"Empty translation value for {reference_locale}:{key}")

    for locale in locale_list[1:]:
        current_flat = flatten_keys(load_catalog(locale, i18n_dir=i18n_dir))
        current_keys = set(current_flat.keys())
        missing = sorted(reference_keys - current_keys)
        extra = sorted(current_keys - reference_keys)
        if missing or extra:
            raise ValueError(
                f"i18n key mismatch between {reference_locale} and {locale}: "
                f"missing={missing}, extra={extra}"
            )
        for key, value in current_flat.items():
            if not value.strip():
                raise ValueError(f"Empty translation value for {locale}:{key}")

    return reference_keys
