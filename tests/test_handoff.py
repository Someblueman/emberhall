"""Handoff projection and fixed resident command checks."""
import json
import unittest

from house import mailbox
from house.handoff import MAX_BYTES, pocket, render
from tests.test_mailbox import MailboxCase


class HandoffProjectionTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            "sequence": 90,
            "residents": {"alice": {"name": "Alice", "awake": False,
                                    "sleep_sequence": 28, "cursor": 16, "note": "Read the sample."},
                          "bob": {"name": "Bob", "awake": True, "note": "Just arrived."}},
            "tasks": {},
        }

    def add_claim(self, name, sequence, *, until=100, project=None):
        self.state["tasks"][name] = {"owner": "alice", "status": "claimed", "until": until,
                                     "claim_sequence": sequence, "project": project}

    def test_sleep_live_claims_and_relevant_projects(self):
        self.add_claim("current", 32, project="for-claim")
        self.add_claim("expired", 33, until=40)
        self.state["shelf"] = {
            "choices": {"for-claim": {"opened_sequence": 20}, "owned": {"opened_sequence": 25}},
            "projects": {
                "for-claim": {"owner": "bob", "status": "active", "started_sequence": 23,
                              "deadline": 100, "milestone": "Open the sample."},
                "owned": {"owner": "alice", "status": "active", "started_sequence": 29,
                          "deadline": 100, "milestone": "Check the restored copy."},
                "closed": {"owner": "alice", "status": "done", "started_sequence": 10,
                            "deadline": 100, "milestone": "Already done."},
            },
        }
        self.assertEqual(pocket(self.state, "bob", "alice", after=None, at=40), {"handoff": [
            "Alice (asleep) · journal @90", "Sleep @28 (read through @16): Read the sample.",
            "Project @20: for-claim · Open the sample.",
            "Project @25: owned · Check the restored copy.", "Claim @32: current",
        ]})

    def test_idle_resident_and_invalid_reads(self):
        self.assertEqual(pocket(self.state, "alice", "bob", after=None, at=40), {"handoff": [
            "Bob (awake) · journal @90", "No sleep note yet.", "No live claims or active projects.",
        ]})
        for actor, target, cursor in (("unknown", "bob", None), ("bob", "unknown", None),
                                      ("bob", "alice", -1), ("bob", "alice", 91)):
            with self.assertRaises(ValueError):
                pocket(self.state, actor, target, after=cursor, at=40)

    def test_large_ids_are_exact_and_every_page_is_bounded(self):
        self.state["residents"]["alice"]["note"] = '界"' * 500
        ids = ["🪶" * 100, "\x01" * 100, "\ud800" * 100, "work's sample"]
        for sequence, name in enumerate(ids, 50):
            self.add_claim(name, sequence)
        cursor = None
        found = []
        for _ in range(len(ids) + 1):
            reply = pocket(self.state, "bob", "alice", after=cursor, at=40)
            rendered = render(reply) + "\n"
            self.assertLessEqual(len(rendered.encode("utf-8")), MAX_BYTES)
            lines = json.loads(rendered)["handoff"]
            if cursor is None:
                self.assertTrue(lines[1].endswith("..."))
            found.extend(line.split(": ", 1)[1] for line in lines if line.startswith("Claim @"))
            following = reply.get("next_after")
            if following is None:
                break
            self.assertGreater(following, -1 if cursor is None else cursor)
            cursor = following
        self.assertEqual(found, ids)
        self.assertIsNone(following)


class HandoffMailboxTests(MailboxCase):
    def test_fixed_mailbox_opens_exact_anchors_without_mutating_the_record(self):
        self.arrive()
        self.task()
        base = self.record.read_state()["sequence"]
        sleep = self.record.append("sleep", "alice", {"through": base, "note": "Read the sample 🪶."})
        self.record.append("wake", "alice", {})
        claim = self.record.append("claim", "alice", {"task": "work", "expect": 0,
                                                     "token": "first-private-token", "seconds": 600})
        self.record.append("release", "alice", {"task": "work", "token": "first-private-token",
                                               "note": "Set it down."})
        current = self.record.append("claim", "alice", {"task": "work", "expect": 1,
                                                       "token": "current-private-token", "seconds": 600})
        before = self.record.read()
        argv = ("handoff", "--for", "alice", "--as", self.resident)
        reply = self.call(*argv)
        self.assertIn("Alice (awake)", reply["handoff"][0])
        self.assertEqual(reply["handoff"][1], f"Sleep @{sleep['sequence']} (read through @{base}): Read the sample 🪶.")
        self.assertEqual(reply["handoff"][2], f"Claim @{current['sequence']}: work")
        self.assertNotIn(f"Claim @{claim['sequence']}", render(reply))
        self.assertNotIn("private-token", render(reply))
        for source, op in ((sleep, "sleep"), (current, "claim")):
            event = self.call("read", "--as", self.resident, "--full", str(source["sequence"]))["event"]
            self.assertEqual((event["op"], event["actor"]), (op, "alice"))
        with self.assertRaisesRegex(ValueError, "another resident"):
            mailbox.parse(["handoff", "--for", "alice", "--as", "bob"], self.repo,
                          self.workspace, self.resident)
        self.assertIn("handoff", mailbox.READ_ONLY)
        self.assertEqual(self.cli(*argv), reply)
        self.assertEqual(self.record.read(), before)
