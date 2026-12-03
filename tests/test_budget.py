"""Tests for `.local/llm-usage.json` schema and USD 10.00 MVP budget guard."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from expense_audit_agent.obs.budget import (
    MVP_BUDGET_LIMIT_USD,
    SCHEMA_VERSION,
    BudgetExceededError,
    BudgetTracker,
    UsageEntry,
)


class TestBudgetTracker(unittest.TestCase):
    def test_missing_usage_file_reports_zero_usage_without_creating_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            usage_path = Path(tmp) / ".local" / "llm-usage.json"
            tracker = BudgetTracker(usage_path=usage_path)
            status = tracker.get_status()
            self.assertEqual(status.schema_version, SCHEMA_VERSION)
            self.assertEqual(status.budget_limit_usd, MVP_BUDGET_LIMIT_USD)
            self.assertEqual(status.total_cost_usd, 0.0)
            self.assertEqual(status.remaining_usd, 10.0)
            self.assertFalse(status.stopped)
            self.assertFalse(status.usage_file_exists)
            self.assertFalse(usage_path.exists())

    def test_record_entries_and_stop_at_10_usd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            usage_path = Path(tmp) / ".local" / "llm-usage.json"
            tracker = BudgetTracker(usage_path=usage_path)

            s1 = tracker.record_entry(
                UsageEntry(
                    timestamp="2026-12-03T05:30:00-08:00",
                    claim_id="CLM-001",
                    stage="extract",
                    model="deepseek-flash",
                    base_url_host="api.deepseek.com",
                    prompt_tokens=400,
                    completion_tokens=150,
                    cost_usd=4.25,
                    cost_source="estimated_unreconciled",
                    pricing_reference_date="2026-12-03",
                    latency_ms=610,
                    retries=0,
                    success=True,
                )
            )
            self.assertFalse(s1.stopped)
            self.assertAlmostEqual(s1.remaining_usd, 5.75)

            s2 = tracker.record_entry(
                UsageEntry(
                    timestamp="2026-12-03T05:35:00-08:00",
                    claim_id="CLM-002",
                    stage="policy",
                    model="deepseek-flash",
                    base_url_host="api.deepseek.com",
                    prompt_tokens=800,
                    completion_tokens=300,
                    cost_usd=5.75,
                    cost_source="estimated_unreconciled",
                    pricing_reference_date="2026-12-03",
                    latency_ms=920,
                    retries=1,
                    success=True,
                )
            )
            self.assertTrue(s2.stopped)
            self.assertEqual(s2.total_cost_usd, 10.0)
            self.assertEqual(s2.total_calls, 2)
            self.assertEqual(s2.total_prompt_tokens, 1200)
            self.assertEqual(s2.total_completion_tokens, 450)

            with self.assertRaises(BudgetExceededError):
                tracker.assert_within_budget()

    def test_rejects_usage_file_containing_secret_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            usage_path = Path(tmp) / "llm-usage.json"
            usage_path.write_text(
                json.dumps(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "api_key": "should-never-be-here",
                        "entries": [],
                    }
                ),
                encoding="utf-8",
            )
            tracker = BudgetTracker(usage_path=usage_path)
            with self.assertRaises(ValueError):
                tracker.get_status()


if __name__ == "__main__":
    unittest.main()
