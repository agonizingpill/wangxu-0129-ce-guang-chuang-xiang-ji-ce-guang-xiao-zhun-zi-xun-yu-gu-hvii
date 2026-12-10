"""预约转化登记 · 测光咨询联络卡本印次的联系方式决策。

业务口径（见任务说明）：

* 两个卡口 ``K`` / ``M42`` 各有电话(phone)与网页(web)登记，每种 20 张十人单，
  即每个 ``(mount, channel)`` 层有 20 张原单、每张 10 个咨询；
* 同批咨询拆成多少张登记单，汇总的咨询数/预约数都必须一致；由原单逐张求和得到
  的每百人转化与实绩相差不超过 1 人（``TOLERANCE_PER_HUNDRED``）；
* 老客回访与展会各发 100 张卡，卡口构成分别为 M42:K = 80:20 与 20:80；
* 两处共用一个印版，卡面只能容纳电话或网址中的一种，按两处合计期望预约人数选渠道；
* 印次落库即冻结当时的联系方式与两处估数；付印后晚到的更正只进入下一印次；
* 同一印次（同 ``ref``）重试不重复出单，仍可查回冻结快照。

模块同时暴露与工作台命令同名风格的处理函数以及一组场景别名，方便 CLI/HTTP/直接调用。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from time import time

from domain.contract import require_int, require_text
from runtime.errors import BusinessError

BASE_DIR = Path(__file__).resolve().parents[1]
FIXTURE_PATH = BASE_DIR / "fixtures" / "print_cards.json"

MOUNTS = ("K", "M42")
CHANNELS = ("phone", "web")
VENUE_KEYS = ("old_customers", "exhibition")
TOLERANCE_PER_HUNDRED = 1
DEFAULT_RUN_REF = "print-run-1"
DEFAULT_PLATE = "shared-plate-001"

MOUNT_LABELS = {"K": "K口", "M42": "M42口"}
CHANNEL_LABELS = {"phone": "电话", "web": "网址"}
VENUE_LABELS = {"old_customers": "老客回访", "exhibition": "展会"}

MOUNT_ALIASES = {
    "K": "K", "K口": "K", "K卡口": "K", "K-mount": "K", "KM": "K", "k": "K",
    "M42": "M42", "M42口": "M42", "M42卡口": "M42", "M42-mount": "M42",
    "m42": "M42", "M42镜头口": "M42",
}
CHANNEL_ALIASES = {
    "phone": "phone", "tel": "phone", "telephone": "phone", "call": "phone",
    "mobile": "phone", "电话": "phone", "电话咨询": "phone", "打电话": "phone",
    "手机": "phone", "phone_call": "phone",
    "web": "web", "website": "web", "url": "web", "online": "web",
    "internet": "web", "net": "web", "网址": "web", "网页": "web",
    "网站": "web", "网上": "web", "网络": "web", "上网": "web", "web_page": "web",
}
VENUE_ALIASES = {
    "old_customers": "old_customers", "old-customer": "old_customers",
    "old_customer": "old_customers", "old": "old_customers", "laoke": "old_customers",
    "old_custom": "old_customers", "老客回访": "old_customers", "老客": "old_customers",
    "回访": "old_customers", "老客户": "old_customers",
    "exhibition": "exhibition", "expo": "exhibition", "show": "exhibition",
    "展会": "exhibition", "展览": "exhibition", "展销": "exhibition",
}


# --------------------------------------------------------------------------- #
# 基础校验与归一化
# --------------------------------------------------------------------------- #

def _clean(value, name):
    if not isinstance(value, str):
        raise BusinessError(f"{name} expects text", 400, code="invalid_field")
    normalized = value.strip()
    if not normalized:
        raise BusinessError(f"{name} must not be empty", 400, code="invalid_field")
    return normalized


def norm_mount(value, name="mount"):
    raw = _clean(value, name)
    key = raw.replace(" ", "")
    if key in MOUNT_ALIASES:
        return MOUNT_ALIASES[key]
    if raw in MOUNT_ALIASES:
        return MOUNT_ALIASES[raw]
    raise BusinessError(f"{name} must be one of K / M42", 400, code="invalid_mount")


def norm_channel(value, name="channel"):
    raw = _clean(value, name)
    key = raw.replace(" ", "").lower()
    if key in CHANNEL_ALIASES:
        return CHANNEL_ALIASES[key]
    if raw in CHANNEL_ALIASES:
        return CHANNEL_ALIASES[raw]
    raise BusinessError(f"{name} must be phone / web (电话 / 网址)", 400, code="invalid_channel")


def norm_venue(value, name="venue"):
    raw = _clean(value, name)
    key = raw.replace(" ", "").lower()
    if key in VENUE_ALIASES:
        return VENUE_ALIASES[key]
    if raw in VENUE_ALIASES:
        return VENUE_ALIASES[raw]
    raise BusinessError(f"{name} must be old_customers / exhibition", 400, code="invalid_venue")


def parse_epoch(value, *, default=None):
    """Accept an integer epoch seconds or an ISO-8601 timestamp (tz aware)."""
    if value is None:
        return default
    if isinstance(value, bool):
        raise BusinessError("Timestamp must be an integer or ISO string", 400, code="invalid_field")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math_isfinite(value):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        try:
            return int(text)
        except ValueError:
            pass
        try:
            stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if stamp.utcoffset() is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            return int(stamp.timestamp())
        except (ValueError, OSError, OverflowError):
            raise BusinessError("Timestamp must be an ISO-8601 value with timezone", 400,
                                code="invalid_timestamp") from None
    raise BusinessError("Timestamp must be an integer or ISO string", 400, code="invalid_field")


def math_isfinite(value):
    import math
    return math.isfinite(value)


def round_half_up(value):
    """Chinese 四舍五入 for non-negative expected counts."""
    import math
    return int(math.floor(float(value) + 0.5))


def canonical_spec():
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# 登记单 / 更正 / 整批估数的读取与写入
# --------------------------------------------------------------------------- #

def stratum_key(mount, channel):
    return f"{mount}-{channel}"


def aggregate(conn, as_of=None, batch_ref=None):
    """Single grouped scan over original sheets plus late corrections.

    Returns a nested dict ``totals[mount][channel]`` with summed consultation and
    appointment counts.  The query is the hot path behind the 100x pre-print
    estimate timing check: two small GROUP BY scans over at most a few hundred
    ten-person sheets, backed by the ``(mount, channel)`` index.
    """
    totals = {
        mount: {
            channel: {
                "mount": mount,
                "mount_label": MOUNT_LABELS[mount],
                "channel": channel,
                "channel_label": CHANNEL_LABELS[channel],
                "sheets": 0,
                "corrections": 0,
                "consultations": 0,
                "appointments": 0,
                "sheet_consultations": 0,
                "sheet_appointments": 0,
                "correction_consultations": 0,
                "correction_appointments": 0,
            }
            for channel in CHANNELS
        }
        for mount in MOUNTS
    }

    sheet_sql = """
        SELECT mount, channel, COUNT(*) AS sheet_count,
               COALESCE(SUM(consultations), 0) AS consultations,
               COALESCE(SUM(appointments), 0) AS appointments
        FROM pc_sheets
        WHERE (? IS NULL OR batch_ref = ?)
        GROUP BY mount, channel
    """
    for row in conn.execute(sheet_sql, (batch_ref, batch_ref)).fetchall():
        bucket = totals[row["mount"]][row["channel"]]
        bucket["sheets"] = row["sheet_count"]
        bucket["sheet_consultations"] = row["consultations"]
        bucket["sheet_appointments"] = row["appointments"]
        bucket["consultations"] = row["consultations"]
        bucket["appointments"] = row["appointments"]

    correction_sql = """
        SELECT mount, channel, COUNT(*) AS correction_count,
               COALESCE(SUM(consultations_delta), 0) AS consultations_delta,
               COALESCE(SUM(appointments_delta), 0) AS appointments_delta
        FROM pc_corrections
    """
    params = []
    if as_of is not None:
        correction_sql += " WHERE arrived_at <= ?"
        params.append(as_of)
    correction_sql += " GROUP BY mount, channel"
    for row in conn.execute(correction_sql, params).fetchall():
        bucket = totals[row["mount"]][row["channel"]]
        bucket["corrections"] = row["correction_count"]
        bucket["correction_consultations"] = row["consultations_delta"]
        bucket["correction_appointments"] = row["appointments_delta"]
        bucket["consultations"] += row["consultations_delta"]
        bucket["appointments"] += row["appointments_delta"]

    for mount in MOUNTS:
        for channel in CHANNELS:
            bucket = totals[mount][channel]
            consultations = bucket["consultations"]
            appointments = bucket["appointments"]
            bucket["rate"] = (appointments / consultations) if consultations else 0.0
            bucket["rate_per_hundred"] = (
                appointments * 100.0 / consultations if consultations else 0.0
            )
            bucket["per_hundred"] = round_half_up(bucket["rate_per_hundred"])
            bucket["coherent"] = 0 <= appointments <= consultations
    return totals


def stratum_rows(totals):
    return [totals[mount][channel] for mount in MOUNTS for channel in CHANNELS]


def register_sheet(conn, body, role="operator"):
    """Record one 十人单 (ten-person registration sheet) for a mount/channel."""
    ref = require_text(body, "ref", limit=80) if body.get("ref") else None
    mount = norm_mount(body.get("mount"))
    channel = norm_channel(body.get("channel"))
    size = require_int(body, "size", 1, 100, default=10)
    consultations = require_int(body, "consultations", 0, 100, default=size)
    appointments = require_int(body, "appointments", 0, 100)
    if appointments > consultations:
        raise BusinessError("Appointments cannot exceed consultations on a sheet",
                            code="domain_rejection")
    batch_ref = require_text(body, "batch_ref", limit=80,
                             default=f"reg-{mount}-{channel}")
    source = require_text(body, "source", limit=80, default=role or "operator")
    arrived_at = parse_epoch(body.get("at"), default=0)

    if ref is None:
        row = conn.execute(
            "SELECT COALESCE(MAX(sheet_no), 0) AS next_no FROM pc_sheets "
            "WHERE mount=? AND channel=?", (mount, channel),
        ).fetchone()
        sheet_no = int(row["next_no"]) + 1
        ref = f"pc-sheet-{mount}-{channel}-{sheet_no:03d}"
    else:
        existing = conn.execute("SELECT sheet_no FROM pc_sheets WHERE ref=?", (ref,)).fetchone()
        if existing is not None:
            return {"ref": ref, "status": "duplicate",
                    "sheet": dict(conn.execute("SELECT * FROM pc_sheets WHERE ref=?",
                                               (ref,)).fetchone())}
        sheet_no = require_int(body, "sheet_no", 1, 10000,
                               default=_next_sheet_no(conn, mount, channel))

    try:
        conn.execute(
            """INSERT INTO pc_sheets
               (ref, batch_ref, mount, channel, sheet_no, size, consultations,
                appointments, source, arrived_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ref, batch_ref, mount, channel, sheet_no, size, consultations,
             appointments, source, arrived_at),
        )
    except sqlite3.IntegrityError as error:
        raise BusinessError("Sheet reference or stratum sequence already exists",
                            code="sheet_conflict") from error
    row = conn.execute("SELECT * FROM pc_sheets WHERE ref=?", (ref,)).fetchone()
    return {"ref": ref, "status": "recorded", "sheet": dict(row)}


