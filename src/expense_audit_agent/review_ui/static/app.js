(function () {
  "use strict";

  const STORAGE_KEY = "expense_audit_agent_locale";
  let currentCatalog = {};
  let lastHealth = null;

  function lookupKey(obj, dotted) {
    return dotted.split(".").reduce(function (acc, part) {
      if (acc && Object.prototype.hasOwnProperty.call(acc, part)) {
        return acc[part];
      }
      return undefined;
    }, obj);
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

    if (lastHealth) {
      renderHealth(lastHealth);
    }
  }

  function renderHealth(data) {
    lastHealth = data;
    const healthEl = document.getElementById("health-value");
    if (healthEl) {
      const ok = data && data.status === "ok";
      const key = ok ? "status.health_ok" : "status.health_error";
      const label = lookupKey(currentCatalog, key) || (ok ? "OK" : "Error");
      healthEl.textContent = label;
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
      const key = ready ? "status.llm_config_ready" : "status.llm_config_incomplete";
      const label = lookupKey(currentCatalog, key);
      if (label) {
        llmCfgEl.textContent = label;
      }
    }

    const budgetNums = document.getElementById("budget-numbers");
    const budgetPill = document.getElementById("budget-pill");
    if (budgetNums && data && data.budget) {
      const spent = Number(data.budget.total_cost_usd || 0).toFixed(2);
      const limit = Number(data.budget.budget_limit_usd || 10).toFixed(2);
      budgetNums.textContent = "$" + spent + " / $" + limit + " USD";
    }
    if (budgetPill && data && data.budget) {
      const stopped = Boolean(data.budget.stopped);
      const key = stopped ? "status.budget_status_stopped" : "status.budget_status_ok";
      const label = lookupKey(currentCatalog, key);
      if (label) {
        budgetPill.textContent = label;
      }
      budgetPill.classList.toggle("pill-ok", !stopped);
      budgetPill.classList.toggle("pill-danger", stopped);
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

    setLocale(initialLocale, false).then(loadHealth);
  });
})();
