# Policy-Heldout Final Evaluation (`week7-policy-heldout-deterministic` · `deterministic`)

- **Model:** `deterministic-rules-v0.1`
- **Split:** `policy-heldout` (`35` locked synthetic cases; one-time user-approved final eval, zero post-eval tuning)
- **Decision Accuracy:** `94.29%` (`33/35`)
- **Violation F1:** `93.33%` (P=100.00%, R=87.50%)
- **Clause Citation Micro F1:** `92.86%` (Exact set match `91.43%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/27`)
- **Tokens / Cost / Latency:** `0` tokens, `$0.000000` USD (mean `$0.000000`), p50 `0.06 ms`, p95 `0.13 ms`

## Representative Failure Cases

```json
{
  "case_id": "CLM-PHO-023",
  "split": "policy-heldout",
  "mode": "deterministic",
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
      "LG-EXP-6.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_restricted_merchant_lounge; cord=cord-v2-train-505; rationale=Receipt line items / subtotal + tax do not reconcile with stated receipt total beyond tolerance."
}
```

```json
{
  "case_id": "CLM-PHO-024",
  "split": "policy-heldout",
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
  "evidence": "scenario=reject_unseen_terse_dp_order_as_transport; cord=cord-v2-train-529; rationale="
}
```

```json
{
  "case_id": "CLM-PHO-030",
  "split": "policy-heldout",
  "mode": "deterministic",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.1"
    ]
  },
  "predicted": {
    "decision": "approve",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_arithmetic_mismatch_real; cord=cord-v2-train-633; rationale="
}
```

