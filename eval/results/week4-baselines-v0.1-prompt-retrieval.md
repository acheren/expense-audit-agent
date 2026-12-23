# Policy-Dev Evaluation (`week4-baselines-v0.1-prompt-retrieval` · `prompt-retrieval`)

- **Model:** `deepseek/deepseek-v4.1-flash-1214`
- **Split:** `policy-dev` (`65` cases; official `test` & 35 `policy-heldout` sealed and verified)
- **Decision Accuracy:** `81.54%` (`53/65`)
- **Violation F1:** `87.72%` (P=92.59%, R=83.33%)
- **Clause Citation Micro F1:** `81.48%` (Exact set match `73.85%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/55`)
- **Tokens / Cost / Latency:** `211690` tokens, `$0.021882` USD (mean `$0.000337`), p50 `3993.0 ms`, p95 `15258.6 ms`

## Representative Failure Cases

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

```json
{
  "case_id": "CLM-PDEV-022",
  "split": "policy-dev",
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
  "evidence": "scenario=reject_late_submission_no_waiver; cord=cord-v2-train-134; rationale=Active employee (LG-EMP-009) submitted a MEALS claim of IDR 54,000 (≈SGD 4.50) for a cafe receipt whose line items (29,000 + 25,000) reconcile exactly with the stated total, well w"
}
```

```json
{
  "case_id": "CLM-PDEV-030",
  "split": "policy-dev",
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
  "evidence": "scenario=reject_terminated_employee; cord=cord-v2-train-225; rationale=Claimant LG-EMP-012 (Farhan Hakim) is listed as terminated effective 2026-01-31, yet the receipt is dated 2026-11-18, so the expense was incurred after termination and is non-reimb"
}
```

```json
{
  "case_id": "CLM-PDEV-031",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "reject",
    "clauses": [
      "LG-EXP-4.2"
    ]
  },
  "predicted": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-4.1"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=reject_future_dated_receipt; cord=cord-v2-train-268; rationale=The claim is otherwise compliant (IDR 17,000 meal is well under the LG-EXP-3.1 single-meal cap, line items reconcile to the total, and the employee is active), but the submission d"
}
```

```json
{
  "case_id": "CLM-PDEV-036",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
  "stage": "citation",
  "expected": {
    "decision": "reject",
    "clauses": [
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
  "evidence": "scenario=reject_pre_hire_receipt; cord=cord-v2-train-304; rationale=Employee LG-EMP-011 (Budi Santoso) has a hire date of 2025-09-01, but the receipt is dated 2025-08-15, so the expense was incurred before employment began and not during approved w"
}
```

```json
{
  "case_id": "CLM-PDEV-043",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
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
  "case_id": "CLM-PDEV-044",
  "split": "policy-dev",
  "mode": "prompt-retrieval",
  "stage": "policy",
  "expected": {
    "decision": "flag",
    "clauses": [
      "LG-EXP-6.2"
    ]
  },
  "predicted": {
    "decision": "approve",
    "clauses": [],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "漏报",
  "evidence": "scenario=flag_unexplained_partial_claim; cord=cord-v2-train-403; rationale=Active employee LG-EMP-007 submitted a MEALS claim 6 days after the 2026-11-18 receipt (within the 30-day window, not future-dated, post-hire), for IDR 10,850 (~SGD 0.90), well und"
}
```

