# Policy-Heldout Final Evaluation (`week7-policy-heldout-deepseek-retrieval` · `prompt-retrieval`)

- **Model:** `deepseek/deepseek-v4.1-flash-1214`
- **Split:** `policy-heldout` (`35` locked synthetic cases; one-time user-approved final eval, zero post-eval tuning)
- **Decision Accuracy:** `74.29%` (`26/35`)
- **Violation F1:** `81.25%` (P=81.25%, R=81.25%)
- **Clause Citation Micro F1:** `74.19%` (Exact set match `62.86%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/33`)
- **Tokens / Cost / Latency:** `117940` tokens, `$0.012380` USD (mean `$0.000354`), p50 `3976.0 ms`, p95 `31313.6 ms`

## Representative Failure Cases

```json
{
  "case_id": "CLM-PHO-005",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "approve",
    "clauses": []
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=approve_meal_standard; cord=cord-v2-train-077; rationale=Line items sum to IDR 118,101; adding stated tax of IDR 10,736 and subtracting the IDR 1 discount yields IDR 128,836, which exceeds the stated total of IDR 118,100 by IDR 10,736 — "
}
```

```json
{
  "case_id": "CLM-PHO-006",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-4.3"
    ]
  },
  "predicted": {
    "decision": "approve",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=flag_weekend_missing_context; cord=cord-v2-train-095; rationale=Active employee (LG-EMP-011) submitted a single MEALS receipt of IDR 12,000 (~SGD 1.00), well within the SGD 25 single-meal and SGD 60 daily aggregate caps, with line items reconci"
}
```

```json
{
  "case_id": "CLM-PHO-010",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-4.1"
    ]
  },
  "predicted": {
    "decision": "approve",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_late_submission_no_waiver; cord=cord-v2-train-188; rationale=Active employee's MEALS claim of IDR 24,000 (≈SGD 2.00) is well within the single-meal cap (IDR 300,000) and daily aggregate cap, line items reconcile exactly (21,818 + 2,182 = 24,"
}
```

```json
{
  "case_id": "CLM-PHO-012",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.2"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.2",
      "LG-EXP-6.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_daily_meals_aggregate_exceeded; cord=cord-v2-train-257; rationale=The MEALS claim of IDR 165,000 (SGD 13.75) combined with same-day prior meals of SGD 50.00 totals SGD 63.75, exceeding the SGD 60.00 daily aggregate cap under LG-EXP-3.2. Additiona"
}
```

```json
{
  "case_id": "CLM-PHO-013",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "approve",
    "clauses": []
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=approve_team_meal_scaled_cap; cord=cord-v2-train-275; rationale=MEALS claim for 2 attendees has a cap of SGD 50.00 (IDR 600,000); the claimed IDR 260,150 is within cap... wait, let me check."
}
```

```json
{
  "case_id": "CLM-PHO-015",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.2"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.1",
      "LG-EXP-6.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_claimed_exceeds_receipt; cord=cord-v2-train-305; rationale=The receipt total is IDR 42,000 (≈SGD 3.50) but the claimed amount is IDR 82,000, which exceeds the SGD 25.00 (IDR 300,000) single-meal cap? No—wait, 82,000 IDR is below 300,000 ID"
}
```

```json
{
  "case_id": "CLM-PHO-018",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-7.3"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.1",
      "LG-EXP-7.3"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=flag_incomplete_metadata; cord=cord-v2-train-435; rationale=Line items sum to IDR 77,000 and stated tax is IDR 7,000, giving IDR 84,000 versus the stated total of IDR 77,000 — a IDR 7,000 gap far exceeding the max(1%, IDR 500) tolerance, vi"
}
```

```json
{
  "case_id": "CLM-PHO-020",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-1.1",
      "LG-EXP-4.2"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-1.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_terminated_employee; cord=cord-v2-train-472; rationale=Claimant LG-EMP-012 (Farhan Hakim) is listed as terminated effective 2026-01-31, yet the receipt is dated 2026-11-18, so the expense was incurred after termination and is non-reimb"
}
```

```json
{
  "case_id": "CLM-PHO-023",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-8.1"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.1",
      "LG-EXP-8.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_restricted_merchant_lounge; cord=cord-v2-train-505; rationale=Line items sum to IDR 78,500 against a stated total of IDR 54,950, a IDR 23,550 gap far exceeding the reconciliation tolerance (max 1% of total or IDR 500) on a legible receipt. Th"
}
```

```json
{
  "case_id": "CLM-PHO-025",
  "split": "policy-heldout",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "approve",
    "clauses": []
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-6.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=approve_office_supplies_within_cap; cord=cord-v2-train-537; rationale=Line items (2 x IDR 120,000 = IDR 240,000) reconcile with the stated total and the claim is within the SGD 50 office-supplies cap and 30-day window, but the receipt evidence text r"
}
```

