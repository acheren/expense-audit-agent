# Week 5 Live ERPNext + Frappe HRMS Integration Report (`week5-erpnext-v0.1`)

- **Date:** 2026-12-23 PT
- **Policy Version:** `policy-v0.1` (frozen Appendix A fixed FX: `1 SGD = 12,000 IDR`, `1 SGD = 0.74 USD`)
- **ERPNext Stack:** Local Docker Compose project `expense-audit-erpnext` (`.local/erpnext-hrms.yml`, gitignored)
- **Endpoint:** `http://127.0.0.1:8080` (`frappe 15.123.1`, `erpnext 15.123.0`, `hrms 15.64.4`, site `frontend`)
- **Safety Invariant:** **Strict Draft-Only (`docstatus = 0`, `approval_status = "Draft"`). Zero auto-submit calls.**
- **Data Provenance:** 100% synthetic company (`LumenGrid Technologies`), synthetic employee (`Alex Chen`), and synthetic compliant claims from locked `policy-dev` (`CLM-PDEV-001`, `CLM-PDEV-002`). Official `test` and 35 `policy-heldout` remain sealed (`0444`, SHA-256 verified).
- **Week 5 External LLM Spend:** `$0.00 USD` (cumulative MVP spend unchanged at `$0.084578 / $10.00 USD`)
- **New Python Dependencies:** `0` (Python 3.12 standard library only)

---

## 1. Idempotent Bootstrap Summary (`python -m expense_audit_agent.erp.bootstrap`)

| Check | Run 1 (Initial Setup) | Run 2 (Idempotency Re-run) |
| --- | --- | --- |
| `GET /api/method/ping` | `pong` | `pong` |
| Setup Wizard Executed (`wizard_ran`) | `true` | `false` |
| Company | `LumenGrid Technologies` (`LGT`, `USD`) | `LumenGrid Technologies` (`LGT`, `USD`) |
| Default Payable Account | `Creditors - LGT` | `Creditors - LGT` |
| Default Expense Account | `Travel Expenses - LGT` | `Travel Expenses - LGT` |
| Synthetic Employee | `HR-EMP-00001` (`Alex Chen`) | `HR-EMP-00001` (`Alex Chen`) |
| API Bot User | `expense-audit-bot@lumengrid.example` | `expense-audit-bot@lumengrid.example` |
| Expense Claim Types (7) | `Meals`, `Travel`, `Local Transport`, `Lodging`, `Office Supplies`, `Software & SaaS`, `Client Entertainment` | All 7 verified |
| Credentials File | `.local/erpnext.env` (`mode 0600`, gitignored) | Reused existing valid credentials (`mode 0600`) |
| Token Auth Verified | `true` (zero secrets printed) | `true` (zero secrets printed) |

---

## 2. Live Draft `Expense Claim` Creation & Idempotency Verification

Two compliant synthetic claims from locked `policy-dev` (`eval/policy_dev/policy-dev-v0.1.json`) were evaluated by `PolicyEngine` (both `decision=approve`, `triggered_clause_ids=[]`) and pushed via `ERPNextClient.create_draft_expense_claim(...)`. Claim #1 was immediately re-pushed to prove idempotent deduplication via `[expense-audit-agent:claim_id=...]`.

