"""Compatibility entry point for the contact-card print-run feature.

The canonical implementation lives in :mod:`domain.print_cards`; this module
re-exports its public API so the scenario can be addressed under the
``contact_cards`` name used by the workbench vocabulary (联络卡).
"""
from domain.print_cards import (  # noqa: F401
    CHANNELS,
    CHANNEL_LABELS,
    MOUNTS,
    MOUNT_LABELS,
    TOLERANCE_PER_HUNDRED,
    VENUE_KEYS,
    VENUE_LABELS,
    add_correction,
    add_sheet,
    aggregate,
    build_plan,
    canonical_spec,
    current_run,
    distribute,
    estimate_contact_cards,
    estimate_print,
    inspect_contact_card,
    inspect_print_run,
    issue_print_card,
    issue_run,
    list_contact_cards,
    list_runs,
    norm_channel,
    norm_mount,
    norm_venue,
    preprint_estimate,
    reconcile,
    reconcile_print_registry,
    record_correction,
    record_sheet,
    register_correction,
    register_sheet,
    seed_canonical,
    seed_contact_cards,
    seed_print_cards,
    submit_sheet,
)

# Common short names used by acceptance-style callers.
estimate = preprint_estimate
apply = issue_run
inspect = inspect_print_run
history = list_runs
seed = seed_canonical
