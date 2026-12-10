"""Conversion registry compatibility entry point.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    build_plan,
    inspect_run,
    issue_run,
    list_runs,
    preprint_estimate,
    reconcile,
    record_correction,
    record_sheet,
    seed_canonical,
)

estimate = preprint_estimate
apply = issue_run
inspect = inspect_run
seed = seed_canonical
