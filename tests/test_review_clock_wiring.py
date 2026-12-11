"""Deadline behavior the runtime must preserve when using the review clock."""

import unittest

from house.review_clock import ReviewLedger, simulate_trial


class ReviewClockTrialTest(unittest.TestCase):
    def test_each_review_ends_in_exactly_one_terminal_state(self):
        led = simulate_trial()
        for entry in led.all_entries():
            self.assertTrue(entry.terminal)
            decided = entry.state == "decided"
            expired = entry.state == "expired"
            self.assertNotEqual(decided, expired)

    def test_no_silent_undecided_after_sweep_past_all_deadlines(self):
        led = ReviewLedger()
        t = 1_000_000.0
        for run in ("r1", "r2", "r3", "r4"):
            led.assign(run, t, lease_seconds=3600.0)
        led.decide("r1", t + 100.0, "accept")
        led.sweep(t + 10_000.0)
        self.assertEqual(led.measure(t + 10_000.0)["pending"], 0)

    def test_sweep_is_idempotent(self):
        led = ReviewLedger()
        t = 500_000.0
        led.assign("r1", t, lease_seconds=60.0)
        first = led.sweep(t + 120.0)
        self.assertEqual(first, ["r1"])
        self.assertEqual(led.sweep(t + 120.0), [])
        self.assertEqual(led.sweep(t + 999_999.0), [])
        self.assertEqual(led.entry("r1").expired_at, t + 120.0)

    def test_one_decision_rule_after_expiry(self):
        led = ReviewLedger()
        t = 2_000_000.0
        led.assign("r1", t, lease_seconds=60.0)
        led.sweep(t + 61.0)
        with self.assertRaises(ValueError):
            led.decide("r1", t + 62.0, "accept")

    def test_one_decision_rule_after_decision(self):
        led = ReviewLedger()
        t = 3_000_000.0
        led.assign("r1", t, lease_seconds=3600.0)
        led.decide("r1", t + 10.0, "accept")
        with self.assertRaises(ValueError):
            led.decide("r1", t + 20.0, "reject")
        with self.assertRaises(ValueError):
            led.assign("r1", t + 30.0)

    def test_deadline_boundary(self):
        led = ReviewLedger()
        t = 4_000_000.0
        led.assign("early", t, lease_seconds=3600.0)
        led.assign("edge", t, lease_seconds=3600.0)
        led.decide("early", t + 3599.0, "accept")
        self.assertEqual(led.sweep(t + 3600.0), ["edge"])
        self.assertEqual(led.entry("early").state, "decided")
        self.assertEqual(led.entry("edge").state, "expired")

    def test_measure_reports_share_and_median(self):
        led = ReviewLedger()
        t = 5_000_000.0
        led.assign("a", t, lease_seconds=3600.0)
        led.assign("b", t, lease_seconds=3600.0)
        led.assign("c", t, lease_seconds=3600.0)
        led.decide("a", t + 600.0, "accept")
        led.decide("b", t + 1800.0, "accept")
        led.sweep(t + 3600.0)
        m = led.measure(t + 3600.0)
        self.assertEqual(m["total"], 3)
        self.assertEqual(m["decided"], 2)
        self.assertEqual(m["expired"], 1)
        self.assertEqual(m["pending"], 0)
        self.assertEqual(m["share_without_decision"], 0.3333)
        self.assertEqual(m["median_hours_to_decision"], 0.3333)

    def test_builder_wait_accrues_only_for_pending_reviews(self):
        ledger = ReviewLedger()
        ledger.assign("decided", 0.0)
        ledger.assign("expired", 0.0)
        ledger.assign("pending", 3600.0, lease_seconds=7200.0)
        ledger.decide("decided", 600.0, "accept")
        self.assertEqual(ledger.sweep(4500.0), ["expired"])

        # Expiry releases the builder when it is recorded, at 4500 seconds.
        self.assertEqual(ledger.measure(5400.0)["builder_wait_hours"], 1.9167)
        self.assertEqual(ledger.measure(7200.0)["builder_wait_hours"], 2.4167)
        ledger.decide("pending", 7200.0, "reject")
        self.assertEqual(ledger.measure(10800.0)["builder_wait_hours"], 2.4167)

    def test_empty_ledger_has_zero_builder_wait(self):
        self.assertEqual(ReviewLedger().measure(3600.0)["builder_wait_hours"], 0.0)

    def test_earlier_decisions_reduce_total_builder_wait(self):
        totals = []
        for decision_time in (1800.0, 600.0):
            ledger = ReviewLedger()
            ledger.assign("decided", 0.0)
            ledger.assign("expired", 0.0)
            ledger.decide("decided", decision_time, "accept")
            ledger.sweep(3600.0)
            totals.append(ledger.measure(7200.0)["builder_wait_hours"])

        self.assertEqual(totals, [1.5, 1.1667])


class ReviewClockDeadlineTest(unittest.TestCase):
    def test_expiry_wins_at_and_after_deadline_in_both_orders(self):
        for now in (160.0, 161.0):
            for sweep_first in (False, True):
                with self.subTest(now=now, sweep_first=sweep_first):
                    ledger = ReviewLedger()
                    ledger.assign("review", 100.0, lease_seconds=60.0)
                    if sweep_first:
                        self.assertEqual(ledger.sweep(now), ["review"])

                    with self.assertRaisesRegex(ValueError, "already ended as expired"):
                        ledger.decide("review", now, "accept")
                    self.assertEqual(ledger.sweep(now), [])
                    with self.assertRaisesRegex(ValueError, "already ended as expired"):
                        ledger.decide("review", now + 30, "reject")
                    self.assertEqual(ledger.sweep(now + 30), [])

                    entry = ledger.entry("review")
                    self.assertEqual(entry.state, "expired")
                    self.assertEqual(entry.expired_at, now)
                    self.assertIsNone(entry.outcome)
                    self.assertIsNone(entry.decided_at)

    def test_decision_immediately_before_deadline_survives_sweep(self):
        ledger = ReviewLedger()
        ledger.assign("review", 100.0, lease_seconds=60.0)

        self.assertEqual(ledger.sweep(159.999), [])
        ledger.decide("review", 159.999, "accept")
        self.assertEqual(ledger.sweep(160.0), [])

        entry = ledger.entry("review")
        self.assertEqual(entry.state, "decided")
        self.assertEqual(entry.outcome, "accept")
        self.assertEqual(entry.decided_at, 159.999)
        self.assertIsNone(entry.expired_at)
