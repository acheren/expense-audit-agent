"""Deterministic normalization and matching functions for receipt fields.

All evaluation metrics depend on these explicit, unit-tested rules (per docs/spec.md §2.2 & §6.2)
rather than subjective string equality.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# Supported currency aliases mapped to canonical ISO 4217 codes.
_CURRENCY_ALIASES: Dict[str, str] = {
    "IDR": "IDR",
    "RP": "IDR",
    "RP.": "IDR",
    "RUPIAH": "IDR",
    "INDONESIAN RUPIAH": "IDR",
    "SGD": "SGD",
    "S$": "SGD",
    "SG$": "SGD",
    "SINGAPORE DOLLAR": "SGD",
    "MYR": "MYR",
    "RM": "MYR",
    "RINGGIT": "MYR",
    "THB": "THB",
    "฿": "THB",
    "BAHT": "THB",
    "USD": "USD",
    "US$": "USD",
    "$": "USD",
    "EUR": "EUR",
    "€": "EUR",
    "CNY": "CNY",
    "RMB": "CNY",
    "¥": "CNY",
}

_CURRENCY_PREFIX_RE = re.compile(
    r"(?i)\b(?:IDR|RP\.?|SGD|SG\$|S\$|MYR|RM|THB|USD|US\$|EUR|CNY|RMB)\b|[฿€¥$]"
)

# English + Indonesian month names & abbreviations.
_MONTH_MAP: Dict[str, int] = {
    "jan": 1, "january": 1, "januari": 1,
    "feb": 2, "february": 2, "februari": 2, "peb": 2,
    "mar": 3, "march": 3, "maret": 3,
    "apr": 4, "april": 4,
    "may": 5, "mei": 5,
    "jun": 6, "june": 6, "juni": 6,
    "jul": 7, "july": 7, "juli": 7,
    "aug": 8, "august": 8, "agu": 8, "ags": 8, "agustus": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "okt": 10, "oktober": 10,
    "nov": 11, "november": 11, "nop": 11,
    "dec": 12, "december": 12, "des": 12, "desember": 12,
}

_LEGAL_SUFFIX_TOKENS = frozenset(
    {"pt", "cv", "tbk", "pte", "ltd", "sdn", "bhd", "inc", "llc", "corp", "co", "limited"}
)


def normalize_currency(raw: Any, *, default_if_empty: Optional[str] = None) -> Optional[str]:
    """Normalize currency symbols/names into canonical ISO 4217 uppercase codes."""
    if raw is None:
        return default_if_empty
    text = unicodedata.normalize("NFKC", str(raw)).strip()
    if not text:
        return default_if_empty
    upper = re.sub(r"\s+", " ", text.upper())
    if upper in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[upper]
    cleaned = upper.rstrip(".")
    if cleaned in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[cleaned]
    if re.fullmatch(r"[A-Z]{3}", cleaned):
        return cleaned
    return None


def _parse_numeric_string(num_str: str, currency: Optional[str]) -> Optional[Decimal]:
    """Parse a sign-stripped numeric token handling both US and Indonesian (IDR) separators."""
    s = num_str.strip()
    if not s:
        return None

    # Collapse internal spaces used as thousands grouping (e.g. "25 000" -> "25000")
    if re.fullmatch(r"\d{1,3}(?: \d{3})+(?:[.,]\d{1,2})?", s):
        s = s.replace(" ", "")
    else:
        s = s.replace(" ", "")

    if not re.fullmatch(r"[\d.,]+", s):
        return None

    has_dot = "." in s
    has_comma = "," in s

    if has_dot and has_comma:
        last_dot = s.rfind(".")
        last_comma = s.rfind(",")
        # Whichever separator appears last with 1-2 trailing digits is decimal; the other is thousands.
        if last_comma > last_dot:
            frac = s[last_comma + 1 :]
            if len(frac) in (1, 2):
                normalized = s[:last_comma].replace(".", "").replace(",", "") + "." + frac
            else:
                normalized = s.replace(".", "").replace(",", "")
        else:
            frac = s[last_dot + 1 :]
            if len(frac) in (1, 2):
                normalized = s[:last_dot].replace(",", "").replace(".", "") + "." + frac
            else:
                normalized = s.replace(",", "").replace(".", "")
    elif has_dot:
        parts = s.split(".")
        if len(parts) > 2:
            # e.g. "1.250.000" or "25.000.00"
            if len(parts[-1]) in (1, 2) and all(len(p) == 3 for p in parts[1:-1]):
                normalized = "".join(parts[:-1]) + "." + parts[-1]
            else:
                normalized = "".join(parts)
        else:
            left, right = parts
            if len(right) == 3 and left.isdigit():
                # On receipts (especially IDR), "25.000" / "1.500" means 25000 / 1500.
                if (currency or "").upper() == "IDR" or left != "0":
                    normalized = left + right
                else:
                    normalized = f"{left}.{right}"
            else:
                normalized = s
    elif has_comma:
        parts = s.split(",")
        if len(parts) > 2:
            if len(parts[-1]) in (1, 2) and all(len(p) == 3 for p in parts[1:-1]):
                normalized = "".join(parts[:-1]) + "." + parts[-1]
            else:
                normalized = "".join(parts)
        else:
            left, right = parts
            if len(right) == 3 and left.isdigit() and left != "0":
                normalized = left + right
            elif len(right) in (1, 2):
                normalized = f"{left}.{right}"
            else:
                normalized = left + right
    else:
        normalized = s

    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def normalize_amount(raw: Any, *, currency: Optional[str] = "IDR") -> Optional[Decimal]:
    """Normalize a monetary value (int, float, Decimal, or formatted receipt string) to Decimal."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        try:
            return Decimal(str(raw))
        except InvalidOperation:
            return None

    text = unicodedata.normalize("NFKC", str(raw)).strip()
    if not text:
        return None

    # Handle accounting parentheses e.g. "(5,000)" -> negative
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()

    # Strip trailing dash markers like "25.000,-" or "25.000.-"
    text = re.sub(r"[.,]\s*-\s*$", "", text).strip()

    # Detect currency if embedded when caller didn't force one
    inferred_currency = currency
    if re.search(r"(?i)\b(?:RP\.?|IDR)\b", text):
        inferred_currency = "IDR"

    # Remove currency symbols / prefixes
    text = _CURRENCY_PREFIX_RE.sub(" ", text).strip()

    if text.startswith("-"):
        negative = not negative
        text = text[1:].strip()
    elif text.startswith("+"):
        text = text[1:].strip()

    # Extract the numeric run if trailing punctuation/labels exist (e.g. "25,000*")
    match = re.search(r"\d[\d., ]*", text)
    if not match:
        return None
    val = _parse_numeric_string(match.group(0), inferred_currency)
    if val is None:
        return None
    return -val if negative else val


