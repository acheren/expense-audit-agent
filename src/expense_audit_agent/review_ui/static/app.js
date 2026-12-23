(function () {
  "use strict";

  const STORAGE_KEY = "expense_audit_agent_locale";
  let currentCatalog = {};
  let lastHealth = null;
  let lastSampleDetail = null;
  let currentSampleIndex = null;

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

    const imgEl = document.getElementById("receipt-img");
    if (imgEl) {
      imgEl.alt = t("review.image_alt", "Original receipt image");
    }

    if (lastHealth) {
      renderHealth(lastHealth);
    }
    if (lastSampleDetail) {
      renderSampleDetail(lastSampleDetail);
    }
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

  function renderSampleDetail(detail) {
    lastSampleDetail = detail;
    const imgEl = document.getElementById("receipt-img");
    const emptyImg = document.getElementById("receipt-empty-msg");
    const extractEmpty = document.getElementById("extract-empty");
    const extractDetails = document.getElementById("extract-details");
    const sourceBadge = document.getElementById("extract-source-badge");
    const errEl = document.getElementById("extract-error");

    if (errEl) {
      if (detail && detail.error) {
        errEl.textContent = t("review.extract_error_prefix", "Extraction failed: ") + detail.error;
        errEl.hidden = false;
      } else {
        errEl.hidden = true;
      }
    }

    if (detail && detail.image_url && imgEl && emptyImg) {
      imgEl.src = detail.image_url;
      imgEl.alt = t("review.image_alt", "Original receipt image") + " (" + detail.sample_id + ")";
      imgEl.hidden = false;
      emptyImg.hidden = true;
    }

    const pred = detail && detail.prediction;
    if (!pred) {
      if (extractEmpty) {
        extractEmpty.textContent = t("review.no_extraction", "No extraction result yet.");
        extractEmpty.hidden = false;
      }
      if (extractDetails) {
        extractDetails.hidden = true;
      }
      if (sourceBadge) {
        sourceBadge.textContent = t("panels.extract_badge", "Week 2");
      }
      return;
    }

    if (extractEmpty) {
      extractEmpty.hidden = true;
    }
    if (extractDetails) {
      extractDetails.hidden = false;
    }
    if (sourceBadge) {
      sourceBadge.textContent =
        detail.source === "live"
          ? t("review.source_live", "Live")
          : t("review.source_cached", "Cached");
    }

    const evidence = pred.evidence || {};
    const fieldRows = [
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
    fieldRows.forEach(function (row) {
      const tr = document.createElement("tr");
      appendCell(tr, t(row[0], row[0]), false);
      appendCell(tr, row[1], true);
      appendCell(tr, row[2], false);
      fieldsTbody.appendChild(tr);
    });

    const itemsTbody = document.getElementById("items-tbody");
    clearChildren(itemsTbody);
    const items = Array.isArray(pred.line_items) ? pred.line_items : [];
    if (items.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.textContent = t("review.no_line_items", "No line items extracted.");
      tr.appendChild(td);
      itemsTbody.appendChild(tr);
    } else {
      items.forEach(function (it) {
        const tr = document.createElement("tr");
        appendCell(tr, it.name, false);
        appendCell(tr, it.quantity || it.quantity_raw, true);
        appendCell(tr, it.unit_price || it.unit_price_raw, true);
        appendCell(tr, it.line_total || it.line_total_raw, true);
        itemsTbody.appendChild(tr);
      });
    }

    const obsBar = document.getElementById("obs-bar");
    clearChildren(obsBar);
    const chips = [
      t("review.obs_model", "Model") + ": " + (pred.model || "—"),
      t("review.obs_latency", "Latency") + ": " + (pred.latency_ms || 0) + " ms",
      t("review.obs_tokens", "Tokens") + ": " + (pred.prompt_tokens || 0) + " / " + (pred.completion_tokens || 0),
      t("review.obs_cost", "Cost (USD)") + ": $" + Number(pred.cost_usd || 0).toFixed(6),
    ];
    chips.forEach(function (text) {
      const span = document.createElement("span");
      span.className = "obs-chip mono";
      span.textContent = text;
      obsBar.appendChild(span);
    });
  }

  async function loadSample(index) {
    currentSampleIndex = index;
    try {
      const resp = await fetch("/api/dev/samples/" + encodeURIComponent(index));
      if (!resp.ok) {
        return;
      }
      const detail = await resp.json();
      renderSampleDetail(detail);
    } catch (_err) {
      // Keep UI responsive if request fails.
    }
  }

  async function loadSampleList() {
    const select = document.getElementById("sample-select");
    const extractBtn = document.getElementById("extract-btn");
    if (!select) {
      return;
    }
    try {
      const resp = await fetch("/api/dev/samples");
      if (!resp.ok) {
        return;
      }
      const data = await resp.json();
      clearChildren(select);
      const samples = Array.isArray(data.samples) ? data.samples : [];
      if (samples.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = t("review.no_samples", "No local CORD v2 dev samples.");
        select.appendChild(opt);
        if (extractBtn) {
          extractBtn.disabled = true;
        }
        return;
      }
      samples.forEach(function (s) {
        const opt = document.createElement("option");
        opt.value = String(s.index);
        opt.textContent = s.sample_id + (s.has_extraction ? " ✓" : "");
        select.appendChild(opt);
      });
      if (extractBtn) {
        extractBtn.disabled = false;
      }
      await loadSample(samples[0].index);
    } catch (_err) {
      // Ignore network hiccups.
    }
  }

  async function triggerLiveExtraction() {
    if (currentSampleIndex === null) {
      return;
    }
    const btn = document.getElementById("extract-btn");
    const errEl = document.getElementById("extract-error");
    if (errEl) {
      errEl.hidden = true;
    }
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("review.extracting", "Extracting...");
    }
    try {
      const resp = await fetch("/api/dev/samples/" + encodeURIComponent(currentSampleIndex) + "/extract", {
        method: "POST",
      });
      const payload = await resp.json();
      if (!resp.ok) {
        if (errEl) {
          errEl.textContent = t("review.extract_error_prefix", "Extraction failed: ") + (payload.message || payload.error);
          errEl.hidden = false;
        }
      } else {
        renderSampleDetail(payload);
        await loadHealth();
      }
    } catch (err) {
      if (errEl) {
        errEl.textContent = t("review.extract_error_prefix", "Extraction failed: ") + String(err);
        errEl.hidden = false;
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
    if (!response.ok) {
      return;
    }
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
      if (!response.ok) {
        throw new Error("health request failed");
      }
      const data = await response.json();
      renderHealth(data);
    } catch (_err) {
      renderHealth({ status: "error" });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-locale-btn]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const locale = btn.getAttribute("data-locale-btn");
        if (locale) {
          setLocale(locale, true);
        }
      });
    });

    const select = document.getElementById("sample-select");
    if (select) {
      select.addEventListener("change", function () {
        if (select.value !== "") {
          loadSample(Number(select.value));
        }
      });
    }

    const btn = document.getElementById("extract-btn");
    if (btn) {
      btn.addEventListener("click", triggerLiveExtraction);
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
      .then(loadSampleList);
  });
})();
