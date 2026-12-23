"""Tests for OpenAI-compatible LLM client (env config, HTTP transport, retries, redaction, provider swap)."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from expense_audit_agent.llm.client import (
    LLMConfig,
    LLMConfigError,
    LLMRequestError,
    OpenAICompatibleClient,
    sanitize_messages_for_log,
)
from expense_audit_agent.llm.probe import generate_synthetic_receipt_png
from expense_audit_agent.obs.budget import BudgetExceededError, BudgetTracker, UsageEntry


class _MockOpenAIServer(ThreadingHTTPServer):
    def __init__(self, responses: List[Dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.received_requests: List[Dict[str, Any]] = []
        super().__init__(("127.0.0.1", 0), _MockOpenAIHandler)


class _MockOpenAIHandler(BaseHTTPRequestHandler):
    server: _MockOpenAIServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        self.server.received_requests.append(
            {
                "path": self.path,
                "auth_header": self.headers.get("Authorization"),
                "body": json.loads(raw),
            }
        )
        spec = self.server.responses.pop(0)
        delay = float(spec.get("delay", 0.0))
        if delay > 0:
            time.sleep(delay)
        status = int(spec.get("status", HTTPStatus.OK))
        body_bytes = json.dumps(spec.get("body", {})).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)


class TestLLMClient(unittest.TestCase):
    def _run_mock_server(self, responses: List[Dict[str, Any]]) -> tuple[_MockOpenAIServer, threading.Thread, str]:
        server = _MockOpenAIServer(responses)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        return server, thread, base_url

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

    def test_provider_switch_via_fake_base_url_env_vars(self) -> None:
        """Switching LLM_BASE_URL / LLM_API_KEY / LLM_MODEL switches target HTTP server with zero code edits."""
        resp_a = [
            {
                "status": 200,
                "body": {
                    "model": "vendor-a-model",
                    "choices": [{"finish_reason": "stop", "message": {"content": '{"ok":"a"}'}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20},
                },
            }
        ]
        resp_b = [
            {
                "status": 200,
                "body": {
                    "model": "vendor-b-model",
                    "choices": [{"finish_reason": "stop", "message": {"content": '{"ok":"b"}'}}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 30},
                },
            }
        ]
        srv_a, th_a, url_a = self._run_mock_server(resp_a)
        srv_b, th_b, url_b = self._run_mock_server(resp_b)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
                client_a = OpenAICompatibleClient.from_env(
                    {"LLM_BASE_URL": url_a, "LLM_API_KEY": "sk-fake-vendor-a-1234", "LLM_MODEL": "vendor-a-model"},
                    budget_tracker=tracker,
                )
                client_b = OpenAICompatibleClient.from_env(
                    {"LLM_BASE_URL": f"{url_b}/v1", "LLM_API_KEY": "sk-fake-vendor-b-5678", "LLM_MODEL": "vendor-b-model"},
                    budget_tracker=tracker,
                )
                out_a = client_a.chat_completions([{"role": "user", "content": "hi"}], claim_id="SWAP-A", stage="other")
                out_b = client_b.chat_completions([{"role": "user", "content": "hi"}], claim_id="SWAP-B", stage="other")

                self.assertEqual(out_a.content, '{"ok":"a"}')
                self.assertEqual(out_b.content, '{"ok":"b"}')
                self.assertEqual(srv_a.received_requests[0]["body"]["model"], "vendor-a-model")
                self.assertEqual(srv_b.received_requests[0]["body"]["model"], "vendor-b-model")
                self.assertEqual(srv_a.received_requests[0]["path"], "/v1/chat/completions")
                self.assertEqual(srv_b.received_requests[0]["path"], "/v1/chat/completions")
                self.assertEqual(tracker.get_status().total_calls, 2)
        finally:
            srv_a.shutdown()
            srv_a.server_close()
            srv_b.shutdown()
            srv_b.server_close()
            th_a.join(timeout=5)
            th_b.join(timeout=5)

    def test_retry_on_503_and_record_usage(self) -> None:
        responses = [
            {"status": 503, "body": {"error": {"message": "temporary overload"}}},
            {
                "status": 200,
                "body": {
                    "model": "deepseek-flash",
                    "choices": [{"finish_reason": "stop", "message": {"content": '{"total": 25000}'}}],
                    "usage": {
                        "prompt_tokens": 1000,
                        "completion_tokens": 200,
                        "prompt_cache_hit_tokens": 400,
                    },
                },
            },
        ]
        srv, th, base_url = self._run_mock_server(responses)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
                client = OpenAICompatibleClient.from_env(
                    {"LLM_BASE_URL": base_url, "LLM_API_KEY": "sk-fake-retry-secret-99", "LLM_MODEL": "deepseek-flash"},
                    budget_tracker=tracker,
                    max_retries=2,
                    retry_backoff_seconds=0.01,
                )
                result = client.chat_completions(
                    [{"role": "user", "content": "extract"}],
                    claim_id="RETRY-1",
                    stage="extract",
                    response_format={"type": "json_object"},
                )
                self.assertEqual(result.retries, 1)
                self.assertEqual(result.cache_hit_tokens, 400)
                self.assertGreater(result.cost_usd, 0.0)
                self.assertEqual(result.cost_source, "provider_public_pricing")
                self.assertEqual(len(srv.received_requests), 2)
                self.assertEqual(tracker.get_status().total_calls, 1)
                self.assertEqual(tracker.get_status().total_prompt_tokens, 1000)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)

    def test_error_redacts_secret_and_logs_failed_call_without_retry_on_400(self) -> None:
        secret = "sk-super-secret-value-xyz999"
        responses = [
            {
                "status": 400,
                "body": {"error": {"message": f"invalid request with Bearer {secret} and key {secret}"}},
            }
        ]
        srv, th, base_url = self._run_mock_server(responses)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                usage_path = Path(tmp) / "llm-usage.json"
                tracker = BudgetTracker(usage_path=usage_path)
                client = OpenAICompatibleClient.from_env(
                    {"LLM_BASE_URL": base_url, "LLM_API_KEY": secret, "LLM_MODEL": "deepseek-flash"},
                    budget_tracker=tracker,
                    max_retries=2,
                    retry_backoff_seconds=0.01,
                )
                with self.assertRaises(LLMRequestError) as ctx:
                    client.chat_completions([{"role": "user", "content": "bad"}], claim_id="ERR-1", stage="probe")
                self.assertEqual(ctx.exception.status_code, 400)
                self.assertNotIn(secret, str(ctx.exception))
                self.assertNotIn(secret, ctx.exception.response_body)
                self.assertNotIn(secret, json.dumps(client.last_sanitized_log))
                self.assertEqual(len(srv.received_requests), 1)
                self.assertEqual(tracker.get_status().total_calls, 1)
                self.assertNotIn(secret, usage_path.read_text(encoding="utf-8"))
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)

    def test_timeout_triggers_llm_request_error(self) -> None:
        responses = [{"status": 200, "delay": 0.4, "body": {}}]
        srv, th, base_url = self._run_mock_server(responses)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
                client = OpenAICompatibleClient.from_env(
                    {"LLM_BASE_URL": base_url, "LLM_API_KEY": "sk-timeout-fake-111", "LLM_MODEL": "deepseek-flash"},
                    budget_tracker=tracker,
                    timeout_seconds=0.05,
                    max_retries=0,
                )
                with self.assertRaises(LLMRequestError):
                    client.chat_completions([{"role": "user", "content": "slow"}], claim_id="TO-1", stage="other")
                self.assertEqual(tracker.get_status().total_calls, 1)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)

    def test_budget_soft_stop_blocks_before_http_call(self) -> None:
        env = {
            "LLM_BASE_URL": "http://127.0.0.1:9",
            "LLM_API_KEY": "sk-fake-budget-stop-123",
            "LLM_MODEL": "deepseek-flash",
        }
        with tempfile.TemporaryDirectory() as tmp:
            tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json", soft_stop_usd=1.50)
            tracker.record_entry(
                UsageEntry(
                    timestamp="2026-12-09T22:00:00-08:00",
                    claim_id="CLM-SIM-W2",
                    stage="eval",
                    model="deepseek-flash",
                    base_url_host="api.deepseek.com",
                    prompt_tokens=1000,
                    completion_tokens=500,
                    cost_usd=1.50,
                    cost_source="provider_public_pricing",
                    pricing_reference_date="2026-12-09",
                    latency_ms=400,
                    retries=0,
                    success=True,
                )
            )
            client = OpenAICompatibleClient.from_env(env, tracker)
            with self.assertRaises(BudgetExceededError):
                client.chat_completions([{"role": "user", "content": "should not send"}])

    def test_sanitize_messages_truncates_base64_and_redacts_secrets(self) -> None:
        secret = "sk-inline-secret-abcde"
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Check receipt with {secret}"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 500}},
                ],
            }
        ]
        safe = sanitize_messages_for_log(msgs, extra_secrets=(secret,))
        serialized = json.dumps(safe)
        self.assertNotIn(secret, serialized)
        self.assertIn("<base64 len=", serialized)
        self.assertNotIn("A" * 100, serialized)

    def test_synthetic_probe_png_is_valid_png(self) -> None:
        png = generate_synthetic_receipt_png()
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png), 200)

    def test_retry_on_null_content_succeeds(self) -> None:
        responses = [
            {
                "status": 200,
                "body": {
                    "model": "deepseek/deepseek-v4.1-flash-1214",
                    "choices": [{"finish_reason": "length", "message": {"content": None}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 10},
                },
            },
            {
                "status": 200,
                "body": {
                    "model": "deepseek/deepseek-v4.1-flash-1214",
                    "choices": [{"finish_reason": "stop", "message": {"content": '{"total": 10000}'}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20, "cost": 0.0001},
                },
            },
        ]
        srv, th, base_url = self._run_mock_server(responses)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
                client = OpenAICompatibleClient.from_env(
                    {"LLM_BASE_URL": base_url, "LLM_API_KEY": "sk-fake-null-retry-11", "LLM_MODEL": "deepseek/deepseek-v4.1-flash-1214"},
                    budget_tracker=tracker,
                    max_retries=1,
                    retry_backoff_seconds=0.01,
                )
                result = client.chat_completions([{"role": "user", "content": "hi"}], claim_id="NULL-1", stage="eval")
                self.assertEqual(result.content, '{"total": 10000}')
                self.assertEqual(result.retries, 1)
                self.assertEqual(result.cost_source, "provider_bill")
                self.assertEqual(len(srv.received_requests), 2)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
