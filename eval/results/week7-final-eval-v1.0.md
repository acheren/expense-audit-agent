# Week 7 One-Time Official Final Evaluation Report (`week7-final-eval-v1.0`)

- **Generated At:** `2026-12-23 PT`
- **Authorization:** Formal user approval recorded in [eval/splits/split-manifest.json](../splits/split-manifest.json) (`unseal_approved_by_user: true`)
- **Zero-Tuning Protocol:** **Strictly obeyed.** Zero prompts, deterministic rules, retrieval logic, normalizers, or held-out gold labels were modified after running any `test` or `policy-heldout` evaluation.
- **Sealed Files Integrity (Post-Eval Verified):**
  - `data/cord-v2/sealed/test/test-00000-of-00001-9c204eb3f4e11791.parquet`: `mode 0444`, SHA-256 unchanged (`sha256_ok: true`)
  - `.local/sealed/policy-heldout-gold.json`: `mode 0444`, SHA-256 unchanged (`policy_heldout_sha256_ok: true`)
- **Models Evaluated:** `deterministic-rules-v0.1`, `deepseek/deepseek-v4.1-flash-1214`, `anthropic/claude-fable-5.2` (OpenAI-compatible endpoint)
- **7-Week Cumulative MVP Spend:** **`$1.573889 / $10.00 USD`** (Week 7 incremental spend: **`$1.489311 USD`**, strictly under the `$1.60` Week 7 budget ceiling and `$2.00` key limit; zero HTTP 402 errors)

---

## 1. Official CORD v2 `test` Receipt Extraction (`dev` → `test` Generalization & Dual-Model Comparison)

### 1.1 Full Split Generalization (`deepseek/deepseek-v4.1-flash-1214`, `n = 100/100`)

| Split / Version | Model | `n` | Valid JSON | `total` EM (MAE IDR) | `subtotal` EM | `tax` EM | `currency` EM | `line_items` F1 | Total Cost (USD) | Mean Cost | Latency p50 / p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` (`dev-v0.2`) | `deepseek/deepseek-v4.1-flash-1214` | `100/100` | `100.00%` | `100.00%` (`0.0`) | `97.01%` | `97.87%` | `98.00%` | `79.96%` | `$0.017922` | `$0.000179` | `4,426.5` / `8,437.3` |
| `test` (`week7-test-deepseek-v1.0`) | `deepseek/deepseek-v4.1-flash-1214` | `100/100` | **99.00%** | **98.95%** (`0.0`) | **92.31%** | **97.56%** | **97.00%** | **76.38%** | `$0.020377` | `$0.000204` | `4,780.5` / `8,457.1` |
| **Generalization Delta (`test - dev`)** | — | — | `-1.00 pp` | `-1.05 pp` | `-4.70 pp` | `-0.31 pp` | `-1.00 pp` | `-3.58 pp` | `+$0.002455` | `+$0.000025` | `+354.0` / `+19.8` |

### 1.2 Matched Official `test` Prefix Comparison (`n = 12/100`, `cord-v2-test-000`..`011`)

> **Budget transparency note:** On `anthropic/claude-fable-5.2` (`$8.00` / 1M prompt, `$40.00` / 1M completion), live probe `cord-v2-test-000` measured `$0.043656` / receipt (full 100 receipts ≈ `$4.37`, exceeding both the `$1.60` Week 7 cap and the `$2.00` API key limit). We therefore ran the largest budget-safe deterministic prefix **`n = 12/100`** (`cord-v2-test-000`..`011`) alongside the exact matched 12-receipt slice from `deepseek/deepseek-v4.1-flash-1214`:

| Model (`test` Prefix `0..11`) | `n` | Valid JSON | `total` EM | `subtotal` EM | `tax` EM | `currency` EM | `line_items` F1 | Cost (12 Receipts) | Mean Cost / Receipt | Latency p50 / p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deepseek/deepseek-v4.1-flash-1214` | `12/100` | `100.00%` | **100.00%** | **100.00%** | **100.00%** | **100.00%** | **79.17%** | **`$0.002328`** | **`$0.000194`** | **`4,895.5`** / **`6,422.1`** |
| `anthropic/claude-fable-5.2` | `12/100` | `100.00%` | **100.00%** | **100.00%** | **100.00%** | **100.00%** | **79.17%** | `$0.496104` | `$0.041342` | `9,583.0` / `13,121.9` |

