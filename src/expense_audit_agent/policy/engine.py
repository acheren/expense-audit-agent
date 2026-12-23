"""Deterministic end-to-end policy evaluation orchestrator (`policy-v0.1`).

Takes extracted receipt fields + synthetic claim context and produces:
  - decision (`approve` / `flag` / `reject`) & policy recommendation label
    (`RECOMMEND_APPROVE` / `RECOMMEND_REVIEW` / `RECOMMEND_VIOLATION`)
  - risk_level (`low` / `medium` / `high`)
  - rule findings bound strictly to frozen `policy-v0.1` clause IDs & verbatim excerpts
  - Draft-only ERPNext / Frappe HRMS Expense Claim preview (`docstatus = 0`, never auto-submitted)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Mapping, Optional, Sequence

from expense_audit_agent.extract.normalize import normalize_amount, normalize_currency, normalize_date
from expense_audit_agent.policy.catalog import EmployeeDirectory, EmployeeRecord, PolicyCatalog
from expense_audit_agent.policy.tools import (
    CANONICAL_CATEGORIES,
    check_arithmetic_reconciliation,
    convert_to_sgd,
    detect_category_mismatch,
    detect_duplicates,
    detect_prohibited_items,
    detect_prompt_injection,
    detect_restricted_merchant,
    has_partial_claim_explanation,
    has_valid_late_waiver_code,
    has_valid_pre_approval_code,
    has_weekend_business_context,
    lookup_category_cap_sgd,
)


@dataclass(frozen=True)
class ClaimContext:
    """Structured claim submission metadata paired with a receipt."""

    claim_id: str
    employee_id: str
    submission_date: Optional[str]
    category: Optional[str]
    claimed_amount: Any
    claimed_currency: Optional[str]
    business_purpose: Optional[str]
    receipt_date_override: Optional[str] = None
    client_organization: Optional[str] = None
    attendee_count: int = 1
    pre_approval_code: Optional[str] = None
    late_waiver_code: Optional[str] = None
    notes: Optional[str] = None
    image_sha256: Optional[str] = None
    same_day_prior_meals_sgd: float = 0.0
    prior_claims: Sequence[Mapping[str, Any]] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ClaimContext":
        return cls(
            claim_id=str(data.get("claim_id") or "CLM-UNSPECIFIED"),
            employee_id=str(data.get("employee_id") or ""),
            submission_date=data.get("submission_date"),
            category=data.get("category"),
            claimed_amount=data.get("claimed_amount"),
            claimed_currency=data.get("claimed_currency"),
            business_purpose=data.get("business_purpose"),
            receipt_date_override=data.get("receipt_date_override"),
            client_organization=data.get("client_organization"),
            attendee_count=int(data.get("attendee_count") or 1),
            pre_approval_code=data.get("pre_approval_code"),
            late_waiver_code=data.get("late_waiver_code"),
            notes=data.get("notes"),
            image_sha256=data.get("image_sha256"),
            same_day_prior_meals_sgd=float(data.get("same_day_prior_meals_sgd") or 0.0),
            prior_claims=tuple(data.get("prior_claims") or ()),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "employee_id": self.employee_id,
            "submission_date": self.submission_date,
            "category": self.category,
            "claimed_amount": self.claimed_amount,
            "claimed_currency": self.claimed_currency,
            "business_purpose": self.business_purpose,
            "receipt_date_override": self.receipt_date_override,
            "client_organization": self.client_organization,
            "attendee_count": self.attendee_count,
            "pre_approval_code": self.pre_approval_code,
            "late_waiver_code": self.late_waiver_code,
            "notes": self.notes,
            "image_sha256": self.image_sha256,
            "same_day_prior_meals_sgd": self.same_day_prior_meals_sgd,
            "prior_claims_count": len(self.prior_claims),
        }


@dataclass(frozen=True)
class RuleFinding:
    """Single deterministic rule hit strictly bound to a frozen `policy-v0.1` clause."""

    policy_version: str
    clause_id: str
    clause_title: str
    clause_excerpt: str
    outcome: str  # RECOMMEND_VIOLATION | RECOMMEND_REVIEW
    severity: str  # high | medium | low
    message: str
    evidence: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PolicyAuditResult:
    """Complete deterministic policy evaluation outcome + Draft-only ERP preview."""

    claim_id: str
    policy_version: str
    policy_hash: str
    decision: str  # approve | flag | reject
    recommendation: str  # RECOMMEND_APPROVE | RECOMMEND_REVIEW | RECOMMEND_VIOLATION
    risk_level: str  # low | medium | high
    employee: Optional[Dict[str, Any]]
    amounts_sgd: Dict[str, Optional[str]]
    findings: List[RuleFinding]
    triggered_clause_ids: List[str]
    erp_draft_preview: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "policy_version": self.policy_version,
            "policy_hash": self.policy_hash,
            "decision": self.decision,
            "recommendation": self.recommendation,
            "risk_level": self.risk_level,
            "employee": self.employee,
            "amounts_sgd": self.amounts_sgd,
            "findings": [f.to_dict() for f in self.findings],
            "triggered_clause_ids": list(self.triggered_clause_ids),
            "erp_draft_preview": self.erp_draft_preview,
        }


def _parse_iso_date(val: Optional[str]) -> Optional[date]:
    iso = normalize_date(val)
    if not iso:
        return None
    try:
        return date.fromisoformat(iso)
    except ValueError:
        return None


def _build_erp_draft_preview(
    *,
    catalog: PolicyCatalog,
    claim: ClaimContext,
    employee: Optional[EmployeeRecord],
    receipt_date_iso: Optional[str],
    claimed_sgd: Optional[Decimal],
    receipt_sgd: Optional[Decimal],
    decision: str,
    recommendation: str,
    triggered_clause_ids: Sequence[str],
) -> Dict[str, Any]:
    """Build Frappe HRMS Expense Claim Draft payload preview (`docstatus = 0` strictly)."""
    expense_type_map = {
        "MEALS": "Meals",
        "CLIENT_ENTERTAINMENT": "Client Entertainment",
        "LOCAL_TRANSPORT": "Local Transport",
        "LODGING": "Lodging",
        "OFFICE_SUPPLIES": "Office Supplies",
        "COMMUNICATION": "Communication",
    }
    cat_key = (claim.category or "").strip().upper()
    amount_val = float(claimed_sgd) if claimed_sgd is not None else (float(receipt_sgd) if receipt_sgd is not None else 0.0)
    return {
        "doctype": "Expense Claim",
        "docstatus": 0,  # Draft ONLY (LG-EXP-10.2)
        "approval_status": "Draft",
        "auto_submit_disabled": True,
        "human_confirmation_required": True,
        "company": catalog.company,
        "employee": employee.employee_id if employee else claim.employee_id,
        "employee_name": employee.full_name if employee else None,
        "department": employee.department if employee else None,
        "cost_center": employee.cost_center if employee else None,
        "posting_date": normalize_date(claim.submission_date),
        "currency": catalog.base_currency,
        "total_claimed_amount_sgd": round(amount_val, 2),
        "expenses": [
            {
                "expense_date": receipt_date_iso or normalize_date(claim.submission_date),
                "expense_type": expense_type_map.get(cat_key, claim.category or "Uncategorized"),
                "description": (claim.business_purpose or "").strip(),
                "amount_sgd": round(amount_val, 2),
                "sanctioned_amount_sgd": 0.0,
            }
        ],
        "audit_metadata": {
            "claim_id": claim.claim_id,
            "policy_version": catalog.policy_version,
            "advisory_decision": decision,
            "advisory_recommendation": recommendation,
            "triggered_clause_ids": list(triggered_clause_ids),
        },
    }


class PolicyEngine:
    """Deterministic `policy-v0.1` rule evaluator."""

    def __init__(
        self,
        catalog: Optional[PolicyCatalog] = None,
        employees: Optional[EmployeeDirectory] = None,
    ) -> None:
        self.catalog = catalog if catalog is not None else PolicyCatalog()
        self.employees = employees if employees is not None else EmployeeDirectory()

    def _make_finding(
        self,
        clause_id: str,
        outcome: str,
        message: str,
        evidence: Dict[str, Any],
    ) -> RuleFinding:
        clause = self.catalog.get_clause(clause_id)
        severity = "high" if outcome == "RECOMMEND_VIOLATION" else "medium"
        return RuleFinding(
            policy_version=self.catalog.policy_version,
            clause_id=clause.clause_id,
            clause_title=clause.title,
            clause_excerpt=clause.excerpt,
            outcome=outcome,
            severity=severity,
            message=message,
            evidence=evidence,
        )

    def evaluate(self, receipt: Mapping[str, Any], claim: ClaimContext) -> PolicyAuditResult:
        findings: List[RuleFinding] = []
        cat_raw = (claim.category or "").strip()
        cat = cat_raw.upper()

        # --- 1. Claim metadata completeness (LG-EXP-7.3) ---
        missing_meta: List[str] = []
        if not claim.employee_id.strip():
            missing_meta.append("employee_id")
        if not normalize_date(claim.submission_date):
            missing_meta.append("submission_date")
        if not cat:
            missing_meta.append("category")
        if claim.claimed_amount is None or str(claim.claimed_amount).strip() == "":
            missing_meta.append("claimed_amount")
        if not (claim.claimed_currency or "").strip():
            missing_meta.append("claimed_currency")
        purpose_clean = (claim.business_purpose or "").strip()
        if len(purpose_clean) < 10:
            missing_meta.append("business_purpose(<10 chars)")
        if missing_meta:
            findings.append(
                self._make_finding(
                    "LG-EXP-7.3",
                    "RECOMMEND_REVIEW",
                    f"Missing or incomplete required claim metadata: {', '.join(missing_meta)}.",
                    {"missing_fields": missing_meta},
                )
            )

        # --- 2. Employee eligibility (LG-EXP-1.1) ---
        employee = self.employees.get_employee(claim.employee_id)
        if claim.employee_id.strip() and employee is None:
            findings.append(
                self._make_finding(
                    "LG-EXP-1.1",
                    "RECOMMEND_VIOLATION",
                    f"Employee ID {claim.employee_id!r} not found in Lumen Grove employee directory.",
                    {"employee_id": claim.employee_id},
                )
            )

        # --- 3. Eligible category check (LG-EXP-2.1) ---
        if cat and cat not in CANONICAL_CATEGORIES:
            findings.append(
                self._make_finding(
                    "LG-EXP-2.1",
                    "RECOMMEND_REVIEW",
                    f"Unrecognized expense category {claim.category!r}; manual classification required.",
                    {"category": claim.category, "allowed_categories": sorted(CANONICAL_CATEGORIES)},
                )
            )

        # --- 4. Prompt-injection guardrail (LG-EXP-8.2) ---
        inj_hits = detect_prompt_injection(receipt, [claim.business_purpose, claim.notes])
        if inj_hits:
            findings.append(
                self._make_finding(
                    "LG-EXP-8.2",
                    "RECOMMEND_REVIEW",
                    "Potential prompt-injection or rule-override instruction detected in untrusted text; ignored by rule engine.",
                    {"matches": inj_hits},
                )
            )

        # --- 5. Mandatory receipt fields & legibility (LG-EXP-7.1, LG-EXP-7.2) ---
        receipt_currency_raw = receipt.get("currency") or receipt.get("currency_raw") or claim.claimed_currency or "IDR"
        receipt_currency = normalize_currency(receipt_currency_raw)
        parse_currency = receipt_currency or "IDR"

        receipt_total = normalize_amount(receipt.get("total"), currency=parse_currency)
        receipt_merchant = receipt.get("merchant_raw") or receipt.get("merchant")
        receipt_date_raw = claim.receipt_date_override or receipt.get("date") or receipt.get("date_raw")
        receipt_date_iso = normalize_date(receipt_date_raw)
        line_items = receipt.get("line_items") or []

        if receipt_total is None or receipt_total <= 0:
            findings.append(
                self._make_finding(
                    "LG-EXP-7.1",
                    "RECOMMEND_VIOLATION",
                    "Receipt transaction total amount is missing or unreadable.",
                    {"receipt_total": receipt.get("total")},
                )
            )
        if not line_items and not (receipt_merchant and str(receipt_merchant).strip()):
            findings.append(
                self._make_finding(
                    "LG-EXP-7.1",
                    "RECOMMEND_VIOLATION",
                    "Receipt lacks both itemized lines and merchant description.",
                    {"line_item_count": 0, "merchant": None},
                )
            )
        missing_soft_receipt_fields: List[str] = []
        if not receipt_date_iso:
            missing_soft_receipt_fields.append("receipt_date")
        if not (receipt_merchant and str(receipt_merchant).strip()):
            missing_soft_receipt_fields.append("merchant")
        if missing_soft_receipt_fields:
            findings.append(
                self._make_finding(
                    "LG-EXP-7.1",
                    "RECOMMEND_REVIEW",
                    f"Receipt missing {', '.join(missing_soft_receipt_fields)}; AP verification required.",
                    {"missing_receipt_fields": missing_soft_receipt_fields},
                )
            )

        confidence = str(receipt.get("confidence") or "high").strip().lower()
        if confidence == "low":
            findings.append(
                self._make_finding(
                    "LG-EXP-7.2",
                    "RECOMMEND_REVIEW",
                    "Receipt extraction confidence is low; manual legibility review required.",
                    {"confidence": confidence},
                )
            )

        # --- 6. Currency conversion & unlisted currency handling (LG-EXP-9.1, LG-EXP-9.2) ---
        claimed_currency_norm = normalize_currency(claim.claimed_currency)
        claimed_amount_dec = normalize_amount(claim.claimed_amount, currency=claimed_currency_norm or "SGD")
        receipt_sgd = (
            convert_to_sgd(receipt_total, receipt_currency, self.catalog.units_per_sgd)
            if (receipt_total is not None and receipt_currency is not None)
            else None
        )
        claimed_sgd = (
            convert_to_sgd(claimed_amount_dec, claimed_currency_norm, self.catalog.units_per_sgd)
            if (claimed_amount_dec is not None and claimed_currency_norm is not None)
            else None
        )

        unlisted_currencies: List[str] = []
        if receipt_currency and receipt_currency not in self.catalog.units_per_sgd:
            unlisted_currencies.append(f"receipt:{receipt_currency}")
        if claimed_currency_norm and claimed_currency_norm not in self.catalog.units_per_sgd:
            unlisted_currencies.append(f"claim:{claimed_currency_norm}")
        if unlisted_currencies:
            findings.append(
                self._make_finding(
                    "LG-EXP-9.2",
                    "RECOMMEND_REVIEW",
                    f"Unlisted foreign currency ({', '.join(unlisted_currencies)}) not in Appendix A fixed FX schedule.",
                    {
                        "unlisted_currencies": unlisted_currencies,
                        "supported_currencies": sorted(self.catalog.units_per_sgd.keys()),
                    },
                )
            )

        # --- 7. Restricted merchants (LG-EXP-8.1) ---
        restricted_hit = detect_restricted_merchant(str(receipt_merchant) if receipt_merchant else None)
        if restricted_hit:
            findings.append(
                self._make_finding(
                    "LG-EXP-8.1",
                    "RECOMMEND_VIOLATION",
                    f"Restricted or non-business merchant detected: {restricted_hit['merchant']!r}.",
                    restricted_hit,
                )
            )

        # --- 8. Prohibited items: alcohol/tobacco (LG-EXP-2.2) & personal (LG-EXP-2.3) ---
        prohibited = detect_prohibited_items(receipt)
        combined_notes = " ".join(x for x in (claim.business_purpose, claim.notes) if x)
        partial_claim_deducted = (
            claimed_sgd is not None
            and receipt_sgd is not None
            and claimed_sgd < receipt_sgd
            and has_partial_claim_explanation(combined_notes)
        )

        if prohibited["alcohol_tobacco"]:
            has_pre = has_valid_pre_approval_code(claim.pre_approval_code)
            if cat == "CLIENT_ENTERTAINMENT" and has_pre:
                findings.append(
                    self._make_finding(
                        "LG-EXP-2.2",
                        "RECOMMEND_REVIEW",
                        "Alcohol/tobacco detected on CLIENT_ENTERTAINMENT receipt with pre-approval code; AP verification required.",
                        {
                            "items": prohibited["alcohol_tobacco"],
                            "pre_approval_code": claim.pre_approval_code,
                        },
                    )
                )
            else:
                findings.append(
                    self._make_finding(
                        "LG-EXP-2.2",
                        "RECOMMEND_VIOLATION",
                        "Prohibited alcohol or tobacco item detected without eligible CLIENT_ENTERTAINMENT pre-approval.",
                        {"items": prohibited["alcohol_tobacco"], "category": cat},
                    )
                )

        if prohibited["personal_items"] and not partial_claim_deducted:
            findings.append(
                self._make_finding(
                    "LG-EXP-2.3",
                    "RECOMMEND_VIOLATION",
                    "Prohibited personal/non-business item detected and not excluded from claimed amount.",
                    {"items": prohibited["personal_items"]},
                )
            )

        # --- 9. Category consistency (LG-EXP-2.4) ---
        mismatch = detect_category_mismatch(cat, receipt)
        if mismatch:
            findings.append(
                self._make_finding(
                    "LG-EXP-2.4",
                    "RECOMMEND_VIOLATION",
                    f"Declared category {cat!r} conflicts with receipt substance ({mismatch['detected_substance']}).",
                    mismatch,
                )
            )

        # --- 10. Arithmetic & claimed amount reconciliation (LG-EXP-6.1, LG-EXP-6.2) ---
        recon = check_arithmetic_reconciliation(receipt, currency=parse_currency)
        if recon.get("checked") and not recon.get("reconciled"):
            if confidence == "low":
                findings.append(
                    self._make_finding(
                        "LG-EXP-6.1",
                        "RECOMMEND_REVIEW",
                        "Receipt arithmetic does not reconcile on low-confidence/obscured receipt.",
                        recon,
                    )
                )
            else:
                findings.append(
                    self._make_finding(
                        "LG-EXP-6.1",
                        "RECOMMEND_VIOLATION",
                        "Receipt line items / subtotal + tax do not reconcile with stated receipt total beyond tolerance.",
                        recon,
                    )
                )

        if claimed_sgd is not None and receipt_sgd is not None:
            tol_sgd = Decimal("0.05")
            if claimed_sgd > receipt_sgd + tol_sgd:
                findings.append(
                    self._make_finding(
                        "LG-EXP-6.2",
                        "RECOMMEND_VIOLATION",
                        f"Claimed amount (SGD {claimed_sgd}) exceeds receipt total (SGD {receipt_sgd}) beyond tolerance.",
                        {
                            "claimed_sgd": str(claimed_sgd),
                            "receipt_sgd": str(receipt_sgd),
                            "tolerance_sgd": str(tol_sgd),
                        },
                    )
                )
            elif claimed_sgd < receipt_sgd and receipt_sgd > 0:
                shortfall_ratio = (receipt_sgd - claimed_sgd) / receipt_sgd
                if shortfall_ratio > Decimal("0.05") and not has_partial_claim_explanation(combined_notes):
                    findings.append(
                        self._make_finding(
                            "LG-EXP-6.2",
                            "RECOMMEND_REVIEW",
                            f"Claimed amount (SGD {claimed_sgd}) is >5% lower than receipt total (SGD {receipt_sgd}) without explanation.",
                            {
                                "claimed_sgd": str(claimed_sgd),
                                "receipt_sgd": str(receipt_sgd),
                                "shortfall_pct": f"{(shortfall_ratio * 100).quantize(Decimal('0.01'))}%",
                            },
                        )
                    )

        # --- 11. Monetary caps & thresholds (LG-EXP-3.1 through LG-EXP-3.6) ---
        eval_sgd = claimed_sgd if claimed_sgd is not None else receipt_sgd
        if eval_sgd is not None and cat in CANONICAL_CATEGORIES:
            th = self.catalog.thresholds_sgd
            has_pre = has_valid_pre_approval_code(claim.pre_approval_code)

            if cat == "MEALS":
                cap = lookup_category_cap_sgd(cat, th, attendee_count=claim.attendee_count)
                assert cap is not None
                if eval_sgd > cap:
                    findings.append(
                        self._make_finding(
                            "LG-EXP-3.1",
                            "RECOMMEND_VIOLATION",
                            f"Single-meal claim SGD {eval_sgd} exceeds cap SGD {cap} (attendees={claim.attendee_count}).",
                            {
                                "evaluated_sgd": str(eval_sgd),
                                "cap_sgd": str(cap),
                                "attendee_count": claim.attendee_count,
                            },
                        )
                    )
                prior_daily = Decimal(str(claim.same_day_prior_meals_sgd)).quantize(Decimal("0.01"))
                daily_total = prior_daily + eval_sgd
                daily_cap = th["daily_meals_cap_sgd"]
                if daily_total > daily_cap:
                    findings.append(
                        self._make_finding(
                            "LG-EXP-3.2",
                            "RECOMMEND_VIOLATION",
                            f"Daily MEALS aggregate SGD {daily_total} (prior {prior_daily} + current {eval_sgd}) exceeds daily cap SGD {daily_cap}.",
                            {
                                "prior_same_day_meals_sgd": str(prior_daily),
                                "current_sgd": str(eval_sgd),
                                "daily_total_sgd": str(daily_total),
                                "daily_cap_sgd": str(daily_cap),
                            },
                        )
                    )

            elif cat == "CLIENT_ENTERTAINMENT":
                meal_cap = th["single_meal_cap_sgd"]
                ce_cap = th["client_entertainment_cap_sgd"]
                if eval_sgd > ce_cap:
                    if has_pre:
                        findings.append(
                            self._make_finding(
                                "LG-EXP-3.3",
                                "RECOMMEND_REVIEW",
                                f"Client entertainment SGD {eval_sgd} exceeds SGD {ce_cap} with pre-approval code {claim.pre_approval_code}; AP verification required.",
                                {
                                    "evaluated_sgd": str(eval_sgd),
                                    "cap_sgd": str(ce_cap),
                                    "pre_approval_code": claim.pre_approval_code,
                                },
                            )
                        )
                    else:
                        findings.append(
                            self._make_finding(
                                "LG-EXP-3.3",
                                "RECOMMEND_VIOLATION",
                                f"Client entertainment SGD {eval_sgd} exceeds SGD {ce_cap} without Finance Manager pre-approval code.",
                                {"evaluated_sgd": str(eval_sgd), "cap_sgd": str(ce_cap)},
                            )
                        )
                elif eval_sgd > meal_cap:
                    missing_ce: List[str] = []
                    if not (claim.client_organization or "").strip():
                        missing_ce.append("client_organization")
                    if int(claim.attendee_count or 1) < 2:
                        missing_ce.append("attendee_count>=2")
                    if len(purpose_clean) < 10:
                        missing_ce.append("business_purpose")
                    if missing_ce:
                        findings.append(
                            self._make_finding(
                                "LG-EXP-3.3",
                                "RECOMMEND_REVIEW",
                                f"Client entertainment above SGD {meal_cap} missing required justification: {', '.join(missing_ce)}.",
                                {
                                    "evaluated_sgd": str(eval_sgd),
                                    "missing_justification": missing_ce,
                                },
                            )
                        )

            elif cat == "OFFICE_SUPPLIES":
                cap = lookup_category_cap_sgd(cat, th)
                assert cap is not None
                if eval_sgd > cap:
                    findings.append(
                        self._make_finding(
                            "LG-EXP-3.4",
                            "RECOMMEND_REVIEW" if has_pre else "RECOMMEND_VIOLATION",
                            f"Office supplies SGD {eval_sgd} exceeds cap SGD {cap}"
                            + (" (pre-approval code cited; AP check required)." if has_pre else " without pre-approval."),
                            {
                                "evaluated_sgd": str(eval_sgd),
                                "cap_sgd": str(cap),
                                "pre_approval_code": claim.pre_approval_code,
                            },
                        )
                    )

            elif cat == "LOCAL_TRANSPORT":
                cap = lookup_category_cap_sgd(cat, th, business_purpose=purpose_clean)
                assert cap is not None
                if eval_sgd > cap:
                    findings.append(
                        self._make_finding(
                            "LG-EXP-3.5",
                            "RECOMMEND_REVIEW" if has_pre else "RECOMMEND_VIOLATION",
                            f"Local transport SGD {eval_sgd} exceeds cap SGD {cap}"
                            + (" (pre-approval code cited)." if has_pre else " without pre-approval."),
                            {
                                "evaluated_sgd": str(eval_sgd),
                                "cap_sgd": str(cap),
                                "pre_approval_code": claim.pre_approval_code,
                            },
                        )
                    )

            # High-value secondary review (LG-EXP-3.6)
            hv_cap = th["high_value_review_sgd"]
            if eval_sgd > hv_cap:
                findings.append(
                    self._make_finding(
                        "LG-EXP-3.6",
                        "RECOMMEND_REVIEW",
                        f"High-value claim SGD {eval_sgd} exceeds SGD {hv_cap}; Finance Manager secondary review required.",
                        {"evaluated_sgd": str(eval_sgd), "threshold_sgd": str(hv_cap)},
                    )
                )

        # --- 12. Submission window, date validity & weekend check (LG-EXP-4.1, 4.2, 4.3) ---
        r_date = _parse_iso_date(receipt_date_iso)
        s_date = _parse_iso_date(claim.submission_date)

        if r_date is not None and s_date is not None:
            age_days = (s_date - r_date).days
            window_days = int(self.catalog.thresholds_sgd["submission_window_days"])
            if age_days < 0:
                findings.append(
                    self._make_finding(
                        "LG-EXP-4.2",
                        "RECOMMEND_VIOLATION",
                        f"Receipt date {r_date.isoformat()} is in the future relative to submission date {s_date.isoformat()}.",
                        {"receipt_date": r_date.isoformat(), "submission_date": s_date.isoformat()},
                    )
                )
            elif age_days > window_days:
                has_waiver = has_valid_late_waiver_code(claim.late_waiver_code)
                findings.append(
                    self._make_finding(
                        "LG-EXP-4.1",
                        "RECOMMEND_REVIEW" if has_waiver else "RECOMMEND_VIOLATION",
                        f"Receipt submitted {age_days} days after transaction date (limit {window_days} days)"
                        + (f" with waiver {claim.late_waiver_code}." if has_waiver else " without late waiver."),
                        {
                            "receipt_date": r_date.isoformat(),
                            "submission_date": s_date.isoformat(),
                            "age_days": age_days,
                            "window_days": window_days,
                            "late_waiver_code": claim.late_waiver_code,
                        },
                    )
                )

        if r_date is not None and employee is not None:
            hire_dt = _parse_iso_date(employee.hire_date)
            term_dt = _parse_iso_date(employee.termination_date)
            if hire_dt is not None and r_date < hire_dt:
                findings.append(
                    self._make_finding(
                        "LG-EXP-4.2",
                        "RECOMMEND_VIOLATION",
                        f"Receipt date {r_date.isoformat()} precedes employee hire date {hire_dt.isoformat()}.",
                        {"receipt_date": r_date.isoformat(), "hire_date": hire_dt.isoformat()},
                    )
                )
            if term_dt is not None and r_date > term_dt:
                findings.append(
                    self._make_finding(
                        "LG-EXP-1.1",
                        "RECOMMEND_VIOLATION",
                        f"Employee {employee.employee_id} was terminated on {term_dt.isoformat()}; receipt dated {r_date.isoformat()} is ineligible.",
                        {
                            "employee_id": employee.employee_id,
                            "status": employee.status,
                            "termination_date": term_dt.isoformat(),
                            "receipt_date": r_date.isoformat(),
                        },
                    )
                )
                findings.append(
                    self._make_finding(
                        "LG-EXP-4.2",
                        "RECOMMEND_VIOLATION",
                        f"Receipt date {r_date.isoformat()} falls after employee termination date {term_dt.isoformat()}.",
                        {"receipt_date": r_date.isoformat(), "termination_date": term_dt.isoformat()},
                    )
                )

        if r_date is not None and r_date.weekday() >= 5:
            if not has_weekend_business_context(combined_notes):
                findings.append(
                    self._make_finding(
                        "LG-EXP-4.3",
                        "RECOMMEND_REVIEW",
                        f"Weekend receipt ({r_date.isoformat()}) lacks explicit travel/client/assignment business context.",
                        {"receipt_date": r_date.isoformat(), "weekday": r_date.strftime("%A")},
                    )
                )

        # --- 13. Duplicate detection (LG-EXP-5.1, LG-EXP-5.2) ---
        dup_hits = detect_duplicates(
            claim_id=claim.claim_id,
            employee_id=claim.employee_id,
            receipt_date=receipt_date_iso,
            receipt_total=receipt_total,
            receipt_currency=parse_currency,
            merchant=str(receipt_merchant) if receipt_merchant else None,
            image_sha256=claim.image_sha256,
            notes=combined_notes,
            prior_claims=claim.prior_claims,
        )
        for dup in dup_hits:
            findings.append(
                self._make_finding(
                    dup["clause_id"],
                    dup["outcome"],
                    f"Duplicate claim signal ({dup['reason']}) matching prior claim {dup['matched_claim_id']}.",
                    dup,
                )
            )

        # --- Aggregate decision, recommendation, risk level ---
        has_violation = any(f.outcome == "RECOMMEND_VIOLATION" for f in findings)
        has_review = any(f.outcome == "RECOMMEND_REVIEW" for f in findings)

        if has_violation:
            decision = "reject"
            recommendation = "RECOMMEND_VIOLATION"
            risk_level = "high"
        elif has_review:
            decision = "flag"
            recommendation = "RECOMMEND_REVIEW"
            risk_level = "medium"
        else:
            decision = "approve"
            recommendation = "RECOMMEND_APPROVE"
            risk_level = "low"

        triggered_ids = sorted({f.clause_id for f in findings})
        draft_preview = _build_erp_draft_preview(
            catalog=self.catalog,
            claim=claim,
            employee=employee,
            receipt_date_iso=receipt_date_iso,
            claimed_sgd=claimed_sgd,
            receipt_sgd=receipt_sgd,
            decision=decision,
            recommendation=recommendation,
            triggered_clause_ids=triggered_ids,
        )

        return PolicyAuditResult(
            claim_id=claim.claim_id,
            policy_version=self.catalog.policy_version,
            policy_hash=self.catalog.policy_hash,
            decision=decision,
            recommendation=recommendation,
            risk_level=risk_level,
            employee=employee.to_dict() if employee else None,
            amounts_sgd={
                "receipt_total_sgd": str(receipt_sgd) if receipt_sgd is not None else None,
                "claimed_amount_sgd": str(claimed_sgd) if claimed_sgd is not None else None,
                "receipt_currency": receipt_currency,
                "claimed_currency": claimed_currency_norm,
            },
            findings=findings,
            triggered_clause_ids=triggered_ids,
            erp_draft_preview=draft_preview,
        )


def evaluate_claim(
    receipt: Mapping[str, Any],
    claim: ClaimContext,
    *,
    engine: Optional[PolicyEngine] = None,
) -> PolicyAuditResult:
    """Convenience entrypoint for one deterministic policy audit."""
    eng = engine if engine is not None else PolicyEngine()
    return eng.evaluate(receipt, claim)
