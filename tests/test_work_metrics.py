"""Observed mailbox timing and immutable finishes are separate from native exits."""
import json
import os
import time

from house import mailbox, work_metrics
from house.body import export
from house.life import CONTROLLER
from tests.test_mailbox import MailboxCase


def rejection_argv(reason="DO-NOT-EXPORT-REASON", target="DO-NOT-EXPORT-TARGET"):
    return ["integrate", target, "--reject", reason]


class WorkMetricsTests(MailboxCase):
    def test_real_mailbox_timing_includes_queue_delay_and_retry_is_stable(self):
        self.arrive()
        key = self.raw(["status"])
        request = self.requests / (key + ".json")
        begin = time.time() - 30
        os.utime(request, (begin, begin))
        mailbox.service(self.record, self.private, self.run)
        path = self.private / self.run / "mailbox" / (key + ".json")
        saved = json.loads(path.read_text())
        self.assertAlmostEqual(saved["queued_at"], begin, places=4)
        self.assertGreaterEqual(saved["response_ready_at"] - saved["queued_at"], 30)
        # Same command and stable receipt must retain its original timing.
        self.raw(["status"], key=key)
        mailbox.service(self.record, self.private, self.run)
        self.assertEqual(json.loads(path.read_text()), saved)
        report = work_metrics.waiting(self.private, self.run, begin, time.time())
        self.assertGreaterEqual(report["mailbox_seconds"], 30)
        self.assertEqual(report["voluntary_seconds"], 0)
        self.assertEqual(report["unmeasured_requests"], 0)

    def test_overlaps_old_and_pending_receipts_and_clipping(self):
        directory = self.private / self.run / "mailbox"
        directory.mkdir(parents=True, exist_ok=True)
        samples = [
            {"queued_at": 5, "response_ready_at": 25, "response": {}, "request": {"argv": ["read"]}},
            {"queued_at": 20, "response_ready_at": 40, "response": {}, "request": {"argv": ["wait"]}},
            {"first_seen": 12, "response": {}},
            {"queued_at": 22},
        ]
        for index, item in enumerate(samples):
            (directory / (str(index).zfill(64) + ".json")).write_text(json.dumps(item))
        report = work_metrics.waiting(self.private, self.run, 10, 30)
        self.assertEqual(report, {"run": self.run, "mailbox_seconds": 20, "voluntary_seconds": 10,
                                  "measured_requests": 2, "unmeasured_requests": 2,
                                  "rejection_seconds": 0, "rejection_successful_requests": 0,
                                  "rejection_failed_requests": 0, "rejection_unfinished_requests": 0,
                                  "rejection_unmeasured_requests": 0})
        self.assertEqual(work_metrics.seconds([(1, 9), (2, 3), (7, 10)]), 9)

    def test_rejection_selector_needs_flag_only(self):
        self.assertTrue(work_metrics.is_rejection(rejection_argv()))
        self.assertTrue(work_metrics.is_rejection(rejection_argv()[:2] + ["--reject=plain"]))
        self.assertFalse(work_metrics.is_rejection(["integrate", "target", "--publish"]))
        self.assertFalse(work_metrics.is_rejection(["integrate", "target", "--reject-extra", "x"]))
        self.assertFalse(work_metrics.is_rejection(["review", "target", "--reject", "x"]))
        self.assertFalse(work_metrics.is_rejection("integrate"))
        self.assertFalse(work_metrics.is_rejection([]))

    def test_rejection_aggregate_splits_outcomes_without_leaking_args(self):
        directory = self.private / self.run / "mailbox"
        directory.mkdir(parents=True, exist_ok=True)
        samples = [
            # Successful rejection reply, waited 10..20.
            {"queued_at": 10, "response_ready_at": 20,
             "response": {"ok": True, "result": {"status": "rejected"}},
             "request": {"argv": rejection_argv()}},
            # Errored rejection reply, waited 15..25 (union 10..25 = 15).
            {"queued_at": 15, "response_ready_at": 25,
             "response": {"ok": False, "error": "DO-NOT-EXPORT-ERROR"},
             "request": {"argv": rejection_argv(reason="OTHER-SECRET", target="OTHER-TARGET")}},
            # Queued but never answered: unfinished.
            {"queued_at": 30, "first_seen": 30, "request": {"argv": rejection_argv()}},
            # Answered without usable timestamps: unmeasurable.
            {"queued_at": None, "response": {"ok": True},
             "request": {"argv": rejection_argv()}},
            # Ordinary measured request, not a rejection.
            {"queued_at": 10, "response_ready_at": 12, "response": {"ok": True},
             "request": {"argv": ["read"]}},
        ]
        for index, item in enumerate(samples):
            (directory / (str(index).zfill(64) + ".json")).write_text(json.dumps(item))
        report = work_metrics.waiting(self.private, self.run, 0, 100)
        self.assertEqual(report["rejection_seconds"], 15)
        self.assertEqual(report["rejection_successful_requests"], 1)
        self.assertEqual(report["rejection_failed_requests"], 1)
        self.assertEqual(report["rejection_unfinished_requests"], 1)
        self.assertEqual(report["rejection_unmeasured_requests"], 1)
        self.assertEqual(report["measured_requests"], 3)
        self.assertEqual(report["unmeasured_requests"], 2)
        blob = json.dumps(report)
        for secret in ("DO-NOT-EXPORT-REASON", "DO-NOT-EXPORT-TARGET",
                       "DO-NOT-EXPORT-ERROR", "OTHER-SECRET", "OTHER-TARGET"):
            self.assertNotIn(secret, blob)

    def test_public_finish_survives_native_failure_without_future_leak_or_log_text(self):
        self.arrive()
        assignment = {"run": self.run, "lane": "work", "reason": "requested-provider",
                      "requested_agent": "codex", "secret": "DO-NOT-EXPORT"}
        self.record.append("say", self.resident, {"text": work_metrics.ASSIGNMENT_PREFIX + json.dumps(assignment)})
        before = export(self.record)["frames"][-1]
        self.assertNotIn("assignment", before["runs"][0])
        self.record.append("say", CONTROLLER, {"text": work_metrics.ASSIGNMENT_PREFIX + json.dumps(assignment)})
        self.call("task", "work", "--as", self.resident, "--title", "Deliver", "--description", "One artifact")
        self.call("claim", "work", "--as", self.resident, "--expect", "0", "--token", "token", "--seconds", "60")
        (self.workspace / "done.txt").write_text("useful draft")
        self.call("finish", "work", "--as", self.resident, "--token", "token", "--result", "Draft",
                  "--artifact", "done.txt")
        item = self.record.read()[0]["life"]["runs"][self.run]
        work_metrics.observe_wait(self.record, self.private, self.run, item, time.time() - item["started_at"])
        receipt = self.record.read()[2]
        work_metrics.observe_wait(self.record, self.private, self.run, item, 999)
        self.assertEqual(self.record.read()[2], receipt)
        self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": self.run,
            "outcome": "failed", "exit_code": 1, "usage": {}, "elapsed_seconds": 60})
        history = export(self.record)
        run = history["frames"][-1]["runs"][0]
        self.assertEqual(run["outcome"], "failed")
        self.assertEqual([x["task"] for x in run["finished_tasks"]], ["work"])
        self.assertGreater(run["waiting"]["measured_requests"], 0)
        self.assertEqual(run["assignment"]["reason"], "requested-provider")
        self.assertEqual(before["runs"][0]["finished_tasks"], [])
        self.assertEqual(history["frames"][before["seq"] - 1], before)
        self.assertNotIn("DO-NOT-EXPORT", json.dumps(history))

    def test_public_observation_accepts_old_and_new_shapes(self):
        runs = {self.run: {}}
        old = {"run": self.run, "mailbox_seconds": 2, "voluntary_seconds": 0,
               "measured_requests": 1, "unmeasured_requests": 0}
        work_metrics.public_observation(
            {"op": "say", "actor": CONTROLLER,
             "data": {"text": work_metrics.WAIT_PREFIX + json.dumps(old)}}, runs)
        self.assertEqual(runs[self.run]["waiting"]["rejection_seconds"], 0)
        big = dict(old, rejection_seconds=99, rejection_successful_requests=1,
                   rejection_failed_requests=0, rejection_unfinished_requests=0,
                   rejection_unmeasured_requests=0)
        work_metrics.public_observation(
            {"op": "say", "actor": CONTROLLER,
             "data": {"text": work_metrics.WAIT_PREFIX + json.dumps(big)}}, runs)
        self.assertEqual(runs[self.run]["waiting"]["rejection_seconds"], 0)

    def test_rejection_aggregate_matches_between_live_and_archive(self):
        import shutil
        from house import mailbox_archive

        directory = self.private / self.run / "mailbox"
        directory.mkdir(parents=True, exist_ok=True)
        samples = [
            {"queued_at": 10, "response_ready_at": 20,
             "response": {"ok": True, "result": {"status": "rejected"}},
             "request": {"argv": rejection_argv()}},
            {"queued_at": 30, "first_seen": 30,
             "request": {"argv": rejection_argv(reason="ARCHIVE-SECRET")}},
        ]
        for index, item in enumerate(samples):
            (directory / (str(index).zfill(64) + ".json")).write_text(json.dumps(item))
        live = work_metrics.waiting(self.private, self.run, 0, 100)
        self.assertEqual(live["rejection_successful_requests"], 1)
        self.assertEqual(live["rejection_unfinished_requests"], 1)
        run_dir = self.private / self.run
        mailbox_archive.migrate_closed_run(run_dir)
        shutil.rmtree(run_dir / "mailbox")
        archived = work_metrics.waiting(self.private, self.run, 0, 100)
        self.assertEqual(archived, live)
        self.assertNotIn("ARCHIVE-SECRET", json.dumps(archived))

    def test_waiting_and_lookup_read_verified_archive_after_originals_removed(self):
        import shutil
        from house import mailbox_archive

        self.arrive()
        begin = time.time() - 10
        read_key = self.raw(["status"])
        alias = "work-metrics-archive-say-1"
        alias_key = mailbox.alias_id(alias)
        self.raw(["say", "--as", self.resident, "archive check", "--request", alias], key=alias_key)
        mailbox.service(self.record, self.private, self.run)
        end = time.time() + 1

        live_waiting = work_metrics.waiting(self.private, self.run, begin, end)
        live_read = mailbox.lookup_receipt(self.private, self.run, read_key)
        live_alias = mailbox.lookup_receipt(self.private, self.run, alias)
        self.assertGreaterEqual(live_waiting["measured_requests"], 2)
        self.assertEqual(
            mailbox.lookup_receipt(self.private, self.run, f"mailbox-{self.run}-{alias_key}"),
            live_alias,
        )

        run_dir = self.private / self.run
        mailbox_archive.migrate_closed_run(run_dir)
        shutil.rmtree(run_dir / "mailbox")

        self.assertEqual(work_metrics.waiting(self.private, self.run, begin, end), live_waiting)
        self.assertEqual(mailbox.lookup_receipt(self.private, self.run, read_key), live_read)
        self.assertEqual(mailbox.lookup_receipt(self.private, self.run, alias), live_alias)
        self.assertEqual(
            mailbox.lookup_receipt(self.private, self.run, f"mailbox-{self.run}-{alias_key}"),
            live_alias,
        )
        with self.assertRaises(FileNotFoundError):
            mailbox.lookup_receipt(self.private, self.run, format(999, "064x"))

        archive_path = run_dir / mailbox_archive.ARCHIVE_DIR_NAME / mailbox_archive.ARCHIVE_NAME
        raw = bytearray(archive_path.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive_path.write_bytes(bytes(raw))
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            work_metrics.waiting(self.private, self.run, begin, end)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox.lookup_receipt(self.private, self.run, read_key)
