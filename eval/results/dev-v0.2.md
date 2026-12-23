# Dev Extraction Evaluation Report (`dev-v0.2`)

- **Generated At:** `2026-12-22T23:31:53.169562-08:00`
- **Dataset Split:** `CORD v2 dev (validation)` — **Official `test` untouched & sealed**
- **Samples Evaluated:** `100` (stopped early for budget: `False`)
- **Model:** `deepseek/deepseek-v4.1-flash-1214` via `openrouter.ai`
- **Prompt Version:** `extract-v0.1`
- **Valid JSON Schema Rate:** `100.00%`

## Per-Field Metrics (CORD v2 `dev`)

| Field | Gold Count | Normalized EM | Raw EM | MAE (IDR) | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `total` | 98 | 100.00% | 88.78% | 0.0 | Primary receipt payable amount |
| `subtotal` | 67 | 97.01% | 85.07% | 0.0 | Null agreement: 100.00% |
| `tax` | 47 | 97.87% | 87.23% | 0.0 | Null agreement: 100.00% |
| `currency` | 100 | 98.00% | — | — | Expected `IDR` on CORD v2 |
| `line_items` (name + total) | 100 | P=78.09% / R=85.25% / **F1=79.96%** | — | — | Name-only F1: 81.96% |
| `merchant` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 26.00% (`store_info` omitted in CORD v2) |
| `date` | 0 (unannotated) | N/A | N/A | N/A | Non-null extracted: 1.00% (omitted in CORD v2 `gt_parse`) |

## Cost & Latency

- **Run Total Cost:** `$0.017922 USD` (mean `$0.000179 USD` / receipt)
- **Cumulative Local Budget Total:** `$0.019604 USD` (stop threshold `$1.50 USD`, MVP cap `$10.00 USD`)
- **Tokens:** prompt `131247`, completion `48225`
- **Latency:** p50 `4426.5 ms`, p95 `8437.3 ms`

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

```text
id: cord-v2-dev-016
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-016
expected: {"total": "20000", "subtotal": null, "tax": null, "line_item_count": 1}
actual: {"total": "20000", "subtotal": null, "tax": null, "line_item_count": 0, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

```text
id: cord-v2-dev-022
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-022
expected: {"total": "308000", "subtotal": "280000", "tax": "28000", "line_item_count": 1}
actual: {"total": "308000", "subtotal": "280000", "tax": "28000", "line_item_count": 3, "line_items_f1": 0.5}
error_type: 字段错误
notes: line_items_f1=0.500
```

```text
id: cord-v2-dev-025
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-025
expected: {"total": "207900", "subtotal": "180000", "tax": "18900", "line_item_count": 7}
actual: {"total": "207900", "subtotal": "180000", "tax": "18900", "line_item_count": 7, "line_items_f1": 0.714286}
error_type: 字段错误
notes: line_items_f1=0.714
```

```text
id: cord-v2-dev-028
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-028
expected: {"total": "22000", "subtotal": null, "tax": null, "line_item_count": 2}
actual: {"total": "22000", "subtotal": null, "tax": null, "line_item_count": 2, "line_items_f1": 0.5}
error_type: 字段错误
notes: line_items_f1=0.500
```

```text
id: cord-v2-dev-029
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-029
expected: {"total": null, "subtotal": "30000", "tax": null, "line_item_count": 1}
actual: {"total": "30000", "subtotal": "30000", "tax": null, "line_item_count": 1, "line_items_f1": 0.0}
error_type: 字段错误
notes: line_items_f1=0.000
```

```text
id: cord-v2-dev-030
split: dev
stage: extract
input_summary: CORD v2 dev receipt cord-v2-dev-030
expected: {"total": "21000", "subtotal": null, "tax": null, "line_item_count": 2}
actual: {"total": "21000", "subtotal": null, "tax": null, "line_item_count": 2, "line_items_f1": 0.5}
error_type: 字段错误
notes: line_items_f1=0.500
```

