"""Append-only local JSONL audit log (`LG-EXP-10.3`).

Stores immutable audit events under `.local/audit-log.jsonl` (gitignored).
Every written field is recursively scrubbed via `redact_secrets` and forbidden
secret keys are rejected before writing.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from expense_audit_agent.obs.budget import FORBIDDEN_KEY_SUBSTRINGS, redact_secrets

DEFAULT_AUDIT_LOG_PATH = Path(".local/audit-log.jsonl")
AUDIT_SCHEMA_VERSION = "audit-log-v1"
ALLOWED_EVENT_TYPES = frozenset(
    {
        "policy_evaluated",
        "human_review_approved",
        "human_review_rejected",
        "human_review_edited",
        "draft_preview_generated",
        "erp_draft_created",
        "erp_draft_failed",
        "guardrail_triggered",
    }
)
ALLOWED_HUMAN_ACTIONS = frozenset({None, "approve", "reject", "edit"})


def _sanitize_value(value: Any, extra_secrets: Sequence[str] = ()) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return redact_secrets(value, extra_secrets)
    if isinstance(value, Mapping):
        clean: Dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            lowered = key_str.lower()
            if any(bad in lowered for bad in FORBIDDEN_KEY_SUBSTRINGS):
                clean[key_str] = "***REDACTED***"
            else:
                clean[key_str] = _sanitize_value(v, extra_secrets)
        return clean
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(item, extra_secrets) for item in value]
    return redact_secrets(str(value), extra_secrets)


@dataclass(frozen=True)
class AuditEvent:
    """Single immutable audit log event."""

    schema_version: str
    event_id: str
    request_id: str
    timestamp: str
    claim_id: str
    event_type: str
    actor_id: str
    actor_role: str
    policy_version: str
    policy_hash: str
    extraction_summary: Dict[str, Any]
    decision: Optional[str]
    recommendation: Optional[str]
    risk_level: Optional[str]
    triggered_clauses: List[Dict[str, str]]
    human_action: Optional[str]
    reason: Optional[str]
    edited_fields: Optional[Dict[str, Any]]
    erp_draft_docstatus: Optional[int]
    erp_doc_name: Optional[str] = None
    erp_deduplicated: Optional[bool] = None
    erp_mode: Optional[str] = None
    docstatus: Optional[int] = None
    deduplicated: Optional[bool] = None
    reviewer_action: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AuditLog:
    """Append-only JSONL audit logger with per-claim querying and secret scrubbing."""

    def __init__(self, log_path: Path = DEFAULT_AUDIT_LOG_PATH) -> None:
        self.log_path = Path(log_path)

    def append(
        self,
        *,
        claim_id: str,
        event_type: str,
        actor_id: str,
        actor_role: str,
        policy_version: str,
        policy_hash: str,
        extraction_summary: Mapping[str, Any],
        decision: Optional[str] = None,
        recommendation: Optional[str] = None,
        risk_level: Optional[str] = None,
        triggered_clauses: Sequence[Mapping[str, Any]] = (),
        human_action: Optional[str] = None,
        reason: Optional[str] = None,
        edited_fields: Optional[Mapping[str, Any]] = None,
        erp_draft_docstatus: Optional[int] = None,
        erp_doc_name: Optional[str] = None,
        erp_deduplicated: Optional[bool] = None,
        erp_mode: Optional[str] = None,
        request_id: Optional[str] = None,
        extra_secrets: Sequence[str] = (),
    ) -> AuditEvent:
        """Append one sanitized event line to `.local/audit-log.jsonl`."""
        if event_type not in ALLOWED_EVENT_TYPES:
            raise ValueError(f"Unsupported audit event_type: {event_type!r}")
        if human_action not in ALLOWED_HUMAN_ACTIONS:
            raise ValueError(f"Unsupported human_action: {human_action!r}")
        if erp_draft_docstatus is not None and erp_draft_docstatus != 0:
            raise ValueError(
                f"Guardrail LG-EXP-10.2 violation: ERP draft docstatus must be 0 (got {erp_draft_docstatus!r})."
            )

        clean_clauses: List[Dict[str, str]] = []
        for item in triggered_clauses:
            clean_clauses.append(
                {
                    "clause_id": str(item.get("clause_id") or ""),
                    "outcome": str(item.get("outcome") or ""),
                    "title": redact_secrets(str(item.get("clause_title") or item.get("title") or ""), extra_secrets),
                }
            )

        event = AuditEvent(
            schema_version=AUDIT_SCHEMA_VERSION,
            event_id=str(uuid.uuid4()),
            request_id=request_id or f"req-{uuid.uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc).astimezone().isoformat(),
            claim_id=redact_secrets(str(claim_id), extra_secrets),
            event_type=event_type,
            actor_id=redact_secrets(str(actor_id), extra_secrets),
            actor_role=redact_secrets(str(actor_role), extra_secrets),
            policy_version=str(policy_version),
            policy_hash=str(policy_hash),
            extraction_summary=_sanitize_value(dict(extraction_summary), extra_secrets),
            decision=decision,
            recommendation=recommendation,
            risk_level=risk_level,
            triggered_clauses=clean_clauses,
            human_action=human_action,
            reason=redact_secrets(reason.strip(), extra_secrets) if reason else None,
            edited_fields=_sanitize_value(dict(edited_fields), extra_secrets) if edited_fields else None,
            erp_draft_docstatus=erp_draft_docstatus,
            erp_doc_name=redact_secrets(str(erp_doc_name), extra_secrets) if erp_doc_name else None,
            erp_deduplicated=erp_deduplicated,
            erp_mode=redact_secrets(str(erp_mode), extra_secrets) if erp_mode else None,
            docstatus=erp_draft_docstatus,
            deduplicated=erp_deduplicated,
            reviewer_action=human_action,
        )

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event.to_dict(), ensure_ascii=False)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return event

    def read_all(self) -> List[Dict[str, Any]]:
        """Read all appended audit events in chronological order."""
        if not self.log_path.exists():
            return []
        events: List[Dict[str, Any]] = []
        with self.log_path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                stripped = raw_line.strip()
                if not stripped:
                    continue
                events.append(json.loads(stripped))
        return events

    def query_by_claim(self, claim_id: str) -> List[Dict[str, Any]]:
        """Return all audit events matching a specific `claim_id`."""
        target = claim_id.strip()
        return [ev for ev in self.read_all() if ev.get("claim_id") == target]

    def query_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return the most recent `limit` audit events (newest last)."""
        all_events = self.read_all()
        if limit <= 0:
            return []
        return all_events[-limit:]
