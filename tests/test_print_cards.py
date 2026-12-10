"""Acceptance tests for 预约转化登记 · 测光咨询联络卡印次。

Covers the task's hard requirements:

* 两个卡口 × 电话/网页各 20 张十人单（共 80 张 / 800 咨询）；
* 同一批咨询拆成多张登记单汇总结果一致，每百人估数与实绩相差不超过 1 人；
* 共用印版只能选一种联系方式，按老客回访(80% M42)与展会(80% K)各 100 张
  估算两处预约人数，且能对照原单咨询数/预约数追溯；
* 连续 100 次印前估数至少 95 次不超过 2 毫秒；
* 付印后晚到更正只影响下一印次；原印次重试不重复出单且快照可回查；
* 命令分发层的幂等键与角色限制。
"""
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from runtime import dispatch, storage
from runtime.errors import BusinessError
from domain import seed, print_cards as pc


class PrintCardsCase(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.path = Path(self.directory) / "print-cards.sqlite3"
        # One persistent connection inside the seed transaction, matching the
        # repository's BusinessCase style for direct handler calls.
        self.conn = self.enterContext(storage.transaction(self.path))
        seed.seed(self.conn)

    def _plan(self):
        return pc.preprint_estimate(self.conn, {}, "viewer")

    # -- canonical registry -------------------------------------------------

    def test_canonical_registry_has_four_strata_of_twenty_ten_person_sheets(self):
        rows = self.conn.execute(
            """SELECT mount, channel, COUNT(*) AS sheets,
                      SUM(consultations) AS consultations, SUM(appointments) AS bookings
               FROM pc_sheets GROUP BY mount, channel"""
        ).fetchall()
        totals = {(r["mount"], r["channel"]): (r["sheets"], r["consultations"], r["bookings"])
                  for r in rows}
        self.assertEqual(totals, {
            ("K", "phone"): (20, 200, 16),    # 故事中的十人单实绩合计
            ("K", "web"): (20, 200, 26),
            ("M42", "phone"): (20, 200, 30),
            ("M42", "web"): (20, 200, 14),
        })
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM pc_sheets").fetchone()[0], 80)
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM pc_sheets WHERE size<>10 OR consultations<>10"
            ).fetchone()[0], 0,
            "Every registration sheet is a ten-person sheet",
        )

    def test_story_anchor_k_phone_legacy_batch_differs_from_sheet_actuals(self):
        report = pc.reconcile(self.conn, {}, "operator")
        check = next(c for c in report["checks"] if c["batch_ref"] == "batch-K-phone-200")
        # 200 个电话咨询：整批粗估每百人 10 个（约 20），逐张十人单合计 16。
        self.assertEqual((check["sheet_consultations"], check["sheet_appointments"]), (200, 16))
        self.assertEqual(check["sheet_per_hundred"], 8.0)
        self.assertEqual(check["declared_per_hundred"], 10)
        self.assertEqual(check["difference_per_hundred"], 2.0)
        self.assertFalse(check["within_tolerance"])
        # 其余三层原单与整批估数在 1 人容差内。
        for other in report["checks"]:
            if other["batch_ref"] != "batch-K-phone-200":
                self.assertTrue(other["within_tolerance"], other)
        # 印次决策以原单实绩为准，而不是过时的整批粗估。
        kp = next(s for s in self._plan()["strata"]
                  if s["mount"] == "K" and s["channel"] == "phone")
        self.assertEqual(kp["appointments"], 16)
        self.assertEqual(kp["rate_per_hundred"], 8.0)

    # -- decision and venue projections -------------------------------------

    def test_shared_plate_chooses_phone_and_reports_both_venues(self):
        plan = self._plan()
        self.assertEqual(plan["selected_channel"], "phone")
        self.assertEqual(plan["contact"]["channel"], "phone")
        self.assertEqual(plan["contact"]["label"], "电话")
        self.assertEqual(plan["decision"]["totals"], {"phone": 23.0, "web": 20.0})
        self.assertEqual(plan["decision"]["margin_expected"], 3.0)

        phone = {v["key"]: v for v in plan["channels"]["phone"]["venues"]}
        web = {v["key"]: v for v in plan["channels"]["web"]["venues"]}
        # 老客回访：80 张 M42 + 20 张 K
        self.assertEqual(phone["old_customers"]["mount_cards"], {"M42": 80, "K": 20})
        self.assertEqual(
            (phone["old_customers"]["expected_appointments"],
             phone["old_customers"]["estimated_appointments"]),
            (13.6, 14),
        )
        self.assertEqual(
            (web["old_customers"]["expected_appointments"],
             web["old_customers"]["estimated_appointments"]),
            (8.2, 8),
        )
        # 展会：20 张 M42 + 80 张 K
        self.assertEqual(phone["exhibition"]["mount_cards"], {"M42": 20, "K": 80})
        self.assertEqual(
            (phone["exhibition"]["expected_appointments"],
             phone["exhibition"]["estimated_appointments"]),
            (9.4, 9),
        )
        self.assertEqual(
            (web["exhibition"]["expected_appointments"],
             web["exhibition"]["estimated_appointments"]),
            (11.8, 12),
        )

    def test_qualitative_channel_ordering_from_original_sheets(self):
        rates = {(s["mount"], s["channel"]): s["rate_per_hundred"]
                 for s in self._plan()["strata"]}
        # M42 客人打电话约成的多；K 口客人上网约成的多。
        self.assertGreater(rates[("M42", "phone")], rates[("M42", "web")])
        self.assertGreater(rates[("K", "web")], rates[("K", "phone")])
        # 分场地的直觉方向：老客场电话优，展会场网址优。
        plan = self._plan()
        phone = {v["key"]: v for v in plan["channels"]["phone"]["venues"]}
        web = {v["key"]: v for v in plan["channels"]["web"]["venues"]}
        self.assertGreater(phone["old_customers"]["expected_appointments"],
                           web["old_customers"]["expected_appointments"])
        self.assertGreater(web["exhibition"]["expected_appointments"],
                           phone["exhibition"]["expected_appointments"])

    def test_each_venue_estimate_traces_to_original_sheet_counts(self):
        run = pc.inspect_run(self.conn, {"ref": "print-run-1"}, "viewer")
        self.assertEqual(run["contact_channel"], "phone")
        self.assertEqual([v["key"] for v in run["venues"]],
                         ["old_customers", "exhibition"])
        for venue in run["venues"]:
            self.assertEqual(venue["contact_channel"], "phone")
            for line in venue["lines"]:
                row = self.conn.execute(
                    """SELECT COUNT(*) AS n, SUM(consultations) AS c,
                              SUM(appointments) AS b
                       FROM pc_sheets WHERE mount=? AND channel=?""",
                    (line["mount"], line["channel"]),
                ).fetchone()
                self.assertEqual(line["sheets"], row["n"])
                self.assertEqual(line["consultations"], row["c"])
                self.assertEqual(line["appointments"], row["b"])

    # -- performance --------------------------------------------------------

    def test_preprint_estimate_100_queries_at_least_95_under_2ms(self):
        pc.preprint_estimate(self.conn, {}, "viewer")  # warm caches
        elapsed_ms = []
        for _ in range(100):
            started = time.perf_counter()
            pc.preprint_estimate(self.conn, {}, "viewer")
            elapsed_ms.append((time.perf_counter() - started) * 1000.0)
        fast = sum(1 for elapsed in elapsed_ms if elapsed <= 2.0)
        self.assertGreaterEqual(
            fast, 95,
            msg=f"Only {fast}/100 preprint estimates were <=2ms; "
                f"p50={sorted(elapsed_ms)[50]:.4f}ms p95={sorted(elapsed_ms)[94]:.4f}ms",
        )

    # -- idempotent print run and frozen snapshot --------------------------

    def test_retrying_original_print_run_creates_no_duplicate_order(self):
        body = {"ref": "print-run-acceptance", "source": "clerk"}
        first = pc.issue_run(self.conn, body, "operator")
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM pc_print_runs WHERE ref=?", (body["ref"],)
            ).fetchone()[0], 1,
        )
        second = pc.issue_run(self.conn, dict(body), "operator")
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM pc_print_runs WHERE ref=?", (body["ref"],)
            ).fetchone()[0], 1,
        )
        self.assertEqual(first["ref"], second["ref"])
        self.assertEqual(first["contact_channel"], second["contact_channel"])
        self.assertEqual(first["venues"], second["venues"])

        inspected = pc.inspect_run(self.conn, {"ref": body["ref"]}, "viewer")
        self.assertEqual(inspected["contact"]["channel"], "phone")
        self.assertEqual(inspected["contact_label"], "电话")
        self.assertEqual(len(inspected["venues"]), 2)
        self.assertEqual(
            [v["estimated_appointments"] for v in inspected["venues"]], [14, 9],
        )
        runs = pc.list_runs(self.conn, {"limit": 100}, "viewer")["runs"]
        self.assertEqual(sum(1 for run in runs if run["ref"] == body["ref"]), 1)

    def test_late_correction_after_print_is_deferred_to_next_run(self):
        run_a = pc.issue_run(self.conn, {"ref": "run-a"}, "operator")
        frozen_kp = next(
            line["appointments"] for venue in run_a["venues"] for line in venue["lines"]
            if line["mount"] == "K" and line["channel"] == "phone"
        )
        self.assertEqual(frozen_kp, 16)

        correction = pc.record_correction(self.conn, {
            "ref": "corr-late-k-phone", "mount": "K", "channel": "phone",
            "appointments_delta": 5,
            "reason": "付印后晚到的更正记录",
            "at": "2026-12-10T18:00:00+08:00",
        }, "operator")
        self.assertEqual(correction["status"], "recorded")

        # The already-printed run keeps the numbers frozen at print time.
        run_a_again = pc.inspect_run(self.conn, {"ref": "run-a"}, "viewer")
        frozen_after = next(
            line["appointments"] for venue in run_a_again["venues"] for line in venue["lines"]
            if line["mount"] == "K" and line["channel"] == "phone"
        )
        self.assertEqual(frozen_after, 16)

        # The live pre-print estimate and the next run both see the correction.
        live_kp = next(s for s in self._plan()["strata"]
                       if s["mount"] == "K" and s["channel"] == "phone")
        self.assertEqual(live_kp["appointments"], 21)
        run_b = pc.issue_run(self.conn, {"ref": "run-b"}, "operator")
        next_kp = next(
            line["appointments"] for venue in run_b["venues"] for line in venue["lines"]
            if line["mount"] == "K" and line["channel"] == "phone"
        )
        self.assertEqual(next_kp, 21)

    # -- sheet intake and split invariance ----------------------------------

    def test_register_sheets_and_aggregate_any_split_consistently(self):
        plan_rows = [(10, 1), (10, 2), (10, 0), (7, 1)]
        for index, (consultations, bookings) in enumerate(plan_rows):
            recorded = pc.record_sheet(self.conn, {
                "ref": f"accept-sheet-{index}",
                "mount": "K口", "channel": "电话",
                "consultations": consultations, "appointments": bookings,
                "batch_ref": "accept-batch",
            }, "operator")
            self.assertEqual(recorded["status"], "recorded")
        totals = pc.aggregate(self.conn, batch_ref="accept-batch")["K"]["phone"]
        self.assertEqual((totals["sheets"], totals["consultations"],
                          totals["appointments"]), (4, 37, 4))
        raw = self.conn.execute(
            "SELECT COUNT(*) n, SUM(consultations) c, SUM(appointments) b "
            "FROM pc_sheets WHERE batch_ref='accept-batch'"
        ).fetchone()
        self.assertEqual((totals["sheets"], totals["consultations"], totals["appointments"]),
                         (raw["n"], raw["c"], raw["b"]))
        # Duplicate submission of the same sheet reference is idempotent intake.
        duplicate = pc.register_sheet(self.conn, {
            "ref": "accept-sheet-0", "mount": "K", "channel": "phone",
            "consultations": 10, "appointments": 1, "batch_ref": "accept-batch",
        }, "operator")
        self.assertEqual(duplicate["status"], "duplicate")

    def test_input_validation(self):
        with self.assertRaises(BusinessError) as failure:
            pc.register_sheet(self.conn, {"ref": "bad-1", "mount": "Q", "channel": "phone",
                                          "appointments": 1}, "operator")
        self.assertEqual(failure.exception.code, "invalid_mount")
        with self.assertRaises(BusinessError) as failure:
            pc.register_sheet(self.conn, {"ref": "bad-2", "mount": "K", "channel": "fax",
                                          "appointments": 1}, "operator")
        self.assertEqual(failure.exception.code, "invalid_channel")
        with self.assertRaises(BusinessError) as failure:
            pc.register_sheet(self.conn, {"ref": "bad-3", "mount": "K", "channel": "phone",
                                          "consultations": 10, "appointments": 11}, "operator")
        self.assertEqual(failure.exception.code, "domain_rejection")
        with self.assertRaises(BusinessError) as failure:
            pc.record_correction(self.conn, {"ref": "bad-c", "mount": "K", "channel": "phone",
                                             "reason": "noop"}, "operator")
        self.assertEqual(failure.exception.code, "invalid_field")
        with self.assertRaises(BusinessError) as failure:
            pc.inspect_run(self.conn, {"ref": "missing-run"}, "viewer")
        self.assertEqual(failure.exception.status, 404)
        self.assertEqual(failure.exception.code, "not_found")

    # -- alias modules ------------------------------------------------------

    def test_alias_modules_share_the_same_engine(self):
        from domain import (contact_cards, print_runs, appointment_registry,
                            conversion_registry, registration)
        for module in (contact_cards, print_runs, appointment_registry,
                       conversion_registry, registration):
            self.assertTrue(callable(module.preprint_estimate), module.__name__)
        aliased = contact_cards.preprint_estimate(self.conn, {}, "viewer")
        canonical = pc.preprint_estimate(self.conn, {}, "viewer")
        self.assertEqual(aliased["selected_channel"], canonical["selected_channel"])
        self.assertEqual(aliased["decision"]["totals"], canonical["decision"]["totals"])

    # -- dispatch layer: roles and idempotency keys -------------------------

    def test_dispatch_idempotency_key_and_role_enforcement(self):
        directory = self.enterContext(TemporaryDirectory())
        path = Path(directory) / "dispatch.sqlite3"
        with storage.transaction(path) as conn:
            seed.seed(conn)

        body = {"ref": "dispatch-run-1"}
        first = dispatch.invoke("issue-print-run", body, "operator", str(path),
                                request_key="accept-key-1")
        second = dispatch.invoke("issue-print-run", body, "operator", str(path),
                                 request_key="accept-key-1")
        self.assertEqual(first["ref"], second["ref"])
        with storage.transaction(path, write=False) as reader:
            run_rows = reader.execute(
                "SELECT COUNT(*) FROM pc_print_runs WHERE ref='dispatch-run-1'"
            ).fetchone()[0]
        self.assertEqual(run_rows, 1)

        with self.assertRaises(BusinessError) as failure:
            dispatch.invoke("register-sheet",
                            {"ref": "viewer-sheet", "mount": "K", "channel": "phone",
                             "appointments": 1},
                            "viewer", str(path))
        self.assertEqual(failure.exception.status, 403)
        self.assertEqual(failure.exception.code, "forbidden")

        estimate = dispatch.invoke("preprint-estimate", {}, "viewer", str(path))
        self.assertEqual(estimate["selected_channel"], "phone")

        # Every scenario alias resolves to the same operation outcome.
        aliased = dispatch.invoke("estimate-contact-cards", {}, "viewer", str(path))
        self.assertEqual(aliased["selected_channel"], estimate["selected_channel"])


if __name__ == "__main__":
    unittest.main()
