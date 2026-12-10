"""预约转化登记（appointment conversion registry）兼容入口。

Canonical implementation: :mod:`domain.print_cards`.
"""
from domain.print_cards import (  # noqa: F401
    aggregate,
    build_plan,
    inspect_run,
    issue_run,
    list_runs,
    preprint_estimate,
    reconcile,
    record_correction,
    register_sheet,
    seed_canonical,
)

estimate = preprint_estimate
apply = issue_run
inspect = inspect_run
reconcile_registry = reconcile
seed = seed_canonical
