# Dev Extraction Evaluation Report (`dev-smoke-v0.1`)

- **Generated At:** `2026-12-22T23:21:18.796133-08:00`
- **Dataset Split:** `CORD v2 dev (validation)` — **Official `test` untouched & sealed**
- **Samples Evaluated:** `10` (stopped early for budget: `False`)
- **Model:** `deepseek/deepseek-v4.1-flash-1214` via `openrouter.ai`
- **Prompt Version:** `extract-v0.1`
- **Valid JSON Schema Rate:** `100.00%`

## Per-Field Metrics (CORD v2 `dev`)

| Field | Gold Count | Normalized EM | Raw EM | MAE (IDR) | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `total` | 10 | 100.00% | 90.00% | 0.0 | Primary receipt payable amount |
| `subtotal` | 6 | 83.33% | 83.33% | 0.0 | Null agreement: 100.00% |
| `tax` | 4 | 100.00% | 100.00% | 0.0 | Null agreement: 100.00% |
| `currency` | 10 | 100.00% | — | — | Expected `IDR` on CORD v2 |
| `line_items` (name + total) | 10 | P=65.00% / R=73.33% / **F1=68.00%** | — | — | Name-only F1: 74.67% |
| `merchant` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 20.00% (`store_info` omitted in CORD v2) |
| `date` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 0.00% (omitted in CORD v2 `gt_parse`) |

## Cost & Latency

- **Run Total Cost:** `$0.001581 USD` (mean `$0.000158 USD` / receipt)
- **Cumulative Local Budget Total:** `$0.001688 USD` (stop threshold `$1.50 USD`, MVP cap `$10.00 USD`)
- **Tokens:** prompt `12696`, completion `3723`
- **Latency:** p50 `4101.0 ms`, p95 `6199.5 ms`

## Failure Case Samples (CORD v2 `dev`)

```text
id: cord-v2-dev-002
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-002
expected: {"total": "20000", "subtotal": "18181", "tax": "1818", "line_item_count": 1}
actual: {"total": "20000", "subtotal": "18181", "tax": "1818", "line_item_count": 1, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

```text
id: cord-v2-dev-004
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-004
expected: {"total": "41000", "subtotal": "41000", "tax": null, "line_item_count": 1}
actual: {"total": "41000", "subtotal": null, "tax": null, "line_item_count": 2, "line_items_f1": 0.666667}
error_type: 字段错误
notes: subtotal(gold=41000, pred=None); line_items_f1=0.667
```

```text
id: cord-v2-dev-005
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-005
expected: {"total": "8000", "subtotal": "7273", "tax": "727", "line_item_count": 1}
actual: {"total": "8000", "subtotal": "7273", "tax": "727", "line_item_count": 1, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

```text
id: cord-v2-dev-006
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-006
expected: {"total": "123000", "subtotal": null, "tax": null, "line_item_count": 3}
actual: {"total": "123000", "subtotal": null, "tax": null, "line_item_count": 3, "line_items_f1": 0.333333}
error_type: 字段错误
notes: line_items_f1=0.333
```

