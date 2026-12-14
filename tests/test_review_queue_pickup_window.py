import json
from pathlib import Path
from unittest.mock import patch

from house import mailbox, mailbox_archive
from house.life import CONTROLLER
from house.record import Record
from scripts.review_queue_live_comparison import ASSIGNMENT, WAIT, pickup_samples
from scripts.review_queue_pickup_window import export_pickup_window
from tests.support import HouseCase
from tests.test_explorer_dispatch_home import configure
from tests.test_source_review import SourceReviewTests


class ReviewQueuePickupWindowTests(HouseCase):
    def setUp(self):
        super().setUp()
        fixture = configure(self, SourceReviewTests)
        self.start_data = fixture.prior.start_data
        self.private = Path(self.repo) / "private-archive-fixture"
        self.clock = self.record.read_state()["at"] + 1
        clock = patch("house.record.time.time", side_effect=lambda: self.clock)
        clock.start()
        self.addCleanup(clock.stop)

    def life(self, kind, **data):
        return self.record.append("life", CONTROLLER, {"kind": kind, **data})

    def report(self, prefix, run, **values):
        text = prefix + json.dumps({"run": run, **values})
        return self.record.append("say", CONTROLLER, {"text": text})

    def start(self, run, lane, **extra):
        self.record.append("life", CONTROLLER, self.start_data(run, **extra))
        if lane:
            self.report(ASSIGNMENT, run, lane=lane)
        return self.clock

    def finish(self, run, *, report=True):
        self.clock += 12
        if report:
            self.report(WAIT, run, measured_requests=1, unmeasured_requests=0,
                        mailbox_seconds=8, voluntary_seconds=0)
        return self.life("run-finish", run=run, outcome="success", exit_code=0,
                         usage={}, elapsed_seconds=12)

    def write_receipt(self, run, start, *, delay=3):
        run_dir = self.private / run
        receipts = run_dir / "mailbox"
        receipts.mkdir(parents=True)
        key = "e" * 64
        argv = ["status"]
        signature = mailbox.fingerprint(argv)
        raw = {"sha256": signature, "request": {"version": 1, "id": key, "argv": argv},
               "queued_at": start + 1, "first_seen": start + 1 + delay,
               "response_ready_at": start + 11,
               "response": {"id": key, "sha256": signature, "ok": True}}
        (receipts / f"{key}.json").write_text(json.dumps(raw))
        return run_dir

    def pack(self, run, start, *, delay=3):
        run_dir = self.write_receipt(run, start, delay=delay)
        archive = mailbox_archive.archive_dir_for(run_dir)
        mailbox_archive.pack_closed_run(run_dir, archive)
        return archive

    def export(self, first, last):
        reopened = Record(self.repo, checkpoint_dir=None)
        return export_pickup_window(reopened, self.private, (first, last))

    def test_join_uses_earlier_start_depth_and_excludes_review(self):
        source, work, reviewer, later = (value * 32 for value in "abcd")
        self.start(source, "work")
        self.finish(source)
        self.life("help", request="source-review", review_run=source, reason="Inspect source")
        started = self.start(work, "work")
        self.write_receipt(work, started)
        self.start(reviewer, "review", mode="review", help_request="source-review", review_lease_seconds=60)
        first = self.finish(work)["sequence"]
        self.record.append("arrive", "resident-" + reviewer, {"name": "Reviewer"})
        self.life("review-decided", run=reviewer, reviewer="resident-" + reviewer, target=source,
                  outcome="rejected")
        self.finish(reviewer)
        self.pack(later, self.start(later, "work"), delay=5)
        last = self.finish(later)
        self.life("help", request="after-window", reason="Outside the measurement")

        result = self.export(first, last["sequence"])
        self.assertEqual(last["head"], result["verified_head"])
        self.assertEqual(3, result["journal"]["finished_runs"])
        self.assertEqual(2, result["journal"]["non_review_runs"])
        self.assertTrue(result["pickup_complete"])
        self.assertEqual({}, result["missing_pickup"])
        self.assertEqual({1: [(3, 8)], 0: [(5, 8)]}, pickup_samples(result, {work: 8, later: 8}))

    def test_absent_corrupt_and_unclassified_runs_leave_evidence_incomplete(self):
        absent, corrupt, unknown, unmeasured = (value * 32 for value in "abcd")
        self.start(absent, "work")
        first = self.finish(absent)["sequence"]
        archive = self.pack(corrupt, self.start(corrupt, "explore"))
        packed = archive / mailbox_archive.ARCHIVE_NAME
        packed.write_bytes(packed.read_bytes() + b"tampered")
        self.finish(corrupt)
        self.start(unknown, None)
        self.finish(unknown)
        self.start(unmeasured, "work")
        last = self.finish(unmeasured, report=False)["sequence"]

        result = self.export(first, last)
        self.assertFalse(result["pickup_complete"])
        self.assertEqual({}, result["pickup"])
        self.assertEqual({absent: "no first-service observations",
                          corrupt: "unusable pickup receipts or clocks"}, result["missing_pickup"])
        self.assertEqual(1, result["journal"]["unknown_lane_runs"])
        self.assertEqual(3, result["journal"]["non_review_runs"])
        self.assertEqual(2, result["journal"]["mailbox_runs"])

    def test_empty_or_unverified_window(self):
        through = self.record.read_state()["sequence"]
        self.assertFalse(self.export(through, through)["pickup_complete"])
        with self.assertRaisesRegex(ValueError, "does not cover"):
            self.export(through, through + 1)
