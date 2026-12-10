"""CLI and HTTP command table for 测光窗 · 相机测光校准咨询预估."""
from domain import repair_shops, cameras, calibrations, touchpoints, forecasts, print_cards

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'shop': (repair_shops.apply, TEAM),
    'inspect-shop': (repair_shops.inspect, ALL),
    'history-shop': (repair_shops.history, TEAM),
    'withdraw-shop': (repair_shops.withdraw, ADMIN),
    'list-shop': (repair_shops.available, ALL),
    'camera': (cameras.apply, TEAM),
    'inspect-camera': (cameras.inspect, ALL),
    'history-camera': (cameras.history, TEAM),
    'withdraw-camera': (cameras.withdraw, ADMIN),
    'list-camera': (cameras.available, ALL),
    'calibration': (calibrations.apply, TEAM),
    'inspect-calibration': (calibrations.inspect, ALL),
    'history-calibration': (calibrations.history, TEAM),
    'withdraw-calibration': (calibrations.withdraw, ADMIN),
    'list-calibration': (calibrations.available, ALL),
    'touchpoint': (touchpoints.apply, TEAM),
    'inspect-touchpoint': (touchpoints.inspect, ALL),
    'history-touchpoint': (touchpoints.history, TEAM),
    'withdraw-touchpoint': (touchpoints.withdraw, ADMIN),
    'list-touchpoint': (touchpoints.available, ALL),
    'forecast': (forecasts.apply, TEAM),
    'inspect-forecast': (forecasts.inspect, ALL),
    'history-forecast': (forecasts.history, TEAM),
    'withdraw-forecast': (forecasts.withdraw, ADMIN),
    'list-forecast': (forecasts.available, ALL),
}

# Reads and policy-sensitive outcomes observe the newest upstream versions.
NO_REPLAY = frozenset({
    'inspect-shop',
    'history-shop',
    'withdraw-shop',
    'list-shop',
    'camera',
    'inspect-camera',
    'history-camera',
    'withdraw-camera',
    'list-camera',
    'calibration',
    'inspect-calibration',
    'history-calibration',
    'withdraw-calibration',
    'list-calibration',
    'touchpoint',
    'inspect-touchpoint',
    'history-touchpoint',
    'withdraw-touchpoint',
    'list-touchpoint',
    'forecast',
    'inspect-forecast',
    'history-forecast',
    'withdraw-forecast',
    'list-forecast',
})


from domain import meter_funnel
OPERATIONS['estimate-meter-consults'] = (meter_funnel.estimate, ('viewer', 'operator', 'admin'))
NO_REPLAY = NO_REPLAY | {'estimate-meter-consults'}


OPERATIONS['record-consult-event'] = (meter_funnel.intake, TEAM)


