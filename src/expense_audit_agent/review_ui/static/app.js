(function () {
  "use strict";

  const STORAGE_KEY = "expense_audit_agent_locale";
  let currentCatalog = {};
  let lastHealth = null;
  let currentMode = "policy-dev";
  let currentItemId = null;
  let lastDetail = null;
  let reviewers = [];

  function lookupKey(obj, dotted) {
    return dotted.split(".").reduce(function (acc, part) {
      if (acc && Object.prototype.hasOwnProperty.call(acc, part)) {
        return acc[part];
      }
      return undefined;
    }, obj);
  }

  function t(dotted, fallback) {
    const v = lookupKey(currentCatalog, dotted);
    return typeof v === "string" ? v : fallback;
  }

  function clearChildren(el) {
    while (el && el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }

  function appendCell(tr, text, isMono) {
    const td = document.createElement("td");
    td.textContent = text === null || text === undefined || text === "" ? "—" : String(text);
    if (isMono) {
      td.className = "mono";
    }
    tr.appendChild(td);
  }

  function setError(msg) {
    const el = document.getElementById("extract-error");
    if (!el) return;
    if (msg) {
      el.textContent = msg;
      el.hidden = false;
    } else {
      el.hidden = true;
    }
  }

  function setSuccess(msg) {
    const el = document.getElementById("action-success");
    if (!el) return;
    if (msg) {
      el.textContent = msg;
      el.hidden = false;
    } else {
      el.hidden = true;
    }
  }

  function applyTranslations(catalog, locale) {
    currentCatalog = catalog;
    document.documentElement.lang = locale;

    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      const key = el.getAttribute("data-i18n");
      const val = lookupKey(catalog, key);
      if (typeof val === "string") {
        el.textContent = val;
      }
    });

    document.querySelectorAll("[data-locale-btn]").forEach(function (btn) {
      const isActive = btn.getAttribute("data-locale-btn") === locale;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-pressed", String(isActive));
    });

    const reasonBox = document.getElementById("review-reason");
    if (reasonBox) {
      reasonBox.placeholder = t("policy_ui.reason_placeholder", "");
    }

    if (lastHealth) {
      renderHealth(lastHealth);
    }
    if (lastDetail) {
      if (currentMode === "policy-dev") {
        renderPolicyDevDetail(lastDetail);
      } else {
        renderDevSampleDetail(lastDetail);
      }
    }
    updateActorPermissions();
  }

  function renderHealth(data) {
    lastHealth = data;
    const healthEl = document.getElementById("health-value");
    if (healthEl) {
      const ok = data && data.status === "ok";
      healthEl.textContent = ok ? t("status.health_ok", "OK") : t("status.health_error", "Error");
      healthEl.classList.toggle("pill-ok", ok);
      healthEl.classList.toggle("pill-danger", !ok);
    }

    const policyEl = document.getElementById("policy-version");
    if (policyEl && data && data.policy_version) {
      policyEl.textContent = data.policy_version;
    }

    const llmCfgEl = document.getElementById("llm-config-status");
    if (llmCfgEl && data && data.llm) {
      const ready = Boolean(data.llm.ready_for_future_calls);
      llmCfgEl.textContent = ready
        ? t("status.llm_config_ready", "Configured")
        : t("status.llm_config_incomplete", "Not configured");
    }

    const erpPill = document.getElementById("erp-status-pill");
    const erpUrlEl = document.getElementById("erp-base-url");
    if (erpPill && data && data.erp) {
      erpPill.className = "metric-value pill";
      if (data.erp.mode === "erpnext" && data.erp.online) {
        erpPill.classList.add("pill-ok");
        erpPill.textContent = t("status.erp_online", "ERPNext Online (Draft-only)");
      } else if (data.erp.mode === "offline") {
        erpPill.classList.add("pill-danger");
        erpPill.textContent = t("status.erp_offline", "ERPNext Offline (Stub fallback available)");
      } else {
        erpPill.classList.add("pill-warn");
        erpPill.textContent = t("status.erp_stub", "Stub Mode (Offline Demo)");
      }
      if (erpUrlEl) {
        erpUrlEl.textContent =
          (data.erp.base_url || "stub://local-offline") +
          (data.erp.company ? " · " + data.erp.company : "");
      }
    }

    const budgetNums = document.getElementById("budget-numbers");
    const budgetPill = document.getElementById("budget-pill");
    if (budgetNums && data && data.budget) {
      const spent = Number(data.budget.total_cost_usd || 0).toFixed(4);
      const limit = Number(data.budget.budget_limit_usd || 10).toFixed(2);
      budgetNums.textContent = "$" + spent + " / $" + limit + " USD";
    }
    if (budgetPill && data && data.budget) {
      const stopped = Boolean(data.budget.stopped || data.budget.soft_stopped);
      budgetPill.textContent = stopped
        ? t("status.budget_status_stopped", "Budget cap reached")
        : t("status.budget_status_ok", "Within budget");
      budgetPill.classList.toggle("pill-ok", !stopped);
      budgetPill.classList.toggle("pill-danger", stopped);
    }
  }

  function updateActorPermissions() {
    const actorSelect = document.getElementById("actor-select");
    const readonlyBanner = document.getElementById("readonly-warning");
    const btns = ["btn-approve", "btn-reject", "btn-edit"].map(function (id) {
      return document.getElementById(id);
    });
    if (!actorSelect) return;
    const selected = reviewers.find(function (r) {
      return r.employee_id === actorSelect.value;
    });
    const canConfirm = !selected || Boolean(selected.can_confirm_claims);
    if (readonlyBanner) {
      readonlyBanner.hidden = canConfirm;
    }
    btns.forEach(function (btn) {
      if (btn) btn.disabled = !canConfirm || currentMode !== "policy-dev";
    });
  }

  function renderReceiptImage(imageUrl, labelId) {
    const imgEl = document.getElementById("receipt-img");
    const emptyImg = document.getElementById("receipt-empty-msg");
    if (imageUrl && imgEl && emptyImg) {
      imgEl.src = imageUrl;
      imgEl.alt = t("review.image_alt", "Original receipt image") + " (" + labelId + ")";
      imgEl.hidden = false;
      emptyImg.hidden = true;
    }
  }

  function renderLineItems(items) {
    const itemsTbody = document.getElementById("items-tbody");
    clearChildren(itemsTbody);
    if (!Array.isArray(items) || items.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.textContent = t("review.no_line_items", "No line items.");
      tr.appendChild(td);
      itemsTbody.appendChild(tr);
      return;
    }
    items.forEach(function (it) {
      const tr = document.createElement("tr");
      appendCell(tr, it.name, false);
      appendCell(tr, it.quantity || it.quantity_raw, true);
      appendCell(tr, it.unit_price || it.unit_price_raw, true);
      appendCell(tr, it.line_total || it.line_total_raw, true);
      itemsTbody.appendChild(tr);
    });
  }

  function renderErpDraftResult(erpResult) {
    const card = document.getElementById("erp-created-card");
    if (!card) return;
    if (!erpResult) {
      card.hidden = true;
      return;
    }
    card.hidden = false;

    const docNameEl = document.getElementById("erp-doc-name");
    if (docNameEl) docNameEl.textContent = erpResult.erp_doc_name || "—";

    const docstatusBadge = document.getElementById("erp-docstatus-badge");
    if (docstatusBadge) {
      docstatusBadge.textContent = t("policy_ui.erp_docstatus_badge", "docstatus=0 (Draft)");
    }

    const dedupBadge = document.getElementById("erp-dedup-badge");
    if (dedupBadge) {
      dedupBadge.className = "pill " + (erpResult.deduplicated ? "pill-warn" : "pill-ok");
      dedupBadge.textContent = erpResult.deduplicated
        ? t("policy_ui.erp_badge_dedup", "Idempotent Deduplicated")
        : t("policy_ui.erp_badge_created", "Created New Draft");
    }

    const modeBadge = document.getElementById("erp-mode-badge");
    if (modeBadge) {
      modeBadge.textContent =
        erpResult.mode === "erpnext"
          ? t("policy_ui.erp_badge_live", "Live ERPNext")
          : t("policy_ui.erp_badge_stub", "Stub Offline");
    }

    const summaryEl = document.getElementById("erp-doc-summary");
    if (summaryEl) {
      summaryEl.textContent =
        (erpResult.company || "") +
        " · " +
        (erpResult.employee || "") +
        " · " +
        (erpResult.currency || "USD") +
        " " +
        Number(erpResult.total_claimed_amount || 0).toFixed(2);
    }

    const linkEl = document.getElementById("erp-doc-link");
    if (linkEl) {
      if (erpResult.mode === "erpnext" && erpResult.erp_url && erpResult.erp_url.startsWith("http")) {
        linkEl.href = erpResult.erp_url;
        linkEl.hidden = false;
      } else {
        linkEl.hidden = true;
      }
    }
  }

  function renderPolicyAudit(auditResult, auditTimeline, erpDraftResult) {
    const emptyEl = document.getElementById("policy-empty");
    const detailsEl = document.getElementById("policy-details");
    const decisionEmpty = document.getElementById("decision-empty");
    const decisionWork = document.getElementById("decision-workspace");

    if (!auditResult) {
      if (emptyEl) emptyEl.hidden = false;
      if (detailsEl) detailsEl.hidden = true;
      if (decisionEmpty) decisionEmpty.hidden = false;
      if (decisionWork) decisionWork.hidden = true;
      renderErpDraftResult(null);
      return;
    }

    if (emptyEl) emptyEl.hidden = true;
    if (detailsEl) detailsEl.hidden = false;
    if (decisionEmpty) decisionEmpty.hidden = true;
    if (decisionWork) decisionWork.hidden = false;

    const decPill = document.getElementById("policy-decision-pill");
    const riskPill = document.getElementById("policy-risk-pill");
    const hitCount = document.getElementById("policy-hit-count");

    if (decPill) {
      decPill.className = "pill";
      if (auditResult.decision === "reject") {
        decPill.classList.add("pill-danger");
        decPill.textContent = t("policy_ui.decision_reject", "REJECT");
      } else if (auditResult.decision === "flag") {
        decPill.classList.add("pill-warn");
        decPill.textContent = t("policy_ui.decision_flag", "FLAG");
      } else {
        decPill.classList.add("pill-ok");
        decPill.textContent = t("policy_ui.decision_approve", "APPROVE");
      }
    }

    if (riskPill) {
      riskPill.className = "pill";
      if (auditResult.risk_level === "high") {
        riskPill.classList.add("pill-danger");
        riskPill.textContent = t("policy_ui.risk_high", "High");
      } else if (auditResult.risk_level === "medium") {
        riskPill.classList.add("pill-warn");
        riskPill.textContent = t("policy_ui.risk_medium", "Medium");
      } else {
        riskPill.classList.add("pill-ok");
        riskPill.textContent = t("policy_ui.risk_low", "Low");
      }
    }

    const findings = Array.isArray(auditResult.findings) ? auditResult.findings : [];
    if (hitCount) {
      hitCount.textContent = String(findings.length);
    }

    const listEl = document.getElementById("policy-findings-list");
    clearChildren(listEl);
    if (findings.length === 0) {
      const p = document.createElement("p");
      p.className = "panel-body";
      p.textContent = t("policy_ui.no_findings", "No policy violations triggered.");
      listEl.appendChild(p);
    } else {
      findings.forEach(function (f) {
        const card = document.createElement("div");
        card.className = "finding-card" + (f.outcome === "RECOMMEND_VIOLATION" ? " violation" : "");

        const header = document.createElement("div");
        header.className = "finding-header";

        const pill = document.createElement("span");
        pill.className = "pill " + (f.outcome === "RECOMMEND_VIOLATION" ? "pill-danger" : "pill-warn");
        pill.textContent =
          f.outcome === "RECOMMEND_VIOLATION"
            ? t("policy_ui.outcome_violation", "VIOLATION")
            : t("policy_ui.outcome_review", "REVIEW");
        header.appendChild(pill);

        const cid = document.createElement("span");
        cid.className = "badge badge-accent mono";
        cid.textContent = f.clause_id;
        header.appendChild(cid);

        const title = document.createElement("strong");
        title.textContent = f.clause_title;
        header.appendChild(title);
        card.appendChild(header);

        const msg = document.createElement("p");
        msg.style.margin = "0.2rem 0";
        msg.textContent = f.message;
        card.appendChild(msg);

        const excerpt = document.createElement("div");
        excerpt.className = "finding-excerpt";
        excerpt.textContent = t("policy_ui.excerpt_label", "Excerpt") + ": " + f.clause_excerpt;
        card.appendChild(excerpt);

        const ev = document.createElement("div");
        ev.className = "finding-evidence mono";
        ev.textContent = t("policy_ui.evidence_label", "Evidence") + ": " + JSON.stringify(f.evidence);
        card.appendChild(ev);

        listEl.appendChild(card);
      });
    }

    renderErpDraftResult(erpDraftResult || null);

    const draftBox = document.getElementById("draft-preview-json");
    if (draftBox) {
      draftBox.textContent = JSON.stringify(auditResult.erp_draft_preview, null, 2);
    }

    const auditEmpty = document.getElementById("audit-empty");
    const auditTable = document.getElementById("audit-table");
    const auditTbody = document.getElementById("audit-tbody");
    clearChildren(auditTbody);
    const events = Array.isArray(auditTimeline) ? auditTimeline : [];
    if (events.length === 0) {
      if (auditEmpty) auditEmpty.hidden = false;
      if (auditTable) auditTable.hidden = true;
    } else {
      if (auditEmpty) auditEmpty.hidden = true;
      if (auditTable) auditTable.hidden = false;
      events.forEach(function (ev) {
        const tr = document.createElement("tr");
        appendCell(tr, ev.timestamp, true);
        appendCell(tr, ev.actor_id + " (" + ev.actor_role + ")", false);
        appendCell(tr, ev.human_action || ev.event_type, true);
        appendCell(tr, ev.decision || "—", true);
        const clauses = (ev.triggered_clauses || [])
          .map(function (c) {
            return c.clause_id;
          })
          .join(", ");
        let detailTxt = (ev.reason ? ev.reason : "—") + (clauses ? " [" + clauses + "]" : "");
        if (ev.erp_doc_name) {
          const erpStateLabel = ev.erp_deduplicated
            ? t("policy_ui.audit_erp_dedup", "dedup")
            : t("policy_ui.audit_erp_new", "new");
          detailTxt +=
            " · ERP=" +
            ev.erp_doc_name +
            " (docstatus=" +
            ev.erp_draft_docstatus +
            ", mode=" +
            (ev.erp_mode || "erpnext") +
            ", " +
            erpStateLabel +
            ")";
        }
        appendCell(tr, detailTxt, false);
        auditTbody.appendChild(tr);
      });
    }
  }

  function populateEditForm(receipt, claim) {
    const setVal = function (id, val) {
      const el = document.getElementById(id);
      if (el) el.value = val === null || val === undefined ? "" : String(val);
    };
    setVal("edit-merchant", receipt.merchant_raw || receipt.merchant || "");
    setVal("edit-date", receipt.date || receipt.date_raw || "");
    setVal("edit-total", receipt.total || receipt.total_raw || "");
    setVal("edit-currency", receipt.currency || receipt.currency_raw || "IDR");
    setVal("edit-category", claim.category || "MEALS");
    setVal("edit-claimed-amount", claim.claimed_amount || "");
    setVal("edit-pre-approval", claim.pre_approval_code || "");
    setVal("edit-purpose", claim.business_purpose || "");
  }

  function renderPolicyDevDetail(detail) {
    lastDetail = detail;
    renderReceiptImage(detail.image_url, detail.case_id + " / " + detail.cord_sample_id);

    const extractEmpty = document.getElementById("extract-empty");
    const extractDetails = document.getElementById("extract-details");
    const sourceBadge = document.getElementById("extract-source-badge");
    if (extractEmpty) extractEmpty.hidden = true;
    if (extractDetails) extractDetails.hidden = false;
    if (sourceBadge) sourceBadge.textContent = t("review.source_policy_dev", "policy-dev");

    const r = detail.receipt || {};
    const c = detail.claim_context || {};
    const a = detail.audit_result || {};
    const amts = a.amounts_sgd || {};
    const emp = a.employee || {};

    const rows = [
      ["review.employee", emp.full_name ? emp.employee_id + " · " + emp.full_name : c.employee_id, emp.status || "unknown"],
      ["review.department", emp.department || "—", emp.cost_center || "—"],
      ["review.category", c.category, detail.scenario_tag],
      ["review.merchant", r.merchant, r.merchant_raw],
      ["review.date", r.date, r.date_raw],
      ["review.submission_date", c.submission_date, c.late_waiver_code || "—"],
      ["review.currency", r.currency, r.currency_raw],
      ["review.subtotal", r.subtotal, r.subtotal_raw],
      ["review.tax", r.tax, r.tax_raw],
      ["review.total", r.total + (amts.receipt_total_sgd ? " (SGD " + amts.receipt_total_sgd + ")" : ""), r.total_raw],
      ["review.claimed_amount", c.claimed_amount + " " + (c.claimed_currency || "") + (amts.claimed_amount_sgd ? " (SGD " + amts.claimed_amount_sgd + ")" : ""), t("review.attendees_prefix", "attendees=") + (c.attendee_count || 1)],
      ["review.pre_approval_code", c.pre_approval_code || c.late_waiver_code || "—", c.client_organization || "—"],
      ["review.business_purpose", c.business_purpose, detail.scenario_tag || "—"],
      ["review.claim_notes", c.notes || "—", "—"],
    ];

    const fieldsTbody = document.getElementById("fields-tbody");
    clearChildren(fieldsTbody);
    rows.forEach(function (row) {
      const tr = document.createElement("tr");
      appendCell(tr, t(row[0], row[0]), false);
      appendCell(tr, row[1], true);
      appendCell(tr, row[2], false);
      fieldsTbody.appendChild(tr);
    });

    renderLineItems(r.line_items || []);

    const obsBar = document.getElementById("obs-bar");
    clearChildren(obsBar);
    [
      "claim_id: " + detail.case_id,
      "cord_id: " + detail.cord_sample_id,
      "policy: " + (a.policy_version || "policy-v0.1"),
      t("review.obs_deterministic_cost", "cost: $0.00 (deterministic)"),
    ].forEach(function (txt) {
      const span = document.createElement("span");
      span.className = "obs-chip mono";
      span.textContent = txt;
      obsBar.appendChild(span);
    });

    populateEditForm(r, c);
    renderPolicyAudit(a, detail.audit_timeline || [], detail.erp_draft_result || null);
    updateActorPermissions();
  }

  function renderDevSampleDetail(detail) {
    lastDetail = detail;
    renderReceiptImage(detail.image_url, detail.sample_id);
    renderPolicyAudit(null, [], null);

    const extractEmpty = document.getElementById("extract-empty");
    const extractDetails = document.getElementById("extract-details");
    const sourceBadge = document.getElementById("extract-source-badge");

    const pred = detail && detail.prediction;
    if (!pred) {
      if (extractEmpty) {
        extractEmpty.textContent = t("review.no_extraction", "No extraction result yet.");
        extractEmpty.hidden = false;
      }
      if (extractDetails) extractDetails.hidden = true;
      return;
    }

    if (extractEmpty) extractEmpty.hidden = true;
    if (extractDetails) extractDetails.hidden = false;
    if (sourceBadge) {
      sourceBadge.textContent =
        detail.source === "live" ? t("review.source_live", "Live") : t("review.source_cached", "Cached");
    }

    const evidence = pred.evidence || {};
    const rows = [
      ["review.merchant", pred.merchant, pred.merchant_raw || evidence.merchant_text],
      ["review.date", pred.date, pred.date_raw || evidence.date_text],
      ["review.currency", pred.currency, pred.currency_raw],
      ["review.subtotal", pred.subtotal, pred.subtotal_raw || evidence.subtotal_text],
      ["review.tax", pred.tax, pred.tax_raw || evidence.tax_text],
      ["review.service_charge", pred.service_charge, pred.service_charge_raw],
      ["review.discount", pred.discount, pred.discount_raw],
      ["review.total", pred.total, pred.total_raw || evidence.total_text],
      ["review.confidence", pred.confidence, pred.prompt_version],
    ];
    const fieldsTbody = document.getElementById("fields-tbody");
    clearChildren(fieldsTbody);
    rows.forEach(function (row) {
      const tr = document.createElement("tr");
      appendCell(tr, t(row[0], row[0]), false);
      appendCell(tr, row[1], true);
      appendCell(tr, row[2], false);
      fieldsTbody.appendChild(tr);
    });
    renderLineItems(pred.line_items || []);

    const obsBar = document.getElementById("obs-bar");
    clearChildren(obsBar);
    [
      t("review.obs_model", "Model") + ": " + (pred.model || "—"),
      t("review.obs_latency", "Latency") + ": " + (pred.latency_ms || 0) + " ms",
      t("review.obs_tokens", "Tokens") + ": " + (pred.prompt_tokens || 0) + " / " + (pred.completion_tokens || 0),
      t("review.obs_cost", "Cost (USD)") + ": $" + Number(pred.cost_usd || 0).toFixed(6),
    ].forEach(function (txt) {
      const span = document.createElement("span");
      span.className = "obs-chip mono";
      span.textContent = txt;
      obsBar.appendChild(span);
    });
  }

  async function loadSelectedItem(itemId) {
    currentItemId = itemId;
    setError("");
    setSuccess("");
    const url =
      currentMode === "policy-dev"
        ? "/api/policy-dev/cases/" + encodeURIComponent(itemId)
        : "/api/dev/samples/" + encodeURIComponent(itemId);
    const resp = await fetch(url);
    if (!resp.ok) return;
    const detail = await resp.json();
    if (currentMode === "policy-dev") {
      renderPolicyDevDetail(detail);
    } else {
      renderDevSampleDetail(detail);
    }
  }

  async function loadItemList() {
    const select = document.getElementById("sample-select");
    const extractBtn = document.getElementById("extract-btn");
    if (!select) return;
    if (extractBtn) extractBtn.hidden = currentMode !== "dev";

    const url = currentMode === "policy-dev" ? "/api/policy-dev/cases" : "/api/dev/samples";
    const resp = await fetch(url);
    if (!resp.ok) return;
    const data = await resp.json();
    clearChildren(select);

    const list = currentMode === "policy-dev" ? data.cases || [] : data.samples || [];
    if (list.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = t("review.no_samples", "No samples.");
      select.appendChild(opt);
      return;
    }

    list.forEach(function (item) {
      const opt = document.createElement("option");
      if (currentMode === "policy-dev") {
        opt.value = item.case_id;
        opt.textContent =
          item.case_id + " [" + item.decision.toUpperCase() + "] · " + item.scenario_tag;
      } else {
        opt.value = String(item.index);
        opt.textContent = item.sample_id + (item.has_extraction ? " ✓" : "");
      }
      select.appendChild(opt);
    });

    await loadSelectedItem(select.value);
  }

  async function loadReviewers() {
    const select = document.getElementById("actor-select");
    if (!select) return;
    const resp = await fetch("/api/reviewers");
    if (!resp.ok) return;
    const data = await resp.json();
    reviewers = data.reviewers || [];
    clearChildren(select);
    reviewers.forEach(function (r) {
      const opt = document.createElement("option");
      opt.value = r.employee_id;
      opt.textContent = r.employee_id + " · " + r.full_name + " (" + r.app_role + ")";
      select.appendChild(opt);
    });
    updateActorPermissions();
  }

  async function submitHumanAction(action) {
    if (currentMode !== "policy-dev" || !currentItemId) return;
    setError("");
    setSuccess("");
    const offlineBox = document.getElementById("erp-offline-box");
    if (offlineBox) offlineBox.hidden = true;

    const actorSelect = document.getElementById("actor-select");
    const erpModeSelect = document.getElementById("erp-mode-select");
    const reasonEl = document.getElementById("review-reason");
    const reason = reasonEl ? reasonEl.value.trim() : "";

    if ((action === "reject" || action === "edit") && !reason) {
      setError(t("policy_ui.reason_required_err", "Reason is required."));
      return;
    }

    const payload = {
      action: action,
      actor_id: actorSelect ? actorSelect.value : "LG-EMP-001",
      reason: reason,
      erp_mode: erpModeSelect ? erpModeSelect.value : "auto",
    };

    if (action === "edit") {
      payload.edits = {
        merchant: document.getElementById("edit-merchant").value,
        date: document.getElementById("edit-date").value,
        total: document.getElementById("edit-total").value,
        currency: document.getElementById("edit-currency").value,
        category: document.getElementById("edit-category").value,
        claimed_amount: document.getElementById("edit-claimed-amount").value,
        pre_approval_code: document.getElementById("edit-pre-approval").value,
        business_purpose: document.getElementById("edit-purpose").value,
      };
    }

    const resp = await fetch(
      "/api/policy-dev/cases/" + encodeURIComponent(currentItemId) + "/review",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
    const data = await resp.json();
    if (!resp.ok) {
      if (data.erp_offline && offlineBox) {
        offlineBox.hidden = false;
      }
      if (data.error === "erp_guardrail_blocked") {
        setError(t("policy_ui.erp_guardrail_notice", "Blocked by safety guardrail.") + " (" + (data.message || "") + ")");
      } else {
        setError(t("review.extract_error_prefix", "Error: ") + (data.message || data.error));
      }
      await loadHealth();
      return;
    }
    renderPolicyDevDetail(data);
    if (reasonEl) reasonEl.value = "";
    const ev = data.last_audit_event || {};
    const erpRes = data.erp_draft_result || null;
    const erpSuffix = erpRes
      ? " · ERP Draft " +
        erpRes.erp_doc_name +
        (erpRes.deduplicated ? " (" + t("policy_ui.audit_erp_dedup", "dedup") + ")" : "")
      : "";
    setSuccess(
      t("policy_ui.action_saved_prefix", "Saved: ") +
        action.toUpperCase() +
        " (" +
        (ev.request_id || ev.event_id || "ok") +
        ")" +
        erpSuffix
    );
    await loadHealth();
  }

  async function triggerLiveExtraction() {
    if (currentMode !== "dev" || currentItemId === null) return;
    setError("");
    const btn = document.getElementById("extract-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("review.extracting", "Extracting...");
    }
    try {
      const resp = await fetch("/api/dev/samples/" + encodeURIComponent(currentItemId) + "/extract", {
        method: "POST",
      });
      const payload = await resp.json();
      if (!resp.ok) {
        setError(t("review.extract_error_prefix", "Error: ") + (payload.message || payload.error));
      } else {
        renderDevSampleDetail(payload);
        await loadHealth();
      }
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("review.extract_button", "Run Live Extraction");
      }
    }
  }

  async function setLocale(locale, persist) {
    const response = await fetch("/api/i18n/" + encodeURIComponent(locale));
    if (!response.ok) return;
    const catalog = await response.json();
    applyTranslations(catalog, locale);
    if (persist) {
      try {
        window.localStorage.setItem(STORAGE_KEY, locale);
      } catch (_err) {
        // Ignore storage restrictions.
      }
      const url = new URL(window.location.href);
      url.searchParams.set("lang", locale);
      window.history.replaceState({}, "", url.toString());
    }
  }

  async function loadHealth() {
    try {
      const response = await fetch("/health");
      if (!response.ok) throw new Error("health failed");
      renderHealth(await response.json());
    } catch (_err) {
      renderHealth({ status: "error" });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-locale-btn]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const locale = btn.getAttribute("data-locale-btn");
        if (locale) setLocale(locale, true);
      });
    });

    const modeSelect = document.getElementById("mode-select");
    if (modeSelect) {
      modeSelect.addEventListener("change", function () {
        currentMode = modeSelect.value;
        loadItemList();
      });
    }

    const sampleSelect = document.getElementById("sample-select");
    if (sampleSelect) {
      sampleSelect.addEventListener("change", function () {
        if (sampleSelect.value !== "") loadSelectedItem(sampleSelect.value);
      });
    }

    const actorSelect = document.getElementById("actor-select");
    if (actorSelect) {
      actorSelect.addEventListener("change", updateActorPermissions);
    }

    const extBtn = document.getElementById("extract-btn");
    if (extBtn) extBtn.addEventListener("click", triggerLiveExtraction);

    const btnApprove = document.getElementById("btn-approve");
    if (btnApprove) btnApprove.addEventListener("click", function () { submitHumanAction("approve"); });
    const btnReject = document.getElementById("btn-reject");
    if (btnReject) btnReject.addEventListener("click", function () { submitHumanAction("reject"); });
    const btnEdit = document.getElementById("btn-edit");
    if (btnEdit) btnEdit.addEventListener("click", function () { submitHumanAction("edit"); });

    const btnSwitchStub = document.getElementById("btn-switch-stub");
    if (btnSwitchStub) {
      btnSwitchStub.addEventListener("click", function () {
        const erpModeSelect = document.getElementById("erp-mode-select");
        if (erpModeSelect) erpModeSelect.value = "stub";
        const offlineBox = document.getElementById("erp-offline-box");
        if (offlineBox) offlineBox.hidden = true;
        setError("");
      });
    }

    const params = new URLSearchParams(window.location.search);
    const urlLang = params.get("lang");
    let savedLang = null;
    try {
      savedLang = window.localStorage.getItem(STORAGE_KEY);
    } catch (_err) {
      savedLang = null;
    }
    const rawLocale =
      urlLang || savedLang || document.body.getAttribute("data-initial-locale") || "en";
    const lowered = String(rawLocale).trim().toLowerCase();
    const initialLocale =
      lowered === "zh" || lowered === "zh-cn" || lowered === "zh_cn" || lowered === "zh-hans"
        ? "zh-CN"
        : "en";

    setLocale(initialLocale, false)
      .then(loadHealth)
      .then(loadReviewers)
      .then(loadItemList);
  });
})();
