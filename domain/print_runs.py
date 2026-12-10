"""Compatibility entry point for print-run (印次/出单) operations.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    build_plan,
    current_run,
    inspect_print_run,
    issue_run,
    list_print_runs,
    list_runs,
    preprint_estimate,
    reconcile_print_registry,
    record_correction,
    record_sheet,
    seed_canonical,
)

estimate = preprint_estimate
apply = issue_run
inspect = inspect_print_run
history = list_runs
seed = seed_canonical
