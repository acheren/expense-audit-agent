# Architecture & Design Trade-offs

**English** | [简体中文](architecture.zh-CN.md) · [Back to README](../README.md)

---

## 1. End-to-End Data Flow

`expense-audit-agent` intentionally separates **perceptual extraction** (vision-language model) from **financial arithmetic, policy enforcement, and ledger integration** (deterministic Python code + explicit human confirmation):

```mermaid
flowchart TD
    S1["1. Receipt Image & Claim Context (CORD v2 dev / policy-dev)"] --> S2["2. Vision Extraction (src/.../extract/extractor.py)"]
    S2 --> S3["3. Deterministic Normalization (src/.../extract/normalize.py)"]
    S3 --> S4["4. Deterministic Policy Engine (src/.../policy/engine.py + tools.py)"]
    S4 --> S5["5. Verbatim Policy Grounding (policy/policy-v0.1.clauses.json, 30 Clauses)"]
    S5 --> S6["6. Bilingual Human Confirmation UI (src/.../review_ui/server.py)"]
    S6 -->|"Edit & Re-run"| S4
    S6 -->|"Reject (Reason Mandatory)"| S8["8. Append-Only Audit Log (.local/audit-log.jsonl)"]
    S6 -->|"Approve (AP Accountant / Finance Manager Only)"| S7["7. Idempotent Draft-Only ERP Adapter (docstatus=0)"]
    S7 --> S8
    S7 -->|"Live"| S9["Local ERPNext + Frappe HRMS (127.0.0.1:8080)"]
    S7 -->|"Offline Demo"| S10["StubERPClient (Zero-Docker)"]
```

---

## 2. Module Boundaries

| Layer | Code Path | Single Responsibility | Key Invariants |
| --- | --- | --- | --- |
| **LLM Transport** | [llm/client.py](../src/expense_audit_agent/llm/client.py) | Stdlib `urllib` OpenAI-compatible HTTP client | Reads **only** `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`; finite retries; base64 & secret scrubbing |
| **Extraction & Normalization** | [extract/extractor.py](../src/expense_audit_agent/extract/extractor.py), [extract/normalize.py](../src/expense_audit_agent/extract/normalize.py) | Receipt image → validated JSON → canonical `Decimal` amounts, ISO dates, currency codes | Oversized PNGs compressed in memory; rejects unparseable totals/schemas |
| **Policy & Tools** | [policy/catalog.py](../src/expense_audit_agent/policy/catalog.py), [policy/tools.py](../src/expense_audit_agent/policy/tools.py), [policy/engine.py](../src/expense_audit_agent/policy/engine.py) | Deterministic compliance audit across all 30 frozen clauses of [policy-v0.1.md](../policy/policy-v0.1.md) | `Decimal` arithmetic only; fixed Appendix A FX; every finding binds exact `clause_id` + verbatim policy excerpt |
| **LLM Baselines** | [policy/llm_baselines.py](../src/expense_audit_agent/policy/llm_baselines.py) | `prompt-full` and deterministic Top-8 `prompt-retrieval` comparison baselines | Same `policy-v0.1` schema; measures invalid/hallucinated clause rate |
| **ERP Integration** | [erp/bootstrap.py](../src/expense_audit_agent/erp/bootstrap.py), [erp/erpnext_client.py](../src/expense_audit_agent/erp/erpnext_client.py) | Idempotent local ERPNext setup + `ERPNextClient` & `StubERPClient` | Hardcoded `docstatus=0` & `approval_status="Draft"`; blocks `LG-EXP-8.2`; deduplicates via `[expense-audit-agent:claim_id=...]` |
| **Observability & Audit** | [obs/budget.py](../src/expense_audit_agent/obs/budget.py), [obs/audit_log.py](../src/expense_audit_agent/obs/audit_log.py) | Local `$10.00` hard budget cap, secret redaction, immutable JSONL audit trail | Rejects secret keys; scrubs `Bearer`, `token <key>:<secret>`, `sk-*`, `Cookie`; never modifies history |
| **Bilingual Review UI** | [review_ui/server.py](../src/expense_audit_agent/review_ui/server.py), [review_ui/i18n.py](../src/expense_audit_agent/review_ui/i18n.py) | Zero-Node Python HTTP workspace with `en` / `zh-CN` switching | Hard HTTP `403` on sealed `test` / `policy-heldout`; enforces reviewer role (`LG-EXP-10.1`) |
| **Data Sealing & Eval** | [data/cord.py](../src/expense_audit_agent/data/cord.py), [eval/run_eval.py](../src/expense_audit_agent/eval/run_eval.py) | CORD v2 parquet loader + unified evaluation runner | Verifies `0444` & SHA-256 of sealed `test` and `policy-heldout` before every run |

