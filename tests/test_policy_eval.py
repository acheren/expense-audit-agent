"""Tests verifying the 65 locked `policy-dev` cases and repeatable policy evaluation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from expense_audit_agent.eval.policy_eval import evaluate_policy_dev

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPolicyDevEval(unittest.TestCase):
    def test_policy_dev_dataset_matches_manifest_with_zero_leakage(self) -> None:
        manifest = json.loads((REPO_ROOT / "eval" / "splits" / "split-manifest.json").read_text(encoding="utf-8"))
        dataset = json.loads((REPO_ROOT / "eval" / "policy_dev" / "policy-dev-v0.1.json").read_text(encoding="utf-8"))

        dev_ids = set(manifest["policy_compliance"]["dev_case_ids"])
        heldout_ids = set(manifest["policy_compliance"]["heldout_case_ids"])
        dataset_cord_ids = {c["cord_sample_id"] for c in dataset["cases"]}

        self.assertTrue(dataset["fictional"])
        self.assertEqual(dataset["n_cases"], 65)
        self.assertEqual(len(dataset["cases"]), 65)
        self.assertEqual(dataset_cord_ids, dev_ids)
        self.assertTrue(dataset_cord_ids.isdisjoint(heldout_ids))
        self.assertFalse(any("test" in cid for cid in dataset_cord_ids))

    def test_repeatable_policy_eval_writes_reports_and_hits_quality_bar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = evaluate_policy_dev(
                version="test-policy-dev",
                dataset_path=REPO_ROOT / "eval" / "policy_dev" / "policy-dev-v0.1.json",
                manifest_path=REPO_ROOT / "eval" / "splits" / "split-manifest.json",
                results_dir=Path(tmp),
            )
            self.assertTrue(Path(out["json_path"]).exists())
            self.assertTrue(Path(out["md_path"]).exists())
            m = out["metrics"]
            self.assertEqual(m["n_cases"], 65)
            self.assertGreaterEqual(m["decision_accuracy"], 0.95)
            self.assertGreaterEqual(m["violation_reject_metrics"]["f1"], 0.95)
            self.assertEqual(m["clause_citation"]["valid_policy_grounding_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
