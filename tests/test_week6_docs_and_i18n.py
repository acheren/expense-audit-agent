"""Week 6 automated quality gates for bilingual documentation, links, privacy, and i18n coverage."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from typing import Iterable, List, Set

from expense_audit_agent.review_ui.i18n import SUPPORTED_LOCALES, flatten_keys, load_catalog, validate_catalog_parity

REPO_ROOT = Path(__file__).resolve().parents[1]

BILINGUAL_DOC_PAIRS = (
    (Path("README.md"), Path("README.zh-CN.md")),
    (Path("docs/architecture.md"), Path("docs/architecture.zh-CN.md")),
    (Path("docs/threat-model.md"), Path("docs/threat-model.zh-CN.md")),
    (Path("docs/failure-cases.md"), Path("docs/failure-cases.zh-CN.md")),
    (Path("docs/demo-runbook.md"), Path("docs/demo-runbook.zh-CN.md")),
)

_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_PLACEHOLDER_RE = re.compile(r"\{[a-zA-Z0-9_]+\}|%[sd]")


def _iter_public_markdown_files() -> List[Path]:
    excluded_dirs = {".git", ".venv", ".local", "data", ".pytest_cache", "__pycache__"}
    files: List[Path] = []
    for md in sorted(REPO_ROOT.rglob("*.md")):
        rel_parts = md.relative_to(REPO_ROOT).parts
        if any(part in excluded_dirs for part in rel_parts):
            continue
        files.append(md)
    return files


class TestWeek6DocsAndI18n(unittest.TestCase):
    def test_i18n_catalog_parity_non_empty_and_placeholders(self) -> None:
        keys = validate_catalog_parity(SUPPORTED_LOCALES)
        self.assertGreaterEqual(len(keys), 130)

        en_flat = flatten_keys(load_catalog("en"))
        zh_flat = flatten_keys(load_catalog("zh-CN"))
        self.assertEqual(set(en_flat.keys()), set(zh_flat.keys()))

        for key in sorted(en_flat.keys()):
            en_val = en_flat[key]
            zh_val = zh_flat[key]
            self.assertTrue(en_val.strip(), f"Empty en value for {key}")
            self.assertTrue(zh_val.strip(), f"Empty zh-CN value for {key}")
            en_vars = set(_PLACEHOLDER_RE.findall(en_val))
            zh_vars = set(_PLACEHOLDER_RE.findall(zh_val))
            self.assertEqual(
                en_vars,
                zh_vars,
                f"Placeholder mismatch for {key}: en={en_vars} vs zh-CN={zh_vars}",
            )

    def test_frontend_and_server_i18n_references_have_zero_missing_or_orphan_keys(self) -> None:
        en_flat = flatten_keys(load_catalog("en"))
        zh_flat = flatten_keys(load_catalog("zh-CN"))

        html_path = REPO_ROOT / "src/expense_audit_agent/review_ui/static/index.html"
        js_path = REPO_ROOT / "src/expense_audit_agent/review_ui/static/app.js"
        srv_path = REPO_ROOT / "src/expense_audit_agent/review_ui/server.py"

        html_txt = html_path.read_text(encoding="utf-8")
        js_txt = js_path.read_text(encoding="utf-8")
        srv_txt = srv_path.read_text(encoding="utf-8")

        html_keys: Set[str] = set(re.findall(r'data-i18n="([^"]+)"', html_txt))
        js_t_keys: Set[str] = set(re.findall(r'\bt\(\s*"([a-zA-Z0-9_.-]+)"', js_txt))
        js_row_keys: Set[str] = set(
            re.findall(r'\[\s*"((?:review|policy_ui|status|panels|app|footer)\.[a-zA-Z0-9_.-]+)"', js_txt)
        )
        srv_keys: Set[str] = set(re.findall(r'flat\["([^"]+)"\]', srv_txt))

        referenced = html_keys | js_t_keys | js_row_keys | srv_keys
        self.assertEqual(sorted(referenced - set(en_flat.keys())), [], "Missing keys in i18n/en.json")
        self.assertEqual(sorted(referenced - set(zh_flat.keys())), [], "Missing keys in i18n/zh-CN.json")

        # Verify every SSR __TOKEN__ in index.html is mapped in server.py
        html_tokens = set(re.findall(r"__[A-Z0-9_]+__", html_txt))
        srv_tokens = set(re.findall(r'"(__[A-Z0-9_]+__)"', srv_txt))
        self.assertEqual(sorted(html_tokens - srv_tokens), [], "Unreplaced SSR tokens in index.html")

        # Verify no dead/unused translation keys (except meta.locale / meta.label)
        unused = sorted((set(en_flat.keys()) - referenced) - {"meta.locale", "meta.label"})
        self.assertEqual(unused, [], f"Unused orphan i18n keys found: {unused}")

    def test_bilingual_flagship_docs_exist_paired_and_mutually_linked(self) -> None:
        for en_rel, zh_rel in BILINGUAL_DOC_PAIRS:
            en_path = REPO_ROOT / en_rel
            zh_path = REPO_ROOT / zh_rel
            self.assertTrue(en_path.is_file(), f"Missing English doc: {en_rel}")
            self.assertTrue(zh_path.is_file(), f"Missing Chinese doc: {zh_rel}")

            en_text = en_path.read_text(encoding="utf-8")
            zh_text = zh_path.read_text(encoding="utf-8")
            self.assertGreater(len(en_text.strip()), 500, f"English doc too short: {en_rel}")
            self.assertGreater(len(zh_text.strip()), 500, f"Chinese doc too short: {zh_rel}")

            # Mutual top-of-document links
            self.assertIn(zh_path.name, en_text[:400], f"{en_rel} missing link to {zh_path.name}")
            self.assertIn(en_path.name, zh_text[:400], f"{zh_rel} missing link to {en_path.name}")

        # READMEs must include embedded Mermaid architecture diagrams and sealed-split notices
        for readme_rel in (Path("README.md"), Path("README.zh-CN.md")):
            text = (REPO_ROOT / readme_rel).read_text(encoding="utf-8")
            self.assertIn("```mermaid", text, f"{readme_rel} missing Mermaid diagram")
            self.assertIn("policy-heldout", text, f"{readme_rel} missing sealed split notice")
            self.assertIn("docstatus=0", text, f"{readme_rel} missing Draft-only docstatus=0 invariant")

    def test_all_public_markdown_relative_links_resolve_with_zero_dead_links(self) -> None:
        dead_links: List[tuple[str, str]] = []
        for md_path in _iter_public_markdown_files():
            raw = md_path.read_text(encoding="utf-8")
            stripped = _FENCED_CODE_RE.sub("", raw)
            for target in _MD_LINK_RE.findall(stripped):
                cleaned = target.strip().split()[0]
                if cleaned.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                rel_part = cleaned.split("#", 1)[0]
                if not rel_part:
                    continue
                resolved = (md_path.parent / rel_part).resolve()
                if not resolved.exists():
                    dead_links.append((md_path.relative_to(REPO_ROOT).as_posix(), target))

        self.assertEqual(dead_links, [], f"Broken relative Markdown links detected: {dead_links}")

    def test_public_markdown_has_no_local_absolute_paths_or_secret_literals(self) -> None:
        # Build path markers dynamically so this test file never embeds host path literals.
        forbidden_paths: Iterable[str] = (
            "/Us" + "ers/",
            "/ho" + "me/",
            "C:\\Us" + "ers\\",
        )
        secret_patterns = (
            ("sk-or-v1", re.compile(r"sk-or-v1-[A-Za-z0-9_-]{8,}")),
            ("sk-ant", re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")),
            ("bearer_token", re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}")),
            ("frappe_token", re.compile(r"\btoken\s+[A-Za-z0-9]{6,}:[A-Za-z0-9]{6,}")),
            ("erpnext_secret_val", re.compile(r"ERPNEXT_API_(?:KEY|SECRET)=[A-Za-z0-9]{6,}")),
            ("llm_key_val", re.compile(r"LLM_API_KEY=[A-Za-z0-9_-]{6,}")),
        )

        violations: List[str] = []
        for md_path in _iter_public_markdown_files():
            rel = md_path.relative_to(REPO_ROOT).as_posix()
            text = md_path.read_text(encoding="utf-8")
            for marker in forbidden_paths:
                if marker in text:
                    violations.append(f"{rel}: contains forbidden local path marker {marker!r}")
            for name, rx in secret_patterns:
                if rx.search(text):
                    violations.append(f"{rel}: matches secret pattern {name}")

        self.assertEqual(violations, [], f"Privacy/secret violations in public Markdown: {violations}")


if __name__ == "__main__":
    unittest.main()
