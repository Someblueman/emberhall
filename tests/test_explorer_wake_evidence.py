import json
import unittest

from house.life import CONTROLLER
from house.work_metrics import ASSIGNMENT_PREFIX, WAIT_PREFIX
from scripts.explorer_wake_evidence import report


def event(sequence, op, actor=CONTROLLER, **data):
    return {"sequence": sequence, "op": op, "actor": actor, "data": data}


def life(sequence, kind, run="run-a", **data):
    return event(sequence, "life", kind=kind, run=run, **data)


def notice(sequence, prefix, run="run-a", actor=CONTROLLER, **data):
    return event(sequence, "say", actor, text=prefix + json.dumps({"run": run, **data}))


def shelf(sequence, kind, round_id="round-a", actor="explorer", **data):
    return event(sequence, "shelf", actor, kind=kind, round=round_id, **data)


def assignment(sequence=11, **data):
    return notice(sequence, ASSIGNMENT_PREFIX, lane="explore", helper=False,
                  reason="balanced", **data)


class ExplorerWakeEvidenceTests(unittest.TestCase):
    def test_joins_wake_round_and_costs_to_original_findings(self):
        events = [
            life(10, "run-start", resident="explorer", agent="codex", model="sol"),
            assignment(prior_finding_sequences=[7, 5]),
            life(12, "run-launched"),
            shelf(13, "explore-start"),
            shelf(14, "explore-publish", ideas=[{}, {}]),
            event(15, "sleep", "explorer", note="Handoff. explorer-source-tally-v1 "
                  "opened=3 repeated=0 unclassifiable=1 searches=unknown failed=0."),
            notice(16, WAIT_PREFIX, measured_requests=8, unmeasured_requests=1,
                   journal_read_replies=3, journal_read_pickups=2, journal_read_result_bytes=1900),
            life(17, "run-finish", outcome="success", elapsed_seconds=42.5,
                 usage={"input_tokens": 500, "output_tokens": 17}),
        ]
        releases = [shelf(5, "explore-release"), shelf(7, "explore-release")]
        (row,) = report([{"events": events}, {"event": releases[1]}, {"events": releases},
                         {"event": events[1]}])
        self.assertEqual(row["findings"], [{"sequence": seq, "status": "matched"} for seq in (7, 5)])
        self.assertEqual(row["round"], {"round": "round-a", "start_sequence": 13,
                                       "close_sequence": 14, "close_kind": "explore-publish",
                                       "published_ideas": 2})
        self.assertEqual(row["source_tally"], {"sequence": 15, "opened": 3, "repeated": 0,
                                              "unclassifiable": 1, "searches": None, "failed": 0})
        self.assertEqual((row["timing_sequence"], row["measured_requests"],
                          row["journal_read_replies"], row["journal_read_result_bytes"]), (16, 8, 3, 1900))
        self.assertEqual(row["journal_read_pickups"], 2)
        self.assertEqual(row["run_input_tokens"], 500)
        self.assertEqual(row["run_output_tokens"], 17)
        self.assertEqual(row["run_elapsed_seconds"], 42.5)
        self.assertIsNone(row["journal_read_tokens"])

    def test_leaves_wrong_run_wrong_actor_and_outside_round_unjoined(self):
        (row,) = report([{"events": [
            shelf(6, "explore-publish"),
            shelf(7, "explore-release"),
            life(10, "run-start", resident="explorer"),
            assignment(prior_finding_sequences=[7, 6, 5]),
            life(12, "run-launched"),
            shelf(13, "explore-start"),
            shelf(14, "explore-release", actor="other"),
            shelf(15, "explore-release", round_id="round-b"),
            notice(16, WAIT_PREFIX, run="run-b", measured_requests=11),
            notice(17, WAIT_PREFIX, actor="not-controller", measured_requests=12),
            life(18, "run-finish"),
            shelf(19, "explore-release"),
            event(20, "sleep", "explorer", note="explorer-source-tally-v1 "
                  "opened=0 repeated=0 unclassifiable=0 searches=0 failed=0"),
        ]}])
        self.assertEqual([item["status"] for item in row["findings"]],
                         ["matched", "invalid", "missing"])
        self.assertEqual(row["round"]["start_sequence"], 13)
        for key in ("timing_sequence", "measured_requests", "journal_read_replies", "source_tally"):
            self.assertIsNone(row[key])
        self.assertIsNone(row["round"]["close_sequence"])

    def test_distinguishes_missing_pickup_provenance_from_measured_zero(self):
        older, newer = report([{"events": [
            assignment(), notice(12, WAIT_PREFIX, journal_read_replies=3),
            notice(13, ASSIGNMENT_PREFIX, run="run-b", lane="explore", helper=False, reason="balanced"),
            notice(14, WAIT_PREFIX, run="run-b", journal_read_replies=0, journal_read_pickups=0),
        ]}])
        self.assertIsNone(older["journal_read_pickups"])
        self.assertEqual(newer["journal_read_pickups"], 0)

    def test_distinguishes_absent_findings_from_an_empty_list(self):
        events = [assignment(), notice(22, ASSIGNMENT_PREFIX, run="run-b", lane="explore",
                                      helper=False, reason="balanced", prior_finding_sequences=[])]
        older, newer = report([{"events": events}])
        self.assertIsNone(older["findings"])
        self.assertEqual(newer["findings"], [])
        self.assertIsNone(newer["round"])

    def test_rejects_conflicting_records_without_picking_one(self):
        with self.assertRaisesRegex(ValueError, "disagree at sequence 11"):
            report([{"event": assignment()}, {"event": assignment(prior_finding_sequences=[])}])
        with self.assertRaisesRegex(ValueError, "multiple controller timing"):
            report([{"events": [assignment(), notice(16, WAIT_PREFIX), notice(17, WAIT_PREFIX)]}])

    def test_tallies_cannot_claim_more_repeated_and_unclassified_opens_than_total(self):
        events = [life(10, "run-start", resident="explorer"), assignment(), life(12, "run-launched"),
                  event(13, "sleep", "explorer", note="explorer-source-tally-v1 "
                        "opened=2 repeated=2 unclassifiable=1 searches=0 failed=0"),
                  life(14, "run-finish")]
        (row,) = report([{"events": events}])
        self.assertIsNone(row["source_tally"])