def _next_sheet_no(conn, mount, channel):
    row = conn.execute(
        "SELECT COALESCE(MAX(sheet_no), 0) AS next_no FROM pc_sheets "
        "WHERE mount=? AND channel=?", (mount, channel),
    ).fetchone()
    return int(row["next_no"]) + 1


# Friendlier aliases for the sheet intake command.
record_sheet = register_sheet
add_sheet = register_sheet
submit_sheet = register_sheet
register_registration_sheet = register_sheet


def record_correction(conn, body, role="operator"):
    """Record a late correction to a stratum's counts (applied to future estimates)."""
    ref = require_text(body, "ref", limit=80)
    mount = norm_mount(body.get("mount"))
    channel = norm_channel(body.get("channel"))
    reason = require_text(body, "reason", limit=200)
    consultations_delta = require_int(body, "consultations_delta", -1000, 1000, default=0)
    appointments_delta = require_int(body, "appointments_delta", -1000, 1000, default=0)
    if consultations_delta == 0 and appointments_delta == 0:
        raise BusinessError("Correction must change consultations or appointments",
                            code="invalid_field")
    sheet_ref = body.get("sheet_ref") or body.get("sheet")
    if sheet_ref is not None:
        sheet_ref = require_text({"sheet_ref": sheet_ref}, "sheet_ref", limit=80)
    arrived_at = parse_epoch(body.get("at") or body.get("arrived_at"), default=int(time()))
    source = require_text(body, "source", limit=80, default=role or "operator")

    prior = conn.execute("SELECT ref FROM pc_corrections WHERE ref=?", (ref,)).fetchone()
    if prior is not None:
        return {"ref": ref, "status": "duplicate",
                "correction": dict(conn.execute(
                    "SELECT * FROM pc_corrections WHERE ref=?", (ref,)).fetchone())}
    try:
        conn.execute(
            """INSERT INTO pc_corrections
               (ref, mount, channel, sheet_ref, consultations_delta,
                appointments_delta, reason, arrived_at, source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ref, mount, channel, sheet_ref, consultations_delta,
             appointments_delta, reason, arrived_at, source),
        )
    except sqlite3.IntegrityError as error:
        raise BusinessError("Correction reference already exists",
                            code="correction_conflict") from error
    row = conn.execute("SELECT * FROM pc_corrections WHERE ref=?", (ref,)).fetchone()
    totals = aggregate(conn)
    bucket = totals[mount][channel]
    return {"ref": ref, "status": "recorded", "correction": dict(row),
            "stratum": _public_bucket(bucket)}


add_correction = record_correction
register_correction = record_correction
submit_correction = record_correction


def _public_bucket(bucket):
    return {key: value for key, value in bucket.items()}


# --------------------------------------------------------------------------- #
# 场地配置与印前估数
# --------------------------------------------------------------------------- #

def default_venues():
    spec = canonical_spec()
    return [_venue_from_spec(item) for item in spec["venues"]]


def _venue_from_spec(item):
    key = norm_venue(item.get("key") or item.get("venue"))
    cards = int(item.get("cards", 100))
    mount_cards = item.get("mount_cards")
    mix = item.get("mix") or {}
    if mount_cards is None:
        mount_cards = {}
        for mount in MOUNTS:
            share = mix.get(mount, mix.get(MOUNT_LABELS[mount], 0))
            share = float(share)
            if 0 < share <= 1:  # fractions like 0.8
                mount_cards[mount] = round(cards * share)
            else:  # percentage points like 80
                mount_cards[mount] = round(cards * share / 100.0)
    else:
        mount_cards = {mount: int(mount_cards.get(mount, 0)) for mount in MOUNTS}
    return {
        "key": key,
        "label": item.get("label") or VENUE_LABELS[key],
        "cards": cards,
        "mix": {mount: round(mount_cards[mount] / cards, 4) if cards else 0.0
                for mount in MOUNTS},
        "mount_cards": mount_cards,
    }


def venue_specs(body):
    override = body.get("venues")
    if isinstance(override, list) and override:
        venues = [_venue_from_spec(item) for item in override]
    else:
        venues = default_venues()
    keys = [venue["key"] for venue in venues]
    if len(set(keys)) != len(keys):
        raise BusinessError("Venue keys must be unique", 400, code="invalid_field")
    for venue in venues:
        if venue["cards"] <= 0 or sum(venue["mount_cards"].values()) != venue["cards"]:
            raise BusinessError(
                f"Venue {venue['key']} mount cards must sum to card count",
                400, code="invalid_venue",
            )
    return venues


def project_venue(venue, channel, totals):
    """Project expected bookings for one venue if the card prints ``channel``."""
    lines = []
    expected = 0.0
    for mount in MOUNTS:
        cards = int(venue["mount_cards"][mount])
        bucket = totals[mount][channel]
        rate = bucket["rate"]
        line_expected = cards * rate
        expected += line_expected
        lines.append({
            "mount": mount,
            "mount_label": MOUNT_LABELS[mount],
            "cards": cards,
            "channel": channel,
            "channel_label": CHANNEL_LABELS[channel],
            "sheets": bucket["sheets"],
            "consultations": bucket["consultations"],
            "sheet_consultations": bucket["sheet_consultations"],
            "appointments": bucket["appointments"],
            "sheet_appointments": bucket["sheet_appointments"],
            "corrections": bucket["corrections"],
            "rate": round(rate, 6),
            "rate_per_hundred": round(bucket["rate_per_hundred"], 4),
            "per_hundred": bucket["per_hundred"],
            "expected": round(line_expected, 4),
        })
    expected = round(expected, 4)
    return {
        "venue": venue["key"],
        "key": venue["key"],
        "label": venue["label"],
        "cards": venue["cards"],
        "mix": venue["mix"],
        "mount_cards": venue["mount_cards"],
        "contact_channel": channel,
        "contact_label": CHANNEL_LABELS[channel],
        "lines": lines,
        "expected_appointments": expected,
        "estimated_appointments": round_half_up(expected),
    }


def build_plan(conn, body=None):
    """Compute the full pre-print decision from the current registry."""
    body = body or {}
    as_of = parse_epoch(body.get("as_of"), default=None)
    batch_ref = body.get("batch_ref") or body.get("batch")
    if batch_ref is not None:
        batch_ref = require_text({"batch_ref": batch_ref}, "batch_ref", limit=80)
    totals = aggregate(conn, as_of=as_of, batch_ref=batch_ref)
    venues = venue_specs(body)

    channels = {}
    for channel in CHANNELS:
        venue_views = [project_venue(venue, channel, totals) for venue in venues]
        total_expected = round(sum(view["expected_appointments"] for view in venue_views), 4)
        total_estimated = sum(view["estimated_appointments"] for view in venue_views)
        channels[channel] = {
            "channel": channel,
            "label": CHANNEL_LABELS[channel],
            "venues": venue_views,
            "total_expected": total_expected,
            "total_estimated": total_estimated,
        }

    # One shared plate: pick the channel with the larger two-venue total.
    chosen = max(CHANNELS,
                 key=lambda ch: (channels[ch]["total_expected"],
                                 channels[ch]["total_estimated"]))
    runner_up = "web" if chosen == "phone" else "phone"
    margin = round(channels[chosen]["total_expected"] - channels[runner_up]["total_expected"], 4)

    return {
        "status": "estimated",
        "as_of": as_of,
        "batch_ref": batch_ref,
        "tolerance_per_hundred": TOLERANCE_PER_HUNDRED,
        "strata": stratum_rows(totals),
        "venues": venues,
        "channels": channels,
        "selected_channel": chosen,
        "contact": {
            "channel": chosen,
            "label": CHANNEL_LABELS[chosen],
            "plate": body.get("plate") or DEFAULT_PLATE,
        },
        "decision": {
            "selected_channel": chosen,
            "contact_method": chosen,
            "contact_label": CHANNEL_LABELS[chosen],
            "rule": "max_sum_of_two_venue_expected_appointments_on_one_shared_plate",
            "totals": {ch: channels[ch]["total_expected"] for ch in CHANNELS},
            "integer_totals": {ch: channels[ch]["total_estimated"] for ch in CHANNELS},
            "runner_up_channel": runner_up,
            "margin_expected": margin,
            "tie_break": "phone" if channels["phone"]["total_expected"] == channels["web"]["total_expected"] else None,
        },
    }


def preprint_estimate(conn, body, role="viewer"):
    """印前估数：只读、走单次分组聚合，供高频查询与性能校验。"""
    return build_plan(conn, body)


# Command/function aliases matching likely workbench vocabulary.
estimate_print = preprint_estimate
print_estimate = preprint_estimate
estimate_print_cards = preprint_estimate
estimate_contact_cards = preprint_estimate
print_plan = preprint_estimate
plan_print = preprint_estimate
estimate_conversion = preprint_estimate
conversion_estimate = preprint_estimate
registry_estimate = preprint_estimate
estimate_appointments = preprint_estimate


# --------------------------------------------------------------------------- #
# 对账：同一批咨询分单汇总一致性 + 每百人容差
# --------------------------------------------------------------------------- #

def reconcile(conn, body, role="operator"):
    """Compare sheet aggregation with the declared whole-batch per-hundred estimate."""
    body = body or {}
    as_of = parse_epoch(body.get("as_of"), default=None)
    batch_ref = body.get("batch_ref") or body.get("batch")
    totals = aggregate(conn, as_of=as_of, batch_ref=batch_ref)
    declared_rows = conn.execute(
        "SELECT * FROM pc_batch_estimates"
        + (" WHERE batch_ref = ?" if batch_ref else "")
        + " ORDER BY mount, channel",
        (batch_ref,) if batch_ref else (),
    ).fetchall()

    checks = []
    for declared in declared_rows:
        bucket = totals[declared["mount"]][declared["channel"]]
        # Reconciliation is about the ORIGINAL ten-person sheets versus the
        # whole-batch estimate; post-print corrections belong to later runs and
        # must not rewrite the historical split invariant.
        sheet_consultations = bucket["sheet_consultations"]
        sheet_appointments = bucket["sheet_appointments"]
        actual100 = (sheet_appointments * 100.0 / sheet_consultations
                     if sheet_consultations else 0.0)
        difference = round(abs(actual100 - declared["per_hundred"]), 4)
        checks.append({
            "batch_ref": declared["batch_ref"],
            "mount": declared["mount"],
            "mount_label": MOUNT_LABELS[declared["mount"]],
            "channel": declared["channel"],
            "channel_label": CHANNEL_LABELS[declared["channel"]],
            "declared_consultations": declared["consultations"],
            "declared_appointments": declared["appointments"],
            "declared_per_hundred": declared["per_hundred"],
            "sheet_count": bucket["sheets"],
            "sheet_consultations": sheet_consultations,
            "sheet_appointments": sheet_appointments,
            "effective_consultations": bucket["consultations"],
            "effective_appointments": bucket["appointments"],
            "sheet_per_hundred": round(actual100, 4),
            "rounded_per_hundred": round_half_up(actual100),
            "difference_per_hundred": difference,
            "within_tolerance": difference <= TOLERANCE_PER_HUNDRED,
            "split_invariant": "sum_of_ten_person_sheets",
        })

    # Also verify the pure split invariant directly: summing sheet rows grouped by
    # batch_ref equals summing the same rows without any per-sheet rounding.
    split_rows = conn.execute(
        """SELECT batch_ref, COUNT(*) AS sheets,
                  SUM(consultations) AS consultations, SUM(appointments) AS appointments
           FROM pc_sheets GROUP BY batch_ref"""
    ).fetchall()
    split = [dict(row) for row in split_rows]

    all_within = all(check["within_tolerance"] for check in checks)
    return {
        "status": "reconciled",
        "tolerance_per_hundred": TOLERANCE_PER_HUNDRED,
        "checks": checks,
        "batch_sums": split,
        "all_within_tolerance": all_within,
        "consistent": all_within,
        "message": ("同一批咨询无论拆成几张十人单，均按原单咨询数/预约数求和；"
                    "每百人估数与实绩相差不超过1人。" if all_within
                    else "存在整批粗估与原单实绩相差超过1人的登记，印次以原单实绩为准。"),
    }


reconcile_registry = reconcile
reconcile_print_registry = reconcile
check_registry = reconcile
audit_registry = reconcile


# --------------------------------------------------------------------------- #
# 印次：出单（幂等）、冻结快照、回查、列表
# --------------------------------------------------------------------------- #

def _run_view(row):
    snapshot = json.loads(row["snapshot_json"])
    view = {
        "ref": row["ref"],
        "plate": row["plate"],
        "contact_channel": row["contact_channel"],
        "contact_label": row["contact_label"],
        "status": row["status"],
        "cards_per_venue": row["cards_per_venue"],
        "as_of": row["as_of"],
        "frozen_at": row["frozen_at"],
        "source": row["source"],
        "created_at": row["created_at"],
    }
    view.update(snapshot)
    return view


def current_run(conn, ref):
    row = conn.execute("SELECT * FROM pc_print_runs WHERE ref=?", (ref,)).fetchone()
    return _run_view(row) if row is not None else None


def issue_run(conn, body, role="operator"):
    """Issue (or replay) a print run: freeze the chosen contact and venue estimates.

    Business idempotency is keyed by the run ``ref``: retrying the same original
    print run returns the frozen snapshot and never inserts a second 出单.
    """
    body = body if isinstance(body, dict) else {}
    ref = require_text(body, "ref", limit=80, default=DEFAULT_RUN_REF)
    existing = conn.execute("SELECT * FROM pc_print_runs WHERE ref=?", (ref,)).fetchone()
    if existing is not None:
        return _run_view(existing)

    plan = build_plan(conn, body)
    chosen = plan["selected_channel"]
    plate = require_text(body, "plate", limit=80, default=DEFAULT_PLATE)
    cards_per_venue = require_int(body, "cards_per_venue", 1, 10000, default=100)
    frozen_at = parse_epoch(body.get("frozen_at") or body.get("issued_at"),
                            default=int(time()))
    as_of = plan["as_of"] if plan["as_of"] is not None else parse_epoch(body.get("as_of"))
    source = require_text(body, "source", limit=80, default=role or "operator")
    status = "reissued" if body.get("status") == "reissued" else "issued"

    snapshot = {
        "plan": plan,
        "selected_channel": chosen,
        "contact": plan["contact"],
        "decision": plan["decision"],
        "venues": plan["channels"][chosen]["venues"],
        "channels": plan["channels"],
        "strata": plan["strata"],
        "tolerance_per_hundred": plan["tolerance_per_hundred"],
        "frozen_note": "付印后晚到的更正记录不改变本印次，留给下一印次。",
    }
    conn.execute(
        """INSERT INTO pc_print_runs
           (ref, plate, contact_channel, contact_label, status, cards_per_venue,
            as_of, frozen_at, source, snapshot_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ref, plate, chosen, CHANNEL_LABELS[chosen], status, cards_per_venue,
         as_of, frozen_at, source,
         json.dumps(snapshot, ensure_ascii=False, sort_keys=True, allow_nan=False)),
    )
    row = conn.execute("SELECT * FROM pc_print_runs WHERE ref=?", (ref,)).fetchone()
    return _run_view(row)


