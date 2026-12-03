"""Tests for the Week 1 OpenAI-compatible LLM client shell."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from expense_audit_agent.llm.client import (
    LLMConfig,
    LLMConfigError,
    OpenAICompatibleClient,
    Week1StubNotEnabledError,
)
from expense_audit_agent.obs.budget import BudgetExceededError, BudgetTracker, UsageEntry


class TestLLMClientShell(unittest.TestCase):
    def test_reads_only_three_llm_env_vars(self) -> None:
        env = {
            "OPENAI_API_KEY": "should-be-ignored",
            "OPENROUTER_API_KEY": "should-be-ignored",
            "LLM_BASE_URL": "https://example.invalid/v1",
            "LLM_API_KEY": "fake-test-key-001",
            "LLM_MODEL": "custom-model-a",
        }
        cfg = LLMConfig.from_env(environ=env)
        self.assertTrue(cfg.is_configured)
        self.assertEqual(cfg.model, "custom-model-a")
        self.assertEqual(
            cfg.chat_completions_url(),
            "https://example.invalid/v1/chat/completions",
        )

    def test_ignores_vendor_specific_env_when_llm_vars_missing(self) -> None:
        env = {
            "OPENAI_API_KEY": "ignored-key",
            "DEEPSEEK_API_KEY": "ignored-key",
            "OPENROUTER_API_KEY": "ignored-key",
        }
        cfg = LLMConfig.from_env(environ=env)
        self.assertFalse(cfg.is_configured)
        with self.assertRaises(LLMConfigError):
            cfg.validate_for_call()

    def test_swapping_env_changes_endpoint_and_model(self) -> None:
        env_a = {
            "LLM_BASE_URL": "https://provider-a.example",
            "LLM_API_KEY": "dummy-a",
            "LLM_MODEL": "model-alpha",
        }
        env_b = {
            "LLM_BASE_URL": "https://provider-b.example/custom/v1",
            "LLM_API_KEY": "dummy-b",
            "LLM_MODEL": "model-beta",
        }
        with tempfile.TemporaryDirectory() as tmp:
            tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
            req_a = OpenAICompatibleClient.from_env(env_a, tracker).dry_run_chat_completions(
                [{"role": "user", "content": "ping"}]
            )
            req_b = OpenAICompatibleClient.from_env(env_b, tracker).dry_run_chat_completions(
                [{"role": "user", "content": "ping"}]
            )
            self.assertEqual(
                req_a["request"]["url"],
                "https://provider-a.example/v1/chat/completions",
            )
            self.assertEqual(req_a["request"]["body"]["model"], "model-alpha")
            self.assertEqual(
                req_b["request"]["url"],
                "https://provider-b.example/custom/v1/chat/completions",
            )
            self.assertEqual(req_b["request"]["body"]["model"], "model-beta")
            self.assertFalse(req_a["network_called"])

    def test_api_key_never_exposed_in_repr_summary_or_dry_run(self) -> None:
        secret = "sk-do-not-leak-987654321"
        env = {
            "LLM_BASE_URL": "https://user:pass@api.example.invalid/v1?token=secretquery",
            "LLM_API_KEY": secret,
            "LLM_MODEL": "test-model",
        }
        cfg = LLMConfig.from_env(environ=env)
        self.assertNotIn(secret, repr(cfg))
        self.assertNotIn("secretquery", repr(cfg))
        self.assertNotIn("pass", repr(cfg))

        summary = cfg.safe_summary()
        self.assertNotIn(secret, str(summary))
        self.assertEqual(summary["base_url_host"], "api.example.invalid")
        self.assertTrue(summary["api_key_configured"])

        with tempfile.TemporaryDirectory() as tmp:
            tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
            preview = OpenAICompatibleClient(cfg, tracker).dry_run_chat_completions(
                [{"role": "user", "content": "hello"}]
            )
            self.assertNotIn(secret, str(preview))
            self.assertEqual(
                preview["request"]["headers"]["Authorization"],
                "Bearer ***REDACTED***",
            )

    def test_week1_stub_refuses_live_call_and_enforces_budget_first(self) -> None:
        env = {
            "LLM_BASE_URL": "https://api.example.invalid",
            "LLM_API_KEY": "dummy-key",
            "LLM_MODEL": "deepseek-flash",
        }
        with tempfile.TemporaryDirectory() as tmp:
            tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
            client = OpenAICompatibleClient.from_env(env, tracker)

            with self.assertRaises(Week1StubNotEnabledError):
                client.chat_completions([{"role": "user", "content": "test"}])

            # Simulate reaching the USD 10.00 MVP cap: budget guard must trip first.
            tracker.record_entry(
                UsageEntry(
                    timestamp="2026-12-03T05:30:00-08:00",
                    claim_id="CLM-SIM-001",
                    stage="eval",
                    model="deepseek-flash",
                    base_url_host="api.example.invalid",
                    prompt_tokens=1000,
                    completion_tokens=500,
                    cost_usd=10.0,
                    cost_source="estimated_unreconciled",
                    pricing_reference_date="2026-12-03",
                    latency_ms=500,
                    retries=0,
                    success=True,
                )
            )
            with self.assertRaises(BudgetExceededError):
                client.chat_completions([{"role": "user", "content": "test"}])


if __name__ == "__main__":
    unittest.main()
