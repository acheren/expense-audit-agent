"""Idempotent local ERPNext + Frappe HRMS bootstrapper (`python -m expense_audit_agent.erp.bootstrap`).

Performs minimal synthetic setup on the local Docker ERPNext instance (`127.0.0.1:8080`):
  1. Completes Setup Wizard (if not yet complete) for synthetic company
     `LumenGrid Technologies` (abbr `LGT`, currency `USD`).
  2. Ensures default Expense Claim payable account and all required `Expense Claim Type`
     records (`Meals`, `Travel`, `Local Transport`, `Lodging`, `Office Supplies`,
     `Software & SaaS`, `Client Entertainment`) with valid company expense accounts.
  3. Ensures synthetic employee `Alex Chen` (`alex.chen@lumengrid.example`) exists.
  4. Generates or reuses dedicated API key/secret for `expense-audit-bot@lumengrid.example`
     and writes `.local/erpnext.env` (chmod `0600`) atomically.
  5. NEVER prints API keys or secrets to stdout or stderr.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from expense_audit_agent.erp.erpnext_client import (
    DEFAULT_ERPNEXT_BASE_URL,
    DEFAULT_ERPNEXT_ENV_PATH,
    load_erp_config,
)

DEFAULT_COMPOSE_PROJECT = "expense-audit-erpnext"
DEFAULT_COMPOSE_FILE = Path(".local/erpnext-hrms.yml")
DEFAULT_SITE_NAME = "frontend"

COMPANY_NAME = "LumenGrid Technologies"
COMPANY_ABBR = "LGT"
COMPANY_CURRENCY = "USD"
EMPLOYEE_FIRST_NAME = "Alex"
EMPLOYEE_LAST_NAME = "Chen"
EMPLOYEE_EMAIL = "alex.chen@lumengrid.example"
API_BOT_EMAIL = "expense-audit-bot@lumengrid.example"

REQUIRED_EXPENSE_CLAIM_TYPES = (
    "Meals",
    "Travel",
    "Local Transport",
    "Lodging",
    "Office Supplies",
    "Software & SaaS",
    "Client Entertainment",
)

# Executed inside the ERPNext backend container via `bench --site frontend console`.
# Outputs ONLY one JSON line prefixed with BOOTSTRAP_RESULT_JSON: (secrets never logged to user stdout).
_CONTAINER_BOOTSTRAP_SCRIPT = r"""
import json, secrets, frappe
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete as run_setup_wizard
from frappe.core.doctype.user.user import generate_keys

COMPANY_NAME = "LumenGrid Technologies"
COMPANY_ABBR = "LGT"
COMPANY_CURRENCY = "USD"
EMP_FIRST = "Alex"
EMP_LAST = "Chen"
EMP_EMAIL = "alex.chen@lumengrid.example"
BOT_EMAIL = "expense-audit-bot@lumengrid.example"
EXPENSE_TYPES = [
    "Meals",
    "Travel",
    "Local Transport",
    "Lodging",
    "Office Supplies",
    "Software & SaaS",
    "Client Entertainment",
]

wizard_ran = False
if not bool(frappe.db.get_single_value("System Settings", "setup_complete")):
    args = {
        "language": "english",
        "country": "United States",
        "timezone": "America/Los_Angeles",
        "currency": COMPANY_CURRENCY,
        "full_name": f"{EMP_FIRST} {EMP_LAST}",
        "email": EMP_EMAIL,
        "password": secrets.token_urlsafe(16) + "!A1",
        "company_name": COMPANY_NAME,
        "company_abbr": COMPANY_ABBR,
        "company_tagline": "Synthetic Expense Audit Portfolio Demo",
        "chart_of_accounts": "Standard",
        "fy_start_date": "2026-01-01",
        "fy_end_date": "2026-12-31",
        "setup_demo": 0,
    }
    res = run_setup_wizard(args)
    frappe.db.commit()
    wizard_ran = True

if not frappe.db.exists("Company", COMPANY_NAME):
    comp = frappe.get_doc({
        "doctype": "Company",
        "company_name": COMPANY_NAME,
        "abbr": COMPANY_ABBR,
        "default_currency": COMPANY_CURRENCY,
        "country": "United States",
    })
    comp.insert(ignore_permissions=True)
    frappe.db.commit()

