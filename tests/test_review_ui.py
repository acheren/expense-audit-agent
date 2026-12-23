"""Tests for i18n parity, /health endpoint, bilingual Week 3 review UI, human confirmation, and audit API."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from expense_audit_agent.data.cord import CordSample, SealedSplitAccessError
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

    def load_policy_dev_sample(self, sample_id: str) -> CordSample:
        if "test" in sample_id or sample_id == "cord-v2-dev-056":
            raise SealedSplitAccessError("sealed")
        return self._sample


class TestReviewUIAndI18n(unittest.TestCase):
    def test_i18n_catalog_key_parity(self) -> None:
        keys = validate_catalog_parity(SUPPORTED_LOCALES)
        self.assertGreaterEqual(len(keys), 80)
        for req_key in (
            "app.subtitle",
            "review.mode_policy_dev",
            "policy_ui.btn_approve",
            "policy_ui.btn_reject",
            "policy_ui.btn_edit",
            "policy_ui.draft_heading",
            "policy_ui.audit_heading",
        ):
            self.assertIn(req_key, keys)

    def test_http_endpoints_policy_confirmation_audit_and_locale_switching(self) -> None:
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
            audit_path = tmp_path / ".local" / "audit-log.jsonl"
            results_dir = tmp_path / "results"
            results_dir.mkdir(parents=True, exist_ok=True)
            policy_dev_file = tmp_path / "policy-dev-v0.1.json"
            policy_dev_file.write_text(
                json.dumps(
                    {
                        "cases": [
                            {
                                "case_id": "CLM-PDEV-001",
                                "cord_sample_id": "cord-v2-dev-012",
                                "split": "policy-dev",
                                "scenario_tag": "flag_missing_receipt_merchant",
                                "receipt": {
                                    "merchant_raw": None,
                                    "merchant": None,
                                    "date": "2026-11-18",
                                    "currency": "IDR",
                                    "total": "72000",
                                    "line_items": [{"name": "ES KOPI SUSU", "line_total": "72000"}],
                                    "confidence": "high",
                                },
                                "claim_context": {
                                    "claim_id": "CLM-PDEV-001",
                                    "employee_id": "LG-EMP-004",
                                    "submission_date": "2026-11-24",
                                    "category": "MEALS",
                                    "claimed_amount": "72000",
                                    "claimed_currency": "IDR",
                                    "business_purpose": "Working coffee meeting during Jakarta client visit.",
                                },
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            server = create_server(
                host="127.0.0.1",
                port=0,
                usage_path=usage_path,
                audit_log_path=audit_path,
                environ=env,
                results_dir=results_dir,
                policy_dev_path=policy_dev_file,
                cord_loader=_FakeCordLoader(png),
            )
            port = server.server_address[1]
            base = f"http://127.0.0.1:{port}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                # 1. Health & reviewers
                with urllib.request.urlopen(f"{base}/health", timeout=5) as resp:
                    raw_health = resp.read().decode("utf-8")
                self.assertNotIn(fake_secret, raw_health)
                health = json.loads(raw_health)
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["policy_version"], "policy-v0.1")
                self.assertTrue(health["test_split_sealed"])
                self.assertTrue(health["policy_heldout_sealed"])
                self.assertEqual(health["policy_dev_cases_available"], 1)

                with urllib.request.urlopen(f"{base}/api/reviewers", timeout=5) as resp:
                    revs = json.loads(resp.read().decode("utf-8"))["reviewers"]
                self.assertEqual(len(revs), 3)

                # 2. Policy-dev case list, detail, and receipt image
                with urllib.request.urlopen(f"{base}/api/policy-dev/cases", timeout=5) as resp:
                    plist = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(plist["total"], 1)
                self.assertEqual(plist["cases"][0]["decision"], "flag")

                with urllib.request.urlopen(f"{base}/api/policy-dev/cases/CLM-PDEV-001/image", timeout=5) as resp:
                    self.assertEqual(resp.headers.get("Content-Type"), "image/png")
                    self.assertEqual(resp.read(), png)

                # 3. Read-only auditor must receive 403 Forbidden (LG-EXP-10.1)
                req_ro = urllib.request.Request(
                    f"{base}/api/policy-dev/cases/CLM-PDEV-001/review",
                    data=json.dumps({"action": "approve", "actor_id": "LG-EMP-003"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_ro:
                    urllib.request.urlopen(req_ro, timeout=5)
                self.assertEqual(ctx_ro.exception.code, 403)

                # 4. Reject without reason must return 400 Bad Request
                req_bad = urllib.request.Request(
                    f"{base}/api/policy-dev/cases/CLM-PDEV-001/review",
                    data=json.dumps({"action": "reject", "actor_id": "LG-EMP-001", "reason": ""}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_bad:
                    urllib.request.urlopen(req_bad, timeout=5)
                self.assertEqual(ctx_bad.exception.code, 400)

                # 5. Edit missing merchant & re-run deterministic rules -> flips flag to approve!
                req_edit = urllib.request.Request(
                    f"{base}/api/policy-dev/cases/CLM-PDEV-001/review",
                    data=json.dumps(
                        {
                            "action": "edit",
                            "actor_id": "LG-EMP-001",
                            "reason": "Verified merchant name from receipt header",
                            "edits": {"merchant": "Kopi Menteng Demo"},
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_edit, timeout=5) as resp:
                    edited = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(edited["audit_result"]["decision"], "approve")
                self.assertEqual(edited["audit_result"]["triggered_clause_ids"], [])

                # 6. Approve -> writes Draft docstatus=0 audit event
                req_app = urllib.request.Request(
                    f"{base}/api/policy-dev/cases/CLM-PDEV-001/review",
                    data=json.dumps(
                        {
                            "action": "approve",
                            "actor_id": "LG-EMP-002",
                            "reason": "Confirmed after merchant verification",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_app, timeout=5) as resp:
                    approved = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(approved["audit_result"]["erp_draft_preview"]["docstatus"], 0)
                self.assertEqual(len(approved["audit_timeline"]), 2)

                # 7. Audit endpoint returns chronological events
                with urllib.request.urlopen(f"{base}/api/audit/CLM-PDEV-001", timeout=5) as resp:
                    audit_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual([e["human_action"] for e in audit_res["events"]], ["edit", "approve"])

                # 8. Sealed test / heldout routes return 403 Forbidden
                for forbidden in ("/api/test/samples", "/api/policy-heldout", "/api/policy-dev/cases/cord-v2-test-000"):
                    with self.assertRaises(urllib.error.HTTPError) as ctx_f:
                        urllib.request.urlopen(f"{base}{forbidden}", timeout=5)
                    self.assertEqual(ctx_f.exception.code, 403)

                # 9. Bilingual EN & zh-CN rendering
                with urllib.request.urlopen(f"{base}/?lang=en", timeout=5) as resp:
                    html_en = resp.read().decode("utf-8")
                self.assertIn("Deterministic Policy Check &amp; Clause Citations", html_en)

                with urllib.request.urlopen(f"{base}/?lang=zh-CN", timeout=5) as resp:
                    html_zh = resp.read().decode("utf-8")
                self.assertIn("确定性制度检查与条款原文出处", html_zh)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
