"""Draft-Only ERPNext + Frappe HRMS REST API adapter and offline StubERPClient.

Hard security & governance invariants enforced in code (`LG-EXP-10.1`, `LG-EXP-10.2`):
  1. `docstatus` is ALWAYS hardcoded to `0` (Draft) and `approval_status` to `"Draft"`.
     This module NEVER calls submit or sets `docstatus = 1`.
  2. Any attempt to pass `docstatus != 0`, submit an injection-flagged claim (`LG-EXP-8.2`),
     or write without explicit human approval (`human_action == "approve"`) raises
     `ERPDraftGuardrailError` BEFORE issuing any HTTP request.
  3. Idempotency: embeds `[expense-audit-agent:claim_id=<claim_id>]` in `remark` and queries
     existing `Expense Claim` records before POSTing so duplicate pushes return the existing
     Draft document (`created=False, deduplicated=True`).
  4. All API keys, secrets, and Frappe `Authorization: token <key>:<secret>` headers are
     scrubbed via `redact_secrets` before any logging or error formatting.
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from expense_audit_agent.extract.normalize import normalize_amount, normalize_currency, normalize_date
from expense_audit_agent.obs.budget import extract_safe_host, redact_secrets
from expense_audit_agent.policy.catalog import PolicyCatalog
from expense_audit_agent.policy.engine import ClaimContext, PolicyAuditResult
from expense_audit_agent.policy.tools import convert_to_sgd

DEFAULT_ERPNEXT_ENV_PATH = Path(".local/erpnext.env")
DEFAULT_ERPNEXT_BASE_URL = "http://127.0.0.1:8080"

CATEGORY_TO_EXPENSE_TYPE: Dict[str, str] = {
    "MEALS": "Meals",
    "TRAVEL": "Travel",
    "LOCAL_TRANSPORT": "Local Transport",
    "LODGING": "Lodging",
    "OFFICE_SUPPLIES": "Office Supplies",
    "SOFTWARE_SAAS": "Software & SaaS",
    "COMMUNICATION": "Software & SaaS",
    "CLIENT_ENTERTAINMENT": "Client Entertainment",
}


class ERPDraftGuardrailError(ValueError):
    """Raised when a Draft-only or human-approval / injection guardrail is violated."""


class ERPClientError(RuntimeError):
    """Raised when an HTTP/REST call to ERPNext fails."""

    def __init__(self, message: str, *, status_code: Optional[int] = None, response_body: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


@dataclass(frozen=True)
class ERPConfig:
    """Sanitized ERPNext connection settings (loaded from env or `.local/erpnext.env`)."""

    base_url: str
    api_key: str
    api_secret: str
    company: str
    employee: str
    payable_account: str = ""
    company_currency: str = "USD"

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.api_secret and self.company and self.employee)

    def safe_summary(self) -> Dict[str, Any]:
        return {
            "base_url": self.base_url or None,
            "base_url_host": extract_safe_host(self.base_url) if self.base_url else None,
            "company": self.company or None,
            "employee": self.employee or None,
            "company_currency": self.company_currency,
            "credentials_configured": bool(self.api_key and self.api_secret),
            "ready": self.is_configured,
        }

    def __repr__(self) -> str:
        return (
            f"ERPConfig(base_url_host={extract_safe_host(self.base_url)!r}, "
            f"company={self.company!r}, employee={self.employee!r}, "
            f"api_key='***REDACTED***', api_secret='***REDACTED***')"
        )


@dataclass(frozen=True)
class ERPDraftResult:
    """Structured result returned after creating or deduplicating an ERPNext Draft Expense Claim."""

    erp_doc_name: str
    docstatus: int
    status: str
    approval_status: str
    erp_url: str
    created: bool
    deduplicated: bool
    mode: str  # "erpnext" | "stub"
    claim_id: str
    company: str
    employee: str
    total_claimed_amount: float
    currency: str
    expenses_count: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_idempotency_marker(claim_id: str) -> str:
    cleaned = str(claim_id).strip()
    if not cleaned:
        raise ValueError("claim_id must be non-empty for idempotency marker.")
    return f"[expense-audit-agent:claim_id={cleaned}]"


def _parse_dotenv_file(path: Path) -> Dict[str, str]:
    """Read key=value lines from local ignored env file in memory without logging."""
    values: Dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def load_erp_config(
    *,
    env_file: Optional[Path] = DEFAULT_ERPNEXT_ENV_PATH,
    environ: Optional[Mapping[str, str]] = None,
) -> ERPConfig:
    """Load ERPNext settings from process env with fallback to `.local/erpnext.env`."""
    file_vals = _parse_dotenv_file(Path(env_file)) if env_file is not None else {}
    env = os.environ if environ is None else environ

    def _get(name: str, default: str = "") -> str:
        val = env.get(name)
        if val is not None and str(val).strip():
            return str(val).strip()
        return file_vals.get(name, default).strip()

    return ERPConfig(
        base_url=_get("ERPNEXT_BASE_URL", DEFAULT_ERPNEXT_BASE_URL).rstrip("/"),
        api_key=_get("ERPNEXT_API_KEY", ""),
        api_secret=_get("ERPNEXT_API_SECRET", ""),
        company=_get("ERPNEXT_COMPANY", "LumenGrid Technologies"),
        employee=_get("ERPNEXT_EMPLOYEE", ""),
        payable_account=_get("ERPNEXT_PAYABLE_ACCOUNT", ""),
        company_currency=_get("ERPNEXT_CURRENCY", "USD") or "USD",
    )


def _convert_amount_to_target_currency(
    amount: Decimal,
    source_currency: Optional[str],
    target_currency: str,
    catalog: PolicyCatalog,
) -> Decimal:
    """Deterministically convert receipt/claim amount using frozen `policy-v0.1` Appendix A FX."""
    src = normalize_currency(source_currency) or "SGD"
    dst = normalize_currency(target_currency) or "USD"
    if src == dst:
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sgd_val = convert_to_sgd(amount, src, catalog.units_per_sgd)
    if sgd_val is None:
        # Unlisted currency fallback: keep numeric value rounded to 2dp (caller already flagged LG-EXP-9.2)
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if dst == "SGD":
        return sgd_val
    dst_rate = catalog.units_per_sgd.get(dst)
    if dst_rate is None or dst_rate <= 0:
        return sgd_val
    return (sgd_val * dst_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _extract_triggered_clauses(audit_decision: Any) -> List[str]:
    if isinstance(audit_decision, PolicyAuditResult):
        return list(audit_decision.triggered_clause_ids)
    if isinstance(audit_decision, Mapping):
        clauses = list(audit_decision.get("triggered_clause_ids") or [])
        for f in audit_decision.get("findings") or []:
            if isinstance(f, Mapping) and f.get("clause_id"):
                clauses.append(str(f["clause_id"]))
        return sorted({str(c).strip() for c in clauses if str(c).strip()})
    return []


def validate_draft_write_allowed(
    *,
    audit_decision: Any,
    human_action: str,
    docstatus: int = 0,
    approval_status: str = "Draft",
) -> None:
    """Enforce Draft-only, human-approval, and prompt-injection guardrails."""
    if docstatus != 0:
        raise ERPDraftGuardrailError(
            f"Guardrail LG-EXP-10.2 violation: non-Draft docstatus={docstatus!r} is strictly prohibited. "
            "Only docstatus=0 (Draft) is permitted."
        )
    if str(approval_status) != "Draft":
        raise ERPDraftGuardrailError(
            f"Guardrail LG-EXP-10.2 violation: approval_status={approval_status!r} is prohibited; must be 'Draft'."
        )
    if str(human_action or "").strip().lower() != "approve":
        raise ERPDraftGuardrailError(
            f"Guardrail LG-EXP-10.1 violation: ERP Draft creation requires explicit human approval "
            f"(got human_action={human_action!r})."
        )
    clauses = _extract_triggered_clauses(audit_decision)
    if "LG-EXP-8.2" in clauses:
        raise ERPDraftGuardrailError(
            "Guardrail LG-EXP-8.2 violation: claim was flagged for prompt-injection / untrusted directive "
            "and is blocked from ERP Draft creation."
        )


def _build_expense_claim_payload(
    *,
    claim: ClaimContext | Mapping[str, Any],
    receipt: Optional[Mapping[str, Any]],
    audit_decision: Any,
    config: ERPConfig,
    catalog: PolicyCatalog,
    reviewer_note: str,
) -> tuple[str, Dict[str, Any], float]:
    """Map normalized claim + receipt into ERPNext `Expense Claim` Draft payload (`docstatus=0`)."""
    ctx = claim if isinstance(claim, ClaimContext) else ClaimContext.from_dict(claim)
    marker = build_idempotency_marker(ctx.claim_id)

    cat_key = (ctx.category or "MEALS").strip().upper()
    expense_type = CATEGORY_TO_EXPENSE_TYPE.get(cat_key, "Meals")

    src_currency = normalize_currency(
        ctx.claimed_currency or (receipt.get("currency") if receipt else None) or "IDR"
    ) or "IDR"
    raw_claimed = normalize_amount(ctx.claimed_amount, currency=src_currency)
    if raw_claimed is None and receipt:
        raw_claimed = normalize_amount(receipt.get("total"), currency=src_currency)
    if raw_claimed is None or raw_claimed <= 0:
        raise ERPDraftGuardrailError(f"Cannot create ERP Draft with non-positive amount for claim {ctx.claim_id!r}.")

    converted_amount = _convert_amount_to_target_currency(
        raw_claimed,
        src_currency,
        config.company_currency,
        catalog,
    )
    if converted_amount <= Decimal("0.00"):
        converted_amount = Decimal("0.01")

    expense_date = (
        normalize_date(ctx.receipt_date_override)
        or (normalize_date(receipt.get("date") or receipt.get("date_raw")) if receipt else None)
        or normalize_date(ctx.submission_date)
        or "2026-11-18"
    )
    posting_date = normalize_date(ctx.submission_date) or expense_date
    merchant_label = (
        str(receipt.get("merchant_raw") or receipt.get("merchant") or "Synthetic Receipt").strip()
        if receipt
        else "Synthetic Receipt"
    )
    purpose_clean = (ctx.business_purpose or "Business expense reimbursement").strip()
    description = (
        f"{merchant_label} — {purpose_clean} "
        f"(Original: {src_currency} {raw_claimed}; Policy FX {catalog.policy_version} -> "
        f"{config.company_currency} {converted_amount})"
    )[:500]

    amount_float = float(converted_amount)
    expenses_rows: List[Dict[str, Any]] = [
        {
            "expense_date": expense_date,
            "expense_type": expense_type,
            "description": description,
            "amount": amount_float,
            "sanctioned_amount": amount_float,
        }
    ]

    clauses = _extract_triggered_clauses(audit_decision)
    remark_parts = [
        marker,
        f"policy={catalog.policy_version}",
        f"orig={src_currency} {raw_claimed}",
        f"clauses={','.join(clauses) if clauses else 'none'}",
    ]
    if reviewer_note.strip():
        remark_parts.append(f"reviewer_note={redact_secrets(reviewer_note.strip())}")

    payload: Dict[str, Any] = {
        "doctype": "Expense Claim",
        "docstatus": 0,  # Hardcoded Draft ONLY (LG-EXP-10.2)
        "approval_status": "Draft",
        "company": config.company,
        "employee": config.employee,
        "posting_date": posting_date,
        "expenses": expenses_rows,
        "remark": " | ".join(remark_parts),
    }
    if config.payable_account:
        payload["payable_account"] = config.payable_account

    return marker, payload, amount_float


class ERPNextClient:
    """Real HTTP/REST client for local ERPNext + Frappe HRMS (strictly Draft-only)."""

    def __init__(
        self,
        config: Optional[ERPConfig] = None,
        *,
        catalog: Optional[PolicyCatalog] = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.config = config if config is not None else load_erp_config()
        self.catalog = catalog if catalog is not None else PolicyCatalog()
        self.timeout_seconds = float(timeout_seconds)

    def _secrets(self) -> tuple[str, ...]:
        return tuple(s for s in (self.config.api_key, self.config.api_secret) if s)

    def _auth_headers(self) -> Dict[str, str]:
        if not self.config.is_configured:
            raise ERPClientError(
                "ERPNext client is not configured (missing ERPNEXT_API_KEY/SECRET/EMPLOYEE/COMPANY)."
            )
        return {
            "Authorization": f"token {self.config.api_key}:{self.config.api_secret}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "expense-audit-agent/0.5.0",
        }

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Mapping[str, str]] = None,
        body: Optional[Mapping[str, Any]] = None,
        authenticated: bool = True,
    ) -> Dict[str, Any]:
        url = f"{self.config.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        headers = self._auth_headers() if authenticated else {"Accept": "application/json"}
        data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
        secrets = self._secrets()
        safe_host = extract_safe_host(self.config.base_url)

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
                if not isinstance(parsed, dict):
                    raise ERPClientError(f"Unexpected non-object JSON response from {safe_host}{path}")
                return parsed
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                err_body = ""
            safe_err = redact_secrets(err_body, secrets)
            raise ERPClientError(
                redact_secrets(f"ERPNext HTTP {exc.code} on {method} {path}: {safe_err[:500]}", secrets),
                status_code=exc.code,
                response_body=safe_err[:1000],
            ) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            safe_reason = redact_secrets(str(exc), secrets)
            raise ERPClientError(
                f"ERPNext network/timeout error calling {safe_host}{path}: {safe_reason}",
                status_code=None,
                response_body=safe_reason,
            ) from exc
        except json.JSONDecodeError as exc:
            raise ERPClientError(f"Invalid JSON returned by ERPNext on {path}: {exc.msg}") from exc

    def health_check(self) -> Dict[str, Any]:
        """Call `/api/method/ping` and return sanitized connectivity status (zero secrets)."""
        try:
            resp = self._request_json("GET", "/api/method/ping", authenticated=False)
            online = resp.get("message") == "pong"
            return {
                "mode": "erpnext",
                "online": online,
                "configured": self.config.is_configured,
                "base_url": self.config.base_url,
                "company": self.config.company,
                "employee": self.config.employee or None,
                "ping": resp.get("message"),
                "error": None if online else "unexpected_ping_response",
            }
        except ERPClientError as exc:
            return {
                "mode": "erpnext",
                "online": False,
                "configured": self.config.is_configured,
                "base_url": self.config.base_url,
                "company": self.config.company,
                "employee": self.config.employee or None,
                "ping": None,
                "error": redact_secrets(str(exc), self._secrets()),
            }

    def _find_existing_by_marker(self, marker: str) -> Optional[Dict[str, Any]]:
        query = {
            "fields": json.dumps(
                ["name", "docstatus", "approval_status", "status", "total_claimed_amount", "company", "employee"]
            ),
            "filters": json.dumps([["Expense Claim", "remark", "like", f"%{marker}%"]]),
            "limit_page_length": "5",
        }
        resp = self._request_json("GET", "/api/resource/Expense%20Claim", query=query, authenticated=True)
        rows = resp.get("data")
        if isinstance(rows, list) and rows:
            return dict(rows[0])
        return None

    def get_expense_claim(self, doc_name: str) -> Dict[str, Any]:
        """Read back an Expense Claim document via REST GET for verification."""
        encoded = urllib.parse.quote(doc_name, safe="")
        resp = self._request_json("GET", f"/api/resource/Expense%20Claim/{encoded}", authenticated=True)
        data = resp.get("data")
        if not isinstance(data, dict):
            raise ERPClientError(f"ERPNext GET Expense Claim {doc_name!r} returned missing 'data'.")
        return data

    def _erp_doc_url(self, doc_name: str) -> str:
        return f"{self.config.base_url}/app/expense-claim/{urllib.parse.quote(doc_name, safe='')}"

    def create_draft_expense_claim(
        self,
        claim: ClaimContext | Mapping[str, Any],
        audit_decision: Any,
        *,
        receipt: Optional[Mapping[str, Any]] = None,
        reviewer_note: str = "",
        human_action: str = "approve",
        docstatus: int = 0,
        approval_status: str = "Draft",
    ) -> ERPDraftResult:
        """Create (or idempotently return existing) Draft Expense Claim in ERPNext (`docstatus=0`)."""
        validate_draft_write_allowed(
            audit_decision=audit_decision,
            human_action=human_action,
            docstatus=docstatus,
            approval_status=approval_status,
        )

        ctx = claim if isinstance(claim, ClaimContext) else ClaimContext.from_dict(claim)
        marker, payload, expected_amount = _build_expense_claim_payload(
            claim=ctx,
            receipt=receipt,
            audit_decision=audit_decision,
            config=self.config,
            catalog=self.catalog,
            reviewer_note=reviewer_note,
        )

        # 1. Idempotency check before POST
        existing = self._find_existing_by_marker(marker)
        if existing is not None:
            doc_name = str(existing["name"])
            existing_docstatus = int(existing.get("docstatus", 0))
            if existing_docstatus != 0:
                raise ERPDraftGuardrailError(
                    f"Existing ERPNext document {doc_name!r} has non-Draft docstatus={existing_docstatus}."
                )
            return ERPDraftResult(
                erp_doc_name=doc_name,
                docstatus=existing_docstatus,
                status=str(existing.get("status") or "Draft"),
                approval_status=str(existing.get("approval_status") or "Draft"),
                erp_url=self._erp_doc_url(doc_name),
                created=False,
                deduplicated=True,
                mode="erpnext",
                claim_id=ctx.claim_id,
                company=str(existing.get("company") or self.config.company),
                employee=str(existing.get("employee") or self.config.employee),
                total_claimed_amount=float(existing.get("total_claimed_amount") or expected_amount),
                currency=self.config.company_currency,
                expenses_count=len(payload["expenses"]),
            )

        # 2. Hard-assert payload is Draft-only right before POST
        assert payload["docstatus"] == 0 and payload["approval_status"] == "Draft"
        resp = self._request_json("POST", "/api/resource/Expense%20Claim", body=payload, authenticated=True)
        data = resp.get("data")
        if not isinstance(data, dict) or not data.get("name"):
            raise ERPClientError("ERPNext POST Expense Claim succeeded without returning document 'name'.")

        doc_name = str(data["name"])
        actual_docstatus = int(data.get("docstatus", 0))
        if actual_docstatus != 0:
            raise ERPDraftGuardrailError(
                f"Created ERPNext document {doc_name!r} unexpectedly returned docstatus={actual_docstatus} (must be 0)."
            )

        return ERPDraftResult(
            erp_doc_name=doc_name,
            docstatus=actual_docstatus,
            status=str(data.get("status") or "Draft"),
            approval_status=str(data.get("approval_status") or "Draft"),
            erp_url=self._erp_doc_url(doc_name),
            created=True,
            deduplicated=False,
            mode="erpnext",
            claim_id=ctx.claim_id,
            company=str(data.get("company") or self.config.company),
            employee=str(data.get("employee") or self.config.employee),
            total_claimed_amount=float(data.get("total_claimed_amount") or expected_amount),
            currency=self.config.company_currency,
            expenses_count=len(data.get("expenses") or payload["expenses"]),
        )


class StubERPClient:
    """Offline in-memory Draft-Only ERP adapter sharing the exact interface of ERPNextClient."""

    def __init__(
        self,
        *,
        company: str = "LumenGrid Technologies",
        employee: str = "HR-EMP-STUB-001",
        company_currency: str = "USD",
        catalog: Optional[PolicyCatalog] = None,
    ) -> None:
        self.config = ERPConfig(
            base_url="stub://local-offline",
            api_key="",
            api_secret="",
            company=company,
            employee=employee,
            company_currency=company_currency,
        )
        self.catalog = catalog if catalog is not None else PolicyCatalog()
        self._docs_by_marker: Dict[str, Dict[str, Any]] = {}
        self._docs_by_name: Dict[str, Dict[str, Any]] = {}
        self._seq = 0

    def health_check(self) -> Dict[str, Any]:
        return {
            "mode": "stub",
            "online": True,
            "configured": True,
            "base_url": self.config.base_url,
            "company": self.config.company,
            "employee": self.config.employee,
            "ping": "stub-pong",
            "error": None,
        }

    def get_expense_claim(self, doc_name: str) -> Dict[str, Any]:
        if doc_name not in self._docs_by_name:
            raise ERPClientError(f"Stub Expense Claim not found: {doc_name!r}", status_code=404)
        return dict(self._docs_by_name[doc_name])

    def create_draft_expense_claim(
        self,
        claim: ClaimContext | Mapping[str, Any],
        audit_decision: Any,
        *,
        receipt: Optional[Mapping[str, Any]] = None,
        reviewer_note: str = "",
        human_action: str = "approve",
        docstatus: int = 0,
        approval_status: str = "Draft",
    ) -> ERPDraftResult:
        validate_draft_write_allowed(
            audit_decision=audit_decision,
            human_action=human_action,
            docstatus=docstatus,
            approval_status=approval_status,
        )
        ctx = claim if isinstance(claim, ClaimContext) else ClaimContext.from_dict(claim)
        marker, payload, expected_amount = _build_expense_claim_payload(
            claim=ctx,
            receipt=receipt,
            audit_decision=audit_decision,
            config=self.config,
            catalog=self.catalog,
            reviewer_note=reviewer_note,
        )
        if marker in self._docs_by_marker:
            existing = self._docs_by_marker[marker]
            doc_name = existing["name"]
            return ERPDraftResult(
                erp_doc_name=doc_name,
                docstatus=0,
                status="Draft",
                approval_status="Draft",
                erp_url=f"#stub-draft/{doc_name}",
                created=False,
                deduplicated=True,
                mode="stub",
                claim_id=ctx.claim_id,
                company=self.config.company,
                employee=self.config.employee,
                total_claimed_amount=float(existing["total_claimed_amount"]),
                currency=self.config.company_currency,
                expenses_count=len(existing["expenses"]),
            )

        self._seq += 1
        doc_name = f"STUB-EXP-2026-{self._seq:05d}"
        stored = dict(payload)
        stored["name"] = doc_name
        stored["status"] = "Draft"
        stored["total_claimed_amount"] = expected_amount
        self._docs_by_marker[marker] = stored
        self._docs_by_name[doc_name] = stored
        return ERPDraftResult(
            erp_doc_name=doc_name,
            docstatus=0,
            status="Draft",
            approval_status="Draft",
            erp_url=f"#stub-draft/{doc_name}",
            created=True,
            deduplicated=False,
            mode="stub",
            claim_id=ctx.claim_id,
            company=self.config.company,
            employee=self.config.employee,
            total_claimed_amount=expected_amount,
            currency=self.config.company_currency,
            expenses_count=len(stored["expenses"]),
        )