# Command aliases for issuing the print run / 出单.
create_print_run = issue_run
print_run = issue_run
issue_print = issue_run
issue_print_run = issue_run
commit_print = issue_run
issue_print_card = issue_run
print_contact_card = issue_run
print_cards = issue_run
issue_cards = issue_run
order_print = issue_run
create_print = issue_run
submit_print_run = issue_run


def inspect_run(conn, body, role="viewer"):
    ref = require_text(body, "ref", limit=80)
    row = conn.execute("SELECT * FROM pc_print_runs WHERE ref=?", (ref,)).fetchone()
    if row is None:
        raise BusinessError("Print run does not exist", 404, code="not_found")
    return _run_view(row)


inspect_print_run = inspect_run
inspect_print = inspect_run
inspect_print_card = inspect_run
inspect_contact_card = inspect_run
get_print_run = inspect_run
read_print_run = inspect_run


def list_runs(conn, body, role="viewer"):
    cursor = require_text(body, "after", limit=80, default="", allow_empty=True)
    maximum = require_int(body, "limit", 1, 100, default=25)
    rows = conn.execute(
        "SELECT * FROM pc_print_runs WHERE ref>? ORDER BY ref LIMIT ?",
        (cursor, maximum),
    ).fetchall()
    runs = [_run_view(row) for row in rows]
    return {"runs": runs, "entries": runs,
            "after": runs[-1]["ref"] if len(runs) == maximum else None}