| Push | Claim ID | CORD Sample | ERP Document Name | `created` | `deduplicated` | `docstatus` | `status` | Original Amount | Converted Amount (`USD`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1st | `CLM-PDEV-001` | `cord-v2-dev-012` | `HR-EXP-2026-00001` | `true` | `false` | `0` | `Draft` | `IDR 72,000` | `4.44` |
| 2nd | `CLM-PDEV-002` | `cord-v2-dev-027` | `HR-EXP-2026-00002` | `true` | `false` | `0` | `Draft` | `IDR 17,999` | `1.11` |
| 3rd (Retry #1) | `CLM-PDEV-001` | `cord-v2-dev-012` | `HR-EXP-2026-00001` | `false` | `true` | `0` | `Draft` | `IDR 72,000` | `4.44` |

---

## 3. Live REST Read-Back Verification (`GET /api/resource/Expense Claim/<name>`)

Both created documents were fetched directly back from `http://127.0.0.1:8080/api/resource/Expense%20Claim/<name>` using authenticated REST `GET`:

### Document 1: `HR-EXP-2026-00001`
- **URL:** `http://127.0.0.1:8080/app/expense-claim/HR-EXP-2026-00001`
- **`docstatus`:** `0` (`status: "Draft"`, `approval_status: "Draft"`)
- **Company / Employee / Payable Account:** `LumenGrid Technologies` / `HR-EMP-00001` (`Alex Chen`) / `Creditors - LGT`
- **`posting_date`:** `2026-11-24`
- **`total_claimed_amount`:** `4.44` (`USD`, from `IDR 72,000` via frozen `policy-v0.1` FX)
- **Line Item (`expenses[0]`):** `expense_date=2026-11-18`, `expense_type=Meals`, `amount=4.44`, `sanctioned_amount=4.44`, `description="Kopi Menteng Demo — Working lunch during Jakarta client implementation visit. (Original: IDR 72000; Policy FX policy-v0.1 -> USD 4.44)"`
- **Idempotency Remark:** `[expense-audit-agent:claim_id=CLM-PDEV-001] | policy=policy-v0.1 | orig=IDR 72000 | clauses=none | reviewer_note=Week 5 live E2E synthetic claim #1`

### Document 2: `HR-EXP-2026-00002`
- **URL:** `http://127.0.0.1:8080/app/expense-claim/HR-EXP-2026-00002`
- **`docstatus`:** `0` (`status: "Draft"`, `approval_status: "Draft"`)
- **Company / Employee / Payable Account:** `LumenGrid Technologies` / `HR-EMP-00001` (`Alex Chen`) / `Creditors - LGT`
- **`posting_date`:** `2026-11-24`
- **`total_claimed_amount`:** `1.11` (`USD`, from `IDR 17,999` via frozen `policy-v0.1` FX)
- **Line Item (`expenses[0]`):** `expense_date=2026-11-18`, `expense_type=Meals`, `amount=1.11`, `sanctioned_amount=1.11`, `description="Warung Nusantara Demo — Working lunch during Jakarta client implementation visit. (Original: IDR 17999; Policy FX policy-v0.1 -> USD 1.11)"`
- **Idempotency Remark:** `[expense-audit-agent:claim_id=CLM-PDEV-002] | policy=policy-v0.1 | orig=IDR 17999 | clauses=none | reviewer_note=Week 5 live E2E synthetic claim #2`

---

## 4. Bilingual Review UI Live Verification & Sanitized Audit Log Sample

- `GET /health` returned `erp.mode="erpnext"`, `erp.online=true`, `erp.configured=true`, `erp.base_url="http://127.0.0.1:8080"` with zero credentials exposed.
- `GET /?lang=en` and `GET /?lang=zh-CN` rendered all new ERP status and mode controls; `i18n/en.json` and `i18n/zh-CN.json` passed 100% key parity check.
- `GET /api/test/samples` and `GET /api/policy-heldout` returned HTTP `403 Forbidden`.
- `POST /api/policy-dev/cases/CLM-PDEV-001/review` (`action="approve"`, `actor_id="LG-EMP-002"`, `erp_mode="auto"`) returned deduplicated live Draft `HR-EXP-2026-00001` (`docstatus=0`, `deduplicated=true`) and appended the following sanitized JSONL event to `.local/audit-log.jsonl`:

```json
{
  "schema_version": "audit-log-v1",
  "event_id": "f28e1fc5-81bd-49db-996b-1377d5cb50c8",
  "request_id": "req-043d9e6c9e40",
  "timestamp": "2026-12-23T01:08:22.613571-08:00",
  "claim_id": "CLM-PDEV-001",
  "event_type": "human_review_approved",
  "actor_id": "LG-EMP-002",
  "actor_role": "finance_manager",
  "policy_version": "policy-v0.1",
  "policy_hash": "7df2a3458578e869f2ba867f28f02293959a3e62cf05c633b3307e8184197ef2",
  "extraction_summary": {
    "cord_sample_id": "cord-v2-dev-012",
    "merchant": "kopi menteng demo",
    "date": "2026-11-18",
    "currency": "IDR",
    "total": "72000",
    "line_item_count": 1
  },
  "decision": "approve",
  "recommendation": "RECOMMEND_APPROVE",
  "risk_level": "low",
  "triggered_clauses": [],
  "human_action": "approve",
  "reviewer_action": "approve",
  "reason": "Week 5 live Review UI confirmation (idempotent check)",
  "edited_fields": null,
  "erp_draft_docstatus": 0,
  "docstatus": 0,
  "erp_doc_name": "HR-EXP-2026-00001",
  "erp_deduplicated": true,
  "deduplicated": true,
  "erp_mode": "erpnext"
}
```

---

## 5. Offline Contract & Security Verification Summary

- **Full `pytest` suite:** `67 passed` (100% offline — passes even with Docker stopped).
- **Guardrails verified in `tests/test_week5_erpnext.py`:**
  - `docstatus != 0` and `approval_status != "Draft"` rejected before HTTP (`ERPDraftGuardrailError`).
  - Claims triggering `LG-EXP-8.2` (prompt injection) blocked before HTTP and returned HTTP `409 Conflict` from Review UI.
  - ERPNext HTTP 401/403/500/503 and timeouts degrade cleanly with `Authorization: token <key>:<secret>` scrubbed across exceptions, `ERPConfig.__repr__`, and `.local/audit-log.jsonl`.
  - Offline fallback to explicit `StubERPClient` (`erp_mode="stub"`) verified end-to-end.
- **Sealed split integrity verified:**
  - `data/cord-v2/sealed/test/test-00000-of-00001-9c204eb3f4e11791.parquet`: `mode 0444`, `sha256_ok=true`
  - `.local/sealed/policy-heldout-gold.json`: `mode 0444`, `policy_heldout_sha256_ok=true`
