"""Validation tests for Week 1 policy-v0.1, fictional employees, splits, and repo config."""

from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPolicyAndWeek1Fixtures(unittest.TestCase):
    def test_policy_clauses_index_matches_markdown(self) -> None:
        policy_md = (REPO_ROOT / "policy" / "policy-v0.1.md").read_text(encoding="utf-8")
        clause_data = json.loads(
            (REPO_ROOT / "policy" / "policy-v0.1.clauses.json").read_text(encoding="utf-8")
        )
        self.assertEqual(clause_data["policy_version"], "policy-v0.1")
        self.assertTrue(clause_data["frozen"])
        self.assertTrue(clause_data["fictional"])

        clause_ids = [item["id"] for item in clause_data["clauses"]]
        self.assertEqual(len(clause_ids), len(set(clause_ids)), "Duplicate clause IDs found")
        self.assertGreaterEqual(len(clause_ids), 20)
        for cid in clause_ids:
            self.assertIn(f"### `{cid}`", policy_md, f"Missing heading for {cid} in policy-v0.1.md")

    def test_fictional_employees_json_and_csv_match(self) -> None:
        emp_json = json.loads(
            (REPO_ROOT / "policy" / "employees-v0.1.json").read_text(encoding="utf-8")
        )
        self.assertTrue(emp_json["fictional"])
        employees = emp_json["employees"]
        self.assertEqual(len(employees), 12)

        roles = {emp["app_role"] for emp in employees}
        self.assertTrue(
            {"ap_accountant", "finance_manager", "auditor_readonly", "submitter"}.issubset(roles)
        )
        statuses = {emp["status"] for emp in employees}
        self.assertIn("active", statuses)
        self.assertIn("terminated", statuses)

        for emp in employees:
            self.assertTrue(
                emp["email"].endswith("@lumengrove.example"),
                f"Non-reserved email domain detected: {emp['email']}",
            )

        with (REPO_ROOT / "policy" / "employees-v0.1.csv").open("r", encoding="utf-8", newline="") as f:
            csv_rows = list(csv.DictReader(f))
        self.assertEqual(len(csv_rows), len(employees))
        for json_row, csv_row in zip(employees, csv_rows):
            self.assertEqual(json_row["employee_id"], csv_row["employee_id"])
            self.assertEqual(json_row["full_name"], csv_row["full_name"])
            self.assertEqual(json_row["email"], csv_row["email"])
            self.assertEqual(json_row["app_role"], csv_row["app_role"])
            self.assertEqual(json_row["status"], csv_row["status"])

    def test_split_manifest_locks_official_test_and_heldout(self) -> None:
        manifest = json.loads(
            (REPO_ROOT / "eval" / "splits" / "split-manifest.json").read_text(encoding="utf-8")
        )
        fe = manifest["field_extraction"]
        self.assertEqual(fe["download_status"], "DOWNLOADED_VERIFIED_WEEK2")
        self.assertTrue(fe["test_sealed"])
        self.assertEqual(fe["test_first_eval_timing"], "WEEK7_ONLY_AFTER_USER_APPROVAL")
        self.assertEqual(fe["official_counts"], {"train": 800, "dev": 100, "test": 100})
        self.assertEqual(fe["unsealed_test_ids"], [])
        self.assertEqual(len(fe["test_sealed_files"]), 1)
        self.assertEqual(len(fe["test_sealed_files"][0]["sha256"]), 64)

        pc = manifest["policy_compliance"]
        self.assertNotIn("test", pc["source_splits_allowed"])
        self.assertIn("test", pc["source_splits_forbidden"])
        self.assertEqual(len(pc["dev_case_ids"]), 65)
        self.assertEqual(len(pc["heldout_case_ids"]), 35)
        self.assertTrue(set(pc["dev_case_ids"]).isdisjoint(set(pc["heldout_case_ids"])))
        self.assertTrue(all("test" not in cid for cid in pc["dev_case_ids"] + pc["heldout_case_ids"]))
        self.assertEqual(len(pc["heldout_gold_sha256"]), 64)

    def test_env_example_and_gitignore_requirements(self) -> None:
        env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("LLM_BASE_URL=https://openrouter.ai/api/v1", env_example)
        self.assertIn("LLM_API_KEY=\n", env_example)
        self.assertIn("LLM_MODEL=deepseek/deepseek-v4.1-flash-1214", env_example)

        gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for required in (".env", "!.env.example", ".local/", "data/", "*.parquet"):
            self.assertIn(required, gitignore)


if __name__ == "__main__":
    unittest.main()
