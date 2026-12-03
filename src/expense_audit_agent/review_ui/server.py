"""Zero-dependency Python stdlib HTTP server for Week 1 health check and empty review UI.

Endpoints:
  GET /health             -> JSON health, policy version, sanitized LLM env status, budget status
  GET /api/i18n/<locale>  -> JSON i18n catalog (`en` or `zh-CN`)
  GET /                   -> Empty review page skeleton (supports `?lang=en|zh-CN`)
  GET /static/<file>      -> Local CSS / JS assets (no external CDN requests)
"""

from __future__ import annotations

import html
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Mapping, Optional
from urllib.parse import parse_qs, unquote, urlsplit

from expense_audit_agent import POLICY_VERSION, __version__
from expense_audit_agent.llm.client import LLMConfig
from expense_audit_agent.obs.budget import BudgetTracker, DEFAULT_USAGE_PATH
from expense_audit_agent.review_ui.i18n import (
    DEFAULT_LOCALE,
    SUPPORTED_LOCALES,
    default_i18n_dir,
    flatten_keys,
    load_catalog,
    resolve_locale,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


def render_index_html(locale: str, i18n_dir: Path | None = None) -> str:
    """Server-render initial localized copy into the empty review page template."""
    resolved = resolve_locale(locale)
    catalog = load_catalog(resolved, i18n_dir=i18n_dir)
    flat = flatten_keys(catalog)
    template = (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    replacements = {
        "__LOCALE__": resolved,
        "__APP_TITLE__": flat["app.title"],
        "__FICTIONAL_BADGE__": flat["app.fictional_badge"],
        "__APP_SUBTITLE__": flat["app.subtitle"],
        "__LANG_SWITCH_LABEL__": flat["app.lang_switch_label"],
        "__STATUS_SECTION_TITLE__": flat["status.section_title"],
        "__STATUS_HEALTH_LABEL__": flat["status.health_label"],
        "__STATUS_HEALTH_LOADING__": flat["status.health_loading"],
        "__STATUS_POLICY_LABEL__": flat["status.policy_label"],
        "__STATUS_LLM_MODE_LABEL__": flat["status.llm_mode_label"],
        "__STATUS_LLM_MODE_STUB__": flat["status.llm_mode_stub"],
        "__STATUS_LLM_CONFIG_LABEL__": flat["status.llm_config_label"],
        "__STATUS_LLM_CONFIG_INCOMPLETE__": flat["status.llm_config_incomplete"],
        "__STATUS_BUDGET_LABEL__": flat["status.budget_label"],
        "__STATUS_BUDGET_STATUS_OK__": flat["status.budget_status_ok"],
        "__STATUS_BUDGET_CAP_NOTE__": flat["status.budget_cap_note"],
        "__PANELS_RECEIPT_TITLE__": flat["panels.receipt_title"],
        "__PANELS_RECEIPT_BADGE__": flat["panels.receipt_badge"],
        "__PANELS_RECEIPT_PLACEHOLDER__": flat["panels.receipt_placeholder"],
        "__PANELS_POLICY_TITLE__": flat["panels.policy_title"],
        "__PANELS_POLICY_BADGE__": flat["panels.policy_badge"],
        "__PANELS_POLICY_PLACEHOLDER__": flat["panels.policy_placeholder"],
        "__PANELS_DECISION_TITLE__": flat["panels.decision_title"],
        "__PANELS_DECISION_BADGE__": flat["panels.decision_badge"],
        "__PANELS_DECISION_PLACEHOLDER__": flat["panels.decision_placeholder"],
        "__FOOTER_DISCLAIMER__": flat["footer.disclaimer"],
        "__FOOTER_CREDITS__": flat["footer.credits"],
    }
    rendered = template
    for token, value in replacements.items():
        rendered = rendered.replace(token, html.escape(value, quote=True))
    return rendered


class ReviewUIAppServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying app dependencies for clean testability."""

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        i18n_dir: Optional[Path] = None,
        usage_path: Path = DEFAULT_USAGE_PATH,
        environ: Optional[Mapping[str, str]] = None,
        default_locale: str = DEFAULT_LOCALE,
    ) -> None:
        self.i18n_dir = default_i18n_dir() if i18n_dir is None else Path(i18n_dir)
        self.budget_tracker = BudgetTracker(usage_path=usage_path)
        self.environ = environ
        self.default_locale = resolve_locale(default_locale)
        super().__init__(server_address, ReviewUIRequestHandler)

    def build_health_payload(self) -> Dict[str, Any]:
        llm_config = LLMConfig.from_env(environ=self.environ)
        budget_status = self.budget_tracker.get_status()
        return {
            "status": "ok",
            "app": "expense-audit-agent",
            "version": __version__,
            "stage": "week1-skeleton",
            "fictional_company": "Lumen Grove Pte. Ltd.",
            "policy_version": POLICY_VERSION,
            "supported_locales": list(SUPPORTED_LOCALES),
            "default_locale": self.default_locale,
            "llm": llm_config.safe_summary(),
            "budget": budget_status.to_dict(),
        }


class ReviewUIRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Week 1 skeleton endpoints."""

    server: ReviewUIAppServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep default access logs quiet during unit tests unless explicitly enabled.
        if os.environ.get("APP_ACCESS_LOG", "").lower() in ("1", "true", "yes"):
            super().log_message(format, *args)

    def _send_bytes(
        self,
        body: bytes,
        content_type: str,
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        self.send_response(int(status))
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self._send_bytes(raw, "application/json; charset=utf-8", status=status)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        path = parsed.path

        if path == "/health":
            self._send_json(self.server.build_health_payload())
            return

        if path in ("/", "/index.html"):
            query = parse_qs(parsed.query)
            requested_lang = query.get("lang", [None])[0]
            locale = resolve_locale(requested_lang, fallback=self.server.default_locale)
            page = render_index_html(locale, i18n_dir=self.server.i18n_dir)
            self._send_bytes(page.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path.startswith("/api/i18n/"):
            raw_locale = unquote(path[len("/api/i18n/") :]).strip("/")
            if raw_locale not in SUPPORTED_LOCALES:
                self._send_json(
                    {
                        "error": "unsupported_locale",
                        "supported_locales": list(SUPPORTED_LOCALES),
                    },
                    status=HTTPStatus.NOT_FOUND,
                )
                return
            catalog = load_catalog(raw_locale, i18n_dir=self.server.i18n_dir)
            self._send_json(catalog)
            return

        if path.startswith("/static/"):
            rel_name = unquote(path[len("/static/") :])
            if "/" in rel_name or "\\" in rel_name or ".." in rel_name or not rel_name:
                self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            asset_path = (STATIC_DIR / rel_name).resolve()
            if asset_path.parent != STATIC_DIR.resolve() or not asset_path.is_file():
                self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            content_type = CONTENT_TYPES.get(asset_path.suffix.lower(), "application/octet-stream")
            self._send_bytes(asset_path.read_bytes(), content_type)
            return

        self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    i18n_dir: Optional[Path] = None,
    usage_path: Path = DEFAULT_USAGE_PATH,
    environ: Optional[Mapping[str, str]] = None,
    default_locale: str = DEFAULT_LOCALE,
) -> ReviewUIAppServer:
    return ReviewUIAppServer(
        (host, port),
        i18n_dir=i18n_dir,
        usage_path=usage_path,
        environ=environ,
        default_locale=default_locale,
    )


def main() -> None:
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "8000"))
    default_locale = os.environ.get("APP_DEFAULT_LOCALE", DEFAULT_LOCALE)
    server = create_server(host=host, port=port, default_locale=default_locale)
    print(f"expense-audit-agent Week 1 skeleton listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