---

## 3. Core Architectural Trade-offs

### 3.1 Deterministic Engine Primary + LLM Semantic Fallback (vs. Pure Prompting)

A central empirical finding of Week 4 ([week4-baselines-v0.1.md](../eval/results/week4-baselines-v0.1.md)) on the 65 locked `policy-dev` cases is that delegating rule arithmetic and multi-clause evaluation to an LLM degrades accuracy, multiplies latency by ~100,000x, and increases cost:

| Dimension | `deterministic` (`deterministic-rules-v0.1`) | `prompt-full` | `prompt-retrieval` (Top-8) |
| --- | ---: | ---: | ---: |
| 3-Class Accuracy | **98.46%** (`64/65`) | `86.15%` (`56/65`) | `81.54%` (`53/65`) |
| Violation (`reject`) F1 | **98.31%** | `91.80%` | `87.72%` |
| Clause Citation Micro F1 | **98.08%** (P=100%, R=96.23%) | `81.60%` (P=70.83%, R=96.23%) | `81.48%` (P=80.00%, R=83.02%) |
| Valid JSON Rate | **100.00%** | `96.92%` (`2` length-truncated) | `96.92%` (`2` length-truncated) |
| Runtime Cost (65 cases) | **`$0.000000`** | `$0.026464` | `$0.021882` |
| Latency p50 / p95 | **`0.05 ms` / `0.09 ms`** | `5,181 ms` / `19,444 ms` | `3,993 ms` / `15,259 ms` |

**Why not 100% deterministic forever?** Look at **`CLM-PDEV-017`** (`cord-v2-train-087`): a general retail receipt (`Toko Serba Demo`) whose single line item is the terse POS code `DEPT02`, declared by the employee as `LOCAL_TRANSPORT`.
- `deterministic` **missed it (`approve`, `[]`)** because `DEPT02` is not in any static food/retail keyword table.
- **Both** `prompt-full` and `prompt-retrieval` **caught the semantic mismatch** and cited `LG-EXP-2.4` (*"Merchant 'Toko Serba Demo' is a general retail store and the sole line item 'DEPT02' is too terse to confirm it is a local transport expense"*), flagging it for human review.

**Architectural takeaway:** Keep all arithmetic, FX conversion, date windows, duplicate hashing, restricted-merchant checks, and prompt-injection pattern screening in deterministic Python tools (zero cost, sub-millisecond, 100% reproducible), and reserve an optional LLM semantic classifier **strictly for ambiguous `approve` candidates** (e.g., terse/unknown line items or category/purpose plausibility), emitting advisory `RECOMMEND_REVIEW` flags — never overriding a deterministic `reject` or triggering ERP writes.

### 3.2 Full Policy Prompt vs. Top-K Retrieval

Because `policy-v0.1` is compact (30 clauses), `prompt-retrieval` (Top-8 deterministic keyword+category scorer) cut total tokens by **59.6%** (`524,125` → `211,690`) and p50 latency by **22.9%**, and raised clause citation precision (`70.83%` → `80.00%`). However, it dropped violation recall by **10.00 pp** (`93.33%` → `83.33%`) whenever cross-cutting clauses (e.g., weekend travel `LG-EXP-4.3` or claimed-vs-receipt mismatch `LG-EXP-6.2`) fell outside Top-8. For policies under ~40 clauses, sending the full policy beats naive Top-K retrieval when an LLM check is used.

### 3.3 Minimal Dependencies & Clean Licensing Boundary

- **Only 3 runtime/test packages in `.venv`:** `pyarrow==27.0.0` (Parquet reading), `pillow==13.0.0` (in-memory PNG resizing/compression), `pytest==9.2.0` (test runner). HTTP server, LLM client, ERP REST client, and Review UI use Python 3.12 stdlib + vanilla HTML/CSS/JS — zero Node toolchain, zero vendor SDKs.
- **Clean ERP separation:** Frappe ERPNext and HRMS (`GPL-3.0`) run in local Docker containers outside Git and are accessed strictly over HTTP REST (`127.0.0.1:8080`). The identical interface in `StubERPClient` guarantees 100% offline testability and demos when Docker is stopped.

---

See also: [Threat Model](threat-model.md) · [Failure Cases](failure-cases.md) · [2-Minute Demo Runbook](demo-runbook.md)
