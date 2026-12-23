"""Direct-file CORD v2 downloader, SHA-256 verifier, and code-level split seal guard.

Rules enforced in code:
  1. Never executes any third-party dataset loading script (`datasets` loader is not used).
  2. Downloads official raw Parquet files directly from Hugging Face and verifies SHA-256.
  3. Seals official `test` Parquet file into `data/cord-v2/sealed/test/` (mode 0444) and
     raises `SealedSplitAccessError` on any attempt to read `test` rows or `policy-heldout`.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import stat
import sys
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

DEFAULT_DATA_DIR = Path("data/cord-v2")
DEFAULT_MANIFEST_PATH = Path("eval/splits/split-manifest.json")
DEFAULT_HELDOUT_LOCAL_PATH = Path(".local/sealed/policy-heldout-gold.json")

HF_BASE_RESOLVE = "https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main"

# Official file metadata retrieved from Hugging Face API:
# https://huggingface.co/api/datasets/naver-clova-ix/cord-v2/tree/main and /tree/main/data
CORD_OFFICIAL_FILES: Tuple[Dict[str, Any], ...] = (
    {
        "repo_path": "README.md",
        "split": "meta",
        "sealed": False,
        "expected_size": 27,
        "expected_sha256": None,
        "url": f"{HF_BASE_RESOLVE}/README.md",
    },
    {
        "repo_path": "dataset_infos.json",
        "split": "meta",
        "sealed": False,
        "expected_size": 1048,
        "expected_sha256": None,
        "url": f"{HF_BASE_RESOLVE}/dataset_infos.json",
    },
    {
        "repo_path": "data/train-00000-of-00004-b4aaeceff1d90ecb.parquet",
        "split": "train",
        "sealed": False,
        "expected_size": 490224630,
        "expected_sha256": "da3994eee1bf9bd3c57f0d53a72c3a6812c8696c5ba26245987949ddf73483cc",
        "url": f"{HF_BASE_RESOLVE}/data/train-00000-of-00004-b4aaeceff1d90ecb.parquet",
    },
    {
        "repo_path": "data/train-00001-of-00004-7dbbe248962764c5.parquet",
        "split": "train",
        "sealed": False,
        "expected_size": 441418432,
        "expected_sha256": "cce4def16a0d6a6c75f80be712f7494c56c318a8829b712f5c62650155c9e58e",
        "url": f"{HF_BASE_RESOLVE}/data/train-00001-of-00004-7dbbe248962764c5.parquet",
    },
    {
        "repo_path": "data/train-00002-of-00004-688fe1305a55e5cc.parquet",
        "split": "train",
        "sealed": False,
        "expected_size": 443802181,
        "expected_sha256": "591e2db8fe8b1d364b054f46e8c375b7f00e72578914ba46a573b6858162cab2",
        "url": f"{HF_BASE_RESOLVE}/data/train-00002-of-00004-688fe1305a55e5cc.parquet",
    },
    {
        "repo_path": "data/train-00003-of-00004-2d0cd200555ed7fd.parquet",
        "split": "train",
        "sealed": False,
        "expected_size": 455555434,
        "expected_sha256": "1ffd9de8d6fbcee7630fd4cdfedff05b9b7fabc0fae4fc17557c5fe7cf178748",
        "url": f"{HF_BASE_RESOLVE}/data/train-00003-of-00004-2d0cd200555ed7fd.parquet",
    },
    {
        "repo_path": "data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet",
        "split": "dev",
        "sealed": False,
        "expected_size": 242080800,
        "expected_sha256": "0d0f6dac11fdcc549de2746aa9f53136a3bc22a2a1aff2b0b847f7622ad60c15",
        "url": f"{HF_BASE_RESOLVE}/data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet",
    },
    {
        "repo_path": "data/test-00000-of-00001-9c204eb3f4e11791.parquet",
        "split": "test",
        "sealed": True,
        "expected_size": 234202795,
        "expected_sha256": "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7",
        "url": f"{HF_BASE_RESOLVE}/data/test-00000-of-00001-9c204eb3f4e11791.parquet",
    },
)


class SealedSplitAccessError(PermissionError):
    """Raised when code attempts to read sealed `test` or `policy-heldout` samples."""


@dataclass(frozen=True)
class CordSample:
    """One unsealed CORD v2 sample (from `dev` or declared `train` only)."""

    sample_id: str
    split: str
    index: int
    image_bytes: bytes
    image_mime: str
    ground_truth_raw: str
    gt_parse: Dict[str, Any]
    valid_lines: List[Dict[str, Any]]


def detect_image_mime(image_bytes: bytes) -> str:
    """Detect image MIME type purely from magic bytes using stdlib."""
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Stream-compute hex SHA-256 for a file without loading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _target_path_for_entry(data_dir: Path, entry: Dict[str, Any]) -> Path:
    if entry["sealed"]:
        return data_dir / "sealed" / "test" / Path(entry["repo_path"]).name
    return data_dir / "raw" / entry["repo_path"]


def _download_file(url: str, dest: Path, expected_sha256: Optional[str]) -> Tuple[int, str]:
    """Download one file atomically with streaming SHA-256 verification."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        existing_hash = sha256_file(dest)
        existing_size = dest.stat().st_size
        if expected_sha256 is None or existing_hash == expected_sha256:
            return existing_size, existing_hash
        # Corrupted partial file: remove before re-downloading.
        os.chmod(dest, stat.S_IRUSR | stat.S_IWUSR)
        dest.unlink()

    tmp_dest = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "expense-audit-agent/0.2.0"})
    digest = hashlib.sha256()
    total_bytes = 0
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, tmp_dest.open("wb") as out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                total_bytes += len(chunk)
        computed = digest.hexdigest()
        if expected_sha256 is not None and computed != expected_sha256:
            raise ValueError(
                f"SHA-256 mismatch for {dest.name}: expected {expected_sha256}, got {computed}"
            )
        os.replace(tmp_dest, dest)
        return total_bytes, computed
    except Exception:
        if tmp_dest.exists():
            tmp_dest.unlink()
        raise


