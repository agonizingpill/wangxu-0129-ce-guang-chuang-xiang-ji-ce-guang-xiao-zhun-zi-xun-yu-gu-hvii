"""Registration-sheet (十人单登记) compatibility entry point.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    aggregate,
    inspect_run,
    issue_run,
    preprint_estimate,
    reconcile,
    record_correction,
    register_sheet,
    seed_canonical,
)

record = register_sheet
apply = register_sheet
estimate = preprint_estimate
inspect = inspect_run
seed = seed_canonical
