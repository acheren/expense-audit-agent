"""Repeatable CORD v2 `dev` field-extraction evaluation harness.

Strictly loads ONLY CORD v2 official `dev` (`validation`) samples via
`CordDatasetLoader`, enforces the Week 2 budget stop threshold ($1.50 default,
hard ceiling $2.00, MVP ceiling $10.00), and writes versioned JSON + Markdown
reports to `eval/results/<version>.{json,md}`.

Official `test` and `policy-heldout` are NEVER accessed by this module.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from expense_audit_agent.data.cord import CordDatasetLoader, CordSample, SealedSplitAccessError
from expense_audit_agent.extract.extractor import (
    EXTRACTION_PROMPT_VERSION,
    ExtractionResult,
    ReceiptExtractionError,
    ReceiptExtractor,
)
from expense_audit_agent.extract.normalize import (
    amount_abs_error,
    amounts_match,
    currencies_match,
    line_items_set_f1,
    normalize_amount,
    normalize_quantity,
)
from expense_audit_agent.llm.client import ENV_LLM_MODEL, LLMConfig, LLMRequestError, OpenAICompatibleClient
from expense_audit_agent.obs.budget import (
    DEFAULT_USAGE_PATH,
    WEEK2_SOFT_STOP_USD,
    BudgetExceededError,
    BudgetTracker,
)

DEFAULT_RESULTS_DIR = Path("eval/results")


@dataclass(frozen=True)
class CordGoldFields:
    """Normalized view of CORD v2 `gt_parse` annotations for one receipt."""

    sample_id: str
    total_raw: Optional[str]
    total: Optional[str]
    subtotal_raw: Optional[str]
    subtotal: Optional[str]
    tax_raw: Optional[str]
    tax: Optional[str]
    currency: str
    line_items: List[Dict[str, Optional[str]]]
    # CORD v2 removes store_info/payment_info for Indonesian legal reasons.
    merchant_annotated: bool = False
    date_annotated: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _flatten_str_field(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        return s if s else None
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        parts = [_flatten_str_field(v) for v in value]
        cleaned = [p for p in parts if p]
        return " ".join(cleaned) if cleaned else None
    return None


def _pick_amount_raw(value: Any, *, currency: str = "IDR") -> Optional[str]:
    """Extract a single amount string from a CORD field that may be str or list[str]."""
    if value is None:
        return None
    if isinstance(value, (str, int, float)):
        s = str(value).strip()
        return s if s else None
    if isinstance(value, list):
        # Prefer the last parseable amount in repeated totals/subtotals.
        candidates = [str(v).strip() for v in value if v is not None and str(v).strip()]
        for cand in reversed(candidates):
            if normalize_amount(cand, currency=currency) is not None:
                return cand
        return candidates[-1] if candidates else None
    return None


def _decimal_to_str(val: Optional[Decimal]) -> Optional[str]:
    if val is None:
        return None
    quantized = val.quantize(Decimal("0.01"))
    if quantized == quantized.to_integral_value():
        return str(quantized.to_integral_value())
    return format(quantized.normalize(), "f")


def _extract_section_dict(section: Any) -> Dict[str, Any]:
    if isinstance(section, dict):
        return section
    if isinstance(section, list):
        merged: Dict[str, Any] = {}
        for item in section:
            if isinstance(item, dict):
                merged.update(item)
        return merged
    return {}


def extract_cord_gold_fields(sample_id: str, gt_parse: Mapping[str, Any]) -> CordGoldFields:
    """Convert raw CORD v2 `gt_parse` structure into canonical evaluation gold fields."""
    total_sec = _extract_section_dict(gt_parse.get("total"))
    sub_sec = _extract_section_dict(gt_parse.get("sub_total"))

    total_raw = _pick_amount_raw(total_sec.get("total_price"), currency="IDR")
    subtotal_raw = _pick_amount_raw(sub_sec.get("subtotal_price"), currency="IDR")
    tax_raw = _pick_amount_raw(sub_sec.get("tax_price"), currency="IDR")

    total_dec = normalize_amount(total_raw, currency="IDR")
    subtotal_dec = normalize_amount(subtotal_raw, currency="IDR")
    tax_dec = normalize_amount(tax_raw, currency="IDR")

    raw_menu = gt_parse.get("menu")
    menu_entries: List[Mapping[str, Any]] = []
    if isinstance(raw_menu, dict):
        menu_entries = [raw_menu]
    elif isinstance(raw_menu, list):
        menu_entries = [entry for entry in raw_menu if isinstance(entry, Mapping)]

    items: List[Dict[str, Optional[str]]] = []
    for entry in menu_entries:
        name = _flatten_str_field(entry.get("nm"))
        if not name:
            continue
        qty_raw = _flatten_str_field(entry.get("cnt"))
        unit_raw = _pick_amount_raw(entry.get("unitprice"), currency="IDR")
        price_raw = _pick_amount_raw(entry.get("price"), currency="IDR")
        items.append(
            {
                "name": name,
                "quantity_raw": qty_raw,
                "quantity": _decimal_to_str(normalize_quantity(qty_raw)),
                "unit_price_raw": unit_raw,
                "unit_price": _decimal_to_str(normalize_amount(unit_raw, currency="IDR")),
                "line_total_raw": price_raw,
                "line_total": _decimal_to_str(normalize_amount(price_raw, currency="IDR")),
            }
        )

    return CordGoldFields(
        sample_id=sample_id,
        total_raw=total_raw,
        total=_decimal_to_str(total_dec),
        subtotal_raw=subtotal_raw,
        subtotal=_decimal_to_str(subtotal_dec),
        tax_raw=tax_raw,
        tax=_decimal_to_str(tax_dec),
        currency="IDR",
        line_items=items,
    )


def _percentile(values: Sequence[float], pct: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(float(ordered[lo]), 2)
    frac = rank - lo
    return round(float(ordered[lo] + frac * (ordered[hi] - ordered[lo])), 2)


def _raw_exact_match(pred_raw: Optional[str], gold_raw: Optional[str]) -> bool:
    if pred_raw is None and gold_raw is None:
        return True
    if pred_raw is None or gold_raw is None:
        return False
    return pred_raw.strip() == gold_raw.strip()


def evaluate_predictions_against_gold(
    records: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Compute per-field metrics, line-item F1, cost/latency stats, and failure cases.

    Each record has keys:
      - `sample_id`: str
      - `gold`: dict (CordGoldFields.to_dict())
      - `prediction`: dict or None (ExtractionResult.to_dict())
      - `error`: str or None
      - `latency_ms`: int
      - `cost_usd`: float
      - `prompt_tokens`: int
      - `completion_tokens`: int
    """
    n_total = len(records)
    if n_total == 0:
        raise ValueError("Cannot evaluate empty record list.")

    valid_json_count = 0
    merchant_non_null = 0
    date_non_null = 0

    field_stats: Dict[str, Dict[str, Any]] = {}
    for field_name in ("total", "subtotal", "tax"):
        n_gold_present = 0
        norm_hits = 0
        raw_hits = 0
        abs_errors: List[float] = []
        null_gold_total = 0
        null_gold_agreed = 0

        for rec in records:
            gold = rec["gold"]
            pred = rec.get("prediction")
            g_val = gold.get(field_name)
            g_raw = gold.get(f"{field_name}_raw")
            p_val = pred.get(field_name) if isinstance(pred, Mapping) else None
            p_raw = pred.get(f"{field_name}_raw") if isinstance(pred, Mapping) else None

            if g_val is not None:
                n_gold_present += 1
                if amounts_match(p_val, g_val, currency="IDR"):
                    norm_hits += 1
                if _raw_exact_match(p_raw, g_raw):
                    raw_hits += 1
                err = amount_abs_error(p_val, g_val, currency="IDR")
                if err is not None:
                    abs_errors.append(float(err))
            else:
                null_gold_total += 1
                if p_val is None:
                    null_gold_agreed += 1

        field_stats[field_name] = {
            "n_gold_present": n_gold_present,
            "normalized_exact_match": round(norm_hits / n_gold_present, 4) if n_gold_present else None,
            "raw_exact_match": round(raw_hits / n_gold_present, 4) if n_gold_present else None,
            "mae_idr": round(sum(abs_errors) / len(abs_errors), 2) if abs_errors else None,
            "median_ae_idr": _percentile(abs_errors, 50.0) if abs_errors else None,
            "null_gold_count": null_gold_total,
            "null_agreement_rate": round(null_gold_agreed / null_gold_total, 4) if null_gold_total else None,
        }

    currency_hits = 0
    item_precisions: List[float] = []
    item_recalls: List[float] = []
    item_f1s: List[float] = []
    item_name_f1s: List[float] = []
    latencies: List[float] = []
    total_cost = 0.0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    failure_cases: List[Dict[str, Any]] = []

    for rec in records:
        sample_id = str(rec["sample_id"])
        gold = rec["gold"]
        pred = rec.get("prediction")
        err_msg = rec.get("error")

        latencies.append(float(rec.get("latency_ms", 0)))
        total_cost += float(rec.get("cost_usd", 0.0))
        total_prompt_tokens += int(rec.get("prompt_tokens", 0))
        total_completion_tokens += int(rec.get("completion_tokens", 0))

        if isinstance(pred, Mapping) and not err_msg:
            valid_json_count += 1
            if pred.get("merchant"):
                merchant_non_null += 1
            if pred.get("date"):
                date_non_null += 1
            if currencies_match(pred.get("currency"), gold.get("currency", "IDR")):
                currency_hits += 1

            li_scores = line_items_set_f1(
                pred.get("line_items") or [],
                gold.get("line_items") or [],
                currency="IDR",
            )
            item_precisions.append(li_scores["precision"])
            item_recalls.append(li_scores["recall"])
            item_f1s.append(li_scores["f1"])
            item_name_f1s.append(li_scores["name_f1"])

            total_ok = True
            if gold.get("total") is not None:
                total_ok = amounts_match(pred.get("total"), gold.get("total"), currency="IDR")
            sub_ok = True
            if gold.get("subtotal") is not None:
                sub_ok = amounts_match(pred.get("subtotal"), gold.get("subtotal"), currency="IDR")
            tax_ok = True
            if gold.get("tax") is not None:
                tax_ok = amounts_match(pred.get("tax"), gold.get("tax"), currency="IDR")

            if (not total_ok or not sub_ok or not tax_ok or li_scores["f1"] < 0.8) and len(failure_cases) < 15:
                mismatches = []
                if not total_ok:
                    mismatches.append(f"total(gold={gold.get('total')}, pred={pred.get('total')})")
                if not sub_ok:
                    mismatches.append(f"subtotal(gold={gold.get('subtotal')}, pred={pred.get('subtotal')})")
                if not tax_ok:
                    mismatches.append(f"tax(gold={gold.get('tax')}, pred={pred.get('tax')})")
                if li_scores["f1"] < 0.8:
                    mismatches.append(f"line_items_f1={li_scores['f1']:.3f}")
                failure_cases.append(
                    {
                        "id": sample_id,
                        "split": "dev",
                        "stage": "extract",
                        "input_summary": f"CORD v2 dev receipt {sample_id}",
                        "expected": {
                            "total": gold.get("total"),
                            "subtotal": gold.get("subtotal"),
                            "tax": gold.get("tax"),
                            "line_item_count": len(gold.get("line_items") or []),
                        },
                        "actual": {
                            "total": pred.get("total"),
                            "subtotal": pred.get("subtotal"),
                            "tax": pred.get("tax"),
                            "line_item_count": len(pred.get("line_items") or []),
                            "line_items_f1": li_scores["f1"],
                        },
                        "error_type": "字段错误",
                        "policy_clause": None,
                        "notes": "; ".join(mismatches),
                    }
                )
        else:
            item_precisions.append(0.0)
            item_recalls.append(0.0)
            item_f1s.append(0.0)
            item_name_f1s.append(0.0)
            if len(failure_cases) < 15:
                failure_cases.append(
                    {
                        "id": sample_id,
                        "split": "dev",
                        "stage": "extract",
                        "input_summary": f"CORD v2 dev receipt {sample_id}",
                        "expected": {"total": gold.get("total")},
                        "actual": {"error": str(err_msg)},
                        "error_type": "其他",
                        "policy_clause": None,
                        "notes": f"Extraction/validation failure: {err_msg}",
                    }
                )

    return {
        "n_samples": n_total,
        "json_valid_rate": round(valid_json_count / n_total, 4),
        "fields": {
            "total": field_stats["total"],
            "subtotal": field_stats["subtotal"],
            "tax": field_stats["tax"],
            "currency": {
                "n_gold_present": n_total,
                "normalized_exact_match": round(currency_hits / n_total, 4),
                "expected_gold_currency": "IDR",
            },
            "line_items": {
                "macro_precision": round(sum(item_precisions) / n_total, 4),
                "macro_recall": round(sum(item_recalls) / n_total, 4),
                "macro_f1": round(sum(item_f1s) / n_total, 4),
                "macro_name_only_f1": round(sum(item_name_f1s) / n_total, 4),
            },
            "merchant": {
                "gold_annotated_in_cord_v2": False,
                "note": "store_info omitted from public CORD v2 due to Indonesian legal rules",
                "non_null_extraction_rate": round(merchant_non_null / n_total, 4),
            },
            "date": {
                "gold_annotated_in_cord_v2": False,
                "note": "receipt date omitted from public CORD v2 gt_parse",
                "non_null_extraction_rate": round(date_non_null / n_total, 4),
            },
        },
        "observability": {
            "total_cost_usd": round(total_cost, 6),
            "mean_cost_usd": round(total_cost / n_total, 6),
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "latency_p50_ms": _percentile(latencies, 50.0),
            "latency_p95_ms": _percentile(latencies, 95.0),
        },
        "failure_cases": failure_cases,
    }