# Pick a valid leaf Payable account for Expense Claims
payable_account = frappe.db.get_value(
    "Account",
    {"company": COMPANY_NAME, "account_type": "Payable", "is_group": 0},
    "name",
)
if not payable_account:
    payable_account = frappe.db.get_value(
        "Account",
        {"company": COMPANY_NAME, "root_type": "Liability", "is_group": 0},
        "name",
    )

comp_doc = frappe.get_doc("Company", COMPANY_NAME)
if payable_account and hasattr(comp_doc, "default_expense_claim_payable_account"):
    if not comp_doc.default_expense_claim_payable_account:
        comp_doc.default_expense_claim_payable_account = payable_account
        comp_doc.save(ignore_permissions=True)
        frappe.db.commit()

# Pick a valid leaf Expense account for Expense Claim Types
expense_account = (
    frappe.db.get_value(
        "Account",
        {"company": COMPANY_NAME, "account_name": ["in", ["Travel Expenses", "Administrative Expenses", "Miscellaneous Expenses", "Office Maintenance Expenses"]], "is_group": 0},
        "name",
    )
    or frappe.db.get_value(
        "Account",
        {"company": COMPANY_NAME, "root_type": "Expense", "is_group": 0},
        "name",
    )
)

ensured_types = []
for et_name in EXPENSE_TYPES:
    if frappe.db.exists("Expense Claim Type", et_name):
        doc = frappe.get_doc("Expense Claim Type", et_name)
    else:
        doc = frappe.get_doc({
            "doctype": "Expense Claim Type",
            "name": et_name,
            "expense_type": et_name,
            "description": f"Synthetic policy-v0.1 category: {et_name}",
        })
        doc.insert(ignore_permissions=True)
    has_company_row = any(row.company == COMPANY_NAME for row in (doc.accounts or []))
    if expense_account and not has_company_row:
        doc.append("accounts", {"company": COMPANY_NAME, "default_account": expense_account})
        doc.save(ignore_permissions=True)
    ensured_types.append(et_name)
frappe.db.commit()

# Ensure synthetic employee Alex Chen
emp_name = frappe.db.get_value(
    "Employee",
    {"company": COMPANY_NAME, "first_name": EMP_FIRST, "last_name": EMP_LAST},
    "name",
)
if not emp_name:
    gender = frappe.db.get_value("Gender", {"name": ["in", ["Prefer not to say", "Other", "Male"]]}, "name") or "Male"
    emp = frappe.get_doc({
        "doctype": "Employee",
        "first_name": EMP_FIRST,
        "last_name": EMP_LAST,
        "company": COMPANY_NAME,
        "gender": gender,
        "date_of_birth": "1992-05-15",
        "date_of_joining": "2024-01-15",
        "status": "Active",
        "company_email": EMP_EMAIL,
    })
    emp.insert(ignore_permissions=True)
    frappe.db.commit()
    emp_name = emp.name

# Ensure dedicated synthetic API bot user with minimum necessary Expense Claim roles
if not frappe.db.exists("User", BOT_EMAIL):
    bot = frappe.get_doc({
        "doctype": "User",
        "email": BOT_EMAIL,
        "first_name": "Expense Audit",
        "last_name": "Bot",
        "enabled": 1,
        "user_type": "System User",
        "send_welcome_email": 0,
        "new_password": secrets.token_urlsafe(18) + "!B2",
    })
    bot.insert(ignore_permissions=True)
    frappe.db.commit()

bot_doc = frappe.get_doc("User", BOT_EMAIL)
existing_roles = {r.role for r in bot_doc.roles}
needed_roles = ["HR User", "Expense Approver", "Accounts User", "Employee"]
roles_added = False
for role_name in needed_roles:
    if frappe.db.exists("Role", role_name) and role_name not in existing_roles:
        bot_doc.append("roles", {"role": role_name})
        roles_added = True
if roles_added:
    bot_doc.save(ignore_permissions=True)
    frappe.db.commit()

need_keys = __NEED_KEYS__
api_key = ""
api_secret = ""
if need_keys:
    keys = generate_keys(BOT_EMAIL)
    frappe.db.commit()
    bot_doc.reload()
    api_key = bot_doc.api_key or ""
    api_secret = keys.get("api_secret") or ""