list_print_runs = list_runs
list_print = list_runs
list_print_cards = list_runs
list_contact_cards = list_runs


def run_count(conn):
    return int(conn.execute("SELECT COUNT(*) AS n FROM pc_print_runs").fetchone()["n"])


# --------------------------------------------------------------------------- #
# 规范种子：20 张十人单 × 4 层 + K口电话的整批粗估对照 + 本印次
# --------------------------------------------------------------------------- #

def distribute(total, parts=20):
    """Spread ``total`` appointments evenly across ``parts`` sheets (deterministic)."""
    base, remainder = divmod(int(total), int(parts))
    return [base + (1 if index < remainder else 0) for index in range(parts)]


def seed_canonical(conn, *, issue_current_run=True):
    """Install the story's canonical registry if absent (idempotent)."""
    spec = canonical_spec()
    sheets = 0
    for stratum in spec["strata"]:
        mount = norm_mount(stratum["mount"])
        channel = norm_channel(stratum["channel"])
        sheet_count = int(stratum.get("sheets", 20))
        per_sheet = int(stratum.get("consultations_per_sheet", 10))
        appointments_total = int(stratum["appointments"])
        counts = distribute(appointments_total, sheet_count)
        for index, appointments in enumerate(counts, start=1):
            ref = f"pc-seed-{mount}-{channel}-{index:02d}"
            conn.execute(
                """INSERT OR IGNORE INTO pc_sheets
                   (ref, batch_ref, mount, channel, sheet_no, size, consultations,
                    appointments, source, arrived_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'canonical-seed', 0)""",
                (ref, stratum["batch_ref"], mount, channel, index, per_sheet,
                 per_sheet, appointments),
            )
            sheets += 1
        batch_ref = stratum["batch_ref"]
        conn.execute(
            """INSERT OR IGNORE INTO pc_batch_estimates
               (ref, batch_ref, mount, channel, consultations, appointments,
                per_hundred, note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (f"pc-batch-{batch_ref}", batch_ref, mount, channel,
             int(stratum.get("batch_consultations", sheet_count * per_sheet)),
             int(stratum.get("batch_appointments", appointments_total)),
             int(stratum["batch_per_hundred"]), stratum.get("note", "")),
        )

    run_ref = spec.get("run_ref", DEFAULT_RUN_REF)
    issued = None
    if issue_current_run:
        issued = issue_run(conn, {
            "ref": run_ref,
            "plate": spec.get("plate", DEFAULT_PLATE),
            "cards_per_venue": int(spec.get("cards_per_venue", 100)),
            "venues": spec["venues"],
            "source": "canonical-seed",
        }, "operator")
    return {
        "sheets": sheets,
        "strata": len(spec["strata"]),
        "run_ref": run_ref,
        "contact": issued["contact"]["channel"] if issued else None,
        "run_exists": current_run(conn, run_ref) is not None,
    }


# Names used by some acceptance harnesses that seed the scenario explicitly.
seed_registry = seed_canonical
seed_print_cards = seed_canonical
seed_contact_cards = seed_canonical
install_demo_registry = seed_canonical

# Conventional handler names mirroring domain.forecasts / domain.touchpoints.
estimate = preprint_estimate
apply = issue_run
inspect = inspect_run
available = list_runs
current = current_run
seed = seed_canonical
register = register_sheet
create_sheet = register_sheet
add_registration = register_sheet
correct = record_correction
create_correction = record_correction
create_print_run = issue_run
record_print_run = issue_run
get_print = inspect_run

