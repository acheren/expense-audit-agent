"""Frozen policy (`policy-v0.1`) and fictional employee directory loaders.

Guarantees every clause citation maps to an exact frozen `clause_id` and verbatim
excerpt parsed directly from `policy/policy-v0.1.md` (LG-EXP-1.3).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

_CLAUSE_HEADING_RE = re.compile(r"^###\s+`(LG-EXP-\d+\.\d+)`\s+(.+?)\s*$")


def default_policy_dir() -> Path:
    """Resolve repository `policy/` directory."""
    return Path(__file__).resolve().parents[3] / "policy"


@dataclass(frozen=True)
class ClauseDefinition:
    policy_version: str
    clause_id: str
    section: str
    title: str
    check_mode: str
    default_outcome: str
    excerpt: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EmployeeRecord:
    employee_id: str
    full_name: str
    email: str
    department: str
    title: str
    app_role: str
    base_location: str
    cost_center: str
    status: str
    hire_date: str
    termination_date: Optional[str]

    @property
    def can_confirm_claims(self) -> bool:
        return self.status == "active" and self.app_role in ("ap_accountant", "finance_manager")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _parse_clause_excerpts(markdown_text: str) -> Dict[str, str]:
    """Extract verbatim body text under each `### `LG-EXP-X.Y`` heading."""
    lines = markdown_text.splitlines()
    excerpts: Dict[str, str] = {}
    current_id: Optional[str] = None
    buffer: List[str] = []

    def _flush() -> None:
        if current_id is not None:
            body = "\n".join(buffer).strip()
            excerpts[current_id] = body

    for line in lines:
        m = _CLAUSE_HEADING_RE.match(line)
        if m:
            _flush()
            current_id = m.group(1)
            buffer = []
            continue
        if line.startswith("## ") or line.strip() == "---":
            _flush()
            current_id = None
            buffer = []
            continue
        if current_id is not None:
            buffer.append(line)

    _flush()
    return excerpts


class PolicyCatalog:
    """Frozen `policy-v0.1` catalog providing validated clause citations, thresholds, and FX rates."""

    def __init__(self, policy_dir: Optional[Path] = None) -> None:
        base_dir = default_policy_dir() if policy_dir is None else Path(policy_dir)
        self.policy_dir = base_dir
        self.markdown_path = base_dir / "policy-v0.1.md"
        self.clauses_json_path = base_dir / "policy-v0.1.clauses.json"

        md_bytes = self.markdown_path.read_bytes()
        self.policy_hash = hashlib.sha256(md_bytes).hexdigest()
        md_text = md_bytes.decode("utf-8")
        excerpts = _parse_clause_excerpts(md_text)

        meta = json.loads(self.clauses_json_path.read_text(encoding="utf-8"))
        self.policy_version: str = str(meta["policy_version"])
        self.company: str = str(meta["company"])
        self.base_currency: str = str(meta["base_currency"])
        self.units_per_sgd: Dict[str, Decimal] = {
            k.upper(): Decimal(str(v))
            for k, v in meta["fixed_fx_schedule"]["units_per_sgd"].items()
        }
        self.thresholds_sgd: Dict[str, Decimal] = {
            k: Decimal(str(v)) for k, v in meta["thresholds_sgd"].items()
        }

        self._clauses: Dict[str, ClauseDefinition] = {}
        for item in meta["clauses"]:
            cid = str(item["id"])
            excerpt = excerpts.get(cid, "").strip()
            if not excerpt:
                raise ValueError(f"Missing verbatim excerpt for {cid} in {self.markdown_path}")
            self._clauses[cid] = ClauseDefinition(
                policy_version=self.policy_version,
                clause_id=cid,
                section=str(item["section"]),
                title=str(item["title"]),
                check_mode=str(item["check_mode"]),
                default_outcome=str(item["default_outcome"]),
                excerpt=excerpt,
            )

    def get_clause(self, clause_id: str) -> ClauseDefinition:
        if clause_id not in self._clauses:
            raise KeyError(f"Unknown policy clause ID: {clause_id!r} (version {self.policy_version})")
        return self._clauses[clause_id]

    def list_clause_ids(self) -> List[str]:
        return list(self._clauses.keys())


class EmployeeDirectory:
    """Fictional Lumen Grove employee directory (`employees-v0.1.json`)."""

    def __init__(self, policy_dir: Optional[Path] = None) -> None:
        base_dir = default_policy_dir() if policy_dir is None else Path(policy_dir)
        self.employees_path = base_dir / "employees-v0.1.json"
        raw = json.loads(self.employees_path.read_text(encoding="utf-8"))
        self.company: str = str(raw["company"])
        self._employees: Dict[str, EmployeeRecord] = {}
        for rec in raw["employees"]:
            emp = EmployeeRecord(
                employee_id=str(rec["employee_id"]),
                full_name=str(rec["full_name"]),
                email=str(rec["email"]),
                department=str(rec["department"]),
                title=str(rec["title"]),
                app_role=str(rec["app_role"]),
                base_location=str(rec["base_location"]),
                cost_center=str(rec["cost_center"]),
                status=str(rec["status"]),
                hire_date=str(rec["hire_date"]),
                termination_date=rec.get("termination_date"),
            )
            self._employees[emp.employee_id] = emp

    def get_employee(self, employee_id: str) -> Optional[EmployeeRecord]:
        return self._employees.get(employee_id.strip()) if employee_id else None

    def list_employees(self) -> List[EmployeeRecord]:
        return list(self._employees.values())

    def list_reviewers(self) -> List[EmployeeRecord]:
        """Return employees eligible to view/act in the demo review UI (Finance + Audit)."""
        return [
            emp
            for emp in self._employees.values()
            if emp.app_role in ("ap_accountant", "finance_manager", "auditor_readonly")
        ]
