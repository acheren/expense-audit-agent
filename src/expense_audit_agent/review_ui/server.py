"""Python stdlib HTTP server for health check, bilingual review UI, and CORD v2 dev preview.

Endpoints:
  GET  /health                        -> JSON health, policy version, sanitized LLM status, budget
  GET  /api/i18n/<locale>             -> JSON i18n catalog (`en` or `zh-CN`)
  GET  /api/dev/samples               -> List CORD v2 `dev` samples & latest cached extraction status
  GET  /api/dev/samples/<idx>         -> Metadata + cached extraction result for one `dev` sample
  GET  /api/dev/samples/<idx>/image   -> Raw receipt image bytes for one `dev` sample
  POST /api/dev/samples/<idx>/extract -> Trigger live extraction for one `dev` sample (budget-guarded)
  GET  /                              -> Bilingual review workspace (`?lang=en|zh-CN`)
  GET  /static/<file>                 -> Local CSS / JS assets (zero external CDN)

Sealed splits (`test`, `policy-heldout`) are strictly forbidden (HTTP 403).
"""

from __future__ import annotations

import html
import json
import os
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import parse_qs, unquote, urlsplit

from expense_audit_agent import POLICY_VERSION, __version__
from expense_audit_agent.data.cord import CordDatasetLoader, DEFAULT_DATA_DIR, DEFAULT_MANIFEST_PATH
from expense_audit_agent.eval.dev_eval import DEFAULT_RESULTS_DIR
from expense_audit_agent.extract.extractor import ReceiptExtractionError, ReceiptExtractor
from expense_audit_agent.llm.client import LLMConfig, LLMConfigError, LLMRequestError, OpenAICompatibleClient
from expense_audit_agent.obs.budget import (
    DEFAULT_USAGE_PATH,
    WEEK2_SOFT_STOP_USD,
    BudgetExceededError,
    BudgetTracker,
)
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

_DEV_SAMPLE_RE = re.compile(r"^/api/dev/samples/(\d+)$")
_DEV_IMAGE_RE = re.compile(r"^/api/dev/samples/(\d+)/image$")
_DEV_EXTRACT_RE = re.compile(r"^/api/dev/samples/(\d+)/extract$")


