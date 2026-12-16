from copy import deepcopy
import hashlib
import json
import unittest

from house.integrate import FULL_REPEAT_NOTE
from scripts.verification_review_cohorts import compare


def pair(contribution, assignment, *, mode, initial_assignment=None):
    result = {
        "run": contribution,
        "actor": "reviewer",
        "base": "a" * 40,
        "contribution": "b" * 40,
        "test_scope": "foundation",
        "test_commands": [["python3", "-m", "unittest", "discover"]],
        "test_exit": 0,
    }
    proof = {"candidate_tree": "c" * 40, "digest": "d" * 64, "output_sha256": "e" * 64}
    full = dict(result, status="reviewed", candidate="integration-" + "1" * 32,
                verification=dict(proof, mode="full", full_seconds=40,
                                  review_assignment=initial_assignment or assignment))
    if mode == "reuse":
        verified = dict(proof, mode="reuse", spot_seconds=1,
                        spot_check=["python3", "-m", "unittest", "tests.test_example"])
    else:
        verified = dict(proof, mode="full", full_seconds=45,
                        digest="f" * 64, output_sha256="0" * 64, note=FULL_REPEAT_NOTE)
    publication = dict(result, status="integrated", candidate="integration-" + "2" * 32,
                       review_assignment=assignment,
                       verification=dict(verified, review_assignment=assignment))
    return {"full": full, "publication": publication}


def notice(result):
    payload = dict(result)
    checkout = hashlib.sha256(payload.pop("candidate").encode("ascii")).hexdigest()
    return {"op": "say", "actor": payload["actor"], "data": {
        "text": "house-integration-v1 " + json.dumps(payload),
        "verification_test_checkout": checkout,
    }}


def row(start, run, contribution, *, seconds=100, route="codex/sol", usage=None):
    return {"start": start, "finish": start + 2, "decision": start + 1,
            "review_run": run, "contribution": contribution, "decision_outcome": "approved",
            "route": route, "elapsed_seconds": seconds, "usage": usage if usage is not None else {}}


def report(*rows):
    return {"after_exclusive": 0, "through_inclusive": 100, "includes_contribution": True,
            "all": {"admitted": len(rows)}, "runs": rows}


