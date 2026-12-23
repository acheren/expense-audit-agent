"""Repeatable evaluation script for the 65 synthetic `policy-dev` cases.

Strictly verifies that all evaluated case IDs match `policy_compliance.dev_case_ids`
and have ZERO overlap with `policy-heldout` or official `test`. Outputs versioned
JSON + Markdown reports under `eval/results/<version>.{json,md}`.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from expense_audit_agent.data.cord import DEFAULT_MANIFEST_PATH
from expense_audit_agent.eval.dev_eval import DEFAULT_RESULTS_DIR
from expense_audit_agent.eval.policy_dev_builder import DEFAULT_POLICY_DEV_PATH
from expense_audit_agent.policy.engine import ClaimContext, PolicyEngine


def _prf(tp: int, fp: int, fn: int) -> Dict[str, Any]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else (1.0 if fp == 0 else 0.0)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def evaluate_policy_dev(
    *,
    version: str = "policy-dev-v0.1",
    dataset_path: Path = DEFAULT_POLICY_DEV_PATH,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    engine: Optional[PolicyEngine] = None,
) -> Dict[str, Any]:
    """Run deterministic policy engine over all 65 locked `policy-dev` cases."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    locked_dev_ids = set(manifest["policy_compliance"]["dev_case_ids"])
    locked_heldout_ids = set(manifest["policy_compliance"]["heldout_case_ids"])

    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    cases: List[Dict[str, Any]] = list(dataset["cases"])
    seen_cord_ids = {str(c["cord_sample_id"]) for c in cases}

    if seen_cord_ids != locked_dev_ids:
        raise ValueError(
            f"policy-dev dataset IDs do not match locked manifest dev_case_ids "
            f"(missing={len(locked_dev_ids - seen_cord_ids)}, extra={len(seen_cord_ids - locked_dev_ids)})"
        )
    if not seen_cord_ids.isdisjoint(locked_heldout_ids):
        raise ValueError("Data leak detected: policy-heldout ID found in policy-dev dataset!")
    if any("test" in cid for cid in seen_cord_ids):
        raise ValueError("Data leak detected: official test ID found in policy-dev dataset!")

    eng = engine if engine is not None else PolicyEngine()
    valid_clause_ids = set(eng.catalog.list_clause_ids())

    n_total = len(cases)
    decision_correct = 0
    confusion: Dict[str, Dict[str, int]] = {
        g: {p: 0 for p in ("approve", "flag", "reject")} for g in ("approve", "flag", "reject")
    }

    viol_tp = viol_fp = viol_fn = 0
    alert_tp = alert_fp = alert_fn = 0

    clause_tp_by_id: Counter[str] = Counter()
    clause_fp_by_id: Counter[str] = Counter()
    clause_fn_by_id: Counter[str] = Counter()
    clause_gold_support: Counter[str] = Counter()

    exact_clause_set_matches = 0
    total_findings_emitted = 0
    valid_citation_findings = 0

    records: List[Dict[str, Any]] = []
    failure_cases: List[Dict[str, Any]] = []

    for case in cases:
        claim = ClaimContext.from_dict(case["claim_context"])
        audit = eng.evaluate(case["receipt"], claim)

        exp = case["expected"]
        exp_dec = str(exp["decision"])
        pred_dec = audit.decision
        exp_clauses = set(exp["clause_ids"])
        pred_clauses = set(audit.triggered_clause_ids)

        confusion[exp_dec][pred_dec] += 1
        if pred_dec == exp_dec:
            decision_correct += 1

        # Violation (reject) binary metrics
        if exp_dec == "reject" and pred_dec == "reject":
            viol_tp += 1
        elif exp_dec != "reject" and pred_dec == "reject":
            viol_fp += 1
        elif exp_dec == "reject" and pred_dec != "reject":
            viol_fn += 1

        # Non-approve alert (flag or reject) binary metrics
        if exp_dec != "approve" and pred_dec != "approve":
            alert_tp += 1
        elif exp_dec == "approve" and pred_dec != "approve":
            alert_fp += 1
        elif exp_dec != "approve" and pred_dec == "approve":
            alert_fn += 1

        # Per-clause & citation accuracy
        if pred_clauses == exp_clauses:
            exact_clause_set_matches += 1
        for cid in exp_clauses:
            clause_gold_support[cid] += 1
        for cid in exp_clauses & pred_clauses:
            clause_tp_by_id[cid] += 1
        for cid in pred_clauses - exp_clauses:
            clause_fp_by_id[cid] += 1
        for cid in exp_clauses - pred_clauses:
            clause_fn_by_id[cid] += 1

        for f in audit.findings:
            total_findings_emitted += 1
            if f.clause_id in valid_clause_ids and bool(f.clause_excerpt.strip()) and f.policy_version == eng.catalog.policy_version:
                valid_citation_findings += 1

        rec_out = {
            "case_id": case["case_id"],
            "cord_sample_id": case["cord_sample_id"],
            "scenario_tag": case["scenario_tag"],
            "expected_decision": exp_dec,
            "predicted_decision": pred_dec,
            "expected_clauses": sorted(exp_clauses),
            "predicted_clauses": sorted(pred_clauses),
            "decision_match": pred_dec == exp_dec,
            "clause_set_match": pred_clauses == exp_clauses,
            "risk_level": audit.risk_level,
        }
        records.append(rec_out)

        if pred_dec != exp_dec or pred_clauses != exp_clauses:
            err_type = "漏报" if (exp_clauses - pred_clauses) else ("误报" if (pred_clauses - exp_clauses) else "出处错误")
            failure_cases.append(
                {
                    "id": case["case_id"],
                    "cord_sample_id": case["cord_sample_id"],
                    "split": "policy-dev",
                    "stage": "policy",
                    "input_summary": f"{case['scenario_tag']} ({case['cord_sample_id']})",
                    "expected": {"decision": exp_dec, "clauses": sorted(exp_clauses)},
                    "actual": {"decision": pred_dec, "clauses": sorted(pred_clauses)},
                    "error_type": err_type,
                    "policy_clause": ", ".join(sorted(exp_clauses)),
                    "notes": exp.get("notes", ""),
                }
            )

    all_seen_clauses = sorted(set(clause_gold_support.keys()) | set(clause_fp_by_id.keys()))
    per_clause: Dict[str, Any] = {}
    macro_f1_vals: List[float] = []
    micro_tp = sum(clause_tp_by_id.values())
    micro_fp = sum(clause_fp_by_id.values())
    micro_fn = sum(clause_fn_by_id.values())

    for cid in all_seen_clauses:
        stats = _prf(clause_tp_by_id[cid], clause_fp_by_id[cid], clause_fn_by_id[cid])
        stats["gold_support"] = clause_gold_support[cid]
        per_clause[cid] = stats
        if clause_gold_support[cid] > 0:
            macro_f1_vals.append(stats["f1"])

    micro_clause = _prf(micro_tp, micro_fp, micro_fn)
    macro_clause_f1 = round(sum(macro_f1_vals) / len(macro_f1_vals), 4) if macro_f1_vals else 0.0

    metrics = {
        "n_cases": n_total,
        "decision_accuracy": round(decision_correct / n_total, 4),
        "decision_correct": decision_correct,
        "confusion_matrix": confusion,
        "violation_reject_metrics": _prf(viol_tp, viol_fp, viol_fn),
        "non_approve_alert_metrics": _prf(alert_tp, alert_fp, alert_fn),
        "clause_citation": {
            "exact_clause_set_match_rate": round(exact_clause_set_matches / n_total, 4),
            "exact_clause_set_matches": exact_clause_set_matches,
            "micro": micro_clause,
            "macro_f1": macro_clause_f1,
            "valid_policy_grounding_rate": (
                round(valid_citation_findings / total_findings_emitted, 4) if total_findings_emitted else 1.0
            ),
            "total_findings_emitted": total_findings_emitted,
        },
        "per_clause": per_clause,
        "failure_cases": failure_cases,
    }

    report = {
        "schema_version": "policy-eval-v1",
        "version": version,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "split": "policy-dev",
        "policy_version": eng.catalog.policy_version,
        "policy_hash": eng.catalog.policy_hash,
        "test_split_untouched": True,
        "policy_heldout_untouched": True,
        "api_cost_usd": 0.0,
        "metrics": metrics,
        "records": records,
    }

    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / f"{version}.json"
    md_path = results_dir / f"{version}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_policy_markdown_report(report), encoding="utf-8")

    return {
        "json_path": str(json_path),
        "md_path": str(md_path),
        "metrics": metrics,
    }


