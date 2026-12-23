"""Tests for i18n parity, /health endpoint, bilingual Week 2 review UI, and dev image preview."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from expense_audit_agent.data.cord import CordSample
from expense_audit_agent.llm.probe import generate_synthetic_receipt_png
from expense_audit_agent.review_ui.i18n import SUPPORTED_LOCALES, validate_catalog_parity
from expense_audit_agent.review_ui.server import create_server


class _FakeCordLoader:
    def __init__(self, png_bytes: bytes) -> None:
        self._sample = CordSample(
            sample_id="cord-v2-dev-000",
            split="dev",
            index=0,
            image_bytes=png_bytes,
            image_mime="image/png",
            ground_truth_raw="{}",
            gt_parse={},
            valid_lines=[],
        )

    def dev_count(self) -> int:
        return 1

    def load_dev_sample(self, index: int) -> CordSample:
        if index != 0:
            raise IndexError(index)
        return self._sample


class TestReviewUIAndI18n(unittest.TestCase):
    def test_i18n_catalog_key_parity(self) -> None:
        keys = validate_catalog_parity(SUPPORTED_LOCALES)
        self.assertGreaterEqual(len(keys), 40)
        self.assertIn("app.subtitle", keys)
        self.assertIn("review.extract_button", keys)
        self.assertIn("review.line_items_heading", keys)

    def test_http_endpoints_dev_image_and_locale_switching(self) -> None:
        fake_secret = "sk-fake-secret-must-not-appear"
        env = {
            "LLM_BASE_URL": "https://openrouter.ai/api/v1",
            "LLM_API_KEY": fake_secret,
            "LLM_MODEL": "deepseek/deepseek-v4.1-flash-1214",
        }
        png = generate_synthetic_receipt_png()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            usage_path = tmp_path / ".local" / "llm-usage.json"
            results_dir = tmp_path / "results"
            results_dir.mkdir(parents=True, exist_ok=True)
            (results_dir / "dev-v0.1.json").write_text(
                json.dumps(
                    {
                        "version": "dev-v0.1",
                        "split": "dev",
                        "records": [
                            {
                                "index": 0,
                                "sample_id": "cord-v2-dev-000",
                                "prediction": {
                                    "merchant": "cafe demo",
                                    "total": "27500",
                                    "currency": "IDR",
                                    "line_items": [{"name": "Latte", "line_total": "25000"}],
                                },
                                "error": None,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            server = create_server(
                host="127.0.0.1",
                port=0,
                usage_path=usage_path,
                environ=env,
                results_dir=results_dir,
                cord_loader=_FakeCordLoader(png),
            )
            port = server.server_address[1]
            base = f"http://127.0.0.1:{port}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                # 1. Health endpoint
                with urllib.request.urlopen(f"{base}/health", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    raw_health = resp.read().decode("utf-8")
                self.assertNotIn(fake_secret, raw_health)
                health = json.loads(raw_health)
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["policy_version"], "policy-v0.1")
                self.assertEqual(health["llm"]["mode"], "openai-compatible-live")
                self.assertTrue(health["llm"]["api_key_configured"])
                self.assertTrue(health["test_split_sealed"])
                self.assertEqual(health["dev_samples_available"], 1)

                # 2. Dev sample list, detail, and raw original receipt image
                with urllib.request.urlopen(f"{base}/api/dev/samples", timeout=5) as resp:
                    listing = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(listing["total"], 1)
                self.assertTrue(listing["samples"][0]["has_extraction"])

                with urllib.request.urlopen(f"{base}/api/dev/samples/0", timeout=5) as resp:
                    detail = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(detail["sample_id"], "cord-v2-dev-000")
                self.assertEqual(detail["prediction"]["total"], "27500")

                with urllib.request.urlopen(f"{base}/api/dev/samples/0/image", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.headers.get("Content-Type"), "image/png")
                    self.assertEqual(resp.read(), png)

                # 3. Sealed test / heldout routes must return 403 Forbidden
                for forbidden in ("/api/test/samples", "/api/policy-heldout"):
                    with self.assertRaises(urllib.error.HTTPError) as ctx_f:
                        urllib.request.urlopen(f"{base}{forbidden}", timeout=5)
                    self.assertEqual(ctx_f.exception.code, 403)

                # 4. Review page renders localized copy for EN and zh-CN
                with urllib.request.urlopen(f"{base}/?lang=en", timeout=5) as resp:
                    html_en = resp.read().decode("utf-8")
                self.assertIn('lang="en"', html_en)
                self.assertIn("Original Receipt Image (CORD v2 dev)", html_en)

                with urllib.request.urlopen(f"{base}/?lang=zh-CN", timeout=5) as resp:
                    html_zh = resp.read().decode("utf-8")
                self.assertIn('lang="zh-CN"', html_zh)
                self.assertIn("小票原图（CORD v2 dev）", html_zh)

                # 5. Static traversal rejection
                with self.assertRaises(urllib.error.HTTPError) as ctx_trav:
                    urllib.request.urlopen(f"{base}/static/..%2Fserver.py", timeout=5)
                self.assertEqual(ctx_trav.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
