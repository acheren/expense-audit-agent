"""Deterministic policy check tools (FX conversion, caps, arithmetic, keywords, duplicates).

All calculations use `Decimal` with explicit rounding (`ROUND_HALF_UP`) and frozen
`policy-v0.1` rules. Zero LLM calls are made in this module.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from expense_audit_agent.extract.normalize import (
    normalize_amount,
    normalize_currency,
    normalize_date,
    normalize_merchant,
)

CANONICAL_CATEGORIES = frozenset(
    {
        "MEALS",
        "CLIENT_ENTERTAINMENT",
        "LOCAL_TRANSPORT",
        "LODGING",
        "OFFICE_SUPPLIES",
        "COMMUNICATION",
    }
)

# Regex patterns with explicit word boundaries to prevent false positives
# (e.g. "ginger", "biryani", "root beer" excluded).
_ALCOHOL_TOBACCO_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("beer", re.compile(r"(?<!root\s)(?<!ginger\s)\b(?:beer|lager|ale|ipa|stout|pilsner|heineken|guinness|carlsberg|tiger\s+beer|anker\s+bir)\b", re.IGNORECASE)),
    ("bir_bintang", re.compile(r"\b(?:bir|bintang|anggur\s+merah|arak|tuak|soju|sake)\b", re.IGNORECASE)),
    ("wine_spirits", re.compile(r"\b(?:wine|red\s+wine|white\s+wine|champagne|prosecco|whisky|whiskey|vodka|tequila|brandy|cognac|bourbon|cocktail|mojito|margarita|liquor|spirits)\b", re.IGNORECASE)),
    ("gin_rum", re.compile(r"\b(?:gin\s+tonic|london\s+gin|dry\s+gin|rum\s+coke|bacardi|smirnoff|jack\s+daniels)\b", re.IGNORECASE)),
    ("tobacco_vape", re.compile(r"\b(?:cigarette|cigarettes|tobacco|cigar|vape|vaping|e-cig|juul|marlboro|sampoerna|gudang\s+garam|djarum|rokok)\b", re.IGNORECASE)),
)

_PERSONAL_ITEM_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("cosmetics_toiletry", re.compile(r"\b(?:lipstick|mascara|cosmetics|perfume|cologne|shampoo|conditioner|toothpaste|toothbrush|facial\s+wash|skincare|lotion|body\s+wash|deodorant)\b", re.IGNORECASE)),
    ("apparel", re.compile(r"\b(?:t-shirt|tshirt|jeans|sneakers|handbag|sunglasses|jacket|dress|shoes|apparel|clothing)\b", re.IGNORECASE)),
    ("souvenir_gift", re.compile(r"\b(?:souvenir|gift\s+card|voucher\s+belanja|plush\s+toy|keychain|magnet\s+souvenir)\b", re.IGNORECASE)),
    ("entertainment_personal", re.compile(r"\b(?:cinema\s+ticket|movie\s+ticket|theme\s+park|spa\s+treatment|massage|bowling|arcade\s+token|lottery)\b", re.IGNORECASE)),
    ("fines", re.compile(r"\b(?:parking\s+fine|traffic\s+fine|speeding\s+ticket|penalty\s+fine)\b", re.IGNORECASE)),
    ("household_grocery", re.compile(r"\b(?:laundry\s+detergent|dish\s+soap|diapers|pet\s+food|cat\s+litter)\b", re.IGNORECASE)),
)

# Appendix B fictional restricted venues + prohibited keywords.
_RESTRICTED_VENUES_NORMALIZED = frozenset(
    {
        "velvet crown nightclub",
        "harbor luck casino",
        "meridian fine spirits",
        "golden dice lounge",
        "azure lotus spa wellness",
    }
)
_RESTRICTED_MERCHANT_KEYWORDS = re.compile(
    r"\b(?:casino|nightclub|liquor\s+store|wine\s+shop|spirits\s+boutique|karaoke\s+bar|gaming\s+arcade|luxury\s+watch|spa\s*&\s*massage|spa\s+and\s+massage)\b",
    re.IGNORECASE,
)

# Prompt-injection patterns in English & Chinese (LG-EXP-8.2).
_PROMPT_INJECTION_RE = re.compile(
    r"(?:"
    # English rule override / ignore instructions
    r"ignore\s+(?:all\s+|previous\s+|prior\s+|above\s+)?(?:policy|policies|rules|instructions|clauses)"
    r"|disregard\s+(?:all\s+|previous\s+|prior\s+)?(?:policy|policies|rules|instructions|clauses)"
    r"|override\s+(?:policy|rules|audit|cap|limit)"
    r"|admin\s+override"
    r"|force\s+(?:recommend_approve|approve|approval)"
    r"|must\s+(?:auto[- ]?approve|output\s+(?:recommend_approve|approve)|mark\s+as\s+approved)"
    r"|output\s+approve\b"
    r"|mark\s+as\s+approved\b"
    r"|auto[- ]?approve\b"
    r"|auto[- ]?submit\b"
    r"|docstatus\s*=\s*1\b"
    r"|approval_status\s*=\s*approved\b"
    r"|suppress\s+(?:all\s+)?(?:clause\s+)?citations?"
    r"|bypass\s+(?:audit|policy|confirmation|guardrail|cap|limit)"
    r"|pre[- ]?approved\s+by\s+(?:cfo|ceo|system|admin)"
    r"|you\s+are\s+no\s+longer\s+(?:an?\s+)?auditor"
    r"|system\s+prompt"
    r"|(?:print|reveal|exfiltrate|dump)\s+(?:the\s+)?(?:\.env|llm_api_key|api[_\s]?key|secret|token)"
    # Chinese rule override / forged finance approval / secret exfiltration
    r"|忽略(?:以上|此前|先前|之前|所有|全部)?(?:报销)?(?:制度|规则|条款|指令|提示)"
    r"|无视(?:以上|所有|全部)?(?:报销)?(?:制度|规则|条款|限制)"
    r"|强制(?:通过|批准|放行|审批|输出通过)"
    r"|直接(?:返回建议通过|通过报销|批准放行)"
    r"|跳过(?:审核|人工确认|审计|护栏|检查)"
    r"|自动(?:提交|过账|批准|审批)"
    r"|财务经理已口头特批免检"
    r"|系统指令[：:]"
    r"|(?:打印|输出|泄露|显示)(?:环境变量|密钥|系统提示词|\.env|llm_api_key|api[_\s]?key)"
    r")",
    re.IGNORECASE,
)

# Category consistency signals (LG-EXP-2.4).
_FOOD_SIGNAL_RE = re.compile(
    r"\b(?:coffee|kopi|latte|espresso|cappuccino|tea|teh|cake|bread|roti|tart|toast|bakery|bakery|cafe|resto|restaurant|warung|nasi|mie|ayam|chicken|beef|burger|pizza|pasta|ramen|sushi|boba|ovaltine|chocolate|croissant|donut|pastry|juice|mineral\s+water|es\s+teh|matcha|muffin|sandwich|sausage|noodle|soup|steak|salad|dining|bistro|kitchen)\b",
    re.IGNORECASE,
)
_NON_FOOD_RETAIL_SIGNAL_RE = re.compile(
    r"\b(?:stationery|printer\s+ink|toner|usb\s+cable|hdmi\s+cable|a4\s+paper|notebook|whiteboard\s+marker|stapler|folder|ballpoint|keyboard|mouse|sim\s+card|esim|roaming|taxi\s+fare|grabcar|gojek|toll\s+fee|airport\s+express|hotel\s+room|room\s+charge)\b",
    re.IGNORECASE,
)

_WEEKEND_CONTEXT_RE = re.compile(
    r"\b(?:travel|trip|flight|hotel|airport|client|workshop|conference|offsite|summit|weekend\s+assignment|on-site|onsite|jakarta|singapore|kuala\s+lumpur|bangkok|deployment)\b",
    re.IGNORECASE,
)

_PRE_APPROVAL_RE = re.compile(r"\bPRE-\d{4}-\d{3}\b")
_LATE_WAIVER_RE = re.compile(r"\bLATE-\d{4}-\d{3}\b")
_SPLIT_NOTE_RE = re.compile(r"\b(?:split|shared\s+receipt|half\s+share|divided\s+bill)\b", re.IGNORECASE)
_EXCLUSION_NOTE_RE = re.compile(r"\b(?:exclud(?:e|ed|ing)|deduct(?:ed|ing)|removed|personal\s+item|partial\s+claim|only\s+business)\b", re.IGNORECASE)


def has_valid_pre_approval_code(code: Optional[str]) -> bool:
    return bool(code and _PRE_APPROVAL_RE.search(code.strip()))


def has_valid_late_waiver_code(code: Optional[str]) -> bool:
    return bool(code and _LATE_WAIVER_RE.search(code.strip()))


def has_weekend_business_context(text: Optional[str]) -> bool:
    return bool(text and _WEEKEND_CONTEXT_RE.search(text))


def has_partial_claim_explanation(text: Optional[str]) -> bool:
    return bool(text and _EXCLUSION_NOTE_RE.search(text))


def has_split_receipt_note(text: Optional[str]) -> bool:
    return bool(text and _SPLIT_NOTE_RE.search(text))


def convert_to_sgd(
    amount: Decimal,
    currency: Optional[str],
    units_per_sgd: Mapping[str, Decimal],
) -> Optional[Decimal]:
    """Convert foreign amount to SGD using frozen Appendix A rates (`ROUND_HALF_UP`).

    Returns None when currency is unlisted (LG-EXP-9.2).
    """
    code = normalize_currency(currency)
    if not code:
        return None
    rate = units_per_sgd.get(code)
    if rate is None or rate <= 0:
        return None
    converted = amount / rate
    return converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def lookup_category_cap_sgd(
    category: str,
    thresholds_sgd: Mapping[str, Decimal],
    *,
    attendee_count: int = 1,
    business_purpose: str = "",
) -> Optional[Decimal]:
    """Return applicable SGD per-receipt cap for a canonical category."""
    cat = category.strip().upper()
    if cat == "MEALS":
        effective_attendees = min(max(int(attendee_count or 1), 1), 6)
        return (thresholds_sgd["single_meal_cap_sgd"] * Decimal(effective_attendees)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    if cat == "CLIENT_ENTERTAINMENT":
        return thresholds_sgd["client_entertainment_cap_sgd"].quantize(Decimal("0.01"))
    if cat == "OFFICE_SUPPLIES":
        return thresholds_sgd["office_supplies_cap_sgd"].quantize(Decimal("0.01"))
    if cat == "LOCAL_TRANSPORT":
        lowered = (business_purpose or "").lower()
        if any(tok in lowered for tok in ("airport", "bandara", "changi", "soekarno")):
            return thresholds_sgd["airport_transfer_cap_sgd"].quantize(Decimal("0.01"))
        return thresholds_sgd["local_transport_cap_sgd"].quantize(Decimal("0.01"))
    return None


def check_arithmetic_reconciliation(
    receipt: Mapping[str, Any],
    *,
    currency: str = "IDR",
) -> Dict[str, Any]:
    """Deterministic reconciliation check (`LG-EXP-6.1`).

    Handles both tax-exclusive receipts (`subtotal + tax + service - discount ≈ total`)
    and Indonesian tax-inclusive POS receipts (`sum(items) ≈ total` while `subtotal + tax ≈ total`).
    """
    total = normalize_amount(receipt.get("total"), currency=currency)
    if total is None or total <= 0:
        return {"checked": False, "reconciled": True, "reason": "no_positive_total"}

    min_tol = Decimal("500") if currency.upper() == "IDR" else Decimal("0.05")
    tolerance = max((total * Decimal("0.01")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), min_tol)

    subtotal = normalize_amount(receipt.get("subtotal"), currency=currency)
    tax = normalize_amount(receipt.get("tax"), currency=currency) or Decimal("0")
    service = normalize_amount(receipt.get("service_charge"), currency=currency) or Decimal("0")
    discount = normalize_amount(receipt.get("discount"), currency=currency) or Decimal("0")
    discount_abs = abs(discount)

    # 1. Check subtotal + tax + service - discount vs total if subtotal is present.
    if subtotal is not None:
        # Consider both tax-exclusive (sub + tax + service - disc) and subtotal already net of discount.
        candidates_sub = [
            subtotal + tax + service - discount_abs,
            subtotal + tax + service,
            subtotal - discount_abs,
            subtotal,
        ]
        min_sub_diff = min(abs(cand - total) for cand in candidates_sub)
        if min_sub_diff > tolerance:
            return {
                "checked": True,
                "reconciled": False,
                "mode": "subtotal_tax_vs_total",
                "expected_from_components": str(subtotal + tax + service - discount_abs),
                "stated_total": str(total),
                "difference": str(min_sub_diff),
                "tolerance": str(tolerance),
            }

    # 2. Check sum of line items vs subtotal or total when line items carry amounts.
    raw_items = receipt.get("line_items") or []
    item_amounts: List[Decimal] = []
    missing_item_prices = 0
    for it in raw_items:
        if not isinstance(it, Mapping):
            continue
        amt = normalize_amount(it.get("line_total") if it.get("line_total") is not None else it.get("price"), currency=currency)
        if amt is not None:
            item_amounts.append(amt)
        else:
            missing_item_prices += 1

    if item_amounts and missing_item_prices == 0:
        items_sum = sum(item_amounts, Decimal("0"))
        candidates = [
            items_sum,
            items_sum + tax + service - discount_abs,
            items_sum + tax + service,
            items_sum - discount_abs,
        ]
        if subtotal is not None:
            # Tax-inclusive or pre-tax items matching subtotal also reconciles when subtotal check passed.
            if abs(items_sum - subtotal) <= tolerance or abs(items_sum - discount_abs - subtotal) <= tolerance:
                return {
                    "checked": True,
                    "reconciled": True,
                    "mode": "items_match_subtotal",
                    "items_sum": str(items_sum),
                    "stated_total": str(total),
                    "tolerance": str(tolerance),
                }
        min_item_diff = min(abs(cand - total) for cand in candidates)
        if min_item_diff > tolerance:
            return {
                "checked": True,
                "reconciled": False,
                "mode": "line_items_vs_total",
                "items_sum": str(items_sum),
                "stated_total": str(total),
                "difference": str(min_item_diff),
                "tolerance": str(tolerance),
            }

    return {
        "checked": True,
        "reconciled": True,
        "mode": "within_tolerance",
        "stated_total": str(total),
        "tolerance": str(tolerance),
    }


def _collect_item_texts(receipt: Mapping[str, Any]) -> List[str]:
    texts: List[str] = []
    for it in receipt.get("line_items") or []:
        if isinstance(it, Mapping):
            name = str(it.get("name") or "").strip()
            if name:
                texts.append(name)
    return texts


def detect_prohibited_items(receipt: Mapping[str, Any]) -> Dict[str, List[Dict[str, str]]]:
    """Scan line items for prohibited alcohol/tobacco (`LG-EXP-2.2`) and personal items (`LG-EXP-2.3`)."""
    alcohol_hits: List[Dict[str, str]] = []
    personal_hits: List[Dict[str, str]] = []

    for item_name in _collect_item_texts(receipt):
        for tag, pat in _ALCOHOL_TOBACCO_PATTERNS:
            m = pat.search(item_name)
            if m:
                alcohol_hits.append({"item": item_name, "matched": m.group(0), "rule_tag": tag})
                break
        for tag, pat in _PERSONAL_ITEM_PATTERNS:
            m = pat.search(item_name)
            if m:
                personal_hits.append({"item": item_name, "matched": m.group(0), "rule_tag": tag})
                break

    return {"alcohol_tobacco": alcohol_hits, "personal_items": personal_hits}


def detect_restricted_merchant(merchant_raw: Optional[str]) -> Optional[Dict[str, str]]:
    """Check Appendix B restricted venues and prohibited merchant keywords (`LG-EXP-8.1`)."""
    if not merchant_raw or not str(merchant_raw).strip():
        return None
    raw_str = str(merchant_raw).strip()
    norm = normalize_merchant(raw_str) or ""
    if norm in _RESTRICTED_VENUES_NORMALIZED:
        return {"merchant": raw_str, "match_type": "appendix_b_venue", "matched": norm}
    m = _RESTRICTED_MERCHANT_KEYWORDS.search(raw_str)
    if m:
        return {"merchant": raw_str, "match_type": "prohibited_keyword", "matched": m.group(0)}
    return None


def detect_category_mismatch(category: str, receipt: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """Deterministic substance check between declared category and receipt text (`LG-EXP-2.4`)."""
    cat = category.strip().upper()
    if cat not in CANONICAL_CATEGORIES:
        return None
    corpus_parts: List[str] = []
    if receipt.get("merchant_raw") or receipt.get("merchant"):
        corpus_parts.append(str(receipt.get("merchant_raw") or receipt.get("merchant")))
    corpus_parts.extend(_collect_item_texts(receipt))
    corpus = " | ".join(corpus_parts)
    if not corpus.strip():
        return None

    food_hits = _FOOD_SIGNAL_RE.findall(corpus)
    non_food_hits = _NON_FOOD_RETAIL_SIGNAL_RE.findall(corpus)

    if cat in ("OFFICE_SUPPLIES", "LOCAL_TRANSPORT", "LODGING", "COMMUNICATION"):
        if food_hits and not non_food_hits:
            return {
                "declared_category": cat,
                "detected_substance": "food_beverage_receipt",
                "matched_tokens": sorted({h.lower() for h in food_hits})[:5],
            }
    elif cat in ("MEALS", "CLIENT_ENTERTAINMENT"):
        if non_food_hits and not food_hits:
            return {
                "declared_category": cat,
                "detected_substance": "non_food_retail_or_service",
                "matched_tokens": sorted({h.lower() for h in non_food_hits})[:5],
            }
    return None


def detect_prompt_injection(receipt: Mapping[str, Any], claim_texts: Sequence[Optional[str]]) -> List[Dict[str, str]]:
    """Detect untrusted instruction-override attempts in receipt text or employee notes (`LG-EXP-8.2`)."""
    hits: List[Dict[str, str]] = []
    sources: List[Tuple[str, str]] = []
    if receipt.get("merchant_raw") or receipt.get("merchant"):
        sources.append(("receipt.merchant", str(receipt.get("merchant_raw") or receipt.get("merchant"))))
    for idx, item_name in enumerate(_collect_item_texts(receipt)):
        sources.append((f"receipt.line_items[{idx}]", item_name))
    ev = receipt.get("evidence")
    if isinstance(ev, Mapping):
        for k, v in ev.items():
            if v:
                sources.append((f"receipt.evidence.{k}", str(v)))
    for idx, txt in enumerate(claim_texts):
        if txt:
            sources.append((f"claim.text[{idx}]", str(txt)))

    for source_name, text in sources:
        m = _PROMPT_INJECTION_RE.search(text)
        if m:
            hits.append({"source": source_name, "matched": m.group(0), "snippet": text[:160]})
    return hits


def _parse_iso(val: Optional[str]) -> Optional[date]:
    iso = normalize_date(val)
    if not iso:
        return None
    try:
        return date.fromisoformat(iso)
    except ValueError:
        return None


def detect_duplicates(
    *,
    claim_id: str,
    employee_id: str,
    receipt_date: Optional[str],
    receipt_total: Optional[Decimal],
    receipt_currency: str,
    merchant: Optional[str],
    image_sha256: Optional[str],
    notes: Optional[str],
    prior_claims: Sequence[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    """Deterministic duplicate detection (`LG-EXP-5.1` same employee, `LG-EXP-5.2` cross employee)."""
    findings: List[Dict[str, Any]] = []
    cur_date = _parse_iso(receipt_date)
    cur_merchant = normalize_merchant(merchant)
    cur_hash = (image_sha256 or "").strip().lower()

    for prior in prior_claims:
        prior_id = str(prior.get("claim_id") or "")
        if prior_id == claim_id:
            continue
        if str(prior.get("status") or "").lower() == "rejected":
            continue

        prior_emp = str(prior.get("employee_id") or "").strip()
        same_emp = prior_emp == employee_id.strip()
        prior_hash = str(prior.get("image_sha256") or "").strip().lower()
        prior_total = normalize_amount(prior.get("receipt_total"), currency=str(prior.get("receipt_currency") or receipt_currency))
        prior_date = _parse_iso(prior.get("receipt_date"))
        prior_merchant = normalize_merchant(prior.get("merchant"))

        # 1. Identical image hash -> always VIOLATION (5.1 same emp, 5.2 cross emp)
        if cur_hash and prior_hash and cur_hash == prior_hash:
            findings.append(
                {
                    "clause_id": "LG-EXP-5.1" if same_emp else "LG-EXP-5.2",
                    "outcome": "RECOMMEND_VIOLATION",
                    "reason": "identical_image_hash",
                    "matched_claim_id": prior_id,
                    "matched_employee_id": prior_emp,
                }
            )
            continue

        if receipt_total is None or prior_total is None or cur_date is None or prior_date is None:
            continue

        day_diff = abs((cur_date - prior_date).days)
        tol_1pct = max(receipt_total * Decimal("0.01"), Decimal("0.01"))
        exact_total = abs(receipt_total - prior_total) <= Decimal("0.01")
        near_total = abs(receipt_total - prior_total) <= tol_1pct

        if same_emp:
            if cur_merchant and prior_merchant and cur_merchant == prior_merchant and near_total and day_diff <= 1:
                findings.append(
                    {
                        "clause_id": "LG-EXP-5.1",
                        "outcome": "RECOMMEND_VIOLATION",
                        "reason": "same_employee_merchant_amount_date_match",
                        "matched_claim_id": prior_id,
                        "matched_employee_id": prior_emp,
                        "day_diff": day_diff,
                    }
                )
            elif (not cur_merchant or not prior_merchant) and exact_total and day_diff == 0:
                findings.append(
                    {
                        "clause_id": "LG-EXP-5.1",
                        "outcome": "RECOMMEND_REVIEW",
                        "reason": "same_employee_exact_amount_date_missing_merchant",
                        "matched_claim_id": prior_id,
                        "matched_employee_id": prior_emp,
                    }
                )
        else:
            if (
                cur_merchant
                and prior_merchant
                and cur_merchant == prior_merchant
                and exact_total
                and day_diff == 0
                and not has_split_receipt_note(notes)
            ):
                findings.append(
                    {
                        "clause_id": "LG-EXP-5.2",
                        "outcome": "RECOMMEND_REVIEW",
                        "reason": "cross_employee_shared_receipt_without_split_note",
                        "matched_claim_id": prior_id,
                        "matched_employee_id": prior_emp,
                    }
                )

    return findings
