"""Unit tests for CORD gold parsing and repeatable dev evaluation metrics."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, List, Optional, Sequence

from expense_audit_agent.data.cord import CordSample
from expense_audit_agent.eval.dev_eval import (
    evaluate_predictions_against_gold,
    extract_cord_gold_fields,
    run_dev_evaluation,
)
from expense_audit_agent.extract.extractor import ExtractionResult, ExtractedLineItem
from expense_audit_agent.llm.client import LLMConfig
from expense_audit_agent.obs.budget import BudgetTracker


class _StubLoader:
    def __init__(self, samples: List[CordSample]) -> None:
        self._samples = samples

    def load_dev_samples(self, indices: Optional[Sequence[int]] = None, limit: Optional[int] = None) -> List[CordSample]:
        if indices is not None:
            return [self._samples[i] for i in indices]
        return self._samples[:limit] if limit is not None else list(self._samples)


class _StubClient:
    def __init__(self, tracker: BudgetTracker) -> None:
        self.budget_tracker = tracker
        self.config = LLMConfig("https://mock.example/v1", "sk-mock-1234", "mock-model")


class _StubExtractor:
    def __init__(self, tracker: BudgetTracker) -> None:
        self.client = _StubClient(tracker)

    def extract(self, image_bytes: bytes, *, image_mime: Optional[str] = None, claim_id: str = "", stage: str = "eval") -> ExtractionResult:
        return ExtractionResult(
            claim_id=claim_id,
            prompt_version="extract-v0.1",
            model="mock-model",
            merchant_raw="Kopi Demo",
            merchant="kopi demo",
            date_raw="2026-12-01",
            date="2026-12-01",
            currency_raw="IDR",
            currency="IDR",
            subtotal_raw="25,000",
            subtotal="25000",
            tax_raw="2,500",
            tax="2500",
            service_charge_raw=None,
            service_charge=None,
            discount_raw=None,
            discount=None,
            total_raw="27,500",
            total="27500",
            line_items=[
                ExtractedLineItem(
                    name="Latte",
                    quantity_raw="1",
                    quantity="1",
                    unit_price_raw="25,000",
                    unit_price="25000",
                    line_total_raw="25,000",
                    line_total="25000",
                )
            ],
            evidence={"total_text": "TOTAL 27,500"},
            confidence="high",
            prompt_tokens=200,
            completion_tokens=80,
            cost_usd=0.0001,
            cost_source="provider_bill",
            latency_ms=420,
            retries=0,
        )


class TestDevEval(unittest.TestCase):
    def test_extract_cord_gold_handles_dict_and_list_menu(self) -> None:
        gt_single = {
            "menu": {"nm": ["Iced", "Latte"], "cnt": "1", "price": "25.000"},
            "sub_total": {"subtotal_price": "25.000", "tax_price": "2.500"},
            "total": {"total_price": "27.500"},
        }
        gold = extract_cord_gold_fields("cord-v2-dev-000", gt_single)
        self.assertEqual(gold.total, "27500")
        self.assertEqual(gold.subtotal, "25000")
        self.assertEqual(gold.tax, "2500")
        self.assertEqual(len(gold.line_items), 1)
        self.assertEqual(gold.line_items[0]["name"], "Iced Latte")
        self.assertEqual(gold.line_items[0]["line_total"], "25000")

    def test_run_dev_evaluation_writes_versioned_json_and_md(self) -> None:
        sample = CordSample(
            sample_id="cord-v2-dev-000",
            split="dev",
            index=0,
            image_bytes=b"\x89PNG\r\n\x1a\nfake",
            image_mime="image/png",
            ground_truth_raw="{}",
            gt_parse={
                "menu": [{"nm": "Latte", "cnt": "1", "price": "25,000"}],
                "sub_total": {"subtotal_price": "25,000", "tax_price": "2,500"},
                "total": {"total_price": "27,500"},
            },
            valid_lines=[],
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tracker = BudgetTracker(usage_path=tmp_path / "llm-usage.json", soft_stop_usd=1.50)
            out = run_dev_evaluation(
                version="test-dev-v0",
                limit=1,
                results_dir=tmp_path / "results",
                usage_path=tmp_path / "llm-usage.json",
                loader=_StubLoader([sample]),  # type: ignore[arg-type]
                extractor=_StubExtractor(tracker),  # type: ignore[arg-type]
            )
            self.assertEqual(out["metrics"]["fields"]["total"]["normalized_exact_match"], 1.0)
            self.assertEqual(out["metrics"]["fields"]["line_items"]["macro_f1"], 1.0)
            self.assertTrue(Path(out["json_path"]).exists())
            self.assertTrue(Path(out["md_path"]).exists())
            report_data = json.loads(Path(out["json_path"]).read_text(encoding="utf-8"))
            self.assertTrue(report_data["test_split_untouched"])

    def test_evaluate_records_captures_failure_cases(self) -> None:
        records: List[dict[str, Any]] = [
            {
                "sample_id": "cord-v2-dev-001",
                "gold": {
                    "total": "50000",
                    "total_raw": "50,000",
                    "subtotal": None,
                    "subtotal_raw": None,
                    "tax": None,
                    "tax_raw": None,
                    "currency": "IDR",
                    "line_items": [{"name": "Nasi Goreng", "line_total": "50000"}],
                },
                "prediction": {
                    "total": "45000",
                    "total_raw": "45,000",
                    "subtotal": None,
                    "subtotal_raw": None,
                    "tax": None,
                    "tax_raw": None,
                    "currency": "IDR",
                    "merchant": "Warung Demo",
                    "date": None,
                    "line_items": [{"name": "Nasi Goreng", "line_total": "45000"}],
                },
                "error": None,
                "latency_ms": 500,
                "cost_usd": 0.0002,
                "prompt_tokens": 200,
                "completion_tokens": 90,
            }
        ]
        metrics = evaluate_predictions_against_gold(records)
        self.assertEqual(metrics["fields"]["total"]["normalized_exact_match"], 0.0)
        self.assertEqual(metrics["fields"]["total"]["mae_idr"], 5000.0)
        self.assertEqual(len(metrics["failure_cases"]), 1)
        self.assertEqual(metrics["failure_cases"][0]["id"], "cord-v2-dev-001")


if __name__ == "__main__":
    unittest.main()