def render_markdown_report(report: Mapping[str, Any]) -> str:
    """Format a concise Markdown summary report alongside the versioned JSON artifact."""
    m = report["metrics"]
    fields = m["fields"]
    obs = m["observability"]

    def _pct(val: Optional[float]) -> str:
        return f"{val * 100:.2f}%" if isinstance(val, (int, float)) else "N/A"

    split_name = str(report.get("split") or "dev")
    title_prefix = "Final Official Test" if split_name == "test" else "Dev"
    split_desc = (
        "`CORD v2 test (sealed official)` — **One-time user-approved final eval (0444 read-only, zero post-eval tuning)**"
        if split_name == "test"
        else "`CORD v2 dev (validation)` — **Official `test` untouched & sealed**"
    )

    lines = [
        f"# {title_prefix} Extraction Evaluation Report (`{report['version']}`)",
        "",
        f"- **Generated At:** `{report['generated_at']}`",
        f"- **Dataset Split:** {split_desc}",
        f"- **Samples Evaluated:** `{m['n_samples']}` (stopped early for budget: `{report['stopped_for_budget']}`)",
        f"- **Model:** `{report['model']}` via `{report['base_url_host']}`",
        f"- **Prompt Version:** `{report['prompt_version']}`",
        f"- **Valid JSON Schema Rate:** `{_pct(m['json_valid_rate'])}`",
        "",
        f"## Per-Field Metrics (CORD v2 `{split_name}`)",
        "",
        "| Field | Gold Count | Normalized EM | Raw EM | MAE (IDR) | Notes |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
        f"| `total` | {fields['total']['n_gold_present']} | {_pct(fields['total']['normalized_exact_match'])} | {_pct(fields['total']['raw_exact_match'])} | {fields['total']['mae_idr']} | Primary receipt payable amount |",
        f"| `subtotal` | {fields['subtotal']['n_gold_present']} | {_pct(fields['subtotal']['normalized_exact_match'])} | {_pct(fields['subtotal']['raw_exact_match'])} | {fields['subtotal']['mae_idr']} | Null agreement: {_pct(fields['subtotal']['null_agreement_rate'])} |",
        f"| `tax` | {fields['tax']['n_gold_present']} | {_pct(fields['tax']['normalized_exact_match'])} | {_pct(fields['tax']['raw_exact_match'])} | {fields['tax']['mae_idr']} | Null agreement: {_pct(fields['tax']['null_agreement_rate'])} |",
        f"| `currency` | {fields['currency']['n_gold_present']} | {_pct(fields['currency']['normalized_exact_match'])} | — | — | Expected `IDR` on CORD v2 |",
        f"| `line_items` (name + total) | {m['n_samples']} | P={_pct(fields['line_items']['macro_precision'])} / R={_pct(fields['line_items']['macro_recall'])} / **F1={_pct(fields['line_items']['macro_f1'])}** | — | — | Name-only F1: {_pct(fields['line_items']['macro_name_only_f1'])} |",
        f"| `merchant` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: {_pct(fields['merchant']['non_null_extraction_rate'])} (`store_info` omitted in CORD v2) |",
        f"| `date` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: {_pct(fields['date']['non_null_extraction_rate'])} (omitted in CORD v2 `gt_parse`) |",
        "",
        "## Cost & Latency",
        "",
        f"- **Run Total Cost:** `${obs['total_cost_usd']:.6f} USD` (mean `${obs['mean_cost_usd']:.6f} USD` / receipt)",
        f"- **Cumulative Local Budget Total:** `${report['cumulative_budget_usd']:.6f} USD` (stop threshold `${report['budget_stop_usd']:.2f} USD`, MVP cap `$10.00 USD`)",
        f"- **Tokens:** prompt `{obs['total_prompt_tokens']}`, completion `{obs['total_completion_tokens']}`",
        f"- **Latency:** p50 `{obs['latency_p50_ms']} ms`, p95 `{obs['latency_p95_ms']} ms`",
        "",
        "## Failure Case Samples (CORD v2 `dev`)",
        "",
    ]

    failures = m["failure_cases"]
    if not failures:
        lines.append("No failures recorded in this run.")
    else:
        for case in failures[:10]:
            lines.extend(
                [
                    "```text",
                    f"id: {case['id']}",
                    f"split: {case['split']}",
                    f"stage: {case['stage']}",
                    f"input_summary: {case['input_summary']}",
                    f"expected: {json.dumps(case['expected'], ensure_ascii=False)}",
                    f"actual: {json.dumps(case['actual'], ensure_ascii=False)}",
                    f"error_type: {case['error_type']}",
                    f"notes: {case['notes']}",
                    "```",
                    "",
                ]
            )
    return "\n".join(lines) + "\n"