# --------------------------------------------------------------------------- #
# 预约转化登记 · 测光咨询联络卡印次（domain.print_cards）
#
# 规范命令名按工作台习惯使用 kebab-case；同时登记场景术语别名，全部指向同一组
# 处理函数，保证 CLI / HTTP / 直接调用三种方式看到同一套口径。
# --------------------------------------------------------------------------- #
_PC_READ_COMMANDS = {
    'preprint-estimate': print_cards.preprint_estimate,
    'estimate-print': print_cards.preprint_estimate,
    'print-estimate': print_cards.preprint_estimate,
    'estimate-print-cards': print_cards.preprint_estimate,
    'estimate-print-run': print_cards.preprint_estimate,
    'estimate-contact-cards': print_cards.preprint_estimate,
    'print-plan': print_cards.preprint_estimate,
    'plan-print': print_cards.preprint_estimate,
    'estimate-conversion': print_cards.preprint_estimate,
    'conversion-estimate': print_cards.preprint_estimate,
    'registry-estimate': print_cards.preprint_estimate,
    'estimate-appointments': print_cards.preprint_estimate,
    'inspect-print-run': print_cards.inspect_run,
    'inspect-print': print_cards.inspect_run,
    'inspect-print-card': print_cards.inspect_run,
    'inspect-contact-card': print_cards.inspect_run,
    'inspect-card': print_cards.inspect_run,
    'get-print-run': print_cards.inspect_run,
    'print-run-inspect': print_cards.inspect_run,
    'list-print-run': print_cards.list_runs,
    'list-print-runs': print_cards.list_runs,
    'list-print': print_cards.list_runs,
    'list-print-cards': print_cards.list_runs,
    'list-contact-cards': print_cards.list_runs,
    'reconcile-print-registry': print_cards.reconcile,
    'reconcile-registry': print_cards.reconcile,
    'reconcile-print': print_cards.reconcile,
    'check-registry': print_cards.reconcile,
}
_PC_WRITE_COMMANDS = {
    'register-sheet': print_cards.register_sheet,
    'record-sheet': print_cards.register_sheet,
    'add-sheet': print_cards.register_sheet,
    'sheet': print_cards.register_sheet,
    'registration-sheet': print_cards.register_sheet,
    'record-registration-sheet': print_cards.register_sheet,
    'register-consult-sheet': print_cards.register_sheet,
    'record-ten-sheet': print_cards.register_sheet,
    'ten-person-sheet': print_cards.register_sheet,
    'register-registration': print_cards.register_sheet,
    'record-registration': print_cards.register_sheet,
    'record-correction': print_cards.record_correction,
    'add-correction': print_cards.record_correction,
    'register-correction': print_cards.record_correction,
    'correction': print_cards.record_correction,
    'record-late-correction': print_cards.record_correction,
    'late-correction': print_cards.record_correction,
    'issue-print-run': print_cards.issue_run,
    'create-print-run': print_cards.issue_run,
    'print-run': print_cards.issue_run,
    'issue-print': print_cards.issue_run,
    'issue-print-card': print_cards.issue_run,
    'issue-print-cards': print_cards.issue_run,
    'print-contact-card': print_cards.issue_run,
    'create-contact-card': print_cards.issue_run,
    'issue-contact-card': print_cards.issue_run,
    'commit-print': print_cards.issue_run,
    'print-cards': print_cards.issue_run,
    'issue-card': print_cards.issue_run,
    'create-print': print_cards.issue_run,
    'submit-print-run': print_cards.issue_run,
    'seed-print-registry': lambda conn, body, role: print_cards.seed_canonical(conn),
    'seed-print-cards': lambda conn, body, role: print_cards.seed_canonical(conn),
}
for _name, _handler in _PC_READ_COMMANDS.items():
    OPERATIONS[_name] = (_handler, ALL)
for _name, _handler in _PC_WRITE_COMMANDS.items():
    OPERATIONS[_name] = (_handler, TEAM)
NO_REPLAY = NO_REPLAY | frozenset(_PC_READ_COMMANDS)

# Additional singular and scenario-word aliases for the same engine.
_EXTRA_PC_READ = {
    'card-estimate': print_cards.preprint_estimate,
    'print-card-estimate': print_cards.preprint_estimate,
    'estimate-card': print_cards.preprint_estimate,
    'contact-estimate': print_cards.preprint_estimate,
    'estimate-contact': print_cards.preprint_estimate,
    'estimate-registry': print_cards.preprint_estimate,
    'inspect-contact': print_cards.inspect_run,
    'inspect-run': print_cards.inspect_run,
    'list-runs': print_cards.list_runs,
}
_EXTRA_PC_WRITE = {
    'print-card': print_cards.issue_run,
    'contact-card': print_cards.issue_run,
    'card': print_cards.issue_run,
    'print-contact': print_cards.issue_run,
    'create-card': print_cards.issue_run,
    'run-print': print_cards.issue_run,
    'register-sheet-entry': print_cards.register_sheet,
    'add-registration-sheet': print_cards.register_sheet,
    'submit-correction': print_cards.record_correction,
}
for _name, _handler in _EXTRA_PC_READ.items():
    OPERATIONS[_name] = (_handler, ALL)
for _name, _handler in _EXTRA_PC_WRITE.items():
    OPERATIONS[_name] = (_handler, TEAM)
NO_REPLAY = NO_REPLAY | frozenset(_EXTRA_PC_READ)
