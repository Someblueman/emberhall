import json
from unittest.mock import patch

from house.life import CONTROLLER
from house.record import Record
from scripts.review_queue_live_comparison import journal_runs
from scripts.review_queue_run_depth import run_start_depths
from tests.support import HouseCase
from tests.test_explorer_dispatch_home import configure
from tests.test_project_work import start_data
from tests.test_source_review import SourceReviewTests


class ReviewQueueRunDepthTests(HouseCase):
    def test_pickup_cohort_joins_earlier_start_and_observes_real_queue_transitions(self):
        fixture = configure(self, SourceReviewTests)
        record = self.record
        start = fixture.prior.start_data

        def life(kind, **data):
            return record.append("life", CONTROLLER, {"kind": kind, **data})

        def finish(run):
            return life("run-finish", run=run, outcome="success", exit_code=0,
                        usage={}, elapsed_seconds=1)

        now = record.read_state()["at"] + 1
        with patch("house.record.time.time", return_value=now):
            record.append("life", CONTROLLER, start("source"))
            finish("source")
            life("help", request="private-review", review_run="source", reason="Private reason")
            life("help", request="other-help", reason="Ordinary help")
            record.append("life", CONTROLLER, start("pending"))
            for prefix, row in (
                ("house-assignment-v1 ", {"run": "pending", "lane": "work"}),
                ("house-mailbox-time-v1 ", {"run": "pending", "measured_requests": 1,
                                             "mailbox_seconds": 3, "voluntary_seconds": 0,
                                             "unmeasured_requests": 0}),
            ):
                record.append("say", CONTROLLER, {"text": prefix + json.dumps(row)})
            earlier_finish = finish("pending")["sequence"]
            record.append("life", CONTROLLER, start("reviewer", mode="review", help_request="private-review",
                                                      review_lease_seconds=60))
            record.append("arrive", "resident-reviewer", {"name": "Reviewer"})
            record.append("life", CONTROLLER, start("assigned"))
            finish("assigned")
            life("review-decided", run="reviewer", reviewer="resident-reviewer", target="source",
                 outcome="rejected")
            last_start = record.append("life", CONTROLLER, start("closed"))
            finish("closed")

        page, _ = record.read_page(CONTROLLER, tail=True, limit=20)
        cohort, _ = journal_runs([page], (earlier_finish, earlier_finish))
        reopened = Record(self.repo, checkpoint_dir=None)
        self.assertEqual({"pending": 3}, cohort)
        self.assertEqual({"pending": 1}, run_start_depths(reopened, cohort)["depths"])
        result = run_start_depths(reopened, ("source", "pending", "assigned", "closed"))
        self.assertEqual({
            "verified_head": last_start["head"],
            "verified_through": last_start["sequence"],
            "depths": {"source": 0, "pending": 1, "assigned": 1, "closed": 0},
        }, result)

    def test_zero_for_first_life_event_and_failure_for_missing_start(self):
        self.record.append("arrive", CONTROLLER, {"name": "Supervisor"})
        self.record.append("life", CONTROLLER, start_data("first"))
        self.assertEqual({"first": 0}, run_start_depths(self.record, ["first"])["depths"])
        with self.assertRaisesRegex(ValueError, "missing verified run-start for 1"):
            run_start_depths(self.record, ["first", "missing"])
        with self.assertRaisesRegex(ValueError, "repeated run ID"):
            run_start_depths(self.record, ["first", "first"])