def _expand_two_digit_year(yy: int) -> int:
    return 2000 + yy if yy <= 69 else 1900 + yy


def _safe_iso_date(year: int, month: int, day: int) -> Optional[str]:
    if not (1990 <= year <= 2100):
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def normalize_date(raw: Any) -> Optional[str]:
    """Normalize common receipt date strings (ISO, DMY, MDY, English/Indonesian months) to YYYY-MM-DD."""
    if raw is None:
        return None
    text = unicodedata.normalize("NFKC", str(raw)).strip()
    if not text:
        return None

    # 1. ISO date or timestamp prefix: YYYY-MM-DD / YYYY/MM/DD / YYYY.MM.DD
    m = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if m:
        return _safe_iso_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    # 2. DD Mon YYYY or DD-Mon-YY (English & Indonesian month names)
    m = re.search(r"\b(\d{1,2})[\s\-/.,]+([A-Za-z]+)[\s\-/.,]+(\d{2,4})\b", text)
    if m:
        mon = _MONTH_MAP.get(m.group(2).lower())
        if mon is not None:
            year = int(m.group(3))
            if year < 100:
                year = _expand_two_digit_year(year)
            return _safe_iso_date(year, mon, int(m.group(1)))

    # 3. Mon DD, YYYY (e.g. "Dec 01, 2026")
    m = re.search(r"\b([A-Za-z]+)[\s\-/.]+(\d{1,2})[,\s\-/.]+(\d{2,4})\b", text)
    if m:
        mon = _MONTH_MAP.get(m.group(1).lower())
        if mon is not None:
            year = int(m.group(3))
            if year < 100:
                year = _expand_two_digit_year(year)
            return _safe_iso_date(year, mon, int(m.group(2)))

    # 4. Numeric DD/MM/YYYY or DD-MM-YY (default Southeast Asia DMY order; falls back to MDY if 2nd > 12)
    m = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b", text)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y = _expand_two_digit_year(y)
        if b <= 12:
            iso = _safe_iso_date(y, b, a)
            if iso:
                return iso
        if a <= 12:
            return _safe_iso_date(y, a, b)

    return None


def normalize_merchant(raw: Any) -> Optional[str]:
    """Normalize merchant name: NFKC, lowercase, strip punctuation & legal suffixes, collapse spaces."""
    if raw is None:
        return None
    text = unicodedata.normalize("NFKC", str(raw)).strip().lower()
    if not text:
        return None
    # Replace punctuation with space
    text = re.sub(r"[^\w\s]", " ", text)
    tokens = [tok for tok in text.split() if tok]
    if not tokens:
        return None
    # Strip leading/trailing legal entity suffixes while keeping core brand tokens.
    filtered = [tok for tok in tokens if tok not in _LEGAL_SUFFIX_TOKENS]
    if filtered:
        tokens = filtered
    return " ".join(tokens)


