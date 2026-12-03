# Week 1 Docker skeleton for expense-audit-agent (app only).
# Status: UNVERIFIED (未验证 — Docker is not yet run in Week 1).
# Note: Image digest pinning will be added once Docker is verified locally.
# Third-party ERPNext / Frappe HRMS containers are NOT included here (deferred to Week 5).

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin appuser

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
COPY i18n /app/i18n
COPY policy /app/policy

RUN mkdir -p /app/.local && chown -R appuser:appuser /app/.local

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["python3", "-m", "expense_audit_agent.review_ui.server"]
