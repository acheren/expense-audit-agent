"""Evaluation harness for CORD v2 `dev` split (never touches sealed `test`)."""

from .dev_eval import (
    CordGoldFields,
    evaluate_predictions_against_gold,
    extract_cord_gold_fields,
    run_dev_evaluation,
)

__all__ = [
    "CordGoldFields",
    "evaluate_predictions_against_gold",
    "extract_cord_gold_fields",
    "run_dev_evaluation",
]