def normalize_item_name(raw: Any) -> str:
    """Normalize a receipt line-item name for set matching."""
    if raw is None:
        return ""
    text = unicodedata.normalize("NFKC", str(raw)).strip().lower()
    if not text:
        return ""
    # Strip common leading qty tags such as "2x " or "1 x "
    text = re.sub(r"^\d+\s*[xX×]\s+", "", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def normalize_quantity(raw: Any) -> Optional[Decimal]:
    """Normalize line-item quantity strings like '2', '2x', 'x 3', '1 pcs'."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        try:
            return Decimal(str(raw))
        except InvalidOperation:
            return None
    text = unicodedata.normalize("NFKC", str(raw)).strip().lower()
    if not text:
        return None
    m = re.search(r"\d+(?:[.,]\d+)?", text)
    if not m:
        return None
    try:
        return Decimal(m.group(0).replace(",", "."))
    except InvalidOperation:
        return None


def amounts_match(
    pred: Any,
    gold: Any,
    *,
    currency: Optional[str] = "IDR",
    tolerance: Decimal = Decimal("0.01"),
) -> bool:
    """Return True if normalized Decimal amounts match within tolerance."""
    p = normalize_amount(pred, currency=currency)
    g = normalize_amount(gold, currency=currency)
    if p is None and g is None:
        return True
    if p is None or g is None:
        return False
    return abs(p - g) <= tolerance


def amount_abs_error(
    pred: Any,
    gold: Any,
    *,
    currency: Optional[str] = "IDR",
) -> Optional[Decimal]:
    """Return |pred - gold| after normalization, or None if either side cannot be parsed."""
    p = normalize_amount(pred, currency=currency)
    g = normalize_amount(gold, currency=currency)
    if p is None or g is None:
        return None
    return abs(p - g)


def dates_match(pred: Any, gold: Any) -> bool:
    p = normalize_date(pred)
    g = normalize_date(gold)
    if p is None and g is None:
        return True
    return p is not None and p == g


def currencies_match(pred: Any, gold: Any) -> bool:
    p = normalize_currency(pred)
    g = normalize_currency(gold)
    if p is None and g is None:
        return True
    return p is not None and p == g


def merchants_match(pred: Any, gold: Any) -> bool:
    p = normalize_merchant(pred)
    g = normalize_merchant(gold)
    if p is None and g is None:
        return True
    return p is not None and p == g


def _canonical_item_pair(item: Mapping[str, Any], currency: Optional[str]) -> Tuple[str, Optional[str]]:
    name = normalize_item_name(item.get("name"))
    price_val = item.get("line_total")
    if price_val is None:
        price_val = item.get("price")
    amt = normalize_amount(price_val, currency=currency)
    amt_key = f"{amt.quantize(Decimal('0.01'))}" if amt is not None else None
    return name, amt_key


def _multiset_prf(pred_keys: Iterable[Any], gold_keys: Iterable[Any]) -> Tuple[float, float, float]:
    pred_counter = Counter(pred_keys)
    gold_counter = Counter(gold_keys)
    pred_total = sum(pred_counter.values())
    gold_total = sum(gold_counter.values())
    if pred_total == 0 and gold_total == 0:
        return 1.0, 1.0, 1.0
    if pred_total == 0 or gold_total == 0:
        return 0.0, 0.0, 0.0
    matched = sum((pred_counter & gold_counter).values())
    precision = matched / pred_total
    recall = matched / gold_total
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def line_items_set_f1(
    pred_items: Sequence[Mapping[str, Any]],
    gold_items: Sequence[Mapping[str, Any]],
    *,
    currency: Optional[str] = "IDR",
) -> Dict[str, float]:
    """Compute normalized multiset Precision/Recall/F1 for line items.

    Reports both:
      - strict `(normalized_name, normalized_line_total)` tuple F1 (`precision`, `recall`, `f1`)
      - name-only F1 (`name_precision`, `name_recall`, `name_f1`)
    """
    pred_pairs = [_canonical_item_pair(it, currency) for it in pred_items if normalize_item_name(it.get("name"))]
    gold_pairs = [_canonical_item_pair(it, currency) for it in gold_items if normalize_item_name(it.get("name"))]

    p, r, f1 = _multiset_prf(pred_pairs, gold_pairs)
    np, nr, nf1 = _multiset_prf((x[0] for x in pred_pairs), (x[0] for x in gold_pairs))
    return {
        "precision": round(p, 6),
        "recall": round(r, 6),
        "f1": round(f1, 6),
        "name_precision": round(np, 6),
        "name_recall": round(nr, 6),
        "name_f1": round(nf1, 6),
        "pred_count": float(len(pred_pairs)),
        "gold_count": float(len(gold_pairs)),
    }
