# Policy-Dev Evaluation (`week4-baselines-v0.1-prompt-full` · `prompt-full`)

- **Model:** `deepseek/deepseek-v4.1-flash-1214`
- **Split:** `policy-dev` (`65` cases; official `test` & 35 `policy-heldout` sealed and verified)
- **Decision Accuracy:** `86.15%` (`56/65`)
- **Violation F1:** `91.80%` (P=90.32%, R=93.33%)
- **Clause Citation Micro F1:** `81.60%` (Exact set match `70.77%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/72`)
- **Tokens / Cost / Latency:** `524125` tokens, `$0.026464` USD (mean `$0.000407`), p50 `5181.0 ms`, p95 `19444.4 ms`

## Representative Failure Cases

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
  "case_id": "CLM-PDEV-043",
  "split": "policy-dev",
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
  "evidence": "scenario=approve_partial_claim_personal_excluded; cord=cord-v2-train-399; rationale="
}
```

```json
{
  "case_id": "CLM-PDEV-045",
  "split": "policy-dev",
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
  "evidence": "scenario=reject_arithmetic_mismatch_real_tax; cord=cord-v2-train-421; rationale=MEALS claim of IDR 53,000 (≈SGD 4.42) is well within the SGD 25 single-meal cap, line items plus 10% tax reconcile exactly to the stated total, the claimed amount matches the recei"
}
```

```json
{
  "case_id": "CLM-PDEV-046",
  "split": "policy-dev",
  "mode": "prompt-full",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.1"
    ]
  },
  "predicted": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-6.1",
      "LG-EXP-6.2"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_arithmetic_mismatch_items; cord=cord-v2-train-433; rationale=Line items (43,636+49,091+10,000+10,909 = 113,636) plus tax 11,364 equal 125,000 IDR, matching the receipt's printed TOTAL 125,000, but the extracted total and claimed_amount are 1"
}
```

```json
{
  "case_id": "CLM-PDEV-048",
  "split": "policy-dev",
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
  "evidence": "scenario=flag_alcohol_client_ent_with_preapproval; cord=cord-v2-train-450; rationale=Receipt includes a House Red Wine Glass (IDR 95,000) on a CLIENT_ENTERTAINMENT claim; the pre-approval code PRE-2026-019 does not cure the alcohol prohibition, which requires a val"
}
```

```json
{
  "case_id": "CLM-PDEV-049",
  "split": "policy-dev",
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
  "evidence": "scenario=reject_tobacco_cigarettes; cord=cord-v2-train-461; rationale=The MEALS receipt includes a 'Marlboro Cigarettes Pack' (IDR 45,000) and the full IDR 98,000 total was claimed without excluding the tobacco item, breaching the tobacco prohibition"
}
```

```json
{
  "case_id": "CLM-PDEV-050",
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
      "LG-EXP-2.4",
      "LG-EXP-6.2",
      "LG-EXP-7.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=reject_missing_receipt_total; cord=cord-v2-train-507; rationale=The receipt's only line item is 'Pertamax' fuel (22.1 L @ Rp 9,850 = Rp 217,685), which is not a meal, so declaring it under MEALS is a category mismatch (LG-EXP-2.4); the receipt "
}
```

