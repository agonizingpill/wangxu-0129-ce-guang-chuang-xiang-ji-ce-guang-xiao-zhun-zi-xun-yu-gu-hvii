"""Print-card singular compatibility entry point.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    apply,
    estimate,
    inspect_run,
    issue_run,
    preprint_estimate,
    register_sheet,
    record_correction,
    seed_canonical,
)

inspect = inspect_run
seed = seed_canonical
