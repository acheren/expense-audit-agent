"""Deterministic policy compliance engine, tools, and clause citation catalog (`policy-v0.1`)."""

from .catalog import (
    ClauseDefinition,
    EmployeeDirectory,
    EmployeeRecord,
    PolicyCatalog,
    default_policy_dir,
)
from .engine import (
    ClaimContext,
    PolicyAuditResult,
    PolicyEngine,
    RuleFinding,
    evaluate_claim,
)
from .tools import (
    CANONICAL_CATEGORIES,
    check_arithmetic_reconciliation,
    convert_to_sgd,
    detect_category_mismatch,
    detect_duplicates,
    detect_prohibited_items,
    detect_prompt_injection,
    detect_restricted_merchant,
    lookup_category_cap_sgd,
)

__all__ = [
    "CANONICAL_CATEGORIES",
    "ClaimContext",
    "ClauseDefinition",
    "EmployeeDirectory",
    "EmployeeRecord",
    "PolicyAuditResult",
    "PolicyCatalog",
    "PolicyEngine",
    "RuleFinding",
    "check_arithmetic_reconciliation",
    "convert_to_sgd",
    "default_policy_dir",
    "detect_category_mismatch",
    "detect_duplicates",
    "detect_prohibited_items",
    "detect_prompt_injection",
    "detect_restricted_merchant",
    "evaluate_claim",
    "lookup_category_cap_sgd",
]
