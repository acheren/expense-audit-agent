# Policy-Heldout Final Evaluation (`week7-policy-heldout-claude-full` · `prompt-full`)

- **Model:** `anthropic/claude-fable-5.2`
- **Split:** `policy-heldout` (`6` locked synthetic cases; one-time user-approved final eval, zero post-eval tuning)
- **Decision Accuracy:** `83.33%` (`5/6`)
- **Violation F1:** `80.00%` (P=66.67%, R=100.00%)
- **Clause Citation Micro F1:** `80.00%` (Exact set match `83.33%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/6`)
- **Tokens / Cost / Latency:** `77329` tokens, `$0.811304` USD (mean `$0.135217`), p50 `9130.0 ms`, p95 `15802.5 ms`

## Representative Failure Cases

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
    "decision": "reject",
    "clauses": [
      "LG-EXP-2.3",
      "LG-EXP-2.4"
    ],
    "hallucinated_clauses": [],
    "parse_error": null
  },
  "error_type": "误报",
  "evidence": "scenario=approve_meal_standard; cord=cord-v2-train-077; rationale=The receipt is claimed under MEALS, but its line items are non-food personal retail goods (M/POKO STD XXL5 diapers, CIPAIN PATCH pain patches, FOOT 6), which is a category mismatch"
}
```

