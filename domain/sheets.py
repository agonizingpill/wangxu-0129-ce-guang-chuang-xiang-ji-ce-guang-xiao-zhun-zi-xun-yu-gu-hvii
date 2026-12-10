"""Ten-person registration sheets compatibility entry point.

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    register_sheet,
    record_sheet,
    record_correction,
    aggregate,
    preprint_estimate,
    seed_canonical,
)

record = register_sheet
apply = register_sheet
estimate = preprint_estimate
seed = seed_canonical
