"""Appointment-conversion registry compatibility entry point.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    aggregate,
    apply,
    estimate,
    inspect_run,
    issue_run,
    list_runs,
    preprint_estimate,
    reconcile,
    record_correction,
    register_sheet,
    seed_canonical,
)

inspect = inspect_run
seed = seed_canonical