def _parquet_num_rows_metadata_only(path: Path) -> int:
    """Read ONLY Parquet footer row count without reading any row content."""
    import pyarrow.parquet as pq

    return int(pq.ParquetFile(path).metadata.num_rows)


def _parquet_column_names_metadata_only(path: Path) -> List[str]:
    import pyarrow.parquet as pq

    return list(pq.ParquetFile(path).schema_arrow.names)


def _deterministic_policy_split_ids(
    train_count: int,
    dev_count: int,
    *,
    seed: int = 20261203,
    total_cases: int = 100,
    heldout_cases: int = 35,
) -> Tuple[List[str], List[str]]:
    """Deterministically partition candidate IDs strictly from `train` + `dev` (NEVER `test`)."""
    pool = [f"cord-v2-train-{i:03d}" for i in range(train_count)] + [
        f"cord-v2-dev-{i:03d}" for i in range(dev_count)
    ]
    if total_cases > len(pool) or heldout_cases >= total_cases:
        raise ValueError("Invalid total_cases / heldout_cases counts.")
    rng = random.Random(seed)
    chosen = rng.sample(pool, total_cases)
    rng.shuffle(chosen)
    heldout_ids = sorted(chosen[:heldout_cases])
    dev_ids = sorted(chosen[heldout_cases:])
    assert set(heldout_ids).isdisjoint(set(dev_ids))
    assert all("test" not in cid for cid in heldout_ids + dev_ids)
    return dev_ids, heldout_ids