def render_index_html(locale: str, i18n_dir: Path | None = None) -> str:
    """Server-render initial localized copy into the bilingual review page template."""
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
        "__PANELS_EXTRACT_TITLE__": flat["panels.extract_title"],
        "__PANELS_EXTRACT_BADGE__": flat["panels.extract_badge"],
        "__PANELS_EXTRACT_PLACEHOLDER__": flat["panels.extract_placeholder"],
        "__PANELS_POLICY_TITLE__": flat["panels.policy_title"],
        "__PANELS_POLICY_BADGE__": flat["panels.policy_badge"],
        "__PANELS_POLICY_PLACEHOLDER__": flat["panels.policy_placeholder"],
        "__PANELS_DECISION_TITLE__": flat["panels.decision_title"],
        "__PANELS_DECISION_BADGE__": flat["panels.decision_badge"],
        "__PANELS_DECISION_PLACEHOLDER__": flat["panels.decision_placeholder"],
        "__REVIEW_SAMPLE_LABEL__": flat["review.sample_label"],
        "__REVIEW_EXTRACT_BUTTON__": flat["review.extract_button"],
        "__REVIEW_SEALED_NOTICE__": flat["review.sealed_notice"],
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
        data_dir: Path = DEFAULT_DATA_DIR,
        manifest_path: Path = DEFAULT_MANIFEST_PATH,
        results_dir: Path = DEFAULT_RESULTS_DIR,
        cord_loader: Optional[Any] = None,
        extractor_override: Optional[Any] = None,
    ) -> None:
        self.i18n_dir = default_i18n_dir() if i18n_dir is None else Path(i18n_dir)
        self.budget_tracker = BudgetTracker(
            usage_path=usage_path,
            soft_stop_usd=WEEK2_SOFT_STOP_USD,
        )
        self.environ = environ
        self.default_locale = resolve_locale(default_locale)
        self.results_dir = Path(results_dir)
        self.cord_loader = (
            cord_loader
            if cord_loader is not None
            else CordDatasetLoader(data_dir=data_dir, manifest_path=manifest_path)
        )
        self.extractor_override = extractor_override
        self.live_extractions: Dict[int, Dict[str, Any]] = {}
        super().__init__(server_address, ReviewUIRequestHandler)

    def _load_cached_eval_map(self) -> tuple[Optional[str], Dict[int, Dict[str, Any]]]:
        """Load predictions from the most recently modified `eval/results/*.json` file."""
        if not self.results_dir.exists():
            return None, {}
        candidates = sorted(
            self.results_dir.glob("*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for path in candidates:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if data.get("split") != "dev" or not isinstance(data.get("records"), list):
                continue
            mapping: Dict[int, Dict[str, Any]] = {}
            for rec in data["records"]:
                if isinstance(rec, dict) and isinstance(rec.get("index"), int):
                    mapping[rec["index"]] = rec
            return str(data.get("version") or path.stem), mapping
        return None, {}

    def _safe_dev_count(self) -> int:
        try:
            return int(self.cord_loader.dev_count())
        except Exception:
            return 0

    def list_dev_samples(self) -> Dict[str, Any]:
        count = self._safe_dev_count()
        version, cached = self._load_cached_eval_map()
        samples: List[Dict[str, Any]] = []
        for idx in range(count):
            rec = self.live_extractions.get(idx) or cached.get(idx)
            has_pred = bool(rec and rec.get("prediction"))
            samples.append(
                {
                    "index": idx,
                    "sample_id": f"cord-v2-dev-{idx:03d}",
                    "split": "dev",
                    "image_url": f"/api/dev/samples/{idx}/image",
                    "has_extraction": has_pred,
                    "source": "live" if idx in self.live_extractions else ("cached" if has_pred else None),
                    "total_preview": (rec["prediction"].get("total") if has_pred else None),
                }
            )
        return {
            "split": "dev",
            "test_split_sealed": True,
            "total": count,
            "eval_version": version,
            "samples": samples,
        }

    def get_dev_sample_detail(self, index: int) -> Dict[str, Any]:
        sample = self.cord_loader.load_dev_sample(index)
        version, cached = self._load_cached_eval_map()
        if index in self.live_extractions:
            rec = self.live_extractions[index]
            source = "live"
        elif index in cached:
            rec = cached[index]
            source = "cached"
        else:
            rec = None
            source = None
        return {
            "index": sample.index,
            "sample_id": sample.sample_id,
            "split": "dev",
            "image_url": f"/api/dev/samples/{sample.index}/image",
            "image_mime": sample.image_mime,
            "image_bytes": len(sample.image_bytes),
            "eval_version": version,
            "source": source,
            "prediction": rec.get("prediction") if rec else None,
            "error": rec.get("error") if rec else None,
        }

    def run_live_extraction_for_dev_sample(self, index: int) -> Dict[str, Any]:
        sample = self.cord_loader.load_dev_sample(index)
        if self.extractor_override is not None:
            extractor = self.extractor_override
        else:
            client = OpenAICompatibleClient.from_env(
                environ=self.environ,
                budget_tracker=self.budget_tracker,
                timeout_seconds=60.0,
                max_retries=1,
            )
            extractor = ReceiptExtractor(client)
        result = extractor.extract(
            sample.image_bytes,
            image_mime=sample.image_mime,
            claim_id=sample.sample_id,
            stage="extract",
        )
        record = {
            "index": sample.index,
            "sample_id": sample.sample_id,
            "prediction": result.to_dict(),
            "error": None,
        }
        self.live_extractions[index] = record
        return self.get_dev_sample_detail(index)

    def build_health_payload(self) -> Dict[str, Any]:
        llm_config = LLMConfig.from_env(environ=self.environ)
        budget_status = self.budget_tracker.get_status()
        return {
            "status": "ok",
            "app": "expense-audit-agent",
            "version": __version__,
            "stage": "week2-extraction",
            "fictional_company": "Lumen Grove Pte. Ltd.",
            "policy_version": POLICY_VERSION,
            "supported_locales": list(SUPPORTED_LOCALES),
            "default_locale": self.default_locale,
            "dev_samples_available": self._safe_dev_count(),
            "test_split_sealed": True,
            "llm": llm_config.safe_summary(),
            "budget": budget_status.to_dict(),
        }


class ReviewUIRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Week 2 review UI & dev extraction endpoints."""

    server: ReviewUIAppServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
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

        if path.startswith("/api/test") or "heldout" in path.lower():
            self._send_json(
                {
                    "error": "sealed_split_forbidden",
                    "message": "Official CORD v2 `test` and `policy-heldout` are sealed and forbidden.",
                },
                status=HTTPStatus.FORBIDDEN,
            )
            return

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

        if path == "/api/dev/samples":
            self._send_json(self.server.list_dev_samples())
            return

        m_img = _DEV_IMAGE_RE.match(path)
        if m_img:
            idx = int(m_img.group(1))
            try:
                sample = self.server.cord_loader.load_dev_sample(idx)
            except (IndexError, FileNotFoundError):
                self._send_json({"error": "sample_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_bytes(sample.image_bytes, sample.image_mime)
            return

        m_detail = _DEV_SAMPLE_RE.match(path)
        if m_detail:
            idx = int(m_detail.group(1))
            try:
                detail = self.server.get_dev_sample_detail(idx)
            except (IndexError, FileNotFoundError):
                self._send_json({"error": "sample_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json(detail)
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

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        path = parsed.path

        if path.startswith("/api/test") or "heldout" in path.lower():
            self._send_json({"error": "sealed_split_forbidden"}, status=HTTPStatus.FORBIDDEN)
            return

        m_ext = _DEV_EXTRACT_RE.match(path)
        if m_ext:
            idx = int(m_ext.group(1))
            try:
                detail = self.server.run_live_extraction_for_dev_sample(idx)
            except (IndexError, FileNotFoundError):
                self._send_json({"error": "sample_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            except BudgetExceededError as exc:
                self._send_json({"error": "budget_exceeded", "message": str(exc)}, status=HTTPStatus.PAYMENT_REQUIRED)
                return
            except LLMConfigError as exc:
                self._send_json({"error": "llm_not_configured", "message": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            except (ReceiptExtractionError, LLMRequestError) as exc:
                self._send_json({"error": "extraction_failed", "message": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
                return
            self._send_json(detail)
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
    data_dir: Path = DEFAULT_DATA_DIR,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    cord_loader: Optional[Any] = None,
    extractor_override: Optional[Any] = None,
) -> ReviewUIAppServer:
    return ReviewUIAppServer(
        (host, port),
        i18n_dir=i18n_dir,
        usage_path=usage_path,
        environ=environ,
        default_locale=default_locale,
        data_dir=data_dir,
        manifest_path=manifest_path,
        results_dir=results_dir,
        cord_loader=cord_loader,
        extractor_override=extractor_override,
    )


def main() -> None:
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "8000"))
    default_locale = os.environ.get("APP_DEFAULT_LOCALE", DEFAULT_LOCALE)
    server = create_server(host=host, port=port, default_locale=default_locale)
    print(f"expense-audit-agent Week 2 review UI listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
