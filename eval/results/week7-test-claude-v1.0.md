# Final Official Test Extraction Evaluation Report (`week7-test-claude-v1.0`)

- **Generated At:** `2026-12-23T02:15:47.650162-08:00`
- **Dataset Split:** `CORD v2 test (sealed official)` — **One-time user-approved final eval (0444 read-only, zero post-eval tuning)**
- **Samples Evaluated:** `12` (stopped early for budget: `False`)
- **Model:** `anthropic/claude-fable-5.2` via `openrouter.ai`
- **Prompt Version:** `extract-v0.1`
- **Valid JSON Schema Rate:** `100.00%`

## Per-Field Metrics (CORD v2 `test`)

| Field | Gold Count | Normalized EM | Raw EM | MAE (IDR) | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `total` | 11 | 100.00% | 100.00% | 0.0 | Primary receipt payable amount |
| `subtotal` | 9 | 100.00% | 100.00% | 0.0 | Null agreement: 100.00% |
| `tax` | 4 | 100.00% | 100.00% | 0.0 | Null agreement: 100.00% |
| `currency` | 12 | 100.00% | — | — | Expected `IDR` on CORD v2 |
| `line_items` (name + total) | 12 | P=75.00% / R=88.89% / **F1=79.17%** | — | — | Name-only F1: 79.17% |
| `merchant` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 25.00% (`store_info` omitted in CORD v2) |
| `date` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 0.00% (omitted in CORD v2 `gt_parse`) |

## Cost & Latency

- **Run Total Cost:** `$0.496104 USD` (mean `$0.041342 USD` / receipt)
- **Cumulative Local Budget Total:** `$1.573889 USD` (stop threshold `$1.65 USD`, MVP cap `$10.00 USD`)
- **Tokens:** prompt `24933`, completion `7416`
- **Latency:** p50 `9583.0 ms`, p95 `13121.9 ms`

## Failure Case Samples (CORD v2 `dev`)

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
id: cord-v2-test-009
split: test
stage: extract
input_summary: CORD v2 test receipt cord-v2-test-009
expected: {"total": null, "subtotal": "36000", "tax": null, "line_item_count": 1}
actual: {"total": "36000", "subtotal": "36000", "tax": null, "line_item_count": 1, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

