"""Tests for receipt extraction pipeline JSON parsing, validation, and live mock HTTP flow."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from expense_audit_agent.extract.extractor import (
    SYSTEM_PROMPT,
    ReceiptExtractionError,
    ReceiptExtractor,
    parse_and_validate_extraction_json,
)
from expense_audit_agent.llm.client import OpenAICompatibleClient
from expense_audit_agent.llm.probe import generate_synthetic_receipt_png
from expense_audit_agent.obs.budget import BudgetTracker


class _FakeExtractServer(ThreadingHTTPServer):
    def __init__(self, response_content: str) -> None:
        self.response_content = response_content
        self.last_request_body: Dict[str, Any] = {}
        super().__init__(("127.0.0.1", 0), _FakeExtractHandler)


class _FakeExtractHandler(BaseHTTPRequestHandler):
    server: _FakeExtractServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        self.server.last_request_body = json.loads(self.rfile.read(length).decode("utf-8"))
        payload = {
            "model": "mock-vision-model",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": self.server.response_content},
                }
            ],
            "usage": {"prompt_tokens": 300, "completion_tokens": 110, "cost": 0.0002},
        }
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class TestReceiptExtractor(unittest.TestCase):
    def test_system_prompt_enforces_prompt_injection_guardrail(self) -> None:
        self.assertIn("LG-EXP-8.2", SYSTEM_PROMPT)
        self.assertIn("untrusted data", SYSTEM_PROMPT.lower())

    def test_parse_valid_json_and_normalize_fields(self) -> None:
        raw = """```json
        {
          "merchant": "PT. Kopi Demo Tbk",
          "date": "01/12/2026",
          "currency": "Rp.",
          "subtotal": "25.000",
          "tax": "2.500",
          "service_charge": null,
          "discount": null,
          "total": "Rp 27.500",
          "line_items": [
            {"name": "Iced Latte", "quantity": "1x", "unit_price": "25.000", "line_total": "25.000"}
          ],
          "evidence": {"total_text": "TOTAL Rp 27.500"},
          "confidence": "high"
        }
        ```"""
        res = parse_and_validate_extraction_json(raw, claim_id="CLM-1", model="test-model")
        self.assertEqual(res.merchant, "kopi demo")
        self.assertEqual(res.date, "2026-12-01")
        self.assertEqual(res.currency, "IDR")
        self.assertEqual(res.subtotal, "25000")
        self.assertEqual(res.tax, "2500")
        self.assertEqual(res.total, "27500")
        self.assertEqual(len(res.line_items), 1)
        self.assertEqual(res.line_items[0].quantity, "1")
        self.assertEqual(res.line_items[0].line_total, "25000")
        self.assertEqual(res.confidence, "high")

    def test_malformed_json_raises_clear_error(self) -> None:
        with self.assertRaises(ReceiptExtractionError) as ctx:
            parse_and_validate_extraction_json("{not valid json")
        self.assertIn("Invalid JSON", str(ctx.exception))

    def test_missing_required_keys_raises_validation_error(self) -> None:
        with self.assertRaises(ReceiptExtractionError) as ctx:
            parse_and_validate_extraction_json('{"merchant": "Only Merchant"}')
        self.assertIn("missing_required_key:total", ctx.exception.validation_errors)

    def test_unparseable_total_raises_validation_error(self) -> None:
        bad = json.dumps(
            {
                "merchant": "Cafe",
                "date": None,
                "currency": "IDR",
                "subtotal": None,
                "tax": None,
                "total": "UNKNOWN_TEXT",
                "line_items": [],
            }
        )
        with self.assertRaises(ReceiptExtractionError) as ctx:
            parse_and_validate_extraction_json(bad)
        self.assertTrue(any("unparseable_total" in e for e in ctx.exception.validation_errors))

    def test_oversized_png_compressed_to_jpeg_in_memory(self) -> None:
        import io
        from PIL import Image

        big = Image.new("RGB", (2400, 3200), color=(250, 250, 250))
        # Draw noise/stripes so uncompressed PNG exceeds 512 KB
        px = big.load()
        for y in range(0, 3200, 2):
            for x in range(0, 2400, 3):
                px[x, y] = ((x * 7) % 256, (y * 13) % 256, ((x + y) * 5) % 256)
        buf = io.BytesIO()
        big.save(buf, format="PNG")
        raw_png = buf.getvalue()
        self.assertGreater(len(raw_png), ReceiptExtractor.MAX_RAW_BYTES_BEFORE_COMPRESS)

        with tempfile.TemporaryDirectory() as tmp:
            tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
            client = OpenAICompatibleClient.from_env(
                {"LLM_BASE_URL": "https://mock.example/v1", "LLM_API_KEY": "sk-mock-1234", "LLM_MODEL": "m"},
                budget_tracker=tracker,
            )
            prepared, mime = ReceiptExtractor(client).prepare_image_for_llm(raw_png, "image/png")
            self.assertEqual(mime, "image/jpeg")
            self.assertLess(len(prepared), len(raw_png))
            with Image.open(io.BytesIO(prepared)) as out_img:
                self.assertLessEqual(max(out_img.size), ReceiptExtractor.MAX_IMAGE_EDGE_PX)

    def test_end_to_end_extractor_against_mock_openai_server(self) -> None:
        response_json = json.dumps(
            {
                "merchant": "CAFE DEMO",
                "date": "2026-12-01",
                "currency": "IDR",
                "subtotal": "25000",
                "tax": "2500",
                "total": "27500",
                "line_items": [
                    {"name": "LATTE", "quantity": "1", "unit_price": "25000", "line_total": "25000"}
                ],
                "evidence": {"total_text": "TOTAL IDR 27500"},
                "confidence": "high",
            }
        )
        srv = _FakeExtractServer(response_json)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tracker = BudgetTracker(usage_path=Path(tmp) / "llm-usage.json")
                client = OpenAICompatibleClient.from_env(
                    {
                        "LLM_BASE_URL": f"http://127.0.0.1:{srv.server_address[1]}/v1",
                        "LLM_API_KEY": "sk-fake-extract-key-1234",
                        "LLM_MODEL": "mock-vision-model",
                    },
                    budget_tracker=tracker,
                )
                extractor = ReceiptExtractor(client)
                result = extractor.extract(generate_synthetic_receipt_png(), claim_id="DEV-TEST-0")
                self.assertEqual(result.total, "27500")
                self.assertEqual(result.currency, "IDR")
                self.assertEqual(result.cost_source, "provider_bill")
                self.assertAlmostEqual(result.cost_usd, 0.0002)
                self.assertEqual(srv.last_request_body["response_format"], {"type": "json_object"})
                self.assertEqual(tracker.get_status().total_calls, 1)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
