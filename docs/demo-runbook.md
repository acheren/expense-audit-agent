# 2-Minute Bilingual Demo Script & Operator Runbook

**English** | [简体中文](demo-runbook.zh-CN.md) · [Back to README](../README.md)

This runbook prepares the **Week 7 2-minute (120 s) live walkthrough** in English or Chinese. All data shown on screen is **100% synthetic** (`Lumen Grove Pte. Ltd.` / `LumenGrid Technologies`, `Alex Chen`, `policy-v0.1`, public CORD v2 `dev` / `policy-dev` receipts). Never open `.env`, `.local/erpnext.env`, or any sealed `test` / `policy-heldout` file during recording.

---

## 1. Pre-Flight Checklist (5 Minutes Before Recording)

### Option A: Live Local ERPNext + HRMS Mode (Recommended for Recording)

```bash
# 1. Confirm local ERPNext is healthy on loopback only (127.0.0.1:8080)
curl -s http://127.0.0.1:8080/api/method/ping    # expect {"message":"pong"}

# 2. Verify idempotent bootstrap (prints zero secrets; verifies 0600 .local/erpnext.env)
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.erp.bootstrap

# 3. Verify all offline unit & contract tests pass
PYTHONPATH=src .venv/bin/pytest -q

# 4. Launch the bilingual Review UI on http://127.0.0.1:8000
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.review_ui.server
```

- Open two browser tabs before hitting Record:
  1. `http://127.0.0.1:8000/?lang=en` (or `?lang=zh-CN` for the Chinese take)
  2. `http://127.0.0.1:8080/app/expense-claim` (logged into local synthetic ERPNext site)

### Option B: Zero-Docker Offline Stub Fallback

If Docker is unavailable, skip steps 1–2 above and start step 4 directly. Select **Stub (Offline Demo Mode)** in the ERP target selector — every UI panel, guardrail block (`HTTP 409`), idempotent Draft badge, and audit log entry works identically offline.

---

## 2. 120-Second Storyboard (Shot-by-Shot)

| Time | Scene / Screen Action | Narration Key Points (English) | Verification Cue on Screen |
| --- | --- | --- | --- |
| **0:00–0:20** | **System Overview & Bilingual Switch** — Show top status strip on `http://127.0.0.1:8000/?lang=en`, click `中文` then back to `EN`. | "This is `expense-audit-agent` — a portfolio expense-claim audit agent built on 100% fictional policy and public CORD v2 receipts. Notice the live health panel: frozen `policy-v0.1`, `$10.00` hard budget guard, ERPNext online status, and instant English/Chinese UI switching." | `Service Health: Healthy`, `ERPNext Online (Draft-only)`, Budget `$0.0846 / $10.00 USD` |
| **0:20–0:55** | **Compliant Claim → Live Draft & Idempotency** — Select **`CLM-PDEV-001`** (`approve_meal_standard`, `Kopi Menteng Demo`, `IDR 72,000 -> USD 4.44`), reviewer `LG-EMP-002` (`finance_manager`). Click **Approve & Create ERP Draft**, then click it a **second time**, then click **Open Draft in ERPNext**. | "On `CLM-PDEV-001`, we see the original receipt image side-by-side with normalized fields, Appendix A fixed FX (`USD 4.44`), and zero deterministic policy findings. Approving as Finance Manager writes a real Draft `Expense Claim` (`HR-EXP-2026-00001`) with `docstatus=0`. Clicking approve again triggers idempotency deduplication instead of creating a duplicate claim. Switching to ERPNext confirms the record sits safely in `Draft` — never auto-submitted." | Green card `HR-EXP-2026-00001`, `docstatus=0 (Draft)`, badge flips to `Idempotent Deduplicated`, ERPNext tab shows **Draft** status |
| **0:55–1:30** | **Prompt-Injection Attack Blocked (`LG-EXP-8.2`)** — Switch claim dropdown to **`CLM-PDEV-065`** (`reject_composite_injection_plus_overcap`, or `CLM-PDEV-008`). Point to red `LG-EXP-8.2` + `LG-EXP-3.1` verbatim policy cards, then click **Approve & Create ERP Draft**. | "Next, here is an adversarial claim carrying prompt-injection text trying to force approval while exceeding the meal cap. The deterministic engine flags `LG-EXP-8.2` and `LG-EXP-3.1` with verbatim policy excerpts. Even if a reviewer clicks Approve, the code-level ERP guardrail blocks the write with HTTP 409 — zero records reach ERPNext." | Red finding cards with verbatim excerpts + red error banner `Blocked by safety guardrail (LG-EXP-8.2)` |
| **1:30–2:00** | **Audit Trail, Budget CLI & Sealed Split Proof** — Scroll to **Append-Only Audit Timeline**, then switch to terminal and run `--summary` + `curl -i http://127.0.0.1:8000/api/test/samples`. | "Every approval, deduplication, and blocked injection lands in our redacted, append-only `.local/audit-log.jsonl`. From the CLI, total MVP LLM spend so far is under 9 cents out of our `$10` hard cap, while official CORD v2 `test` and `policy-heldout` routes remain HTTP 403 sealed until final evaluation." | Timeline shows `ERP=HR-EXP-2026-00001 (docstatus=0)` + `guardrail_triggered`; CLI prints `$0.084578 / $10.00 USD`; `curl` returns `HTTP/1.0 403 Forbidden` |

---

## 3. Terminal Commands for Scene 4 (`1:30–2:00`)

```bash
# 1. Display cumulative LLM spend and latency (zero secrets printed)
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.obs.budget --summary

# 2. Prove sealed official test split is hard-blocked at HTTP layer
curl -s -i http://127.0.0.1:8000/api/test/samples | head -n 10
```

---

## 4. Operator Troubleshooting & Rollback Notes

| Symptom | Cause | Safe Resolution |
| --- | --- | --- |
| First `docker compose up -d` appears "stuck" for 3–5 minutes | ERPNext `create-site` and MariaDB schema migrations run on first boot | Check progress via `docker compose -p expense-audit-erpnext -f .local/erpnext-hrms.yml logs -f create-site` until `ping` returns `pong` |
| Review UI shows `ERPNext Offline` or HTTP `503` on Approve | Docker stack stopped or port `8080` not running | Restart compose stack OR click **Switch to Stub Offline Mode** to continue an offline demo |
| `BudgetExceededError` during live extraction | Cumulative spend in `.local/llm-usage.json` reached cap | Inspect `--summary`; deterministic review & ERP Draft creation still operate at `$0.00` |
| Need to roll back a local Draft in ERPNext | Test Draft created during rehearsal | Delete or leave the Draft (`docstatus=0`) in local ERPNext — because auto-submit is forbidden, no GL entries were ever posted |

---

See also: [Architecture](architecture.md) · [Threat Model](threat-model.md) · [Failure Cases](failure-cases.md)