print("BOOTSTRAP_RESULT_JSON:" + json.dumps({
    "wizard_ran": wizard_ran,
    "company": COMPANY_NAME,
    "company_abbr": COMPANY_ABBR,
    "company_currency": COMPANY_CURRENCY,
    "payable_account": payable_account,
    "expense_account": expense_account,
    "employee": emp_name,
    "employee_name": f"{EMP_FIRST} {EMP_LAST}",
    "bot_user": BOT_EMAIL,
    "expense_claim_types": ensured_types,
    "api_key": api_key,
    "api_secret": api_secret,
}))
"""


def find_docker_binary() -> str:
    """Locate docker CLI, checking standard macOS Docker Desktop bin path as fallback."""
    found = shutil.which("docker")
    if found:
        return found
    mac_docker = Path("/Applications/Docker.app/Contents/Resources/bin/docker")
    if mac_docker.exists():
        return str(mac_docker)
    raise FileNotFoundError("docker CLI not found in PATH or /Applications/Docker.app/Contents/Resources/bin/docker")


def _existing_credentials_valid(base_url: str, env_path: Path) -> bool:
    """Silently verify if `.local/erpnext.env` already authenticates against ERPNext."""
    if not env_path.exists():
        return False
    cfg = load_erp_config(env_file=env_path, environ={})
    if not (cfg.api_key and cfg.api_secret and cfg.employee and cfg.company):
        return False
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/method/frappe.auth.get_logged_user",
        headers={
            "Authorization": f"token {cfg.api_key}:{cfg.api_secret}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(data.get("message") and data.get("message") != "Guest")
    except Exception:
        return False


def _write_env_file_secure(
    env_path: Path,
    *,
    base_url: str,
    api_key: str,
    api_secret: str,
    company: str,
    employee: str,
    payable_account: str,
    currency: str,
) -> None:
    """Atomically write `.local/erpnext.env` with mode 0600 (never prints credentials)."""
    env_path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "# Local ERPNext + Frappe HRMS credentials (gitignored, chmod 0600)\n"
        "# NEVER commit or print this file.\n"
        f"ERPNEXT_BASE_URL={base_url}\n"
        f"ERPNEXT_API_KEY={api_key}\n"
        f"ERPNEXT_API_SECRET={api_secret}\n"
        f"ERPNEXT_COMPANY={company}\n"
        f"ERPNEXT_EMPLOYEE={employee}\n"
        f"ERPNEXT_PAYABLE_ACCOUNT={payable_account}\n"
        f"ERPNEXT_CURRENCY={currency}\n"
    )
    fd, tmp_name = tempfile.mkstemp(dir=str(env_path.parent), prefix=".erpnext-env-", suffix=".tmp")
    try:
        os.chmod(tmp_name, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, env_path)
        os.chmod(env_path, stat.S_IRUSR | stat.S_IWUSR)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def bootstrap_local_erpnext(
    *,
    base_url: str = DEFAULT_ERPNEXT_BASE_URL,
    compose_project: str = DEFAULT_COMPOSE_PROJECT,
    compose_file: Path = DEFAULT_COMPOSE_FILE,
    site_name: str = DEFAULT_SITE_NAME,
    env_path: Path = DEFAULT_ERPNEXT_ENV_PATH,
    force_rotate_keys: bool = False,
) -> Dict[str, Any]:
    """Idempotently initialize local ERPNext + HRMS and write `.local/erpnext.env` (0600)."""
    base_url = base_url.rstrip("/")
    env_path = Path(env_path)
    compose_file = Path(compose_file)

    # 1. Confirm ERPNext HTTP endpoint responds to /api/method/ping
    try:
        with urllib.request.urlopen(f"{base_url}/api/method/ping", timeout=10) as resp:
            ping_data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if ping_data.get("message") != "pong":
                raise RuntimeError(f"Unexpected ping payload: {ping_data}")
    except Exception as exc:
        raise RuntimeError(f"Local ERPNext at {base_url} is unreachable: {exc}") from exc

    reuse_existing_keys = (not force_rotate_keys) and _existing_credentials_valid(base_url, env_path)
    need_keys = not reuse_existing_keys

    # 2. Execute idempotent setup inside backend container (secrets stay in-memory only).
    # Base64-wrap into a single-line exec(..., {}) so IPython `bench console` avoids auto-indent
    # quirks AND comprehensions share globals/locals cleanly.
    docker_bin = find_docker_binary()
    script_text = _CONTAINER_BOOTSTRAP_SCRIPT.replace("__NEED_KEYS__", "True" if need_keys else "False")
    encoded_script = base64.b64encode(script_text.encode("utf-8")).decode("ascii")
    one_liner = f"import base64; exec(base64.b64decode({encoded_script!r}).decode('utf-8'), {{}})\n"
    cmd = [
        docker_bin,
        "compose",
        "-p",
        compose_project,
        "-f",
        str(compose_file),
        "exec",
        "-T",
        "backend",
        "bench",
        "--site",
        site_name,
        "console",
    ]
    proc = subprocess.run(
        cmd,
        input=one_liner,
        text=True,
        capture_output=True,
        timeout=240,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"ERPNext bootstrap bench command failed with exit code {proc.returncode}."
        )

    result_payload: Optional[Dict[str, Any]] = None
    for line in proc.stdout.splitlines():
        if "BOOTSTRAP_RESULT_JSON:" in line:
            json_part = line.split("BOOTSTRAP_RESULT_JSON:", 1)[1].strip()
            result_payload = json.loads(json_part)
            break

    if result_payload is None:
        raise RuntimeError("ERPNext bootstrap did not emit BOOTSTRAP_RESULT_JSON marker.")

    # 3. Write or update `.local/erpnext.env` with mode 0600
    if need_keys:
        api_key = str(result_payload.get("api_key") or "")
        api_secret = str(result_payload.get("api_secret") or "")
        if not api_key or not api_secret:
            raise RuntimeError("Failed to generate API key/secret for ERPNext bot user.")
        _write_env_file_secure(
            env_path,
            base_url=base_url,
            api_key=api_key,
            api_secret=api_secret,
            company=str(result_payload["company"]),
            employee=str(result_payload["employee"]),
            payable_account=str(result_payload.get("payable_account") or ""),
            currency=str(result_payload.get("company_currency") or COMPANY_CURRENCY),
        )
        credentials_action = "generated_and_written_0600"
    else:
        os.chmod(env_path, stat.S_IRUSR | stat.S_IWUSR)
        credentials_action = "reused_existing_valid_0600"

    # Verify newly written or reused credentials silently without echoing secrets
    auth_ok = _existing_credentials_valid(base_url, env_path)
    if not auth_ok:
        raise RuntimeError("Post-bootstrap ERPNext API token authentication check failed.")

    # Return strictly sanitized summary (ZERO secrets!)
    return {
        "ok": True,
        "base_url": base_url,
        "wizard_ran": bool(result_payload.get("wizard_ran")),
        "company": result_payload.get("company"),
        "company_abbr": result_payload.get("company_abbr"),
        "company_currency": result_payload.get("company_currency"),
        "payable_account": result_payload.get("payable_account"),
        "expense_account": result_payload.get("expense_account"),
        "employee": result_payload.get("employee"),
        "employee_name": result_payload.get("employee_name"),
        "bot_user": result_payload.get("bot_user"),
        "expense_claim_types": result_payload.get("expense_claim_types"),
        "env_file": str(env_path),
        "env_file_mode": oct(env_path.stat().st_mode & 0o777),
        "credentials_action": credentials_action,
        "auth_verified": auth_ok,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Idempotently bootstrap local ERPNext + HRMS for Week 5.")
    parser.add_argument("--base-url", default=DEFAULT_ERPNEXT_BASE_URL)
    parser.add_argument("--compose-project", default=DEFAULT_COMPOSE_PROJECT)
    parser.add_argument("--compose-file", default=str(DEFAULT_COMPOSE_FILE))
    parser.add_argument("--site", default=DEFAULT_SITE_NAME)
    parser.add_argument("--env-path", default=str(DEFAULT_ERPNEXT_ENV_PATH))
    parser.add_argument("--rotate-keys", action="store_true")
    args = parser.parse_args(argv)

    summary = bootstrap_local_erpnext(
        base_url=args.base_url,
        compose_project=args.compose_project,
        compose_file=Path(args.compose_file),
        site_name=args.site,
        env_path=Path(args.env_path),
        force_rotate_keys=args.rotate_keys,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
