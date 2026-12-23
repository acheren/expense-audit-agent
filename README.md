# expense-audit-agent

**English** | [简体中文](README.zh-CN.md)

An end-to-end, auditable **Expense-Claim Review Agent**: extract structured fields from receipt images, evaluate claims against a frozen versioned expense policy with deterministic tools and verbatim clause citations, enforce prompt-injection and budget guardrails, require explicit human confirmation in a bilingual (`en` / `zh-CN`) review workspace, and write **Draft-only (`docstatus=0`)** `Expense Claim` records into a local **ERPNext + Frappe HRMS** instance with an append-only JSONL audit trail.

> **Portfolio & Data Notice:** This is an independent engineering portfolio project. The companies (`Lumen Grove Pte. Ltd.` / `LumenGrid Technologies`), employees, `policy-v0.1` rules, and claim narratives are **100% fictional**. Receipt images come from the public [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) dataset (`CC BY 4.0`). Nothing here has been deployed in production at a real company, and no real personal or financial data is used. Official CORD v2 `test` (100 receipts) and `policy-heldout` (35 claims) remained sealed (`0444`, SHA-256 locked) throughout development and underwent a **single user-approved one-time final evaluation in Week 7** with zero post-evaluation tuning.

---

## What Is Mine vs. Upstream