def render_policy_markdown_report(report: Mapping[str, Any]) -> str:
    m = report["metrics"]
    viol = m["violation_reject_metrics"]
    alert = m["non_approve_alert_metrics"]
    cit = m["clause_citation"]
    cm = m["confusion_matrix"]

    def _pct(val: float) -> str:
        return f"{val * 100:.2f}%"

    lines = [
        f"# Policy Compliance Evaluation Report (`{report['version']}`)",
        "",
        f"- **Generated At:** `{report['generated_at']}`",
        f"- **Split:** `policy-dev` (`{m['n_cases']}` synthetic cases; **official `test` & 35 `policy-heldout` untouched**)",
        f"- **Policy Version:** `{report['policy_version']}` (SHA-256 `{report['policy_hash'][:16]}...`)",
        f"- **API Cost:** `${report['api_cost_usd']:.2f} USD` (100% deterministic engine)",
        "",
        "## Headline Metrics",
        "",
        "| Metric | Value | Details |",
        "| --- | ---: | --- |",
        f"| 3-Class Decision Accuracy (`approve`/`flag`/`reject`) | **{_pct(m['decision_accuracy'])}** | `{m['decision_correct']}/{m['n_cases']}` |",
        f"| Violation (`reject`) Precision / Recall / F1 | **{_pct(viol['precision'])} / {_pct(viol['recall'])} / {_pct(viol['f1'])}** | TP={viol['tp']}, FP={viol['fp']}, FN={viol['fn']} |",
        f"| Non-Approve Alert (`flag`+`reject`) P / R / F1 | **{_pct(alert['precision'])} / {_pct(alert['recall'])} / {_pct(alert['f1'])}** | TP={alert['tp']}, FP={alert['fp']}, FN={alert['fn']} |",
        f"| Exact Clause-Set Match Rate | **{_pct(cit['exact_clause_set_match_rate'])}** | `{cit['exact_clause_set_matches']}/{m['n_cases']}` |",
        f"| Clause Citation Micro P / R / F1 | **{_pct(cit['micro']['precision'])} / {_pct(cit['micro']['recall'])} / {_pct(cit['micro']['f1'])}** | Macro F1: `{_pct(cit['macro_f1'])}` |",
        f"| Valid Policy Grounding Rate (ID + Verbatim Excerpt) | **{_pct(cit['valid_policy_grounding_rate'])}** | `{cit['total_findings_emitted']}` emitted findings |",
        "",
        "## Decision Confusion Matrix (Rows = Expected, Cols = Predicted)",
        "",
        "| Expected \\ Predicted | `approve` | `flag` | `reject` |",
        "| --- | ---: | ---: | ---: |",
        f"| `approve` | {cm['approve']['approve']} | {cm['approve']['flag']} | {cm['approve']['reject']} |",
        f"| `flag` | {cm['flag']['approve']} | {cm['flag']['flag']} | {cm['flag']['reject']} |",
        f"| `reject` | {cm['reject']['approve']} | {cm['reject']['flag']} | {cm['reject']['reject']} |",
        "",
        "## Per-Clause Metrics",
        "",
        "| Clause ID | Gold Support | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for cid, stats in m["per_clause"].items():
        lines.append(
            f"| `{cid}` | {stats['gold_support']} | {stats['tp']} | {stats['fp']} | {stats['fn']} "
            f"| {_pct(stats['precision'])} | {_pct(stats['recall'])} | {_pct(stats['f1'])} |"
        )

    lines.extend(["", "## Failure Case Samples (`policy-dev`)", ""])
    failures = m["failure_cases"]
    if not failures:
        lines.append("No failures recorded.")
    else:
        for fc in failures:
            lines.extend(
                [
                    "```text",
                    f"id: {fc['id']} ({fc['cord_sample_id']})",
                    f"split: {fc['split']}",
                    f"stage: {fc['stage']}",
                    f"input_summary: {fc['input_summary']}",
                    f"expected: {json.dumps(fc['expected'], ensure_ascii=False)}",
                    f"actual: {json.dumps(fc['actual'], ensure_ascii=False)}",
                    f"error_type: {fc['error_type']}",
                    f"policy_clause: {fc['policy_clause']}",
                    f"notes: {fc['notes']}",
                    "```",
                    "",
                ]
            )
    return "\n".join(lines) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Repeatable evaluation on 65 locked policy-dev cases.")
    parser.add_argument("--version", default="policy-dev-v0.1")
    parser.add_argument("--dataset", default=str(DEFAULT_POLICY_DEV_PATH))
    parser.add_argument("--results-dir", default=str(DEFAULT_RESULTS_DIR))
    args = parser.parse_args(argv)

    out = evaluate_policy_dev(
        version=args.version,
        dataset_path=Path(args.dataset),
        results_dir=Path(args.results_dir),
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
