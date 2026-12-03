"""Tests for i18n parity, /health endpoint, and bilingual Week 1 review UI skeleton."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from expense_audit_agent.review_ui.i18n import SUPPORTED_LOCALES, validate_catalog_parity
from expense_audit_agent.review_ui.server import create_server


class TestReviewUIAndI18n(unittest.TestCase):
    def test_i18n_catalog_key_parity(self) -> None:
        keys = validate_catalog_parity(SUPPORTED_LOCALES)
        self.assertGreaterEqual(len(keys), 15)
        self.assertIn("app.subtitle", keys)
        self.assertIn("status.budget_cap_note", keys)

    def test_http_endpoints_and_locale_switching(self) -> None:
        fake_secret = "sk-fake-secret-must-not-appear"
        env = {
            "LLM_BASE_URL": "https://api.deepseek.com",
            "LLM_API_KEY": fake_secret,
            "LLM_MODEL": "deepseek-flash",
        }
        with tempfile.TemporaryDirectory() as tmp:
            usage_path = Path(tmp) / ".local" / "llm-usage.json"
            server = create_server(
                host="127.0.0.1",
                port=0,
                usage_path=usage_path,
                environ=env,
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
                self.assertEqual(health["llm"]["mode"], "week1-stub-no-live-calls")
                self.assertTrue(health["llm"]["api_key_configured"])
                self.assertEqual(health["budget"]["budget_limit_usd"], 10.0)
                self.assertFalse(health["budget"]["stopped"])

                # 2. i18n API endpoints
                with urllib.request.urlopen(f"{base}/api/i18n/en", timeout=5) as resp:
                    en_cat = json.loads(resp.read().decode("utf-8"))
                with urllib.request.urlopen(f"{base}/api/i18n/zh-CN", timeout=5) as resp:
                    zh_cat = json.loads(resp.read().decode("utf-8"))
                self.assertIn("Week 1 Skeleton", en_cat["app"]["subtitle"])
                self.assertIn("第 1 周骨架", zh_cat["app"]["subtitle"])

                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{base}/api/i18n/fr", timeout=5)
                self.assertEqual(ctx.exception.code, 404)

                # 3. Review page renders localized placeholder copy for EN and zh-CN
                with urllib.request.urlopen(f"{base}/?lang=en", timeout=5) as resp:
                    html_en = resp.read().decode("utf-8")
                self.assertIn('lang="en"', html_en)
                self.assertIn("Expense-Claim Review Workspace (Week 1 Skeleton)", html_en)

                with urllib.request.urlopen(f"{base}/?lang=zh-CN", timeout=5) as resp:
                    html_zh = resp.read().decode("utf-8")
                self.assertIn('lang="zh-CN"', html_zh)
                self.assertIn("费用报销审核复核台（第 1 周骨架）", html_zh)

                # 4. Static assets and traversal rejection
                with urllib.request.urlopen(f"{base}/static/app.js", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("setLocale", resp.read().decode("utf-8"))

                with self.assertRaises(urllib.error.HTTPError) as ctx_trav:
                    urllib.request.urlopen(f"{base}/static/..%2Fserver.py", timeout=5)
                self.assertEqual(ctx_trav.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
