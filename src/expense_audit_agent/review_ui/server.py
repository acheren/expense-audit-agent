"""Python stdlib HTTP server for health check, bilingual review UI, policy check, confirmation, and audit log.

Endpoints:
  GET  /health                                  -> Health, policy version, sanitized LLM status, budget
  GET  /api/i18n/<locale>                       -> Bilingual i18n catalog (`en` or `zh-CN`)
  GET  /api/reviewers                           -> Fictional demo reviewer roles (LG-EXP-10.1)
  GET  /api/policy-dev/cases                    -> List 65 locked `policy-dev` synthetic claims
  GET  /api/policy-dev/cases/<case_id>          -> Case detail + deterministic policy audit + Draft preview + audit log
  GET  /api/policy-dev/cases/<case_id>/image    -> Original CORD v2 image bytes for locked `policy-dev` case
  POST /api/policy-dev/cases/<case_id>/review   -> Human confirmation (approve / reject / edit + re-run rules) -> AuditLog
  GET  /api/audit/<claim_id>                    -> Append-only audit events for a claim
  GET  /api/dev/samples                         -> List CORD v2 `dev` samples & cached extraction status
  GET  /api/dev/samples/<idx>                   -> Metadata + cached extraction result for one `dev` sample
  GET  /api/dev/samples/<idx>/image             -> Raw receipt image bytes for one `dev` sample
  POST /api/dev/samples/<idx>/extract           -> Trigger live extraction for one `dev` sample (budget-guarded)
  GET  /                                        -> Bilingual review workspace (`?lang=en|zh-CN`)
  GET  /static/<file>                           -> Local CSS / JS assets

Sealed splits (`test`, `policy-heldout`) are strictly forbidden (HTTP 403).
"""

from __future__ import annotations

import copy
import html
import json
import os
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import parse_qs, unquote, urlsplit

from expense_audit_agent import POLICY_VERSION, __version__
from expense_audit_agent.data.cord import (
    CordDatasetLoader,
    DEFAULT_DATA_DIR,
    DEFAULT_MANIFEST_PATH,
    SealedSplitAccessError,
)
from expense_audit_agent.erp import (
    DEFAULT_ERPNEXT_ENV_PATH,
    ERPClientError,
    ERPDraftGuardrailError,
    ERPNextClient,
    StubERPClient,
    load_erp_config,
)
from expense_audit_agent.eval.dev_eval import DEFAULT_RESULTS_DIR
from expense_audit_agent.eval.policy_dev_builder import DEFAULT_POLICY_DEV_PATH
from expense_audit_agent.extract.extractor import ReceiptExtractionError, ReceiptExtractor
from expense_audit_agent.extract.normalize import normalize_amount, normalize_currency, normalize_date, normalize_merchant
from expense_audit_agent.llm.client import LLMConfig, LLMConfigError, LLMRequestError, OpenAICompatibleClient
from expense_audit_agent.obs.audit_log import AuditLog, DEFAULT_AUDIT_LOG_PATH
from expense_audit_agent.obs.budget import (
    DEFAULT_USAGE_PATH,
    WEEK2_SOFT_STOP_USD,
    BudgetExceededError,
    BudgetTracker,
    redact_secrets,
)
from expense_audit_agent.policy.engine import ClaimContext, PolicyEngine
from expense_audit_agent.review_ui.i18n import (
    DEFAULT_LOCALE,
    SUPPORTED_LOCALES,
    default_i18n_dir,
    flatten_keys,
    load_catalog,
    resolve_locale,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}

_DEV_SAMPLE_RE = re.compile(r"^/api/dev/samples/(\d+)$")
_DEV_IMAGE_RE = re.compile(r"^/api/dev/samples/(\d+)/image$")
_DEV_EXTRACT_RE = re.compile(r"^/api/dev/samples/(\d+)/extract$")
_POLICY_CASE_RE = re.compile(r"^/api/policy-dev/cases/([A-Za-z0-9_-]+)$")
_POLICY_IMAGE_RE = re.compile(r"^/api/policy-dev/cases/([A-Za-z0-9_-]+)/image$")
_POLICY_REVIEW_RE = re.compile(r"^/api/policy-dev/cases/([A-Za-z0-9_-]+)/review$")
_AUDIT_CLAIM_RE = re.compile(r"^/api/audit/([A-Za-z0-9_-]+)$")


def _is_sealed_route(path: str) -> bool:
    lowered = path.lower()
    return (
        lowered.startswith("/api/test")
        or "heldout" in lowered
        or "held-out" in lowered
        or "cord-v2-test-" in lowered
    )


