"""Unit tests for append-only local JSONL audit log (`src/expense_audit_agent/obs/audit_log.py`)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from expense_audit_agent.obs.audit_log import AuditLog


class TestAuditLog(unittest.TestCase):
    def test_append_only_query_and_secret_redaction(self) -> None:
        secret = "sk-fake-audit-unit-987654321"
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / ".local" / "audit-log.jsonl"
            audit = AuditLog(log_path=log_path)

            ev1 = audit.append(
                claim_id="CLM-001",
                event_type="human_review_edited",
                actor_id="LG-EMP-001",
                actor_role="ap_accountant",
                policy_version="policy-v0.1",
                policy_hash="abc123",
                extraction_summary={"total": "50000", "api_key": secret},
                decision="flag",
                recommendation="RECOMMEND_REVIEW",
                risk_level="medium",
                triggered_clauses=[{"clause_id": "LG-EXP-7.1", "outcome": "RECOMMEND_REVIEW", "clause_title": "Mandatory Receipt Fields"}],
                human_action="edit",
                reason=f"Fixed merchant name; do not log Bearer {secret}",
                edited_fields={"merchant": {"before": None, "after": "Kopi Demo"}},
                extra_secrets=(secret,),
            )
            ev2 = audit.append(
                claim_id="CLM-001",
                event_type="human_review_approved",
                actor_id="LG-EMP-002",
                actor_role="finance_manager",
                policy_version="policy-v0.1",
                policy_hash="abc123",
                extraction_summary={"total": "50000"},
                decision="approve",
                recommendation="RECOMMEND_APPROVE",
                risk_level="low",
                human_action="approve",
                reason="Verified receipt matches travel itinerary",
                erp_draft_docstatus=0,
            )
            audit.append(
                claim_id="CLM-002",
                event_type="human_review_rejected",
                actor_id="LG-EMP-001",
                actor_role="ap_accountant",
                policy_version="policy-v0.1",
                policy_hash="abc123",
                extraction_summary={"total": "400000"},
                decision="reject",
                recommendation="RECOMMEND_VIOLATION",
                risk_level="high",
                human_action="reject",
                reason="Over single meal cap",
            )

            raw_text = log_path.read_text(encoding="utf-8")
            self.assertNotIn(secret, raw_text)
            self.assertEqual(len(raw_text.strip().splitlines()), 3)

            c1_events = audit.query_by_claim("CLM-001")
            self.assertEqual(len(c1_events), 2)
            self.assertEqual(c1_events[0]["event_id"], ev1.event_id)
            self.assertEqual(c1_events[0]["extraction_summary"]["api_key"], "***REDACTED***")
            self.assertEqual(c1_events[1]["event_id"], ev2.event_id)
            self.assertEqual(c1_events[1]["erp_draft_docstatus"], 0)

            recent = audit.query_recent(limit=2)
            self.assertEqual([e["claim_id"] for e in recent], ["CLM-001", "CLM-002"])

    def test_refuses_non_draft_docstatus_guardrail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            audit = AuditLog(log_path=Path(tmp) / "audit-log.jsonl")
            with self.assertRaises(ValueError):
                audit.append(
                    claim_id="CLM-BAD",
                    event_type="human_review_approved",
                    actor_id="LG-EMP-001",
                    actor_role="ap_accountant",
                    policy_version="policy-v0.1",
                    policy_hash="abc123",
                    extraction_summary={},
                    human_action="approve",
                    erp_draft_docstatus=1,  # Forbidden auto-submit!
                )


if __name__ == "__main__":
    unittest.main()
