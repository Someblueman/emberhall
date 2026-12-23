"""Shared head-keyed read-only state snapshot in coordinator tick phases."""
from __future__ import annotations

import copy
import hashlib
import types
from unittest.mock import patch

from house import home, mailbox, source_delivery
from house.governance import canonical
from house.record import Record
from tests.support import HouseCase


class CountingRecord(Record):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read_state_calls = 0

    def read_state(self):
        self.read_state_calls += 1
        return super().read_state()


class CoordinatorStateSnapshotTests(HouseCase):
    def setUp(self):
        super().setUp()
        # Fixtures have no Steward-authorized wake_policy; Coordinator.start
        # calls active_policy and would raise "wake policy is not authorized"
        # even on an idle tick that wants admission. Mock the policy revision
        # so admission can run without a real Steward grant and does not mask
        # the snapshot guard this suite is testing.
        self.record.append("arrive", "watch-keeper", {"name": "Watch keeper"})
        self.record = CountingRecord(self.repo)
        self.runtime = self.root / "fixture.pyz"
        self.runtime.write_bytes(b"snapshot test runtime")
        self.coordinator = home.Coordinator(self.record, self.runtime)
        self.addCleanup(self.coordinator.close)
        self.coordinator.recorded_checked = True
        self.coordinator.delivered_checked = True

    def tick(self):
        # Force the allowance observation due so every read-only phase runs on each tick.
        # Keep start=False for the idle-queue fixture: with start=True admission
        # wants one start even when idle and Coordinator.start would need a real
        # wake_policy and a source HEAD, which a small HouseCase git-init repo
        # cannot provide. The snapshot guard is about read-only phases, so an
        # idle start=False tick still exercises every _readonly_state call.
        self.coordinator.allowance_at = 0.0
        return self.coordinator.tick(start=False, poll=False)

    def test_unchanged_tick_uses_shared_snapshot_without_copying_state(self):
        state, head = mailbox.state_snapshot(self.record)
        self.assertEqual(head, self.record.ref("refs/heads/house-ledger"))
        self.record.read_state_calls = 0
        result = self.tick()
        self.assertEqual([], result["started"])
        self.assertEqual(0, self.record.read_state_calls)
        self.assertEqual(head, self.record.ref("refs/heads/house-ledger"))

    def test_head_move_refreshes_once_and_reuses_the_new_snapshot(self):
        old, old_head = mailbox.state_snapshot(self.record)
        self.record.append("say", "alice", {"text": "Advance the journal head"})
        self.assertNotEqual(old_head, self.record.ref("refs/heads/house-ledger"))
        self.record.read_state_calls = 0
        self.tick()
        self.assertEqual(1, self.record.read_state_calls)
        new, new_head = mailbox.state_snapshot(self.record)
        self.assertEqual(new_head, self.record.ref("refs/heads/house-ledger"))
        self.assertEqual(old["sequence"] + 1, new["sequence"])
        self.record.read_state_calls = 0
        self.tick()
        self.assertEqual(0, self.record.read_state_calls)
        self.assertIs(new, mailbox.state_snapshot(self.record)[0])

    def test_mocked_and_stand_in_records_bypass_the_snapshot_cache(self):
        base = self.record.read_state()
        calls = []

        def layered():
            calls.append(1)
            state = copy.deepcopy(base)
            state["layer"] = len(calls)
            return state

        with patch.object(self.record, "read_state", side_effect=layered) as reader:
            first = source_delivery._readonly_state(self.record)
            second = source_delivery._readonly_state(self.record)
        self.assertEqual((1, 2), (first["layer"], second["layer"]))
        self.assertEqual(2, reader.call_count)
        self.assertNotIn("layer", mailbox.state_snapshot(self.record)[0])

        fixture = {"sequence": 7, "receipts": {"r": 1}}
        stand_in = types.SimpleNamespace(read_state=lambda: fixture)
        self.assertIs(fixture, source_delivery._readonly_state(stand_in))

    def test_tick_does_not_mutate_the_shared_snapshot(self):
        state, head = mailbox.state_snapshot(self.record)
        before = hashlib.sha256(canonical(state)).hexdigest()
        self.record.read_state_calls = 0
        self.tick()
        self.assertEqual(0, self.record.read_state_calls)
        current, current_head = mailbox.state_snapshot(self.record)
        self.assertIs(state, current)
        self.assertEqual(head, current_head)
        after = hashlib.sha256(canonical(current)).hexdigest()
        self.assertEqual(before, after)
        fresh = self.record.read_state()
        self.assertEqual(canonical(current), canonical(fresh))


if __name__ == "__main__":
    import unittest
    unittest.main()