class VerificationReviewCohortsTests(unittest.TestCase):
    def setUp(self):
        self.control = pair("control", "review-a", mode="full")
        self.reuse = pair("receipt", "review-b", mode="reuse")
        self.control_cost = row(10, "review-a", "control", seconds=100,
                                usage={"input_tokens": 1000, "output_tokens": 40})
        self.reuse_cost = row(20, "review-b", "receipt", seconds=65, usage={"input_tokens": 870})

    def test_matched_costs_count_each_whole_review_once_and_leave_missing_tokens_out(self):
        costs = report(self.control_cost, self.reuse_cost)
        result = compare([self.control, self.reuse, deepcopy(self.reuse)], [costs, costs])
        self.assertEqual(result["excluded"], {})
        group, = result["groups"]
        self.assertEqual(group["median_deltas_reuse_minus_full_repeat"],
                         {"elapsed_seconds": -35, "input_tokens": -130})
        self.assertEqual(group["full_repeat"]["finished"], 1)
        self.assertEqual(group["receipt_reuse"]["finished"], 1)
        self.assertEqual(group["decision_sequences"], {"full_repeat": [11], "receipt_reuse": [21]})

    def test_unrequested_full_repeats_do_not_supply_control_costs(self):
        costs = report(self.control_cost, self.reuse_cost)
        fallback = deepcopy(self.control)
        proof = fallback["publication"]["verification"]
        del proof["note"]
        for note in (None, "spot-check failed: run the full checks"):
            with self.subTest(note=note):
                if note is not None:
                    proof["note"] = note
                result = compare([fallback, self.reuse, deepcopy(fallback)], [costs])
                self.assertEqual(result["excluded"], {"full_repeat_not_requested": 1})
                group, = result["groups"]
                self.assertEqual(group["full_repeat"]["finished"], 0)
                self.assertEqual(group["receipt_reuse"]["finished"], 1)
                self.assertEqual(group["median_deltas_reuse_minus_full_repeat"], {})

    def test_verified_events_recover_the_same_comparison_and_deduplicate_worker_replies(self):
        costs = report(self.control_cost, self.reuse_cost)
        originals = [self.control, self.reuse]
        events = [{"full": {"event": notice(pair["full"])}, "publication": notice(pair["publication"])}
                  for pair in originals]
        expected = compare(originals, [costs])
        self.assertEqual(compare(events, [costs]), expected)

        published = self.reuse["publication"]
        published["verification_test_checkout"] = events[1]["publication"]["data"]["verification_test_checkout"]
        published["review_install"] = {"status": "queued"}
        self.assertEqual(compare(events + originals, [costs]), expected)

    def test_statement_only_and_same_checkout_events_cannot_supply_execution_evidence(self):
        initial = notice(self.control["full"])
        final = notice(self.control["publication"])
        statement = deepcopy(initial)
        del statement["data"]["verification_test_checkout"]
        statement["data"]["text"] = "house-integration-v1 " + json.dumps(self.control["full"])
        with self.assertRaisesRegex(ValueError, "lacks worker checkout evidence"):
            compare([{"full": statement, "publication": final}], [])

        final["data"]["verification_test_checkout"] = initial["data"]["verification_test_checkout"]
        with self.assertRaisesRegex(ValueError, "same test checkout"):
            compare([{"full": initial, "publication": final}], [])

    def test_different_route_plan_or_review_shape_prevents_matching(self):
        other_plan = deepcopy(self.reuse)
        for record in other_plan.values():
            record["test_commands"] = [["python3", "-m", "unittest", "discover", "-v"]]
        earlier = pair("receipt", "review-b", mode="reuse", initial_assignment="earlier")
        for alternative, cost in ((other_plan, self.reuse_cost), (earlier, self.reuse_cost),
                                  (self.reuse, dict(self.reuse_cost, route="codex/terra"))):
            with self.subTest(pair=alternative, route=cost["route"]):
                result = compare([self.control, alternative], [report(self.control_cost, cost)])
                self.assertEqual(len(result["groups"]), 2)
                self.assertTrue(all(not group["median_deltas_reuse_minus_full_repeat"]
                                    for group in result["groups"]))

    def test_missing_assignment_unfinished_and_unrelated_decision_supply_no_delta(self):
        unlinked = deepcopy(self.reuse)
        del unlinked["full"]["verification"]["review_assignment"]
        split = deepcopy(self.reuse)
        split["publication"]["review_assignment"] = "different-decider"
        cases = [
            (unlinked, report(self.control_cost, self.reuse_cost), "missing_test_assignment"),
            (split, report(self.control_cost, self.reuse_cost), "test_and_decision_assignments_differ"),
            (self.reuse, report(self.control_cost), "missing_review_admission"),
            (self.reuse, report(self.control_cost, dict(self.reuse_cost, finish=None)), "no_completed_decision"),
            (self.reuse, report(self.control_cost, dict(self.reuse_cost, elapsed_seconds=None)), "no_elapsed_time"),
        ]
        for candidate, costs, reason in cases:
            with self.subTest(reason=reason):
                result = compare([self.control, candidate], [costs])
                self.assertEqual(result["excluded"], {reason: 1})
                missing_admissions = ["review-b"] if reason == "missing_review_admission" else []
                self.assertEqual(result["missing_review_admissions"], missing_admissions)
                group, = result["groups"]
                self.assertEqual(group["median_deltas_reuse_minus_full_repeat"], {})
        with self.assertRaisesRegex(ValueError, "decided a different contribution"):
            compare([self.reuse], [report(dict(self.reuse_cost, contribution="other"))])
        with self.assertRaisesRegex(ValueError, "needs a recorded approval"):
            compare([self.reuse], [report(dict(self.reuse_cost, decision_outcome="rejected"))])

    def test_stale_replayed_or_single_full_worker_evidence_is_refused(self):
        stale = deepcopy(self.control)
        stale["publication"]["base"] = "f" * 40
        same_checkout = deepcopy(self.control)
        same_checkout["publication"]["candidate"] = same_checkout["full"]["candidate"]
        notice = deepcopy(self.control)
        del notice["full"]["candidate"]
        wrong_digest = deepcopy(self.reuse)
        wrong_digest["publication"]["verification"]["digest"] = "9" * 64
        full_spot = deepcopy(self.reuse)
        full_spot["publication"]["verification"]["spot_check"] = full_spot["full"]["test_commands"][0]
        for pair_input, message in ((stale, "differ in base"), (same_checkout, "same test checkout"),
                                    (notice, "original worker results"), (wrong_digest, "verification digest"),
                                    (full_spot, "spot check repeated the full plan")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                compare([pair_input], [])
        with self.assertRaises(KeyError):
            compare([{"publication": self.control["publication"]}], [])
        changed = deepcopy(self.reuse)
        changed["publication"]["candidate"] = "integration-" + "3" * 32
        with self.assertRaisesRegex(ValueError, "conflicting publication evidence"):
            compare([self.reuse, changed], [report(self.reuse_cost)])
