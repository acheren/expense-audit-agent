# Week 4 Baseline Comparison Report (`week4-baselines-v0.1`)

- **Generated At:** `2026-12-23T00:23:48.084217-08:00`
- **Split:** `policy-dev` (65 locked synthetic cases; official `test` & 35 `policy-heldout` sealed & verified)
- **Policy Version:** `policy-v0.1`
- **Cumulative MVP Spend After Runs:** `$0.084578 USD` (MVP cap `$10.00 USD`)

## Side-by-Side Comparison (`deterministic` vs `prompt-full` vs `prompt-retrieval`)

| Mode | Model | 3-Class Acc | Violation F1 | Clause Micro F1 | Invalid/Hallucinated Clause Rate | Total Tokens | Mean Cost (USD) | Total Cost (USD) | Latency p50 / p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deterministic` | `deterministic-rules-v0.1` | **98.46%** | **98.31%** | **98.08%** | 0.00% (0) | 0 | `$0.000000` | `$0.000000` | `0.05` / `0.09` |
| `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | **86.15%** | **91.80%** | **81.60%** | 0.00% (0) | 524,125 | `$0.000407` | `$0.026464` | `5181.0` / `19444.4` |
| `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | **81.54%** | **87.72%** | **81.48%** | 0.00% (0) | 211,690 | `$0.000337` | `$0.021882` | `3993.0` / `15258.6` |

## Standardized Representative Failure Cases

```json
{
  "case_id": "CLM-PDEV-017",
  "split": "policy-dev",
  "mode": "deterministic",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.4"
    ]
  },
  "predicted": {
    "decision": "approve",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_ambiguous_dept_code_edge_case; cord=cord-v2-train-087; rationale="
}
```

```json
{
  "case_id": "CLM-PDEV-054",
  "split": "policy-dev",
  "mode": "deterministic",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.2",
      "LG-EXP-3.1"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_real_makoli_alcohol_edge_case; cord=cord-v2-train-589; rationale=Single-meal claim SGD 35.52 exceeds cap SGD 25.00 (attendees=1)."
}
```

```json
{
  "case_id": "CLM-PDEV-017",
  "split": "policy-dev",
  "mode": "prompt-full",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.4"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-2.4"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "出处错误",
  "evidence": "scenario=reject_ambiguous_dept_code_edge_case; cord=cord-v2-train-087; rationale=Merchant 'Toko Serba Demo' is a general retail store and the sole line item 'DEPT02' is too terse to confirm it is a local transport expense, so category consistency under LG-EXP-2"
}
```

```json
{
  "case_id": "CLM-PDEV-019",
  "split": "policy-dev",
  "mode": "prompt-full",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-7.1"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.2",
      "LG-EXP-7.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_missing_receipt_total; cord=cord-v2-train-113; rationale=The receipt lacks a legible transaction total (LG-EXP-7.1 mandatory field), and the claimed IDR 45,000 exceeds the only itemized line of IDR 22,000 with no stated total or document"
}
```

```json
{
  "case_id": "CLM-PDEV-040",
  "split": "policy-dev",
  "mode": "prompt-full",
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
      "LG-EXP-2.4",
      "LG-EXP-8.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_restricted_merchant_nightclub; cord=cord-v2-train-333; rationale=The receipt is from Velvet Crown Nightclub, a venue explicitly listed in Appendix B's Fictional Restricted Merchant Schedule, making the expense strictly non-reimbursable under LG-"
}
```

```json
{
  "case_id": "CLM-PDEV-042",
  "split": "policy-dev",
  "mode": "prompt-full",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.3"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.3",
      "LG-EXP-7.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_personal_item_cosmetics; cord=cord-v2-train-372; rationale=The receipt contains a 'Luxury Perfume 50ml' line (IDR 180,000), a personal cosmetic item that is non-reimbursable, and the claimed IDR 198,000 includes it with no documented exclu"
}
```

```json
{
  "case_id": "CLM-PDEV-004",
  "split": "policy-dev",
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
  "evidence": "scenario=flag_weekend_missing_context; cord=cord-v2-dev-068; rationale=Cafe receipt (2x Honey Mandarin, IDR 26,000 ≈ SGD 2.17) is consistent with the declared MEALS category and well within the SGD 25 single-meal and SGD 60 daily caps; the employee is"
}
```

```json
{
  "case_id": "CLM-PDEV-014",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.2"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-3.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_claimed_exceeds_receipt; cord=cord-v2-train-045; rationale=Claim is a MEALS expense within the single-meal cap (IDR 82,000 vs IDR 300,000 cap) and within the 30-day window, but the claimed amount (IDR 82,000) exceeds the receipt total (IDR"
}
```

```json
{
  "case_id": "CLM-PDEV-016",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
  "stage": "citation",
  "expected": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-7.2"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-2.4",
      "LG-EXP-7.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=flag_low_confidence; cord=cord-v2-train-084; rationale=Receipt extraction confidence is low and line items are terse/ambiguous ('Large 1'), so per LG-EXP-7.2 the claim cannot be auto-approved and must be escalated for review; the terse"
}
```

```json
{
  "case_id": "CLM-PDEV-017",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.4"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-2.4"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "出处错误",
  "evidence": "scenario=reject_ambiguous_dept_code_edge_case; cord=cord-v2-train-087; rationale=Merchant 'Toko Serba Demo' (a retail shop) with a single terse line item 'DEPT02' cannot be confidently classified as LOCAL_TRANSPORT, so LG-EXP-2.4 requires RECOMMEND_REVIEW. All "
}
```

