# Final Official Test Extraction Evaluation Report (`week7-test-deepseek-v1.0`)

- **Generated At:** `2026-12-23T02:11:36.369900-08:00`
- **Dataset Split:** `CORD v2 test (sealed official)` — **One-time user-approved final eval (0444 read-only, zero post-eval tuning)**
- **Samples Evaluated:** `100` (stopped early for budget: `False`)
- **Model:** `deepseek/deepseek-v4.1-flash-1214` via `openrouter.ai`
- **Prompt Version:** `extract-v0.1`
- **Valid JSON Schema Rate:** `99.00%`

## Per-Field Metrics (CORD v2 `test`)

| Field | Gold Count | Normalized EM | Raw EM | MAE (IDR) | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `total` | 95 | 98.95% | 93.68% | 0.0 | Primary receipt payable amount |
| `subtotal` | 65 | 92.31% | 90.77% | 0.03 | Null agreement: 94.29% |
| `tax` | 41 | 97.56% | 92.68% | 166.29 | Null agreement: 100.00% |
| `currency` | 100 | 97.00% | — | — | Expected `IDR` on CORD v2 |
| `line_items` (name + total) | 100 | P=74.58% / R=80.73% / **F1=76.38%** | — | — | Name-only F1: 77.71% |
| `merchant` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 18.00% (`store_info` omitted in CORD v2) |
| `date` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 2.00% (omitted in CORD v2 `gt_parse`) |

## Cost & Latency

- **Run Total Cost:** `$0.020377 USD` (mean `$0.000204 USD` / receipt)
- **Cumulative Local Budget Total:** `$0.266481 USD` (stop threshold `$1.65 USD`, MVP cap `$10.00 USD`)
- **Tokens:** prompt `126463`, completion `51443`
- **Latency:** p50 `4780.5 ms`, p95 `8457.05 ms`

## Failure Case Samples (CORD v2 `dev`)

```text
id: cord-v2-test-000
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-000
expected: {"total": "60000", "subtotal": "60000", "tax": "5455", "line_item_count": 1}
actual: {"total": "60000", "subtotal": "60000", "tax": "5455", "line_item_count": 1, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

```text
id: cord-v2-test-002
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-002
expected: {"total": "28000", "subtotal": "28000", "tax": null, "line_item_count": 1}
actual: {"total": "28000", "subtotal": "28000", "tax": null, "line_item_count": 2, "line_items_f1": 0.666667}
error_type: 字段错误
notes: line_items_f1=0.667
```

```text
id: cord-v2-test-006
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-006
expected: {"total": "46000", "subtotal": null, "tax": null, "line_item_count": 3}
actual: {"total": "46000", "subtotal": null, "tax": null, "line_item_count": 3, "line_items_f1": 0.666667}
error_type: 字段错误
notes: line_items_f1=0.667
```

```text
id: cord-v2-test-007
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-007
expected: {"total": "111000", "subtotal": "100909", "tax": "10091", "line_item_count": 1}
actual: {"total": "111000", "subtotal": "100909", "tax": "10091", "line_item_count": 2, "line_items_f1": 0.666667}
error_type: 字段错误
notes: line_items_f1=0.667
```

```text
id: cord-v2-test-008
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-008
expected: {"total": "50000", "subtotal": "45455", "tax": "4545", "line_item_count": 1}
actual: {"total": "50000", "subtotal": "45455", "tax": "4545", "line_item_count": 3, "line_items_f1": 0.5}
error_type: 字段错误
notes: line_items_f1=0.500
```

```text
id: cord-v2-test-012
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-012
expected: {"total": "120000", "subtotal": null, "tax": null, "line_item_count": 2}
actual: {"total": "120000", "subtotal": null, "tax": null, "line_item_count": 2, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

```text
id: cord-v2-test-013
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-013
expected: {"total": "51300", "subtotal": "46636", "tax": "4664", "line_item_count": 2}
actual: {"total": "51300", "subtotal": "46634", "tax": "4664", "line_item_count": 2, "line_items_f1": 0.5}
error_type: 字段错误
notes: subtotal(gold=46636, pred=46634); line_items_f1=0.500
```

```text
id: cord-v2-test-016
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-016
expected: {"total": "70000", "subtotal": "63636", "tax": "6364", "line_item_count": 2}
actual: {"total": "70000", "subtotal": "63636", "tax": "6364", "line_item_count": 5, "line_items_f1": 0.285714}
error_type: 字段错误
notes: line_items_f1=0.286
```

```text
id: cord-v2-test-017
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-017
expected: {"total": "91000", "subtotal": "91000", "tax": null, "line_item_count": 6}
actual: {"total": "91000", "subtotal": "91000", "tax": null, "line_item_count": 7, "line_items_f1": 0.769231}
error_type: 字段错误
notes: line_items_f1=0.769
```

```text
id: cord-v2-test-018
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-018
expected: {"total": "156000", "subtotal": null, "tax": null, "line_item_count": 1}
actual: {"total": "156000", "subtotal": "156000", "tax": null, "line_item_count": 1, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

