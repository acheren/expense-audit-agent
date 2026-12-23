# Policy Compliance Evaluation Report (`policy-dev-v0.1`)

- **Generated At:** `2026-12-22T23:44:53.264795-08:00`
- **Split:** `policy-dev` (`65` synthetic cases; **official `test` & 35 `policy-heldout` untouched**)
- **Policy Version:** `policy-v0.1` (SHA-256 `7df2a3458578e869...`)
- **API Cost:** `$0.00 USD` (100% deterministic engine)

## Headline Metrics

| Metric | Value | Details |
| --- | ---: | --- |
| 3-Class Decision Accuracy (`approve`/`flag`/`reject`) | **98.46%** | `64/65` |
| Violation (`reject`) Precision / Recall / F1 | **100.00% / 96.67% / 98.31%** | TP=29, FP=0, FN=1 |
| Non-Approve Alert (`flag`+`reject`) P / R / F1 | **100.00% / 97.83% / 98.90%** | TP=45, FP=0, FN=1 |
| Exact Clause-Set Match Rate | **96.92%** | `63/65` |
| Clause Citation Micro P / R / F1 | **100.00% / 96.23% / 98.08%** | Macro F1: `98.15%` |
| Valid Policy Grounding Rate (ID + Verbatim Excerpt) | **100.00%** | `52` emitted findings |

## Decision Confusion Matrix (Rows = Expected, Cols = Predicted)

| Expected \ Predicted | `approve` | `flag` | `reject` |
| --- | ---: | ---: | ---: |
| `approve` | 19 | 0 | 0 |
| `flag` | 0 | 16 | 0 |
| `reject` | 1 | 0 | 29 |

## Per-Clause Metrics

| Clause ID | Gold Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LG-EXP-1.1` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-2.1` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-2.2` | 5 | 4 | 0 | 1 | 100.00% | 80.00% | 88.89% |
| `LG-EXP-2.3` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-2.4` | 2 | 1 | 0 | 1 | 100.00% | 50.00% | 66.67% |
| `LG-EXP-3.1` | 5 | 5 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-3.2` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-3.3` | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-3.4` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-3.5` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-3.6` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-4.1` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-4.2` | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-4.3` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-5.1` | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-5.2` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-6.1` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-6.2` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-7.1` | 6 | 6 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-7.2` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-7.3` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-8.1` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-8.2` | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| `LG-EXP-9.2` | 1 | 1 | 0 | 0 | 100.00% | 100.00% | 100.00% |

## Failure Case Samples (`policy-dev`)

```text
id: CLM-PDEV-017 (cord-v2-train-087)
split: policy-dev
stage: policy
input_summary: reject_ambiguous_dept_code_edge_case (cord-v2-train-087)
expected: {"decision": "reject", "clauses": ["LG-EXP-2.4"]}
actual: {"decision": "approve", "clauses": []}
error_type: 漏报
policy_clause: LG-EXP-2.4
notes: Honest hybrid edge case: terse POS code DEPT02 on retail receipt misclassified as LOCAL_TRANSPORT (tests deterministic keyword limitation).
```

```text
id: CLM-PDEV-054 (cord-v2-train-589)
split: policy-dev
stage: policy
input_summary: reject_real_makoli_alcohol_edge_case (cord-v2-train-589)
expected: {"decision": "reject", "clauses": ["LG-EXP-2.2", "LG-EXP-3.1"]}
actual: {"decision": "reject", "clauses": ["LG-EXP-3.1"]}
error_type: 漏报
policy_clause: LG-EXP-2.2, LG-EXP-3.1
notes: Honest hybrid edge case: real CORD item MAKOLI (Korean rice wine, LG-EXP-2.2) + single-meal overcap SGD 35.52 (LG-EXP-3.1).
```