def render_index_html(locale: str, i18n_dir: Path | None = None) -> str:
    """Server-render initial localized copy into the bilingual review page template."""
    resolved = resolve_locale(locale)
    catalog = load_catalog(resolved, i18n_dir=i18n_dir)
    flat = flatten_keys(catalog)
    template = (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    replacements = {
        "__LOCALE__": resolved,
        "__APP_TITLE__": flat["app.title"],
        "__FICTIONAL_BADGE__": flat["app.fictional_badge"],
        "__APP_SUBTITLE__": flat["app.subtitle"],
        "__LANG_SWITCH_LABEL__": flat["app.lang_switch_label"],
        "__STATUS_SECTION_TITLE__": flat["status.section_title"],
        "__STATUS_HEALTH_LABEL__": flat["status.health_label"],
        "__STATUS_HEALTH_LOADING__": flat["status.health_loading"],
        "__STATUS_POLICY_LABEL__": flat["status.policy_label"],
        "__STATUS_LLM_MODE_LABEL__": flat["status.llm_mode_label"],
        "__STATUS_LLM_MODE_STUB__": flat["status.llm_mode_stub"],
        "__STATUS_LLM_CONFIG_LABEL__": flat["status.llm_config_label"],
        "__STATUS_LLM_CONFIG_INCOMPLETE__": flat["status.llm_config_incomplete"],
        "__STATUS_ERP_LABEL__": flat["status.erp_label"],
        "__STATUS_ERP_LOADING__": flat["status.erp_loading"],
        "__STATUS_BUDGET_LABEL__": flat["status.budget_label"],
        "__STATUS_BUDGET_STATUS_OK__": flat["status.budget_status_ok"],
        "__STATUS_BUDGET_CAP_NOTE__": flat["status.budget_cap_note"],
        "__PANELS_RECEIPT_TITLE__": flat["panels.receipt_title"],
        "__PANELS_RECEIPT_BADGE__": flat["panels.receipt_badge"],
        "__PANELS_RECEIPT_PLACEHOLDER__": flat["panels.receipt_placeholder"],
        "__PANELS_EXTRACT_TITLE__": flat["panels.extract_title"],
        "__PANELS_EXTRACT_BADGE__": flat["panels.extract_badge"],
        "__PANELS_EXTRACT_PLACEHOLDER__": flat["panels.extract_placeholder"],
        "__PANELS_POLICY_TITLE__": flat["panels.policy_title"],
        "__PANELS_POLICY_BADGE__": flat["panels.policy_badge"],
        "__PANELS_POLICY_PLACEHOLDER__": flat["panels.policy_placeholder"],
        "__PANELS_DECISION_TITLE__": flat["panels.decision_title"],
        "__PANELS_DECISION_BADGE__": flat["panels.decision_badge"],
        "__PANELS_DECISION_PLACEHOLDER__": flat["panels.decision_placeholder"],
        "__REVIEW_MODE_LABEL__": flat["review.mode_label"],
        "__REVIEW_SAMPLE_LABEL__": flat["review.sample_label"],
        "__REVIEW_ACTOR_LABEL__": flat["review.actor_label"],
        "__REVIEW_EXTRACT_BUTTON__": flat["review.extract_button"],
        "__REVIEW_SEALED_NOTICE__": flat["review.sealed_notice"],
        "__FOOTER_DISCLAIMER__": flat["footer.disclaimer"],
        "__FOOTER_CREDITS__": flat["footer.credits"],
    }
    rendered = template
    for token, value in replacements.items():
        rendered = rendered.replace(token, html.escape(value, quote=True))
    return rendered


class ReviewUIAppServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying app dependencies for clean testability."""

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        i18n_dir: Optional[Path] = None,
        usage_path: Path = DEFAULT_USAGE_PATH,
        audit_log_path: Path = DEFAULT_AUDIT_LOG_PATH,
        environ: Optional[Mapping[str, str]] = None,
        default_locale: str = DEFAULT_LOCALE,
        data_dir: Path = DEFAULT_DATA_DIR,
        manifest_path: Path = DEFAULT_MANIFEST_PATH,
        results_dir: Path = DEFAULT_RESULTS_DIR,
        policy_dev_path: Path = DEFAULT_POLICY_DEV_PATH,
        cord_loader: Optional[Any] = None,
        extractor_override: Optional[Any] = None,
        policy_engine: Optional[PolicyEngine] = None,
        erp_client: Optional[ERPNextClient] = None,
        stub_erp_client: Optional[StubERPClient] = None,
        erp_env_path: Optional[Path] = None,
    ) -> None:
        self.i18n_dir = default_i18n_dir() if i18n_dir is None else Path(i18n_dir)
        self.budget_tracker = BudgetTracker(
            usage_path=usage_path,
            soft_stop_usd=WEEK2_SOFT_STOP_USD,
        )
        self.audit_log = AuditLog(log_path=audit_log_path)
        self.policy_engine = policy_engine if policy_engine is not None else PolicyEngine()
        self.environ = environ
        self.default_locale = resolve_locale(default_locale)
        self.results_dir = Path(results_dir)
        self.policy_dev_path = Path(policy_dev_path)
        self.cord_loader = (
            cord_loader
            if cord_loader is not None
            else CordDatasetLoader(data_dir=data_dir, manifest_path=manifest_path)
        )
        self.extractor_override = extractor_override
        self._explicit_erp_client = erp_client is not None
        if erp_client is not None:
            self.erp_client = erp_client
        elif erp_env_path is not None:
            self.erp_client = ERPNextClient(
                load_erp_config(env_file=Path(erp_env_path), environ=environ),
                catalog=self.policy_engine.catalog,
                timeout_seconds=10.0,
            )
        elif environ is None:
            self.erp_client = ERPNextClient(
                load_erp_config(env_file=DEFAULT_ERPNEXT_ENV_PATH),
                catalog=self.policy_engine.catalog,
                timeout_seconds=10.0,
            )
        else:
            self.erp_client = ERPNextClient(
                load_erp_config(env_file=None, environ=environ),
                catalog=self.policy_engine.catalog,
                timeout_seconds=10.0,
            )
        self.stub_erp_client = (
            stub_erp_client
            if stub_erp_client is not None
            else StubERPClient(catalog=self.policy_engine.catalog)
        )
        self.live_extractions: Dict[int, Dict[str, Any]] = {}
        # In-memory working overrides for edited policy-dev cases (original JSON on disk stays immutable).
        self.policy_dev_overrides: Dict[str, Dict[str, Any]] = {}
        self.human_decisions: Dict[str, Dict[str, Any]] = {}
        self.erp_draft_results: Dict[str, Dict[str, Any]] = {}
        super().__init__(server_address, ReviewUIRequestHandler)

    def _load_policy_dev_cases_raw(self) -> Dict[str, Dict[str, Any]]:
        if not self.policy_dev_path.exists():
            return {}
        data = json.loads(self.policy_dev_path.read_text(encoding="utf-8"))
        out: Dict[str, Dict[str, Any]] = {}
        for item in data.get("cases", []):
            cid = str(item["case_id"])
            out[cid] = item
        return out

    def _get_working_policy_case(self, case_id: str) -> Dict[str, Any]:
        if case_id in self.policy_dev_overrides:
            return self.policy_dev_overrides[case_id]
        cases = self._load_policy_dev_cases_raw()
        if case_id not in cases:
            raise KeyError(case_id)
        return copy.deepcopy(cases[case_id])

    def list_policy_dev_cases(self) -> Dict[str, Any]:
        cases = self._load_policy_dev_cases_raw()
        items: List[Dict[str, Any]] = []
        for cid, raw_case in cases.items():
            working = self.policy_dev_overrides.get(cid, raw_case)
            claim = ClaimContext.from_dict(working["claim_context"])
            audit = self.policy_engine.evaluate(working["receipt"], claim)
            human_state = self.human_decisions.get(cid)
            items.append(
                {
                    "case_id": cid,
                    "cord_sample_id": working["cord_sample_id"],
                    "scenario_tag": working.get("scenario_tag"),
                    "decision": audit.decision,
                    "recommendation": audit.recommendation,
                    "risk_level": audit.risk_level,
                    "triggered_clause_count": len(audit.triggered_clause_ids),
                    "human_status": human_state["action"] if human_state else None,
                    "image_url": f"/api/policy-dev/cases/{cid}/image",
                }
            )
        return {
            "split": "policy-dev",
            "policy_version": self.policy_engine.catalog.policy_version,
            "test_split_sealed": True,
            "policy_heldout_sealed": True,
            "total": len(items),
            "cases": items,
        }

    def get_policy_dev_case_detail(self, case_id: str) -> Dict[str, Any]:
        working = self._get_working_policy_case(case_id)
        claim = ClaimContext.from_dict(working["claim_context"])
        audit = self.policy_engine.evaluate(working["receipt"], claim)
        audit_events = self.audit_log.query_by_claim(claim.claim_id)
        return {
            "case_id": case_id,
            "cord_sample_id": working["cord_sample_id"],
            "split": "policy-dev",
            "scenario_tag": working.get("scenario_tag"),
            "image_url": f"/api/policy-dev/cases/{case_id}/image",
            "receipt": working["receipt"],
            "claim_context": working["claim_context"],
            "audit_result": audit.to_dict(),
            "human_review": self.human_decisions.get(case_id),
            "erp_draft_result": self.erp_draft_results.get(case_id),
            "audit_timeline": audit_events,
        }

    def submit_policy_dev_review(self, case_id: str, body: Mapping[str, Any]) -> tuple[HTTPStatus, Dict[str, Any]]:
        working = self._get_working_policy_case(case_id)
        action = str(body.get("action") or "").strip().lower()
        actor_id = str(body.get("actor_id") or "").strip()
        reason = str(body.get("reason") or "").strip()
        request_id = str(body.get("request_id") or "").strip() or None
        erp_mode = str(body.get("erp_mode") or "auto").strip().lower()

        if action not in ("approve", "reject", "edit"):
            return HTTPStatus.BAD_REQUEST, {
                "error": "invalid_action",
                "message": "action must be one of: approve, reject, edit.",
            }

        if erp_mode not in ("auto", "erpnext", "stub"):
            return HTTPStatus.BAD_REQUEST, {
                "error": "invalid_erp_mode",
                "message": "erp_mode must be one of: auto, erpnext, stub.",
            }

        actor = self.policy_engine.employees.get_employee(actor_id)
        if actor is None or not actor.can_confirm_claims:
            return HTTPStatus.FORBIDDEN, {
                "error": "reviewer_role_forbidden",
                "message": "Only active ap_accountant or finance_manager roles may confirm, reject, or edit claims (LG-EXP-10.1).",
            }

        if action in ("reject", "edit") and not reason:
            return HTTPStatus.BAD_REQUEST, {
                "error": "reason_required",
                "message": "A non-empty reason is required when rejecting a claim or editing fields.",
            }

        edited_fields: Optional[Dict[str, Any]] = None
        if action == "edit":
            edits = body.get("edits")
            if not isinstance(edits, Mapping) or not edits:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "edits_required",
                    "message": "edits object must be provided for action='edit'.",
                }
            edited_fields = {}
            receipt = working["receipt"]
            claim_ctx = working["claim_context"]

            if "merchant" in edits:
                new_m = str(edits["merchant"]).strip() or None
                edited_fields["merchant"] = {"before": receipt.get("merchant_raw"), "after": new_m}
                receipt["merchant_raw"] = new_m
                receipt["merchant"] = normalize_merchant(new_m)
            if "date" in edits:
                new_d = str(edits["date"]).strip() or None
                edited_fields["date"] = {"before": receipt.get("date"), "after": normalize_date(new_d) or new_d}
                receipt["date_raw"] = new_d
                receipt["date"] = normalize_date(new_d)
            if "currency" in edits:
                new_c = str(edits["currency"]).strip() or None
                norm_c = normalize_currency(new_c) or new_c
                edited_fields["currency"] = {"before": receipt.get("currency"), "after": norm_c}
                receipt["currency_raw"] = new_c
                receipt["currency"] = norm_c
                claim_ctx["claimed_currency"] = norm_c
            if "total" in edits:
                raw_t = str(edits["total"]).strip()
                norm_t = normalize_amount(raw_t, currency=str(receipt.get("currency") or "IDR"))
                val_t = str(norm_t) if norm_t is not None else (raw_t or None)
                edited_fields["total"] = {"before": receipt.get("total"), "after": val_t}
                receipt["total_raw"] = raw_t or None
                receipt["total"] = val_t
            if "claimed_amount" in edits:
                raw_ca = str(edits["claimed_amount"]).strip()
                edited_fields["claimed_amount"] = {"before": claim_ctx.get("claimed_amount"), "after": raw_ca}
                claim_ctx["claimed_amount"] = raw_ca
            if "category" in edits:
                new_cat = str(edits["category"]).strip().upper()
                edited_fields["category"] = {"before": claim_ctx.get("category"), "after": new_cat}
                claim_ctx["category"] = new_cat
            if "business_purpose" in edits:
                new_bp = str(edits["business_purpose"]).strip()
                edited_fields["business_purpose"] = {"before": claim_ctx.get("business_purpose"), "after": new_bp}
                claim_ctx["business_purpose"] = new_bp
            if "pre_approval_code" in edits:
                new_pre = str(edits["pre_approval_code"]).strip() or None
                edited_fields["pre_approval_code"] = {"before": claim_ctx.get("pre_approval_code"), "after": new_pre}
                claim_ctx["pre_approval_code"] = new_pre

            self.policy_dev_overrides[case_id] = working

        claim = ClaimContext.from_dict(working["claim_context"])
        audit_res = self.policy_engine.evaluate(working["receipt"], claim)
        extraction_summary = {
            "cord_sample_id": working["cord_sample_id"],
            "merchant": working["receipt"].get("merchant"),
            "date": working["receipt"].get("date"),
            "currency": working["receipt"].get("currency"),
            "total": working["receipt"].get("total"),
            "line_item_count": len(working["receipt"].get("line_items") or []),
        }
        event_type_map = {
            "approve": "human_review_approved",
            "reject": "human_review_rejected",
            "edit": "human_review_edited",
        }

        erp_draft_dict: Optional[Dict[str, Any]] = None
        if action == "approve":
            use_live = erp_mode == "erpnext" or (
                erp_mode == "auto" and (self._explicit_erp_client or self.erp_client.config.is_configured)
            )
            if use_live and not self.erp_client.config.is_configured:
                err_msg = "Local ERPNext is not configured (.local/erpnext.env missing). Switch to Stub mode for offline demo."
                self.audit_log.append(
                    claim_id=claim.claim_id,
                    event_type="erp_draft_failed",
                    actor_id=actor.employee_id,
                    actor_role=actor.app_role,
                    policy_version=audit_res.policy_version,
                    policy_hash=audit_res.policy_hash,
                    extraction_summary=extraction_summary,
                    decision=audit_res.decision,
                    recommendation=audit_res.recommendation,
                    risk_level=audit_res.risk_level,
                    triggered_clauses=[f.to_dict() for f in audit_res.findings],
                    human_action="approve",
                    reason=err_msg,
                    erp_mode="erpnext",
                    request_id=request_id,
                )
                return HTTPStatus.SERVICE_UNAVAILABLE, {
                    "error": "erp_offline",
                    "erp_offline": True,
                    "suggest_stub": True,
                    "message": err_msg,
                }

            target_client = self.erp_client if use_live else self.stub_erp_client
            target_mode = "erpnext" if use_live else "stub"
            try:
                draft_res = target_client.create_draft_expense_claim(
                    claim,
                    audit_res,
                    receipt=working["receipt"],
                    reviewer_note=reason,
                    human_action="approve",
                    docstatus=0,
                    approval_status="Draft",
                )
            except ERPDraftGuardrailError as exc:
                safe_msg = redact_secrets(str(exc))
                self.audit_log.append(
                    claim_id=claim.claim_id,
                    event_type="guardrail_triggered",
                    actor_id=actor.employee_id,
                    actor_role=actor.app_role,
                    policy_version=audit_res.policy_version,
                    policy_hash=audit_res.policy_hash,
                    extraction_summary=extraction_summary,
                    decision=audit_res.decision,
                    recommendation=audit_res.recommendation,
                    risk_level=audit_res.risk_level,
                    triggered_clauses=[f.to_dict() for f in audit_res.findings],
                    human_action="approve",
                    reason=safe_msg,
                    erp_mode=target_mode,
                    request_id=request_id,
                )
                return HTTPStatus.CONFLICT, {
                    "error": "erp_guardrail_blocked",
                    "message": safe_msg,
                    "triggered_clause_ids": audit_res.triggered_clause_ids,
                }
            except ERPClientError as exc:
                safe_msg = redact_secrets(str(exc))
                self.audit_log.append(
                    claim_id=claim.claim_id,
                    event_type="erp_draft_failed",
                    actor_id=actor.employee_id,
                    actor_role=actor.app_role,
                    policy_version=audit_res.policy_version,
                    policy_hash=audit_res.policy_hash,
                    extraction_summary=extraction_summary,
                    decision=audit_res.decision,
                    recommendation=audit_res.recommendation,
                    risk_level=audit_res.risk_level,
                    triggered_clauses=[f.to_dict() for f in audit_res.findings],
                    human_action="approve",
                    reason=safe_msg,
                    erp_mode=target_mode,
                    request_id=request_id,
                )
                return HTTPStatus.SERVICE_UNAVAILABLE, {
                    "error": "erp_offline",
                    "erp_offline": True,
                    "suggest_stub": True,
                    "message": safe_msg,
                }

            erp_draft_dict = draft_res.to_dict()
            self.erp_draft_results[case_id] = erp_draft_dict

        event = self.audit_log.append(
            claim_id=claim.claim_id,
            event_type=event_type_map[action],
            actor_id=actor.employee_id,
            actor_role=actor.app_role,
            policy_version=audit_res.policy_version,
            policy_hash=audit_res.policy_hash,
            extraction_summary=extraction_summary,
            decision=audit_res.decision,
            recommendation=audit_res.recommendation,
            risk_level=audit_res.risk_level,
            triggered_clauses=[f.to_dict() for f in audit_res.findings],
            human_action=action,
            reason=reason or None,
            edited_fields=edited_fields,
            erp_draft_docstatus=0 if action == "approve" else None,
            erp_doc_name=erp_draft_dict["erp_doc_name"] if erp_draft_dict else None,
            erp_deduplicated=erp_draft_dict["deduplicated"] if erp_draft_dict else None,
            erp_mode=erp_draft_dict["mode"] if erp_draft_dict else None,
            request_id=request_id,
        )
        self.human_decisions[case_id] = {
            "action": action,
            "actor_id": actor.employee_id,
            "actor_name": actor.full_name,
            "actor_role": actor.app_role,
            "reason": reason or None,
            "event_id": event.event_id,
            "request_id": event.request_id,
            "timestamp": event.timestamp,
            "erp_draft_ready": action == "approve",
            "erp_doc_name": erp_draft_dict["erp_doc_name"] if erp_draft_dict else None,
            "erp_mode": erp_draft_dict["mode"] if erp_draft_dict else None,
            "deduplicated": erp_draft_dict["deduplicated"] if erp_draft_dict else None,
        }
        detail = self.get_policy_dev_case_detail(case_id)
        detail["last_audit_event"] = event.to_dict()
        return HTTPStatus.OK, detail

    def _load_cached_eval_map(self) -> tuple[Optional[str], Dict[int, Dict[str, Any]]]:
        """Load predictions from the most recently modified `eval/results/dev-*.json` file."""
        if not self.results_dir.exists():
            return None, {}
        candidates = sorted(
            self.results_dir.glob("dev-*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for path in candidates:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if data.get("split") != "dev" or not isinstance(data.get("records"), list):
                continue
            mapping: Dict[int, Dict[str, Any]] = {}
            for rec in data["records"]:
                if isinstance(rec, dict) and isinstance(rec.get("index"), int):
                    mapping[rec["index"]] = rec
            return str(data.get("version") or path.stem), mapping
        return None, {}

    def _safe_dev_count(self) -> int:
        try:
            return int(self.cord_loader.dev_count())
        except Exception:
            return 0

    def list_dev_samples(self) -> Dict[str, Any]:
        count = self._safe_dev_count()
        version, cached = self._load_cached_eval_map()
        samples: List[Dict[str, Any]] = []
        for idx in range(count):
            rec = self.live_extractions.get(idx) or cached.get(idx)
            has_pred = bool(rec and rec.get("prediction"))
            samples.append(
                {
                    "index": idx,
                    "sample_id": f"cord-v2-dev-{idx:03d}",
                    "split": "dev",
                    "image_url": f"/api/dev/samples/{idx}/image",
                    "has_extraction": has_pred,
                    "source": "live" if idx in self.live_extractions else ("cached" if has_pred else None),
                    "total_preview": (rec["prediction"].get("total") if has_pred else None),
                }
            )
        return {
            "split": "dev",
            "test_split_sealed": True,
            "total": count,
            "eval_version": version,
            "samples": samples,
        }

    def get_dev_sample_detail(self, index: int) -> Dict[str, Any]:
        sample = self.cord_loader.load_dev_sample(index)
        version, cached = self._load_cached_eval_map()
        if index in self.live_extractions:
            rec = self.live_extractions[index]
            source = "live"
        elif index in cached:
            rec = cached[index]
            source = "cached"
        else:
            rec = None
            source = None
        return {
            "index": sample.index,
            "sample_id": sample.sample_id,
            "split": "dev",
            "image_url": f"/api/dev/samples/{sample.index}/image",
            "image_mime": sample.image_mime,
            "image_bytes": len(sample.image_bytes),
            "eval_version": version,
            "source": source,
            "prediction": rec.get("prediction") if rec else None,
            "error": rec.get("error") if rec else None,
        }

    def run_live_extraction_for_dev_sample(self, index: int) -> Dict[str, Any]:
        sample = self.cord_loader.load_dev_sample(index)
        if self.extractor_override is not None:
            extractor = self.extractor_override
        else:
            client = OpenAICompatibleClient.from_env(
                environ=self.environ,
                budget_tracker=self.budget_tracker,
                timeout_seconds=60.0,
                max_retries=1,
            )
            extractor = ReceiptExtractor(client)
        result = extractor.extract(
            sample.image_bytes,
            image_mime=sample.image_mime,
            claim_id=sample.sample_id,
            stage="extract",
        )
        record = {
            "index": sample.index,
            "sample_id": sample.sample_id,
            "prediction": result.to_dict(),
            "error": None,
        }
        self.live_extractions[index] = record
        return self.get_dev_sample_detail(index)

    def build_health_payload(self) -> Dict[str, Any]:
        llm_config = LLMConfig.from_env(environ=self.environ)
        budget_status = self.budget_tracker.get_status()
        policy_cases_count = len(self._load_policy_dev_cases_raw())

        if self._explicit_erp_client or self.erp_client.config.is_configured:
            raw_erp = self.erp_client.health_check()
            erp_status = {
                "mode": "erpnext" if raw_erp["online"] else "offline",
                "active_backend": "erpnext" if raw_erp["online"] else "stub",
                "online": bool(raw_erp["online"]),
                "configured": bool(raw_erp["configured"]),
                "base_url": raw_erp["base_url"],
                "company": raw_erp["company"],
                "employee": raw_erp["employee"],
                "stub_fallback_available": True,
                "error": raw_erp["error"],
            }
        else:
            stub_h = self.stub_erp_client.health_check()
            erp_status = {
                "mode": "stub",
                "active_backend": "stub",
                "online": False,
                "configured": False,
                "base_url": self.erp_client.config.base_url,
                "company": stub_h["company"],
                "employee": stub_h["employee"],
                "stub_fallback_available": True,
                "error": None,
            }

        return {
            "status": "ok",
            "app": "expense-audit-agent",
            "version": __version__,
            "stage": "week5-erpnext-draft-integration",
            "fictional_company": "Lumen Grove Pte. Ltd. / LumenGrid Technologies",
            "policy_version": POLICY_VERSION,
            "policy_hash": self.policy_engine.catalog.policy_hash,
            "supported_locales": list(SUPPORTED_LOCALES),
            "default_locale": self.default_locale,
            "dev_samples_available": self._safe_dev_count(),
            "policy_dev_cases_available": policy_cases_count,
            "test_split_sealed": True,
            "policy_heldout_sealed": True,
            "llm": llm_config.safe_summary(),
            "erp": erp_status,
            "budget": budget_status.to_dict(),
        }


class ReviewUIRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Week 3 review UI, policy check, confirmation, and audit log."""

    server: ReviewUIAppServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if os.environ.get("APP_ACCESS_LOG", "").lower() in ("1", "true", "yes"):
            super().log_message(format, *args)

    def _send_bytes(
        self,
        body: bytes,
        content_type: str,
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        self.send_response(int(status))
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self._send_bytes(raw, "application/json; charset=utf-8", status=status)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 1024 * 1024)).decode("utf-8", errors="replace")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object.")
        return parsed

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        path = parsed.path

        if _is_sealed_route(path):
            self._send_json(
                {
                    "error": "sealed_split_forbidden",
                    "message": "Official CORD v2 `test` and `policy-heldout` are sealed and forbidden.",
                },
                status=HTTPStatus.FORBIDDEN,
            )
            return

        if path == "/health":
            self._send_json(self.server.build_health_payload())
            return

        if path in ("/", "/index.html"):
            query = parse_qs(parsed.query)
            requested_lang = query.get("lang", [None])[0]
            locale = resolve_locale(requested_lang, fallback=self.server.default_locale)
            page = render_index_html(locale, i18n_dir=self.server.i18n_dir)
            self._send_bytes(page.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path.startswith("/api/i18n/"):
            raw_locale = unquote(path[len("/api/i18n/") :]).strip("/")
            if raw_locale not in SUPPORTED_LOCALES:
                self._send_json(
                    {
                        "error": "unsupported_locale",
                        "supported_locales": list(SUPPORTED_LOCALES),
                    },
                    status=HTTPStatus.NOT_FOUND,
                )
                return
            catalog = load_catalog(raw_locale, i18n_dir=self.server.i18n_dir)
            self._send_json(catalog)
            return

        if path == "/api/reviewers":
            reviewers = [
                {
                    "employee_id": emp.employee_id,
                    "full_name": emp.full_name,
                    "title": emp.title,
                    "app_role": emp.app_role,
                    "can_confirm_claims": emp.can_confirm_claims,
                }
                for emp in self.server.policy_engine.employees.list_reviewers()
            ]
            self._send_json({"reviewers": reviewers})
            return

        if path == "/api/policy-dev/cases":
            self._send_json(self.server.list_policy_dev_cases())
            return

        m_pimg = _POLICY_IMAGE_RE.match(path)
        if m_pimg:
            case_id = m_pimg.group(1)
            try:
                working = self.server._get_working_policy_case(case_id)
                sample = self.server.cord_loader.load_policy_dev_sample(working["cord_sample_id"])
            except SealedSplitAccessError as exc:
                self._send_json({"error": "sealed_split_forbidden", "message": str(exc)}, status=HTTPStatus.FORBIDDEN)
                return
            except (KeyError, IndexError, FileNotFoundError):
                self._send_json({"error": "case_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_bytes(sample.image_bytes, sample.image_mime)
            return

        m_pcase = _POLICY_CASE_RE.match(path)
        if m_pcase:
            case_id = m_pcase.group(1)
            try:
                detail = self.server.get_policy_dev_case_detail(case_id)
            except KeyError:
                self._send_json({"error": "case_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json(detail)
            return

        m_audit = _AUDIT_CLAIM_RE.match(path)
        if m_audit:
            claim_id = m_audit.group(1)
            self._send_json(
                {
                    "claim_id": claim_id,
                    "events": self.server.audit_log.query_by_claim(claim_id),
                }
            )
            return

        if path == "/api/dev/samples":
            self._send_json(self.server.list_dev_samples())
            return

        m_img = _DEV_IMAGE_RE.match(path)
        if m_img:
            idx = int(m_img.group(1))
            try:
                sample = self.server.cord_loader.load_dev_sample(idx)
            except (IndexError, FileNotFoundError):
                self._send_json({"error": "sample_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_bytes(sample.image_bytes, sample.image_mime)
            return

        m_detail = _DEV_SAMPLE_RE.match(path)
        if m_detail:
            idx = int(m_detail.group(1))
            try:
                detail = self.server.get_dev_sample_detail(idx)
            except (IndexError, FileNotFoundError):
                self._send_json({"error": "sample_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json(detail)
            return

        if path.startswith("/static/"):
            rel_name = unquote(path[len("/static/") :])
            if "/" in rel_name or "\\" in rel_name or ".." in rel_name or not rel_name:
                self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            asset_path = (STATIC_DIR / rel_name).resolve()
            if asset_path.parent != STATIC_DIR.resolve() or not asset_path.is_file():
                self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            content_type = CONTENT_TYPES.get(asset_path.suffix.lower(), "application/octet-stream")
            self._send_bytes(asset_path.read_bytes(), content_type)
            return

        self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        path = parsed.path

        if _is_sealed_route(path):
            self._send_json({"error": "sealed_split_forbidden"}, status=HTTPStatus.FORBIDDEN)
            return

        m_rev = _POLICY_REVIEW_RE.match(path)
        if m_rev:
            case_id = m_rev.group(1)
            try:
                body = self._read_json_body()
            except (json.JSONDecodeError, ValueError) as exc:
                self._send_json({"error": "invalid_json", "message": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                status, payload = self.server.submit_policy_dev_review(case_id, body)
            except KeyError:
                self._send_json({"error": "case_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json(payload, status=status)
            return

        m_ext = _DEV_EXTRACT_RE.match(path)
        if m_ext:
            idx = int(m_ext.group(1))
            try:
                detail = self.server.run_live_extraction_for_dev_sample(idx)
            except (IndexError, FileNotFoundError):
                self._send_json({"error": "sample_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            except BudgetExceededError as exc:
                self._send_json({"error": "budget_exceeded", "message": str(exc)}, status=HTTPStatus.PAYMENT_REQUIRED)
                return
            except LLMConfigError as exc:
                self._send_json({"error": "llm_not_configured", "message": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            except (ReceiptExtractionError, LLMRequestError) as exc:
                self._send_json({"error": "extraction_failed", "message": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
                return
            self._send_json(detail)
            return

        self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    i18n_dir: Optional[Path] = None,
    usage_path: Path = DEFAULT_USAGE_PATH,
    audit_log_path: Path = DEFAULT_AUDIT_LOG_PATH,
    environ: Optional[Mapping[str, str]] = None,
    default_locale: str = DEFAULT_LOCALE,
    data_dir: Path = DEFAULT_DATA_DIR,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    policy_dev_path: Path = DEFAULT_POLICY_DEV_PATH,
    cord_loader: Optional[Any] = None,
    extractor_override: Optional[Any] = None,
    policy_engine: Optional[PolicyEngine] = None,
    erp_client: Optional[ERPNextClient] = None,
    stub_erp_client: Optional[StubERPClient] = None,
    erp_env_path: Optional[Path] = None,
) -> ReviewUIAppServer:
    return ReviewUIAppServer(
        (host, port),
        i18n_dir=i18n_dir,
        usage_path=usage_path,
        audit_log_path=audit_log_path,
        environ=environ,
        default_locale=default_locale,
        data_dir=data_dir,
        manifest_path=manifest_path,
        results_dir=results_dir,
        policy_dev_path=policy_dev_path,
        cord_loader=cord_loader,
        extractor_override=extractor_override,
        policy_engine=policy_engine,
        erp_client=erp_client,
        stub_erp_client=stub_erp_client,
        erp_env_path=erp_env_path,
    )


def main() -> None:
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "8000"))
    default_locale = os.environ.get("APP_DEFAULT_LOCALE", DEFAULT_LOCALE)
    server = create_server(host=host, port=port, default_locale=default_locale)
    print(f"expense-audit-agent Week 5 review UI listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
