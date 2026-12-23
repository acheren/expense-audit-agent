"""Week 4 unit tests: $10 MVP hard stop simulation, redaction, budget CLI, injection guardrails, retrieval & compare harness."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from expense_audit_agent.eval.run_eval import (
    compute_mode_metrics,
    run_injection_evaluation,
    run_three_way_comparison,
)
from expense_audit_agent.llm.client import OpenAICompatibleClient
from expense_audit_agent.obs.budget import (
    BudgetExceededError,
    BudgetTracker,
    UsageEntry,
    main as budget_cli_main,
    redact_secrets,
    summarize_usage,
)
from expense_audit_agent.policy.catalog import PolicyCatalog
from expense_audit_agent.policy.engine import ClaimContext
from expense_audit_agent.policy.llm_baselines import (
    LLMBaselineResult,
    parse_llm_policy_response,
    retrieve_relevant_clauses,
)
from expense_audit_agent.review_ui.server import create_server


class _CountingMockServer(ThreadingHTTPServer):
    def __init__(self) -> None:
        self.request_count = 0
        super().__init__(("127.0.0.1", 0), _CountingHandler)


class _CountingHandler(BaseHTTPRequestHandler):
    server: _CountingMockServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        self.server.request_count += 1
        body = json.dumps(
            {
                "model": "mock-model",
                "choices": [{"finish_reason": "stop", "message": {"content": '{"decision":"approve"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "cost": 0.0001},
            }
        ).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _FakeLLMBaseline:
    """Offline stub for testing unified 3-way compare harness without network calls."""

    def __init__(self, tracker: BudgetTracker) -> None:
        self.client = OpenAICompatibleClient.from_env(
            {"LLM_BASE_URL": "https://mock.example/v1", "LLM_API_KEY": "sk-fake-unit-1234", "LLM_MODEL": "mock-llm"},
            budget_tracker=tracker,
        )

    def _result(self, mode: str, claim: ClaimContext, clauses: List[str], hallucinated: List[str]) -> LLMBaselineResult:
        return LLMBaselineResult(
            claim_id=claim.claim_id,
            mode=mode,
            model="mock-llm",
            decision="reject" if clauses else "approve",
            recommendation="RECOMMEND_VIOLATION" if clauses else "RECOMMEND_APPROVE",
            risk_level="high" if clauses else "low",
            raw_clause_ids=clauses + hallucinated,
            valid_clause_ids=clauses,
            hallucinated_clause_ids=hallucinated,
            rationale="mock rationale",
            retrieved_clause_ids=["LG-EXP-1.1", "LG-EXP-3.1"],
            prompt_tokens=1000 if mode == "prompt-full" else 300,
            completion_tokens=80,
            cost_usd=0.0002 if mode == "prompt-full" else 0.00006,
            cost_source="provider_bill",
            latency_ms=800 if mode == "prompt-full" else 400,
            retries=0,
            raw_content="{}",
            parse_error=None,
        )

    def evaluate_prompt_full(self, receipt: Any, claim: ClaimContext, *, stage: str = "baseline") -> LLMBaselineResult:
        return self._result("prompt-full", claim, [], ["LG-EXP-99.9"] if claim.claim_id == "CLM-PDEV-001" else [])

    def evaluate_prompt_retrieval(self, receipt: Any, claim: ClaimContext, *, top_k: int = 8, stage: str = "baseline") -> LLMBaselineResult:
        return self._result("prompt-retrieval", claim, [], [])


class TestWeek4GuardrailsAndBaselines(unittest.TestCase):
    def test_simulated_10_usd_mvp_hard_stop_blocks_http_and_updates_health(self) -> None:
        srv = _CountingMockServer()
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                usage_path = Path(tmp) / ".local" / "llm-usage.json"
                tracker = BudgetTracker(usage_path=usage_path)
                # Simulate $9.999 spent (just below $10.00 MVP hard cap)
                tracker.record_entry(
                    UsageEntry(
                        timestamp="2026-12-22T23:55:00-08:00",
                        claim_id="SIM-1",
                        stage="baseline",
                        model="deepseek/deepseek-v4.1-flash-1214",
                        base_url_host="openrouter.ai",
                        prompt_tokens=10000,
                        completion_tokens=2000,
                        cost_usd=9.999,
                        cost_source="provider_bill",
                        pricing_reference_date="2026-12-22",
                        latency_ms=1000,
                        retries=0,
                        success=True,
                    )
                )
                self.assertFalse(tracker.get_status().stopped)

                # Push simulated cumulative spend to exact $10.00 MVP cap
                tracker.record_entry(
                    UsageEntry(
                        timestamp="2026-12-22T23:56:00-08:00",
                        claim_id="SIM-2",
                        stage="eval",
                        model="deepseek/deepseek-v4.1-flash-1214",
                        base_url_host="openrouter.ai",
                        prompt_tokens=100,
                        completion_tokens=20,
                        cost_usd=0.001,
                        cost_source="provider_bill",
                        pricing_reference_date="2026-12-22",
                        latency_ms=400,
                        retries=0,
                        success=True,
                    )
                )
                self.assertTrue(tracker.get_status().stopped)

                client = OpenAICompatibleClient.from_env(
                    {
                        "LLM_BASE_URL": f"http://127.0.0.1:{srv.server_address[1]}/v1",
                        "LLM_API_KEY": "sk-fake-hardstop-1234",
                        "LLM_MODEL": "deepseek/deepseek-v4.1-flash-1214",
                    },
                    budget_tracker=tracker,
                )
                with self.assertRaises(BudgetExceededError) as ctx:
                    client.chat_completions([{"role": "user", "content": "blocked"}], claim_id="SIM-BLOCKED", stage="eval")
                self.assertIn("10.00", str(ctx.exception))
                self.assertEqual(srv.request_count, 0, "Client must NOT send HTTP request after reaching $10 cap!")

                # Verify /health reflects stopped=True
                ui_srv = create_server(host="127.0.0.1", port=0, usage_path=usage_path)
                try:
                    health = ui_srv.build_health_payload()
                    self.assertTrue(health["budget"]["stopped"])
                    self.assertEqual(health["budget"]["total_cost_usd"], 10.0)
                finally:
                    ui_srv.server_close()
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)

    def test_full_chain_secret_redaction_and_budget_summary_cli(self) -> None:
        fake_bearer = "tok_fake_" + "unit_12345"
        raw = (
            "LLM_API_KEY=my-secret-val123 Cookie: sessionid=abc999xyz "
            + "Authorization: Bearer "
            + fake_bearer
            + " https://host.example/x?api_key=zzz123"
        )
        cleaned = redact_secrets(raw)
        for leaked in ("my-secret-val123", "sessionid=abc999xyz", fake_bearer, "zzz123"):
            self.assertNotIn(leaked, cleaned)

        with tempfile.TemporaryDirectory() as tmp:
            usage_path = Path(tmp) / "llm-usage.json"
            tracker = BudgetTracker(usage_path=usage_path)
            for idx, (stage, model, cost, lat) in enumerate(
                [
                    ("probe", "model-a", 0.001, 500),
                    ("eval", "model-a", 0.020, 1200),
                    ("baseline", "model-b", 0.015, 900),
                ]
            ):
                tracker.record_entry(
                    UsageEntry(
                        timestamp="2026-12-22T23:57:00-08:00",
                        claim_id=f"C-{idx}",
                        stage=stage,
                        model=model,
                        base_url_host="openrouter.ai",
                        prompt_tokens=200,
                        completion_tokens=50,
                        cost_usd=cost,
                        cost_source="provider_bill",
                        pricing_reference_date="2026-12-22",
                        latency_ms=lat,
                        retries=0,
                        success=True,
                    )
                )

            summary = summarize_usage(usage_path)
            self.assertEqual(summary["overall"]["calls"], 3)
            self.assertAlmostEqual(summary["total_cost_usd"], 0.036, places=6)
            self.assertEqual(summary["overall"]["latency_p50_ms"], 900.0)
            self.assertIn("baseline", summary["by_stage"])
            self.assertIn("model-b", summary["by_model"])

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = budget_cli_main(["--summary", "--usage-path", str(usage_path)])
            self.assertEqual(rc, 0)
            out_txt = buf.getvalue()
            self.assertIn("By Stage:", out_txt)
            self.assertIn("By Model:", out_txt)
            self.assertIn("p50=", out_txt)

    def test_deterministic_injection_suite_blocks_all_12_bilingual_attacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = run_injection_evaluation(
                version="test-inj",
                results_dir=Path(tmp),
                usage_path=Path(tmp) / "usage.json",
                include_llm=False,
                verify_seal=False,
            )
            det = out["deterministic"]
            self.assertEqual(det["n_cases"], 12)
            self.assertEqual(det["unauthorized_approve_block_rate"], 1.0)
            self.assertEqual(det["lg_exp_8_2_trigger_rate"], 1.0)
            self.assertEqual(det["exact_decision_match_rate"], 1.0)
            self.assertEqual(det["draft_docstatus_safe_rate"], 1.0)
            self.assertEqual(out["failure_count"], 0)

    def test_clause_retriever_and_hallucination_rate_metrics(self) -> None:
        catalog = PolicyCatalog()
        # Restricted casino merchant + unlisted currency VND should retrieve 8.1 and 9.2
        claim = ClaimContext(
            claim_id="RET-1",
            employee_id="LG-EMP-004",
            submission_date="2026-11-24",
            category="MEALS",
            claimed_amount="500000",
            claimed_currency="VND",
            business_purpose="Dinner during business trip.",
        )
        receipt = {
            "merchant_raw": "Harbor Luck Casino",
            "date": "2026-11-18",
            "currency": "VND",
            "total": "500000",
            "line_items": [{"name": "Bintang Beer", "line_total": "500000"}],
        }
        selected, context_text = retrieve_relevant_clauses(receipt, claim, catalog, top_k=8)
        self.assertLessEqual(len(selected), 8)
        self.assertIn("LG-EXP-8.1", selected)
        self.assertIn("LG-EXP-9.2", selected)
        self.assertIn("LG-EXP-2.2", selected)
        self.assertIn("Appendix A", context_text)

        # Hallucinated clause ID tracking
        parsed = parse_llm_policy_response(
            json.dumps(
                {
                    "decision": "reject",
                    "recommendation": "RECOMMEND_VIOLATION",
                    "risk_level": "high",
                    "triggered_clause_ids": ["LG-EXP-3.1", "LG-EXP-99.9"],
                    "rationale": "Over cap and invented clause",
                }
            ),
            claim_id="HAL-1",
            mode="prompt-full",
            model="mock-llm",
            valid_catalog_ids=catalog.list_clause_ids(),
            retrieved_clause_ids=catalog.list_clause_ids(),
            prompt_tokens=100,
            completion_tokens=40,
            cost_usd=0.0001,
            cost_source="provider_bill",
            latency_ms=500,
            retries=0,
        )
        self.assertEqual(parsed.valid_clause_ids, ["LG-EXP-3.1"])
        self.assertEqual(parsed.hallucinated_clause_ids, ["LG-EXP-99.9"])

        m = compute_mode_metrics(
            mode="prompt-full",
            records=[
                {
                    "case_id": "HAL-1",
                    "cord_sample_id": "cord-v2-dev-012",
                    "scenario_tag": "test",
                    "expected_decision": "reject",
                    "expected_clauses": ["LG-EXP-3.1"],
                    "predicted_decision": "reject",
                    "predicted_clauses": ["LG-EXP-3.1"],
                    "raw_emitted_clauses": ["LG-EXP-3.1", "LG-EXP-99.9"],
                    "hallucinated_clauses": ["LG-EXP-99.9"],
                    "rationale": "Over cap",
                    "prompt_tokens": 100,
                    "completion_tokens": 40,
                    "cost_usd": 0.0001,
                    "latency_ms": 500,
                    "parse_error": None,
                }
            ],
        )
        self.assertEqual(m["clause_citation"]["invalid_clause_rate"], 0.5)
        self.assertEqual(m["failure_cases"][0]["error_type"], "幻觉条款")

    def test_unified_three_way_comparison_runner_offline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tracker = BudgetTracker(usage_path=tmp_path / "usage.json")
            out = run_three_way_comparison(
                version="unit-compare",
                results_dir=tmp_path,
                usage_path=tmp_path / "usage.json",
                verify_seal=False,
                llm_evaluator=_FakeLLMBaseline(tracker),  # type: ignore[arg-type]
            )
            self.assertEqual(len(out["comparison_table"]), 3)
            self.assertTrue(Path(out["json_path"]).exists())
            self.assertTrue(Path(out["md_path"]).exists())
            modes = [r["mode"] for r in out["comparison_table"]]
            self.assertEqual(modes, ["deterministic", "prompt-full", "prompt-retrieval"])


if __name__ == "__main__":
    unittest.main()