**Extraction Takeaway:** On the matched 12-receipt official `test` slice, both models tied point-for-point (`100%` on every headline financial field and `79.17%` `line_items` F1), while `deepseek/deepseek-v4.1-flash-1214` was **213x cheaper per receipt** and **~2x faster**. Across all 100 official `test` receipts, DeepSeek Flash's **only** total/schema error (`cord-v2-test-065`) was a validator rejection `unparseable_tax:'-'` when the receipt printed a dash for zero tax — zero OCR total misreads across the 94 validated receipts with gold totals.

---

## 2. `policy-heldout` Compliance Evaluation (`policy-dev` → `policy-heldout` Generalization)

### 2.1 Full Split Generalization (`policy-dev` `n=65` vs. `policy-heldout` `n=35/35`)

| Split | Mode | Model | `n` | Valid JSON | 3-Class Acc | Violation F1 | Clause Micro F1 | Exact Clause Set | Hallucinated Rate | Total Cost (USD) | Latency p50 / p95 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `policy-dev` | `deterministic` | `deterministic-rules-v0.1` | `65` | `100.00%` | `98.46%` | `98.31%` | `98.08%` | `96.92%` | `0.00%` | `$0.000000` | `0.05` / `0.09` |
| `policy-heldout` | `deterministic` | `deterministic-rules-v0.1` | `35/35` | `100.00%` | **94.29%** (`-4.17 pp`) | **93.33%** (`-4.98 pp`) | **92.86%** (`-5.22 pp`) | **91.43%** | `0.00%` | **`$0.000000`** | **`0.06`** / **`0.13`** |
| `policy-dev` | `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `65` | `96.92%` | `86.15%` | `91.80%` | `81.60%` | `70.77%` | `0.00%` | `$0.026464` | `5,181.0` / `19,444.4` |
| `policy-heldout` | `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `35/35` | `94.29%` | **80.00%** (`-6.15 pp`) | **90.32%** (`-1.48 pp`) | **81.82%** (`+0.22 pp`) | `65.71%` | `0.00%` | `$0.013612` | `5,237.0` / `34,676.1` |
| `policy-dev` | `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `65` | `96.92%` | `81.54%` | `87.72%` | `81.48%` | `73.85%` | `0.00%` | `$0.021882` | `3,993.0` / `15,258.6` |
| `policy-heldout` | `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `35/35` | `97.14%` | **74.29%** (`-7.25 pp`) | **81.25%** (`-6.47 pp`) | **74.19%** (`-7.29 pp`) | `62.86%` | `0.00%` | `$0.012380` | `3,976.0` / `31,313.6` |

### 2.2 Matched `policy-heldout` Prefix Comparison (`n = 6/35`, `CLM-PHO-001`..`006`: 2 `approve`, 2 `flag`, 2 `reject`)

> **Budget transparency note:** On OpenRouter, `anthropic/claude-fable-5.2` `prompt-full` (~12K tokens including full `policy-v0.1.md`) did not hit cross-request ephemeral prompt caching and billed `$0.118–$0.141` / claim (full 35 cases ≈ `$4.15`, impossible under a `$1.60` run budget / `$2.00` key limit). We ran the balanced deterministic prefix **`n = 6/35`** (`CLM-PHO-001`..`006`) and report exact matched-prefix metrics across all 4 engines:

| Mode (`policy-heldout` Prefix `001..006`) | Model | `n` | Valid JSON | 3-Class Acc | Violation F1 | Clause Micro F1 | Hallucinated Rate | Total Cost (USD) | Mean Cost | Latency p50 / p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deterministic` | `deterministic-rules-v0.1` | `6/35` | `100.00%` | **100.00%** | **100.00%** | **100.00%** | `0.00%` | **`$0.000000`** | `$0.000000` | **`0.07`** / **`0.26`** |
| `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `6/35` | `83.33%` | `83.33%` | `100.00%` | `88.89%` | `0.00%` | `$0.003718` | `$0.000620` | `4,754.0` / `30,877.5` |
| `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `6/35` | `100.00%` | `66.67%` | `80.00%` | `75.00%` | `0.00%` | `$0.002086` | `$0.000348` | `3,532.5` / `18,169.8` |
| `prompt-full` | `anthropic/claude-fable-5.2` | `6/35` | **100.00%** | `83.33%` | `80.00%` | `80.00%` | `0.00%` | `$0.811304` | `$0.135217` | `9,130.0` / `15,802.5` |

---

## 3. Honest Failure & Discrepancy Analysis (Zero Post-Eval Edits)

1. **`CLM-PHO-005` (`cord-v2-train-077`) — Frontier Model Caught Real Non-Food Retail Items:**
   - The blind synthetic builder assigned `approve_meal_standard` based on receipt total (`IDR 118,100 <= 300,000`), and `deterministic` approved it.
   - `deepseek prompt-full` suffered `finish_reason="length"` truncation (`flag`), while **`anthropic/claude-fable-5.2` accurately decoded the Indonesian supermarket abbreviations** (`M/POKO STD XXL5` = MamyPoko baby diapers, `CIPAIN PATCH` = pain-relief patches) and rejected the meal claim under `LG-EXP-2.3` + `LG-EXP-2.4`! Under strict zero-tuning scoring, this counts against Claude's raw score (`5/6 = 83.33%`), yet it is the clearest real-world proof of frontier semantic value on obscure localized POS items.
2. **`CLM-PHO-024` (`cord-v2-train-529`, `DP. ORDER` declared as `LOCAL_TRANSPORT`):**
   - Replicated our `policy-dev` `CLM-PDEV-017` (`DEPT02`) boundary on unseen held-out data: `deterministic` missed it (`approve`), while **both** `deepseek prompt-full` and `deepseek prompt-retrieval` caught it (`reject`, `["LG-EXP-2.4"]`).
3. **`CLM-PHO-023` (`Crimson Spirits Lounge` on `cord-v2-train-505`):**
   - `deterministic` missed `LG-EXP-8.1` because `Crimson Spirits Lounge` did not match its Appendix B string table, though it still caught `reject` via genuine CORD line-item discrepancy `LG-EXP-6.1` (`78,500` vs `54,950`). `deepseek prompt-retrieval` caught both `LG-EXP-6.1` and `LG-EXP-8.1`, while `deepseek prompt-full` hit `finish_reason="length"`.
4. **`CLM-PHO-030` (`cord-v2-train-633`, blind arithmetic mismatch label):**
   - The underlying CORD `gt_parse` contained an explicit `20,000` discount line (`88,500 - 20,000 = 68,500`). All three engines (`deterministic`, `deepseek prompt-full`, `deepseek prompt-retrieval`) mathematically reconciled it to `approve` — an honest blind-labeling artifact preserved verbatim without post-hoc adjustment.
5. **DeepSeek `test` Extraction Sole Error (`cord-v2-test-065`):**
   - Printed `TAX -` caused strict validator failure `unparseable_tax:'-'` (`99.00%` valid JSON). Treating literal `"-"` as `null` in a future version would eliminate this class of failure (not patched now per zero-tuning rule).

---

## 4. 7-Week Cumulative Cost & Architectural Verdict

| Model (All 7 Weeks) | Calls (`ok`/`total`) | Total Tokens | Cumulative Spend (USD) | Latency p50 / p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| `deepseek/deepseek-v4.1-flash-1214` | `435 / 467` | `1,727,020` | `$0.131801` | `4,795.0` / `18,594.5` |
| `anthropic/claude-fable-5.2` | `20 / 20` | `123,205` | `$1.442088` | `9,387.0` / `15,252.2` |
| `deepseek-flash` (Week 2 failed TLS probe) | `0 / 1` | `0` | `$0.000000` | `4,235.0` / `4,235.0` |
| **Total MVP (Weeks 1–7)** | **`455 / 488`** | **`1,850,225`** | **`$1.573889 / $10.00`** | — |

**Final Engineering Verdict:**
- **Receipt Extraction:** `deepseek/deepseek-v4.1-flash-1214` generalizes cleanly from `dev` to official `test` (`98.95%` `total` EM, `97.56%` `tax` EM, `76.38%` `line_items` F1 across 100 unseen receipts) and matches `anthropic/claude-fable-5.2` on the matched 12-receipt prefix at **213x lower cost** and **2x lower latency**.
- **Policy Enforcement:** **Deterministic rules primary (`$0.00`, `0.06 ms`, `94.29%` held-out accuracy, `0%` hallucinations) + targeted LLM semantic escalation ONLY on ambiguous/terse retail `approve` candidates** gives the optimal cost/latency/recall Pareto frontier — capturing localized edge cases like `DEPT02`, `DP. ORDER`, and `M/POKO STD XXL5` without incurring `$0.135/claim` on routine expense claims.
