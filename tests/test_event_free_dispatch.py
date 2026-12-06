"""Event-free CLI, mailbox, sleep-gate, and custodian dispatch tests."""
from __future__ import annotations

import base64
import copy
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

from house import custodian, mailbox, shelf, stay
from house.__main__ import parser, read_state_head, run
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase
from tests.test_lesson_artifacts import envelope


class ReadStateHeadTests(HouseCase):
    def test_matches_full_read_without_calling_read_or_copying_events(self):
        expected_state, _, expected_head = self.record.read()
        saved_events = self.record._replay["events"]
        real_deepcopy = copy.deepcopy
        copied = []

        def spy_copy(value, *args, **kwargs):
            copied.append(value)
            return real_deepcopy(value, *args, **kwargs)

        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch("house.record.copy.deepcopy", side_effect=spy_copy):
            state, head = read_state_head(self.record)
        self.assertEqual(state, expected_state)
        self.assertEqual(head, expected_head)
        self.assertFalse(any(v is saved_events for v in copied))

    def test_retries_when_ref_moves_mid_read_and_matches_latest(self):
        first_head = self.record.ref(REF)
        self.record.append("say", "alice", {"text": "Concurrent extension"})
        second_state, _, second_head = Record(self.repo).read()

        calls = {"n": 0}
        real_ref = self.record.ref

        def moving_ref(name):
            if name == REF:
                calls["n"] += 1
                if calls["n"] == 1:
                    return first_head
            return real_ref(name)

        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(self.record, "ref", side_effect=moving_ref):
            state, head = read_state_head(self.record)
        self.assertEqual(head, second_head)
        self.assertEqual(state, second_state)

    def test_falls_back_to_full_read_if_ref_never_stabilizes(self):
        expected_state, _, expected_head = self.record.read()
        counter = {"n": 0}

        def unstable_ref(_name):
            counter["n"] += 1
            return f"{counter['n']:040x}"

        with patch.object(self.record, "ref", side_effect=unstable_ref), \
                patch.object(self.record, "read_state", return_value=expected_state), \
                patch.object(self.record, "read", return_value=(expected_state, [], expected_head)) as full_read:
            state, head = read_state_head(self.record)
        self.assertEqual(state, expected_state)
        self.assertEqual(head, expected_head)
        self.assertEqual(full_read.call_count, 1)

    def test_refuses_tampered_anchor(self):
        self.record.append("say", "alice", {"text": "Second event"})
        head = self.record.ref(REF)
        self.record.git("update-ref", ANCHOR, head)
        with self.assertRaisesRegex(ValueError, "foundation anchor mismatch"):
            read_state_head(self.record)


class EventFreeCliDispatchTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("task", "alice", {"task": "t1", "title": "Task one", "description": "Own x", "ready": True})
        self.record.append("claim", "alice", {"task": "t1", "expect": 0, "token": "tok1", "seconds": 600})
        self.record.append("finish", "alice", {
            "task": "t1", "token": "tok1", "result": "Done",
            "artifacts": {"note.txt": envelope(b"hello world\n")},
        })
        self.record.append("learn", "alice", {
            "lesson": "l1", "key": "k1", "claim": "Checkable", "evidence": "Fixture",
        })
        self.record.append("review", "bob", {"lesson": "l1", "evidence": "Verified"})
        self.record.append("propose", "alice", {
            "proposal": "p1", "base": self.record.read_state()["rule_revision"],
            "text": "New rules", "reason": "Test ballot",
        })

    def dispatch(self, rec, *argv):
        return run(parser().parse_args(["--repo", str(self.repo), *argv]), record=rec)

    def test_state_only_cli_commands_never_call_full_read_and_match_cold(self):
        commands = [
            ("status",),
            ("status", "--tasks"),
            ("status", "--queue", "--as", "alice"),
            ("status", "--snapshot"),
            ("verify",),
            ("rules",),
            ("lesson", "l1", "--as", "alice"),
        ]
        fixed_now = self.record.read_state()["at"] + 5
        for argv in commands:
            with self.subTest(argv=argv), patch("time.time", return_value=fixed_now):
                expected = self.dispatch(Record(self.repo), *argv)
                with patch.object(self.record, "read", side_effect=AssertionError("full read")):
                    actual = self.dispatch(self.record, *argv)
                self.assertEqual(json.dumps(actual, sort_keys=True), json.dumps(expected, sort_keys=True))

    def test_ballot_extract_seed_and_adopt_avoid_full_read(self):
        buf = io.StringIO()
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                redirect_stdout(buf):
            # ballot writes to sys.stdout.buffer
            raw = io.BytesIO()
            with patch("sys.stdout", new=type("S", (), {"buffer": raw})()):
                self.dispatch(self.record, "ballot", "p1")
        self.assertIn(b"proposal", raw.getvalue())

        extract_dir = self.root / "extracted"
        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            res = self.dispatch(self.record, "extract", "t1", str(extract_dir))
        self.assertEqual(res["files"], ["note.txt"])
        self.assertEqual((extract_dir / "note.txt").read_bytes(), b"hello world\n")

        seed_path = self.root / "wisdom.json"
        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            seeded = self.dispatch(self.record, "seed", str(seed_path))
        self.assertEqual(seeded["lessons"], 1)
        seed_doc = json.loads(seed_path.read_text())
        self.assertEqual(seed_doc["source_head"], self.record.ref(REF))

        # adopt only reads state before appending
        with patch.object(self.record, "read_state", wraps=self.record.read_state) as rs, \
                patch.object(self.record, "append", return_value={"sequence": 99, "replayed": False}) as app:
            with patch.object(self.record, "read", side_effect=AssertionError("full read")):
                adopted = self.dispatch(self.record, "adopt", "--as", "bob", str(seed_path))
        self.assertEqual(adopted["adopted"], 1)
        self.assertGreaterEqual(rs.call_count, 1)
        self.assertEqual(app.call_count, 1)

    def test_wait_observes_external_append_without_full_read(self):
        seq = self.record.read_state()["sequence"]
        appended = {"done": False}

        def push_once(_seconds):
            if not appended["done"]:
                appended["done"] = True
                Record(self.repo).append("say", "bob", {"text": "Waking waiter"})

        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch("house.__main__.time.sleep", side_effect=push_once):
            res = self.dispatch(self.record, "wait", "--as", "alice", "--after", str(seq), "--seconds", "10")
        self.assertTrue(res["changed"])
        self.assertEqual(res["through"], seq + 1)
        self.assertEqual(res["head"], self.record.ref(REF))

    def test_event_requiring_cli_commands_remain_exact(self):
        receipt_id = self.record.read()[1][-1]["id"]
        rec_res = self.dispatch(self.record, "receipt", receipt_id)
        self.assertEqual(rec_res["event"]["id"], receipt_id)
        lens_res = self.dispatch(self.record, "lens", "--task", "t1", "--limit", "10")
        self.assertGreaterEqual(len(lens_res["events"]), 1)


class EventFreeMailboxAndStayTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.workspace = self.root / "room"
        self.workspace.mkdir()
        self.receipts = self.root / "receipts"
        self.receipts.mkdir()
        self.counter = 0

    def process_cmd(self, *argv, run_id="fixture", key=None):
        self.counter += 1
        req_key = key or mailbox.alias_id(str(self.counter))
        request = {"version": 1, "id": req_key, "argv": list(argv)}
        with mailbox.directory(self.receipts) as fd:
            return mailbox.process(self.record, self.workspace, "alice", run_id, req_key, request, fd)

    def test_state_snapshot_caches_by_ref_and_never_calls_full_read(self):
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(self.record, "read_state", wraps=self.record.read_state) as rs:
            first = mailbox.state_snapshot(self.record)
            second = mailbox.state_snapshot(self.record)
        self.assertEqual(first, second)
        self.assertEqual(rs.call_count, 1)
        Record(self.repo).append("say", "alice", {"text": "Advance head"})
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(self.record, "read_state", wraps=self.record.read_state) as rs:
            third = mailbox.state_snapshot(self.record)
        self.assertEqual(rs.call_count, 1)
        self.assertEqual(third[0]["sequence"], first[0]["sequence"] + 1)
        self.assertEqual(third[1], self.record.ref(REF))

    def test_mailbox_reads_and_wait_never_call_full_read(self):
        for argv in (("status", "--tasks"), ("rules",), ("verify",),
                     ("read", "--as", "alice", "--after", "0", "--limit", "5"),
                     ("digest", "--as", "alice", "--after", "0", "--limit", "5"),
                     ("wait", "--as", "alice", "--after", "0", "--seconds", "5")):
            with self.subTest(argv=argv), \
                    patch.object(self.record, "read", side_effect=AssertionError("full read")):
                resp = self.process_cmd(*argv)
                self.assertTrue(resp["ok"], resp)

    def test_mutation_receipt_retry_uses_read_page_without_full_read(self):
        req_id = "stable-say"
        key = mailbox.alias_id(req_id)
        canonical_req = f"mailbox-fixture-{key}"
        self.record.append("say", "alice", {"text": "Already recorded"}, request=canonical_req)

        # Fresh receipts dir (simulating lost mailbox receipt file) hits state["receipts"] branch
        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            resp = self.process_cmd("say", "--as", "alice", "--request", req_id, "Already recorded", key=key)
        self.assertTrue(resp["ok"], resp)
        self.assertTrue(resp["result"]["replayed"])

        # Wrong command reusing the same recorded receipt ID must still be refused
        bad_key = mailbox.alias_id("bad-reuse")
        canonical_bad = f"mailbox-fixture-{bad_key}"
        self.record.append("say", "alice", {"text": "Original"}, request=canonical_bad)
        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            rejected = self.process_cmd("wake", "--as", "alice", "--request", "bad-reuse", key=bad_key)
        self.assertFalse(rejected["ok"])
        self.assertIn("mailbox receipt does not match", rejected["error"])

    def test_stay_events_offset_matches_full_events_and_mailbox_sleep_avoids_full_read(self):
        # Construct a synthetic active deep-run state with a project task claimed after started_sequence
        state, events, _ = self.record.read()
        started_seq = len(events)
        self.record.append("task", "alice", {"task": "p-task", "title": "Build", "description": "Own f", "ready": True})
        self.record.append("claim", "alice", {"task": "p-task", "expect": 0, "token": "t", "seconds": 1800})
        state, events, _ = self.record.read()
        now = state["at"] + 60
        state.setdefault("maintenance", {}).setdefault("migrations", {})[shelf.DEEP_RUNS] = {"at": state["at"]}
        state.setdefault("shelf", {})["projects"] = {"proj-1": {"status": "active", "milestone": "Ship checkpoints"}}
        state["tasks"]["p-task"]["project"] = "proj-1"
        state.setdefault("life", {})["runs"] = {
            "run-1": {
                "resident": "alice", "status": "active",
                "started_at": state["at"], "started_sequence": started_seq,
            }
        }
        full_stretch = stay.stretch(state, events, "run-1", now)
        tail_view = stay.tail_events(started_seq, events[started_seq:])
        self.assertEqual(len(tail_view), len(events))
        self.assertEqual(tail_view[started_seq:], events[started_seq:])
        offset_stretch = stay.stretch(state, tail_view, "run-1", now)
        self.assertEqual(full_stretch, offset_stretch)
        self.assertEqual(full_stretch["kind"], "project")

        full_refusal = stay.refusal(state, events, "run-1", "done", now, 0)
        offset_refusal = stay.refusal(state, tail_view, "run-1", "done", now, 0)
        self.assertEqual(full_refusal, offset_refusal)
        self.assertIsNotNone(offset_refusal)

        # Mailbox sleep path uses state_snapshot + bounded read_page without calling record.read()
        head = self.record.ref(REF)
        self.record._mailbox_state_snapshot = (state, head)
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch("house.stay.time.time", return_value=now):
            resp = self.process_cmd("sleep", "--as", "alice", "--through", str(state["sequence"]),
                                    "--note", "leaving early", run_id="run-1")
        self.assertFalse(resp["ok"])
        self.assertIn("Not yet.", resp["error"])


class EventFreeCustodianTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("learn", "alice", {
            "lesson": "l1", "key": "k1", "claim": "Checkable", "evidence": "Fixture",
            "artifacts": {"blob.txt": envelope(b"artifact-bytes")},
        })
        self.record.append("propose", "alice", {
            "proposal": "p1", "base": self.record.read_state()["rule_revision"],
            "text": "Updated rules", "reason": "Test",
        })
        self.anchor = self.record.ref(ANCHOR)
        self.house_id = self.record.read_state()["house_id"]

    def req(self, action, data, request_id="r1"):
        return {
            "version": 1, "house": self.house_id, "resident": "alice",
            "request": request_id, "action": action, "data": data,
        }

    def test_verify_status_rules_ballot_read_avoid_full_read_and_match_baseline(self):
        state, events, head = self.record.read()
        expected_page = custodian.read_page(state, events, "alice", {"after": 0, "limit": 50})

        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            v = custodian.handle(self.record, self.anchor, "alice", self.req("verify", {}))
            s = custodian.handle(self.record, self.anchor, "alice", self.req("status", {}))
            r = custodian.handle(self.record, self.anchor, "alice", self.req("rules", {}))
            b = custodian.handle(self.record, self.anchor, "alice", self.req("ballot", {"proposal": "p1"}))
            p = custodian.handle(self.record, self.anchor, "alice", self.req("read", {"after": 0, "limit": 50}))

        self.assertEqual(v["result"], {
            "valid": True, "events": len(events), "head": head,
            "house": state["house_id"], "rule_revision": state["rule_revision"],
        })
        self.assertEqual(s["result"]["sequence"], state["sequence"])
        self.assertEqual(r["result"], {"revision": state["rule_revision"], "text": state["rules"]})
        self.assertTrue(base64.b64decode(b["result"]["payload_base64"]))
        self.assertEqual(p["result"], expected_page)

    def test_custodian_read_enforces_byte_budget_and_cursor_validation(self):
        state, events, _ = self.record.read()
        # Tight budget that fits only the first event, trimming the rest
        first_only = custodian.read_page(state, events, "alice", {"after": 0, "limit": 1})
        first_size = len(custodian.canonical(first_only["events"][0])) + 1
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(custodian, "MAX_RESPONSE", first_size + 4096):
            trimmed = custodian.handle(self.record, self.anchor, "alice", self.req("read", {"after": 0, "limit": 50}))
        self.assertEqual(len(trimmed["result"]["events"]), 1)
        self.assertEqual(trimmed["result"]["through"], 1)
        self.assertTrue(trimmed["result"]["has_more"])

        # Budget too small for even one event raises identically
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(custodian, "MAX_RESPONSE", 4097):
            with self.assertRaisesRegex(ValueError, "event exceeds response page budget"):
                custodian.handle(self.record, self.anchor, "alice", self.req("read", {"after": 0, "limit": 1}))

        # Invalid cursor and limit still rejected
        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            with self.assertRaisesRegex(ValueError, "invalid read cursor"):
                custodian.handle(self.record, self.anchor, "alice", self.req("read", {"after": True, "limit": 1}))
            with self.assertRaisesRegex(ValueError, "invalid read limit"):
                custodian.handle(self.record, self.anchor, "alice", self.req("read", {"after": 0, "limit": 201}))

    def test_custodian_append_validates_house_without_full_read_and_receipt_stays_exact(self):
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(self.record, "append", return_value={"sequence": 9, "replayed": False}) as app:
            res = custodian.handle(self.record, self.anchor, "alice",
                                   self.req("append", {"operation": "say", "body": {"text": "Hi"}}, "req-say"))
        self.assertTrue(res["ok"])
        app.assert_called_once_with("say", "alice", {"text": "Hi"}, "req-say")

        # receipt still returns full unredacted event
        ev = self.record.read()[1][-2]
        rec = custodian.handle(self.record, self.anchor, "alice", self.req("receipt", {"id": ev["id"]}))
        self.assertEqual(rec["result"]["event"], ev)
