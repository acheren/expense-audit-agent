# Policy-Dev Evaluation (`week4-baselines-v0.1-deterministic` · `deterministic`)

- **Model:** `deterministic-rules-v0.1`
- **Split:** `policy-dev` (`65` cases; official `test` & 35 `policy-heldout` sealed and verified)
- **Decision Accuracy:** `98.46%` (`64/65`)
- **Violation F1:** `98.31%` (P=100.00%, R=96.67%)
- **Clause Citation Micro F1:** `98.08%` (Exact set match `96.92%`)
- **Invalid / Hallucinated Clause Rate:** `0.00%` (`0/51`)
- **Tokens / Cost / Latency:** `0` tokens, `$0.000000` USD (mean `$0.000000`), p50 `0.05 ms`, p95 `0.09 ms`

## Representative Failure Cases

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