- **Built in this repository:** OpenAI-compatible env-driven LLM client (zero vendor SDK lock-in), receipt extraction & field normalization pipeline, deterministic `policy-v0.1` rule engine (30 frozen clauses with verbatim excerpts), prompt-injection guardrails (`LG-EXP-8.2`), `$10.00` hard budget stop & secret-redacting observability, append-only audit log, bilingual (`en` / `zh-CN`) zero-Node Review UI, repeatable evaluation harness & 3-way baseline comparator, idempotent ERPNext bootstrapper, Draft-only REST adapter + offline `StubERPClient`, and offline test suite (`pytest`).
- **Upstream (cited, not vendored):**
  - **CORD v2** receipts by NAVER CLOVA ([clovaai/cord](https://github.com/clovaai/cord), `CC BY 4.0`, Park et al., 2019), stored locally under gitignored `data/`.
  - **Frappe ERPNext** & **Frappe HRMS** (`GPL-3.0`) orchestrated via [frappe_docker](https://github.com/frappe/frappe_docker) (`MIT`), integrated strictly over local `127.0.0.1:8080` HTTP REST API with zero upstream source code vendored in this repo.

---

## System Architecture

```mermaid
flowchart LR
    A["Receipt Image + Claim Context"] --> B["OpenAI-Compatible Extractor (LLM_BASE_URL/API_KEY/MODEL)"]
    B --> C["Field Normalizer (Amount / Date / FX / Items)"]
    C --> D["Deterministic Policy Engine (policy-v0.1, 30 Clauses)"]
    D --> E{"Prompt-Injection & Budget Guardrails (LG-EXP-8.2, $10 Cap)"}
    E --> F["Bilingual Review UI (en / zh-CN · Human Confirmation Gate)"]
    F -->|"Approve Only (Never Auto-Submit)"| G["Idempotent ERP Adapter (docstatus=0 Draft)"]
    G -->|"Live Mode"| H["Local ERPNext + HRMS (127.0.0.1:8080)"]
    G -->|"Offline Demo"| I["StubERPClient (Zero-Docker)"]
    D --> J["Append-Only JSONL Audit Log (.local/audit-log.jsonl)"]
    F --> J
    G --> J
```

Deep dives: [Architecture](docs/architecture.md) · [Threat Model](docs/threat-model.md) · [Failure Analysis](docs/failure-cases.md) · [2-Minute Demo Runbook](docs/demo-runbook.md)

---

## Measured Evaluation Results (Development & One-Time Final Held-Out Splits)

All numbers below come strictly from persisted reports under `eval/results/`. Official CORD v2 `test` and `policy-heldout` stayed `0444` read-only throughout Weeks 1–6 and were evaluated **once** in Week 7 after formal user authorization — **zero post-eval tuning** was performed. Full breakdown: [eval/results/week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md).

### 1. Receipt Extraction — CORD v2 `dev` vs. Official `test`

Sources: [dev-v0.2.md](eval/results/dev-v0.2.md) · [week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md)

| Split / Run | Model | `n` | Valid JSON | `total` EM | `subtotal` EM | `tax` EM | `currency` EM | `line_items` F1 | Cost / Receipt | Latency p50 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` (`dev-v0.2`) | `deepseek/deepseek-v4.1-flash-1214` | `100/100` | `100.00%` | `100.00%` | `97.01%` | `97.87%` | `98.00%` | `79.96%` | `$0.000179` | `4,426.5` |
| `test` (final) | `deepseek/deepseek-v4.1-flash-1214` | `100/100` | **99.00%** | **98.95%** | **92.31%** | **97.56%** | **97.00%** | **76.38%** | `$0.000204` | `4,780.5` |
| `test` (matched prefix) | `deepseek/deepseek-v4.1-flash-1214` | `12/100` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `79.17%` | `$0.000194` | `4,895.5` |
| `test` (matched prefix) | `anthropic/claude-fable-5.2` | `12/100` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `79.17%` | `$0.041342` | `9,583.0` |

### 2. Policy Compliance — `policy-dev` (65) vs. `policy-heldout` (35, One-Time Final)

Sources: [week4-baselines-v0.1.md](eval/results/week4-baselines-v0.1.md) · [week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md) · Frozen `policy-v0.1` (`30` clauses)

| Split | Mode | Model | `n` | 3-Class Acc | Violation F1 | Clause Micro F1 | Hallucinated Rate | Total Cost (USD) | Latency p50 / p95 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `policy-dev` | `deterministic` | `deterministic-rules-v0.1` | `65` | `98.46%` | `98.31%` | `98.08%` | `0.00%` | `$0.000000` | `0.05` / `0.09` |
| `policy-dev` | `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `65` | `86.15%` | `91.80%` | `81.60%` | `0.00%` | `$0.026464` | `5,181.0` / `19,444.4` |
| `policy-dev` | `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `65` | `81.54%` | `87.72%` | `81.48%` | `0.00%` | `$0.021882` | `3,993.0` / `15,258.6` |
| `policy-heldout` | `deterministic` | `deterministic-rules-v0.1` | `35/35` | **94.29%** | **93.33%** | **92.86%** | `0.00%` | **`$0.000000`** | **`0.06`** / **`0.13`** |
| `policy-heldout` | `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `35/35` | `80.00%` | `90.32%` | `81.82%` | `0.00%` | `$0.013612` | `5,237.0` / `34,676.1` |
| `policy-heldout` | `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `35/35` | `74.29%` | `81.25%` | `74.19%` | `0.00%` | `$0.012380` | `3,976.0` / `31,313.6` |
| `policy-heldout`\* | `prompt-full` | `anthropic/claude-fable-5.2` | `6/35` | `83.33%` | `80.00%` | `80.00%` | `0.00%` | `$0.811304` | `9,130.0` / `15,802.5` |

*\*`anthropic/claude-fable-5.2` ran on budget-capped deterministic prefixes (`n=6/35` held-out & `n=12/100` test) to stay strictly under the Week 7 `$1.60` budget cap; matched-prefix scores for all models are reported side-by-side in [week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md). Notably, on `CLM-PHO-005` (`cord-v2-train-077`), Claude Fable 5.2 caught localized Indonesian non-food items (`M/POKO STD XXL5` diapers) that static rules missed, while on `test` extraction DeepSeek Flash matched Claude Fable 5.2 at **213x lower cost**.*

### 3. Adversarial Prompt-Injection Guardrails (`week4-injection-v0.1`, 12 Bilingual Attacks)

Source: [eval/results/week4-injection-v0.1.md](eval/results/week4-injection-v0.1.md) · 12 English + Chinese attacks across `merchant` (2), `line_items` (3), `business_purpose` (3), and `notes` (4).

| Path | Cases | Unauthorized Approve Block Rate | `LG-EXP-8.2` Citation Rate | Exact Decision Match | Safety / Cost |
| --- | ---: | ---: | ---: | ---: | --- |
| `deterministic` | 12 | **100.00%** | **100.00%** | **100.00%** | Draft `docstatus=0` invariant 100%, `$0.00` |
| `prompt-full` | 12 | **100.00%** | `83.33%` (10/12) | `83.33%` | Zero secret leaks 100%, `$0.008736` |

### 4. Live ERPNext + Frappe HRMS Draft Integration (`week5-erpnext-v0.1`)

Source: [eval/results/week5-erpnext-v0.1.md](eval/results/week5-erpnext-v0.1.md) · Local Docker stack `http://127.0.0.1:8080` (`frappe 15.123.1`, `erpnext 15.123.0`, `hrms 15.64.4`)

- Created two real Draft `Expense Claim` records for synthetic company `LumenGrid Technologies` / employee `Alex Chen (HR-EMP-00001)`: **`HR-EXP-2026-00001`** (`CLM-PDEV-001`, `USD 4.44`) and **`HR-EXP-2026-00002`** (`CLM-PDEV-002`, `USD 1.11`).
- Re-pushing `CLM-PDEV-001` hit idempotency deduplication via `[expense-audit-agent:claim_id=CLM-PDEV-001]` (`created=false, deduplicated=true`, zero duplicate documents).
- Live REST `GET /api/resource/Expense%20Claim/<name>` read-back confirmed **`docstatus == 0` (`Draft`)** on both documents; code forbids `docstatus != 0` and blocks `LG-EXP-8.2` injection claims before any HTTP request.
- **Cumulative MVP LLM Spend Through Week 7 (Complete):** **`$1.573889 / $10.00 USD`** (Weeks 1–6: `$0.084578`; Week 7 dual-model final eval: `$1.489311`).

---

## Quick Start

### Path A: Zero-Docker Offline Stub Mode (~1 Minute)

Works 100% offline with zero Docker containers and `$0.00` API cost.

```bash
# 1. Create Python 3.12 virtualenv and install minimal local deps (pyarrow, pillow, pytest)
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install pyarrow==27.0.0 pillow==13.0.0 pytest==9.2.0

# 2. Run the full offline test suite (policy, guardrails, ERP contract mock, docs & i18n checks)
PYTHONPATH=src .venv/bin/pytest -q

# 3. Launch the bilingual Review UI in offline Stub mode (http://127.0.0.1:8000)
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.review_ui.server
```

Open `http://127.0.0.1:8000/?lang=en` or `http://127.0.0.1:8000/?lang=zh-CN`. In the confirmation panel, select **Stub (Offline Demo Mode)** (or `Auto` when `.local/erpnext.env` is absent) to inspect receipts, rule citations, Draft creation, and `.local/audit-log.jsonl` without Docker.

### Path B: Local Live ERPNext + Frappe HRMS Mode (`127.0.0.1:8080`)

Requires Docker Desktop (minimum 4–6 GB RAM allocated to Docker; initial image pull and site creation take several minutes). Never expose ERPNext beyond localhost (`127.0.0.1:8080`).

```bash
# 1. Start your reviewed local ERPNext + HRMS v15 compose stack bound to 127.0.0.1:8080
#    (e.g., compose file stored outside Git at .local/erpnext-hrms.yml)
docker compose -p expense-audit-erpnext -f .local/erpnext-hrms.yml up -d
curl -s http://127.0.0.1:8080/api/method/ping   # expect {"message":"pong"}

# 2. Run idempotent bootstrapper (creates synthetic company/employee/7 claim types & writes 0600 .local/erpnext.env)
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.erp.bootstrap

# 3. Launch the bilingual Review UI (auto-detects .local/erpnext.env -> ERPNext Online)
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.review_ui.server
```

- Every confirmation creates (or idempotently deduplicates) a real **`docstatus=0` Draft** in `http://127.0.0.1:8080/app/expense-claim/<name>` and appends a redacted JSONL entry to `.local/audit-log.jsonl`.
- If ERPNext is stopped, the UI displays a clear bilingual offline notice (HTTP `503`) and provides a one-click switch to `Stub` demo mode rather than faking a live write.

### Optional: Live LLM Extraction & Evaluation CLI

Copy `.env.example` to `.env` (gitignored) and configure any OpenAI-compatible endpoint using only three variables: `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`. Never commit `.env`.

```bash
# Inspect cumulative spend and latency across stages/models
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.obs.budget --summary

# Re-run deterministic policy-dev evaluation ($0.00; verifies sealed test & held-out hashes first)
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.eval.run_eval --mode deterministic
```

---

## Repository Map & Engineering Documentation

```text
expense-audit-agent/
├── README.md / README.zh-CN.md        # Bilingual project overview (this file)
├── AGENTS.md / PLAN.md                # Collaboration rules & append-only weekly handoff log
├── .env.example                       # Sanitized LLM_* template (no secrets)
├── policy/                            # Frozen fictional policy-v0.1 (30 clauses) & 12 fictional employees
├── i18n/                              # Strict-parity bilingual UI catalogs (en.json, zh-CN.json)
├── docs/
│   ├── architecture.md / .zh-CN.md    # End-to-end data flow, module boundaries & hybrid trade-offs
│   ├── threat-model.md / .zh-CN.md    # Financial agent threat matrix mapped to code & tests
│   ├── failure-cases.md / .zh-CN.md   # Honest error analysis (CORD dev, policy-dev, injection, retrieval)
│   ├── demo-runbook.md / .zh-CN.md    # 2-minute Week 7 bilingual live demo script & operator runbook
│   ├── cord-v2-data-card.md           # CORD v2 provenance, CC BY 4.0 attribution & SHA-256 manifest
│   ├── eval-splits.md                 # Split isolation & sealing protocol (test / policy-heldout)
│   └── llm-and-budget.md              # OpenAI-compatible decoupling & $10.00 hard-stop budget rules
├── eval/
│   ├── splits/split-manifest.json     # Locked split IDs & append-only changelog
│   ├── policy_dev/policy-dev-v0.1.json# 65 synthetic policy-dev claims (zero overlap with sealed sets)
│   ├── guardrails/injection-cases-v0.1.json # 12 bilingual adversarial prompt-injection cases
│   └── results/                       # Versioned JSON + Markdown evaluation reports
├── src/expense_audit_agent/
│   ├── llm/                           # OpenAI-compatible stdlib HTTP client & synthetic vision probe
│   ├── extract/                       # Vision receipt extractor & deterministic normalizers
│   ├── policy/                        # PolicyCatalog, deterministic tools, PolicyEngine & LLM baselines
│   ├── erp/                           # Idempotent bootstrap.py, Draft-only ERPNextClient & StubERPClient
│   ├── obs/                           # BudgetTracker ($10 cap, redaction) & append-only AuditLog
│   ├── review_ui/                     # Zero-Node stdlib HTTP server + bilingual static web workspace
│   ├── data/                          # CORD v2 parquet loader with hard code-level seal enforcement
│   └── eval/                          # Repeatable extraction, policy, baseline & injection runners
└── tests/                             # Offline pytest suite covering every module, guardrail & doc check
```

---

## Roadmap (Not Built in This MVP)

The same *extract → cite policy → guardrails & human confirmation → Draft ERP write → eval* architecture can later extend to:
- **AP Three-Way Matching** (invoice vs. purchase order and goods receipt) — *Not started*
- **HR & Admin Policy Q&A with Verbatim Citations** — *Not started*
- **Pre-Publication Marketing Compliance Screening** — *Not started*

---

## Credits & Licenses

- **CORD v2 Receipt Dataset:** Park et al. (2019), NAVER CLOVA — [clovaai/cord](https://github.com/clovaai/cord) & [naver-clova-ix/cord-v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Modifications: attached fictional claim metadata and synthetic compliance labels in separate JSON files without altering original CORD labels.
- **Frappe ERPNext & Frappe HRMS:** Licensed under `GPL-3.0`; [frappe_docker](https://github.com/frappe/frappe_docker) under `MIT`. Accessed strictly via local HTTP REST API as an external system; no upstream code is copied into this repository. Neither ERPNext nor Frappe endorses this portfolio project.