def run_dev_evaluation(
    *,
    version: str,
    split: str = "dev",
    allow_unsealed_final_eval: bool = False,
    model_override: Optional[str] = None,
    limit: Optional[int] = None,
    indices: Optional[Sequence[int]] = None,
    budget_stop_usd: float = WEEK2_SOFT_STOP_USD,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    usage_path: Path = DEFAULT_USAGE_PATH,
    loader: Optional[CordDatasetLoader] = None,
    extractor: Optional[ReceiptExtractor] = None,
    reuse_from: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run repeatable evaluation on CORD v2 `dev` (or user-approved one-time `test`) split."""
    import os

    normalized_split = split.strip().lower()
    if normalized_split not in ("dev", "test"):
        raise ValueError(f"Unsupported extraction eval split: {split!r}")

    ds_loader = loader if loader is not None else CordDatasetLoader()
    if normalized_split == "test":
        samples: List[CordSample] = ds_loader.load_sealed_test_samples(
            indices=indices,
            limit=limit,
            allow_unsealed_final_eval=allow_unsealed_final_eval,
        )
    else:
        samples = ds_loader.load_dev_samples(indices=indices, limit=limit)
    if not samples:
        raise ValueError(f"No CORD v2 {normalized_split} samples selected.")

    tracker = BudgetTracker(usage_path=usage_path, soft_stop_usd=budget_stop_usd)
    if extractor is None:
        env_map: Optional[Dict[str, str]] = None
        if model_override:
            env_map = dict(os.environ)
            env_map[ENV_LLM_MODEL] = model_override.strip()
        client = OpenAICompatibleClient.from_env(
            environ=env_map,
            budget_tracker=tracker,
            timeout_seconds=90.0,
            max_retries=2,
        )
        ext = ReceiptExtractor(client)
    else:
        ext = extractor
        tracker = ext.client.budget_tracker

    reused_by_id: Dict[str, Dict[str, Any]] = {}
    if reuse_from is not None and Path(reuse_from).exists():
        prev = json.loads(Path(reuse_from).read_text(encoding="utf-8"))
        for rec in prev.get("records", []):
            if rec.get("prediction") and not rec.get("error"):
                reused_by_id[str(rec["sample_id"])] = rec

    records: List[Dict[str, Any]] = []
    stopped_for_budget = False
    budget_stop_reason: Optional[str] = None

    for sample in samples:
        gold = extract_cord_gold_fields(sample.sample_id, sample.gt_parse)
        if sample.sample_id in reused_by_id:
            prev_rec = dict(reused_by_id[sample.sample_id])
            prev_rec["gold"] = gold.to_dict()
            prev_rec["reused_from"] = str(reuse_from)
            records.append(prev_rec)
            continue

        try:
            tracker.assert_within_budget()
        except BudgetExceededError as exc:
            stopped_for_budget = True
            budget_stop_reason = str(exc)
            break

        try:
            result: ExtractionResult = ext.extract(
                sample.image_bytes,
                image_mime=sample.image_mime,
                claim_id=sample.sample_id,
                stage="eval",
            )
            records.append(
                {
                    "sample_id": sample.sample_id,
                    "index": sample.index,
                    "split": normalized_split,
                    "gold": gold.to_dict(),
                    "prediction": result.to_dict(),
                    "error": None,
                    "latency_ms": result.latency_ms,
                    "cost_usd": result.cost_usd,
                    "cost_source": result.cost_source,
                    "prompt_tokens": result.prompt_tokens,
                    "completion_tokens": result.completion_tokens,
                }
            )
        except BudgetExceededError as exc:
            stopped_for_budget = True
            budget_stop_reason = str(exc)
            break
        except (ReceiptExtractionError, LLMRequestError) as exc:
            records.append(
                {
                    "sample_id": sample.sample_id,
                    "index": sample.index,
                    "split": normalized_split,
                    "gold": gold.to_dict(),
                    "prediction": None,
                    "error": str(exc),
                    "latency_ms": getattr(exc, "latency_ms", 0),
                    "cost_usd": 0.0,
                    "cost_source": "estimated_unreconciled",
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                }
            )

    if not records:
        raise RuntimeError(f"Evaluation stopped before completing any sample: {budget_stop_reason}")

    metrics = evaluate_predictions_against_gold(records)
    for fc in metrics.get("failure_cases", []):
        fc["split"] = normalized_split
        fc["input_summary"] = f"CORD v2 {normalized_split} receipt {fc['id']}"
    budget_status = tracker.get_status()
    summary = ext.client.config.safe_summary()

    report: Dict[str, Any] = {
        "schema_version": "dev-eval-v1",
        "version": version,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "split": normalized_split,
        "test_split_untouched": normalized_split != "test",
        "one_time_final_eval": normalized_split == "test",
        "prompt_version": EXTRACTION_PROMPT_VERSION,
        "model": summary.get("model"),
        "base_url_host": summary.get("base_url_host"),
        "budget_stop_usd": budget_stop_usd,
        "stopped_for_budget": stopped_for_budget,
        "budget_stop_reason": budget_stop_reason,
        "cumulative_budget_usd": budget_status.total_cost_usd,
        "metrics": metrics,
        "records": records,
    }

    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / f"{version}.json"
    md_path = results_dir / f"{version}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown_report(report), encoding="utf-8")

    return {
        "json_path": str(json_path),
        "md_path": str(md_path),
        "stopped_for_budget": stopped_for_budget,
        "budget_stop_reason": budget_stop_reason,
        "cumulative_budget_usd": budget_status.total_cost_usd,
        "metrics": metrics,
    }


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Repeatable CORD v2 extraction evaluation (`dev` by default; `test` requires explicit --allow-unsealed-final-eval)."
    )
    parser.add_argument("--version", required=True, help="Version tag for eval/results/<version>.{json,md}")
    parser.add_argument("--split", choices=["dev", "test"], default="dev", help="Split to evaluate (default: dev)")
    parser.add_argument(
        "--allow-unsealed-final-eval",
        action="store_true",
        help="Explicit read-only authorization flag required when --split test is specified.",
    )
    parser.add_argument("--model", type=str, default=None, help="Optional LLM_MODEL override (does not modify .env)")
    parser.add_argument("--limit", type=int, default=None, help="Number of samples to evaluate (default: all 100)")
    parser.add_argument("--indices", type=str, default=None, help="Comma-separated sample indices, e.g. 0,1,2")
    parser.add_argument(
        "--budget-stop-usd",
        type=float,
        default=WEEK2_SOFT_STOP_USD,
        help=f"Stop threshold in USD (default: {WEEK2_SOFT_STOP_USD})",
    )
    parser.add_argument("--reuse-from", type=str, default=None, help="Optional previous result JSON to reuse valid predictions from")
    parser.add_argument("--results-dir", type=str, default=str(DEFAULT_RESULTS_DIR))
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    idx_list = [int(x.strip()) for x in args.indices.split(",") if x.strip()] if args.indices else None
    out = run_dev_evaluation(
        version=args.version,
        split=args.split,
        allow_unsealed_final_eval=args.allow_unsealed_final_eval,
        model_override=args.model,
        limit=args.limit,
        indices=idx_list,
        budget_stop_usd=args.budget_stop_usd,
        results_dir=Path(args.results_dir),
        reuse_from=Path(args.reuse_from) if args.reuse_from else None,
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
