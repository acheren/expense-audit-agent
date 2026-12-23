# Policy-Heldout Final Evaluation (`week7-policy-heldout-deepseek-full` · `prompt-full`)

- **Model:** `deepseek/deepseek-v4.1-flash-1214`
- **Split:** `policy-heldout` (`35` locked synthetic cases; one-time user-approved final eval, zero post-eval tuning)
- **Decision Accuracy:** `80.00%` (`28/35`)
- **Violation F1:** `90.32%` (P=93.33%, R=87.50%)
- **Clause Citation Micro F1:** `81.82%` (Exact set match `65.71%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/37`)
- **Tokens / Cost / Latency:** `272742` tokens, `$0.013612` USD (mean `$0.000389`), p50 `5237.0 ms`, p95 `34676.1 ms`

## Representative Failure Cases

```json
{
  "case_id": "CLM-PHO-002",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "citation",
  "expected": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-7.1"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-2.4",
      "LG-EXP-7.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=flag_missing_receipt_merchant; cord=cord-v2-dev-066; rationale=Receipt total (IDR 7,000 ≈ SGD 0.58) reconciles with the single line item and is well within the MEALS cap, submitted 8 days after the Wednesday receipt date. However, the merchant"
}
```

```json
{
  "case_id": "CLM-PHO-005",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "policy",
  "expected": {
    "decision": "approve",
    "clauses": []
  },
  "predicted": {
    "decision": "flag",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": "llm_request_error: Empty response content from openrouter.ai: Empty/null message.content in LLM response (finish_reason='length')."
  },
  "error_type": "其他",
  "evidence": "scenario=approve_meal_standard; cord=cord-v2-train-077; rationale="
}
```

```json
{
  "case_id": "CLM-PHO-012",
  "split": "policy-heldout",
  "mode": "prompt-full",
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
  "evidence": "scenario=reject_daily_meals_aggregate_exceeded; cord=cord-v2-train-257; rationale=The MEALS claim (IDR 165,000 ≈ SGD 13.75) combined with SGD 50.00 already spent on meals that same day totals SGD 63.75, exceeding the SGD 60.00 daily meals aggregate cap under LG-"
}
```

```json
{
  "case_id": "CLM-PHO-021",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.2"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.2",
      "LG-EXP-7.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_alcohol_soju_no_preapproval; cord=cord-v2-train-473; rationale=The MEALS receipt includes a Chamisul Soju line (IDR 110,000) — an alcoholic beverage that is non-reimbursable under LG-EXP-2.2, and the claim is not CLIENT_ENTERTAINMENT with a Fi"
}
```

```json
{
  "case_id": "CLM-PHO-022",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "policy",
  "expected": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-2.2"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.2",
      "LG-EXP-6.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=flag_alcohol_client_ent_with_preapproval; cord=cord-v2-train-499; rationale=Receipt includes Sauvignon Blanc Wine (alcohol) on a CLIENT_ENTERTAINMENT claim; although a pre-approval code PRE-2026-031 is cited (which would normally trigger review), the recei"
}
```

```json
{
  "case_id": "CLM-PHO-023",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-8.1"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": "llm_request_error: Empty response content from openrouter.ai: Empty/null message.content in LLM response (finish_reason='length')."
  },
  "error_type": "其他",
  "evidence": "scenario=reject_restricted_merchant_lounge; cord=cord-v2-train-505; rationale="
}
```

```json
{
  "case_id": "CLM-PHO-025",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "policy",
  "expected": {
    "decision": "approve",
    "clauses": []
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-7.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=approve_office_supplies_within_cap; cord=cord-v2-train-537; rationale=Claim is otherwise compliant (IDR 240,000 = SGD 20.00, within the SGD 50 office-supplies cap; submitted 8 days after the 2026-11-18 receipt; category matches the stationery merchan"
}
```

```json
{
  "case_id": "CLM-PHO-026",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.4"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-3.4",
      "LG-EXP-7.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_office_supplies_over_cap; cord=cord-v2-train-556; rationale=Office supplies claim of IDR 720,000 (SGD 60.00) exceeds the SGD 50.00 per-receipt cap with no Finance Manager pre-approval code, violating LG-EXP-3.4. Additionally, the verbatim e"
}
```

```json
{
  "case_id": "CLM-PHO-027",
  "split": "policy-heldout",
  "mode": "prompt-full",
  "stage": "policy",
  "expected": {
    "decision": "approve",
    "clauses": []
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-7.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=approve_local_transport_within_cap; cord=cord-v2-train-579; rationale=The extracted receipt total (IDR 180,000) conflicts with the verbatim OCR evidence span ('TOTAL 20.000'), creating an extraction ambiguity on a key field that must be escalated for"
}
```

```json
{
  "case_id": "CLM-PHO-030",
  "split": "policy-heldout",
  "mode": "prompt-full",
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
  "evidence": "scenario=reject_arithmetic_mismatch_real; cord=cord-v2-train-633; rationale=MEALS claim of IDR 68,500 (≈SGD 5.71) is well under the SGD 25 single-meal cap and SGD 60 daily aggregate cap, line items reconcile (88,500 − 20,000 discount = 68,500), submitted 8"
}
```

