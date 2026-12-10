"""Printing workflow compatibility entry point.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    apply,
    available,
    build_plan,
    estimate,
    inspect,
    issue_run,
    list_runs,
    preprint_estimate,
    record_correction,
    register_sheet,
    seed_canonical,
)

seed = seed_canonical
