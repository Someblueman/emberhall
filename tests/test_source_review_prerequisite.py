"""Source-review admission against a disposable journal and Git rooms."""

import json
from unittest.mock import patch

from house import home, life, mailbox, source_delivery
from house.home_work import contribution, git, room
from house.integrate import integrate
from house.record import Record
from tests.support import HouseCase
from tests.test_project_work import start_data


class SourceReviewPrerequisiteTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", life.CONTROLLER, {"name": "Clock"})
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
            "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Base")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.private = self.record.common / "house-home"
        self.private.mkdir()
        self.rooms = {}
        self.receipts = self.root / "receipts"
        self.receipts.mkdir()
        for name, value in (("house.source_delivery.enabled", True), ("house.staffing.review_slots", 3)):
            activation = patch(name, return_value=value)
            activation.start()
            self.addCleanup(activation.stop)
        self.start("earlier")
        self.earlier = self.finish("earlier")
        self.start("later")

    def start(self, run):
        self.record.append("life", life.CONTROLLER, start_data(run, source_head=self.base))
        self.record.append("arrive", f"resident-{run}", {"name": run})
        self.rooms[run] = room(self.record, self.private, run, self.base)

    def finish(self, run):
        checkout = self.rooms[run]
        (checkout / f"{run}.txt").write_text(f"{run}\n")
        report = contribution(checkout, self.base, self.private / run / "contribution.json", journal_artifacts={})
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        return report["commit"]

    def declare(self, label, **overrides):
        data = {"kind": "source-prerequisite", "run": "later", "prerequisite_run": "earlier",
                "prerequisite_source": self.earlier} | overrides
        key = mailbox.alias_id(label)
        request = {"version": 1, "id": key, "argv": ["life", "--as", "resident-later", "--data", json.dumps(data)]}
        checkout = self.rooms["later"]
        with mailbox.directory(self.receipts) as fd:
            return mailbox.process(self.record, checkout, "resident-later", "later", key, request, fd)

    def queue(self):
        source_delivery.queue_review(self.record, self.private)
        return self.record.read_state()["life"]["requests"]

    def acceptance(self, run, commit, **overrides):
        path = self.private / run / "integration.json"
        receipt = {"run": run, "actor": "alice", "status": "integrated", "contribution": commit,
                   "candidate_head": commit, "test_exit": 0} | overrides
        path.write_text(json.dumps(receipt))

    def put_on_main(self, run, commit):
        checkout = self.rooms[run]
        git(self.repo, "fetch", "--quiet", str(checkout), commit)
        git(self.repo, "merge", "--ff-only", commit)

    def test_mailbox_checks_exact_identity_and_records_one_prerequisite(self):
        self.assertIn("this mailbox", self.declare("other-run", run="earlier")["error"])
        self.assertIn("stopped run", self.declare("live-source", prerequisite_run="later")["error"])
        self.assertIn("differs", self.declare("bad-hash", prerequisite_source=self.base)["error"])
        receipt = self.declare("right-hash")
        self.assertTrue(receipt["ok"], receipt)
        self.assertEqual(receipt, self.declare("right-hash"))
        self.assertIn("already has", self.declare("second-declaration")["error"])

    def test_exact_accepted_source_releases_review_after_cold_restart(self):
        self.assertTrue(self.declare("pin")["ok"])
        self.finish("later")
        self.start("unrelated")
        unrelated = self.finish("unrelated")
        requests = self.queue()
        self.assertIn("source-review-unrelated", requests)
        self.assertIn("source-review-earlier", requests)
        self.assertNotIn("source-review-later", requests)
        with self.assertRaisesRegex(ValueError, "exact earlier change"):
            integrate(self.record, "later", "alice", publish=True)

        def held():
            state = self.record.read_state()
            return source_delivery.source_prerequisite_pending(self.record, state, "later")

        self.acceptance("unrelated", unrelated)
        self.assertTrue(held())
        self.acceptance("earlier", self.earlier, status="tests-failed", test_exit=1)
        self.assertTrue(held())
        self.acceptance("earlier", self.earlier, contribution=unrelated)
        self.assertTrue(held())
        self.acceptance("earlier", self.earlier)
        self.assertTrue(held())
        self.put_on_main("earlier", self.earlier)
        self.acceptance("earlier", self.earlier, actor="resident-earlier")
        self.assertTrue(held())

        self.record = Record(self.repo)
        self.assertTrue(held())
        self.acceptance("earlier", self.earlier)
        self.assertFalse(held())
        with (patch("house.providers.review_queue_changed", return_value=True),
              patch.object(source_delivery, "STALE_REVIEW_SECONDS", 0)):
            self.assertIn("source-review-later", self.queue())

    def test_explicit_pending_request_waits_without_delaying_another_request(self):
        self.assertTrue(self.declare("pin")["ok"])
        self.finish("later")
        self.record.append("life", "alice", {"kind": "help", "request": "manual-later",
            "review_run": "later", "reason": "Review a stopped copy"})
        self.queue()
        state = self.record.read_state()
        at = state["at"]
        deferred = source_delivery.deferred_reviews(self.record, state, at)
        self.assertIn("manual-later", deferred)
        demand = home.review_demand(state, life.workload(state, at), self.private, False, deferred)
        self.assertNotIn("manual-later", demand["pending_help"])
        self.assertIn("source-review-earlier", demand["pending_help"])
