"""Tests enforcing code-level sealing of official CORD v2 `test` and `policy-heldout`."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from expense_audit_agent.data.cord import (
    CordDatasetLoader,
    SealedSplitAccessError,
    _deterministic_policy_split_ids,
    sha256_file,
)


class TestCordSealing(unittest.TestCase):
    def test_deterministic_policy_split_excludes_test_and_is_disjoint(self) -> None:
        dev_ids, heldout_ids = _deterministic_policy_split_ids(800, 100, seed=20261203)
        self.assertEqual(len(dev_ids), 65)
        self.assertEqual(len(heldout_ids), 35)
        self.assertTrue(set(dev_ids).isdisjoint(set(heldout_ids)))
        for cid in dev_ids + heldout_ids:
            self.assertNotIn("test", cid)

    def test_loader_hard_blocks_test_and_policy_heldout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            test_file = tmp_path / "test.parquet"
            test_file.write_bytes(b"sealed-test-bytes")
            heldout_file = tmp_path / "heldout.json"
            heldout_file.write_text('{"heldout_case_ids": ["cord-v2-dev-005"]}\n', encoding="utf-8")

            manifest_path = tmp_path / "split-manifest.json"
            manifest = {
                "field_extraction": {
                    "extraction_fewshot_train_ids": [],
                    "test_sealed": True,
                    "test_sealed_files": [
                        {"local_path": str(test_file), "sha256": sha256_file(test_file), "num_rows": 100}
                    ],
                },
                "policy_compliance": {
                    "heldout_gold_local_path": str(heldout_file),
                    "heldout_gold_sha256": sha256_file(heldout_file),
                    "heldout_case_ids": ["cord-v2-dev-005"],
                    "dev_case_ids": ["cord-v2-dev-001"],
                },
            }
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            loader = CordDatasetLoader(data_dir=tmp_path, manifest_path=manifest_path)
            for forbidden in ("test", "TEST", "test-heldout", "policy-heldout"):
                with self.assertRaises(SealedSplitAccessError):
                    loader.load_sample(forbidden, 0)

            with self.assertRaises(SealedSplitAccessError):
                loader.assert_not_policy_heldout("cord-v2-dev-005")

            with self.assertRaises(SealedSplitAccessError):
                loader.load_sample("train", 0)

            for sealed_id in ("cord-v2-dev-005", "cord-v2-test-000", "cord-v2-train-999"):
                with self.assertRaises(SealedSplitAccessError):
                    loader.load_policy_dev_sample(sealed_id)

            # Final-eval read-only helpers must stay blocked unless BOTH flag and manifest approval are true.
            with self.assertRaises(SealedSplitAccessError):
                loader.load_sealed_test_samples(allow_unsealed_final_eval=False)
            with self.assertRaises(SealedSplitAccessError):
                loader.load_sealed_test_samples(allow_unsealed_final_eval=True)
            with self.assertRaises(SealedSplitAccessError):
                loader.load_sealed_policy_heldout_sample("cord-v2-dev-005", allow_unsealed_final_eval=False)
            with self.assertRaises(SealedSplitAccessError):
                loader.load_sealed_policy_heldout_sample("cord-v2-dev-005", allow_unsealed_final_eval=True)

            integrity = loader.verify_sealed_integrity()
            self.assertTrue(integrity["policy_heldout_sha256_ok"])
            self.assertTrue(integrity["test_files"][0]["sha256_ok"])

            # Tampering with sealed test file must fail SHA-256 verification.
            test_file.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                loader.verify_sealed_integrity()


if __name__ == "__main__":
    unittest.main()