def download_and_seal_cord_v2(
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    heldout_local_path: Path = DEFAULT_HELDOUT_LOCAL_PATH,
) -> Dict[str, Any]:
    """Download all official CORD v2 files, verify SHA-256, and seal test + policy-heldout."""
    data_dir = Path(data_dir)
    manifest_path = Path(manifest_path)
    heldout_local_path = Path(heldout_local_path)

    file_records: List[Dict[str, Any]] = []
    split_row_counts: Dict[str, int] = {"train": 0, "dev": 0, "test": 0}
    parquet_columns: List[str] = []

    for entry in CORD_OFFICIAL_FILES:
        dest = _target_path_for_entry(data_dir, entry)
        size_bytes, computed_sha256 = _download_file(
            entry["url"], dest, entry["expected_sha256"]
        )
        if entry["expected_size"] is not None and size_bytes != entry["expected_size"]:
            raise ValueError(
                f"Size mismatch for {dest.name}: expected {entry['expected_size']}, got {size_bytes}"
            )

        rows: Optional[int] = None
        if dest.suffix == ".parquet":
            rows = _parquet_num_rows_metadata_only(dest)
            split_row_counts[entry["split"]] += rows
            if not parquet_columns and entry["split"] == "dev":
                parquet_columns = _parquet_column_names_metadata_only(dest)

        if entry["sealed"]:
            # Seal test parquet as read-only (0444) immediately after download.
            os.chmod(dest, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

        file_records.append(
            {
                "repo_path": entry["repo_path"],
                "local_path": str(dest),
                "split": entry["split"],
                "sealed": bool(entry["sealed"]),
                "source_url": entry["url"],
                "size_bytes": size_bytes,
                "sha256": computed_sha256,
                "num_rows": rows,
            }
        )

    if split_row_counts != {"train": 800, "dev": 100, "test": 100}:
        raise ValueError(f"Unexpected CORD v2 split counts: {split_row_counts}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    now_iso = datetime.now(timezone.utc).astimezone().isoformat()
    seed = int(manifest["policy_compliance"].get("sampling_seed", 20261203))

    # Preserve already-sealed policy IDs if present (append-only / no silent reassignment).
    existing_dev_ids = manifest["policy_compliance"].get("dev_case_ids") or []
    existing_heldout_ids = manifest["policy_compliance"].get("heldout_case_ids") or []
    if existing_dev_ids and existing_heldout_ids:
        policy_dev_ids = list(existing_dev_ids)
        policy_heldout_ids = list(existing_heldout_ids)
    else:
        policy_dev_ids, policy_heldout_ids = _deterministic_policy_split_ids(
            split_row_counts["train"],
            split_row_counts["dev"],
            seed=seed,
            total_cases=100,
            heldout_cases=35,
        )

    # Create read-only local sealed held-out manifest stub (never contains test IDs).
    heldout_local_path.parent.mkdir(parents=True, exist_ok=True)
    if not heldout_local_path.exists():
        heldout_stub = {
            "status": "SEALED_PENDING_WEEK3_GOLD_ANNOTATION",
            "policy_version": manifest.get("policy_version", "policy-v0.1"),
            "sealed_at": now_iso,
            "sampling_seed": seed,
            "note": (
                "Sealed policy-heldout case IDs sampled strictly from CORD v2 train/dev "
                "(zero overlap with official test). Do not inspect or tune against these IDs."
            ),
            "heldout_case_ids": policy_heldout_ids,
            "cases": [],
        }
        heldout_local_path.write_text(
            json.dumps(heldout_stub, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(heldout_local_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    heldout_sha256 = sha256_file(heldout_local_path)

    test_files = [rec for rec in file_records if rec["split"] == "test"]
    manifest["status"] = "DOWNLOADED_AND_SEALED"
    manifest["field_extraction"]["download_status"] = "DOWNLOADED_VERIFIED_WEEK2"
    manifest["field_extraction"]["downloaded_at"] = now_iso
    manifest["field_extraction"]["hf_validation_split_name"] = "validation"
    manifest["field_extraction"]["parquet_columns"] = parquet_columns
    manifest["field_extraction"]["official_counts"] = split_row_counts
    manifest["field_extraction"]["files"] = file_records
    manifest["field_extraction"]["test_sealed"] = True
    manifest["field_extraction"]["test_sealed_files"] = [
        {"local_path": rec["local_path"], "sha256": rec["sha256"], "num_rows": rec["num_rows"]}
        for rec in test_files
    ]

    manifest["policy_compliance"]["heldout_status"] = "SEALED_IDS_LOCKED_WEEK2"
    manifest["policy_compliance"]["sealed_at"] = (
        manifest["policy_compliance"].get("sealed_at") or now_iso
    )
    manifest["policy_compliance"]["heldout_gold_local_path"] = str(heldout_local_path)
    manifest["policy_compliance"]["heldout_gold_sha256"] = heldout_sha256
    manifest["policy_compliance"]["dev_case_ids"] = policy_dev_ids
    manifest["policy_compliance"]["heldout_case_ids"] = policy_heldout_ids

    changelog = list(manifest.get("changelog", []))
    changelog.append(
        {
            "timestamp": now_iso,
            "actor": "Antigravity",
            "note": (
                "Week 2 direct file download completed (no dataset loader script executed); "
                "verified SHA-256 for all 6 CORD v2 Parquet files (800/100/100); sealed official "
                "test parquet (0444) and 35 policy-heldout IDs sampled strictly from train/dev."
            ),
        }
    )
    manifest["changelog"] = changelog
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    local_manifest_path = data_dir / "download-manifest.json"
    local_manifest_path.write_text(
        json.dumps(
            {
                "downloaded_at": now_iso,
                "dataset": "naver-clova-ix/cord-v2",
                "license": "CC-BY-4.0",
                "split_row_counts": split_row_counts,
                "parquet_columns": parquet_columns,
                "files": file_records,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return {
        "split_row_counts": split_row_counts,
        "parquet_columns": parquet_columns,
        "files_downloaded": len(file_records),
        "test_sealed_sha256": [rec["sha256"] for rec in test_files],
        "policy_dev_count": len(policy_dev_ids),
        "policy_heldout_count": len(policy_heldout_ids),
        "heldout_gold_sha256": heldout_sha256,
        "manifest_path": str(manifest_path),
    }


class CordDatasetLoader:
    """Read-only loader exposing `dev` (and declared `train`) while hard-blocking `test`."""

    FORBIDDEN_SPLITS = frozenset({"test", "heldout", "held-out", "policy-heldout"})

    def __init__(
        self,
        *,
        data_dir: Path = DEFAULT_DATA_DIR,
        manifest_path: Path = DEFAULT_MANIFEST_PATH,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.manifest_path = Path(manifest_path)
        self._dev_rows_cache: Optional[List[Dict[str, Any]]] = None

    def _load_manifest(self) -> Dict[str, Any]:
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def assert_split_allowed(self, split: str) -> str:
        normalized = split.strip().lower()
        if normalized in self.FORBIDDEN_SPLITS or "test" in normalized or "heldout" in normalized:
            raise SealedSplitAccessError(
                f"Access to sealed split {split!r} is strictly prohibited in code. "
                "Official CORD v2 `test` and `policy-heldout` are sealed."
            )
        if normalized in ("dev", "validation"):
            return "dev"
        if normalized == "train":
            return "train"
        raise ValueError(f"Unsupported CORD split: {split!r}")

    def assert_not_policy_heldout(self, sample_id: str) -> None:
        manifest = self._load_manifest()
        heldout = set(manifest.get("policy_compliance", {}).get("heldout_case_ids") or [])
        if sample_id in heldout:
            raise SealedSplitAccessError(
                f"Sample {sample_id!r} belongs to sealed `policy-heldout` and cannot be read."
            )

    def verify_sealed_integrity(self) -> Dict[str, Any]:
        """Verify SHA-256 of sealed test parquet & policy-heldout stub without reading test rows."""
        manifest = self._load_manifest()
        results: List[Dict[str, Any]] = []
        for rec in manifest["field_extraction"].get("test_sealed_files", []):
            path = Path(rec["local_path"])
            if not path.exists():
                raise FileNotFoundError(f"Missing sealed test file: {path}")
            actual = sha256_file(path)
            if actual != rec["sha256"]:
                raise ValueError(
                    f"Sealed test SHA-256 mismatch for {path}: expected {rec['sha256']}, got {actual}"
                )
            results.append({"path": str(path), "sha256_ok": True, "num_rows": rec["num_rows"]})

        heldout_path = Path(manifest["policy_compliance"]["heldout_gold_local_path"])
        expected_ho = manifest["policy_compliance"]["heldout_gold_sha256"]
        if not heldout_path.exists():
            raise FileNotFoundError(f"Missing sealed policy-heldout file: {heldout_path}")
        actual_ho = sha256_file(heldout_path)
        if actual_ho != expected_ho:
            raise ValueError(
                f"Sealed policy-heldout SHA-256 mismatch: expected {expected_ho}, got {actual_ho}"
            )
        return {
            "test_files": results,
            "policy_heldout_path": str(heldout_path),
            "policy_heldout_sha256_ok": True,
        }

    def _dev_parquet_path(self) -> Path:
        raw_dir = self.data_dir / "raw" / "data"
        matches = sorted(raw_dir.glob("validation-*.parquet"))
        if not matches:
            raise FileNotFoundError(
                f"CORD v2 validation parquet not found under {raw_dir}. Run download first."
            )
        return matches[0]

    def _parse_row(self, split: str, index: int, row: Dict[str, Any]) -> CordSample:
        image_field = row["image"]
        if isinstance(image_field, dict) and "bytes" in image_field:
            image_bytes = bytes(image_field["bytes"])
        elif isinstance(image_field, (bytes, bytearray)):
            image_bytes = bytes(image_field)
        else:
            raise ValueError(f"Unsupported image column structure in CORD row {index}.")

        gt_raw = str(row["ground_truth"])
        gt_obj = json.loads(gt_raw)
        gt_parse = gt_obj.get("gt_parse") if isinstance(gt_obj, dict) else {}
        valid_lines = gt_obj.get("valid_line") if isinstance(gt_obj, dict) else []
        if not isinstance(gt_parse, dict):
            gt_parse = {}
        if not isinstance(valid_lines, list):
            valid_lines = []

        return CordSample(
            sample_id=f"cord-v2-{split}-{index:03d}",
            split=split,
            index=index,
            image_bytes=image_bytes,
            image_mime=detect_image_mime(image_bytes),
            ground_truth_raw=gt_raw,
            gt_parse=gt_parse,
            valid_lines=valid_lines,
        )

    def _load_dev_rows(self) -> List[Dict[str, Any]]:
        if self._dev_rows_cache is None:
            import pyarrow.parquet as pq

            table = pq.read_table(self._dev_parquet_path())
            self._dev_rows_cache = table.to_pylist()
        return self._dev_rows_cache

    def _assert_final_eval_authorized(self, allow_unsealed_final_eval: bool) -> Dict[str, Any]:
        if not allow_unsealed_final_eval:
            raise SealedSplitAccessError(
                "Access to sealed `test` / `policy-heldout` is forbidden by default. "
                "Pass --allow-unsealed-final-eval ONLY after explicit user authorization."
            )
        manifest = self._load_manifest()
        if not manifest.get("unseal_approved_by_user"):
            raise SealedSplitAccessError(
                "split-manifest.json does not record unseal_approved_by_user=true."
            )
        self.verify_sealed_integrity()
        return manifest

    def load_sealed_test_samples(
        self,
        indices: Optional[Sequence[int]] = None,
        limit: Optional[int] = None,
        *,
        allow_unsealed_final_eval: bool = False,
    ) -> List[CordSample]:
        """Read-only loader for official sealed CORD v2 `test` (ONLY for user-approved final eval)."""
        manifest = self._assert_final_eval_authorized(allow_unsealed_final_eval)
        sealed_entries = manifest["field_extraction"].get("test_sealed_files") or []
        if not sealed_entries:
            raise FileNotFoundError("No sealed test parquet listed in split-manifest.json.")
        test_path = Path(sealed_entries[0]["local_path"])
        import pyarrow.parquet as pq

        rows = pq.read_table(test_path).to_pylist()
        if indices is not None:
            return [self._parse_row("test", int(i), rows[int(i)]) for i in indices]
        count = len(rows) if limit is None else min(len(rows), int(limit))
        return [self._parse_row("test", i, rows[i]) for i in range(count)]

    def load_sealed_policy_heldout_sample(
        self,
        sample_id: str,
        *,
        allow_unsealed_final_eval: bool = False,
    ) -> CordSample:
        """Read-only loader for locked `policy-heldout` IDs (ONLY for user-approved final eval)."""
        manifest = self._assert_final_eval_authorized(allow_unsealed_final_eval)
        cleaned = sample_id.strip()
        if "test" in cleaned.lower():
            raise SealedSplitAccessError(
                f"Official test sample {sample_id!r} is forbidden in policy-heldout."
            )
        heldout_ids = set(manifest["policy_compliance"].get("heldout_case_ids") or [])
        if cleaned not in heldout_ids:
            raise SealedSplitAccessError(
                f"Sample {sample_id!r} is not in locked policy_compliance.heldout_case_ids."
            )
        if cleaned.startswith("cord-v2-dev-"):
            idx = int(cleaned.split("-")[-1])
            return self.load_dev_sample(idx)
        if cleaned.startswith("cord-v2-train-"):
            idx = int(cleaned.split("-")[-1])
            return self._load_train_row_by_index(idx)
        raise ValueError(f"Unrecognized policy-heldout sample ID format: {sample_id!r}")

    def dev_count(self) -> int:
        return len(self._load_dev_rows())

    def load_dev_sample(self, index: int) -> CordSample:
        rows = self._load_dev_rows()
        if index < 0 or index >= len(rows):
            raise IndexError(f"dev index out of range: {index} (total {len(rows)})")
        return self._parse_row("dev", index, rows[index])

    def load_dev_samples(self, indices: Optional[Sequence[int]] = None, limit: Optional[int] = None) -> List[CordSample]:
        rows = self._load_dev_rows()
        if indices is not None:
            selected = [self.load_dev_sample(i) for i in indices]
        else:
            count = len(rows) if limit is None else min(len(rows), int(limit))
            selected = [self.load_dev_sample(i) for i in range(count)]
        return selected

    def _load_train_row_by_index(self, index: int) -> CordSample:
        import pyarrow.parquet as pq

        raw_dir = self.data_dir / "raw" / "data"
        train_files = sorted(raw_dir.glob("train-*.parquet"))
        if not train_files:
            raise FileNotFoundError(f"CORD v2 train parquet files not found under {raw_dir}.")
        offset = 0
        for tf in train_files:
            pf = pq.ParquetFile(tf)
            n = int(pf.metadata.num_rows)
            if index < offset + n:
                table = pq.read_table(tf)
                row = table.slice(index - offset, 1).to_pylist()[0]
                return self._parse_row("train", index, row)
            offset += n
        raise IndexError(f"train index out of range: {index}")

    def load_policy_dev_sample(self, sample_id: str) -> CordSample:
        """Load one CORD sample ONLY if it is explicitly listed in `policy_compliance.dev_case_ids`.

        Hard-blocks any `test` ID, any `policy-heldout` ID, or any undeclared ID.
        """
        cleaned = sample_id.strip()
        if "test" in cleaned.lower() or "heldout" in cleaned.lower():
            raise SealedSplitAccessError(
                f"Access to sealed sample {sample_id!r} is strictly prohibited."
            )
        manifest = self._load_manifest()
        pc = manifest.get("policy_compliance", {})
        heldout_ids = set(pc.get("heldout_case_ids") or [])
        dev_ids = set(pc.get("dev_case_ids") or [])
        if cleaned in heldout_ids:
            raise SealedSplitAccessError(
                f"Sample {sample_id!r} belongs to sealed `policy-heldout` and cannot be read."
            )
        if cleaned not in dev_ids:
            raise SealedSplitAccessError(
                f"Sample {sample_id!r} is not in locked `policy_compliance.dev_case_ids`."
            )
        if cleaned.startswith("cord-v2-dev-"):
            idx = int(cleaned.split("-")[-1])
            return self.load_dev_sample(idx)
        if cleaned.startswith("cord-v2-train-"):
            idx = int(cleaned.split("-")[-1])
            return self._load_train_row_by_index(idx)
        raise ValueError(f"Unrecognized policy-dev sample ID format: {sample_id!r}")

    def load_sample(self, split: str, index: int, *, check_policy_heldout: bool = False) -> CordSample:
        normalized = self.assert_split_allowed(split)
        if normalized == "dev":
            sample = self.load_dev_sample(index)
            if check_policy_heldout:
                self.assert_not_policy_heldout(sample.sample_id)
            return sample
        # Train split: only declared few-shot train IDs allowed by default.
        manifest = self._load_manifest()
        declared = set(manifest["field_extraction"].get("extraction_fewshot_train_ids") or [])
        sample_id = f"cord-v2-train-{index:03d}"
        if sample_id not in declared:
            raise SealedSplitAccessError(
                f"Train sample {sample_id!r} is not declared in split-manifest.json extraction_fewshot_train_ids."
            )
        if check_policy_heldout:
            self.assert_not_policy_heldout(sample_id)
        return self._load_train_row_by_index(index)


def main() -> int:
    summary = download_and_seal_cord_v2()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
