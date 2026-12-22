"""Verified history projections keep event retention bounded."""
from unittest.mock import patch
from unittest import TestCase

from house import checks, home_work, record_checkpoint
from house.record import REF, Record
from tests.support import HouseCase


class EventSliceTests(HouseCase):
    def learn(self, key):
        return self.record.append("learn", "bob", {
            "lesson": key, "key": key, "claim": key, "evidence": "Fixture observation",
        })

    def test_slice_uses_python_bounds_and_returns_isolated_values(self):
        expected_state, expected_events, expected_head = Record(self.repo).read()
        state, events, head = self.record.read_events_slice(1, 3)
        self.assertEqual((state, events, head), (expected_state, expected_events[1:3], expected_head))
        events[0]["data"]["name"] = "Changed"
        state["residents"].clear()
        self.assertEqual(self.record.read_events_slice(1, 3),
                         (expected_state, expected_events[1:3], expected_head))
        for start, end in ((0, None), (3, 3), (9, None), (-2, None), (0, -1), (3, 2)):
            with self.subTest(start=start, end=end):
                self.assertEqual(self.record.read_events_slice(start, end)[1], expected_events[start:end])
        self.assertIsNone(self.record._replay["events"])
        for start, end in ((True, None), (1, False), (1, 1.5)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.record.read_events_slice(start, end)

    def test_birth_index_advances_incrementally_and_rebuilds_on_rewind(self):
        first = self.learn("first")
        _, indexed, _ = self.record.read_lesson_births()
        indexed.clear()
        self.assertEqual(set(self.record.read_lesson_births()[1]), {"first"})
        second = self.learn("second")
        with patch.object(self.record, "_read_verified_commit_stream",
                          wraps=self.record._read_verified_commit_stream) as stream:
            self.record.read_state()
            state, births, head = self.record.read_lesson_births()
            stream.assert_called_once()
            self.assertEqual(stream.call_args.args[1], first["sequence"])
            stream.reset_mock()
            self.assertEqual(self.record.read_lesson_births(), (state, births, head))
            stream.assert_not_called()
        self.assertEqual(set(births), {"first", "second"})
        self.record.git("update-ref", REF, first["head"], second["head"])
        self.assertEqual(self.record.read_lesson_births()[1], {"first": births["first"]})
        self.learn("replacement")
        self.assertEqual(set(self.record.read_lesson_births()[1]), {"first", "replacement"})
        self.assertIsNone(self.record._replay["events"])

    def test_birth_index_cold_replay_and_checkpoint_backfill(self):
        self.learn("first")
        expected_state, expected_events, expected_head = self.record.read()
        expected = (expected_state, checks.births(expected_events), expected_head)

        folder = self.root / "checkpoints"
        folder.mkdir(mode=0o700)
        key = folder / record_checkpoint.KEY_NAME
        key.write_bytes(b"x" * 32)
        key.chmod(0o600)
        writer = Record(self.repo, checkpoint_dir=folder)
        with patch.object(writer, "_read_verified_commit_stream",
                          wraps=writer._read_verified_commit_stream) as stream:
            self.assertEqual(writer.read_lesson_births(), expected)
            self.assertEqual([call.args[1] for call in stream.call_args_list], [0])

        self.assertTrue((folder / record_checkpoint.CHECKPOINT_NAME).is_file())
        reader = Record(self.repo, checkpoint_dir=folder)
        with patch.object(reader, "_read_verified_commit_stream",
                          side_effect=AssertionError("checkpoint should cover the state replay")):
            self.assertEqual(reader.read_state(), expected_state)
        self.assertEqual(reader.read_lesson_births(), expected)
        with patch.object(reader, "_read_verified_commit_stream",
                          side_effect=AssertionError("index should cover the unchanged chain")):
            self.assertEqual(reader.read_lesson_births(), expected)
        self.assertIsNone(reader._replay["events"])

    def test_checks_accept_birth_projection_with_exact_output_parity(self):
        self.learn("first")
        self.learn("second")
        state, events, _ = Record(self.repo).read()
        state["maintenance"] = {"migrations": {checks.MOMENTUM: {}}}
        state["at"] += 5000
        indexed = self.record.read_lesson_births()[1]
        self.assertEqual(checks.births(events), checks.births(lesson_births=indexed))
        for helper in (checks.lessons, checks.offer, checks.focus):
            self.assertEqual(helper(state, "alice", events=events),
                             helper(state, "alice", lesson_births=indexed))
            self.assertEqual(helper(state, "alice", events=events), helper(state, "alice", events=indexed))
        self.assertIsNone(self.record._replay["events"])

    def test_slice_from_retained_full_read_does_not_expose_cached_events(self):
        self.record.read()
        _, copied, _ = self.record.read_events_slice(1, 2)
        copied[0]["data"].clear()
        self.assertEqual(self.record.read_events_slice(1, 2)[1][0]["data"], {"name": "Alice"})

    def test_invalid_extension_cannot_supply_slice_or_lesson_births(self):
        self.record.read_lesson_births()
        head = self.record.ref(REF)
        event = {"id": "bad", "op": "learn", "actor": "unknown",
                 "at": self.record.read_state()["at"],
                 "data": {"lesson": "bad", "key": "bad", "claim": "bad", "evidence": "bad"}}
        invalid = self.record.commit(event, head)
        self.record.git("update-ref", REF, invalid, head)
        with self.assertRaises(ValueError):
            self.record.read_events_slice(1, 2)
        with self.assertRaises(ValueError):
            self.record.read_lesson_births()


class EventWindowTests(TestCase):
    def test_bounded_finished_outputs_match_full_history(self):
        def finish(actor, task, name):
            return {"op": "finish", "actor": actor, "data": {
                "task": task, "artifacts": {name: {"sha256": task}},
            }}

        events = [
            finish("alice", "earlier", "excluded.md"),
            {"op": "life"}, {"op": "life"},
            finish("alice", "work", "proof.md"),
            finish("alice", "more", "proof.md"),
            finish("bob", "other", "excluded.md"),
            finish("alice", "later", "later.md"),
        ]
        state = {"tasks": {"work": {"title": "Fixture work"}, "more": {"title": "More work"}}}
        for end in ({}, {"ended_sequence": 6}):
            run = {"resident": "alice", "started_sequence": 2, "launched_sequence": 3, **end}
            start, stop = home_work.run_event_window(run)
            window = events[start:stop]
            reports = home_work.finished_reports(events, run)
            self.assertEqual(reports["proof.md"], {"sequence": 5, "task": "more", "sha256": "more"})
            self.assertEqual(list(reports), ["proof.md"] if end else ["proof.md", "later.md"])
            self.assertEqual(home_work.finished_titles(state, events, run),
                             ["Fixture work", "More work"] + ([] if end else ["later"]))
            self.assertEqual(home_work.finished_reports(window, run, start_sequence=start + 1), reports)
            self.assertEqual(home_work.finished_titles(state, window, run, start_sequence=start + 1),
                             home_work.finished_titles(state, events, run))
        self.assertEqual(home_work.run_event_window(run, from_start=True), (2, 5))
        self.assertIsNone(home_work.run_event_window({}))
        with self.assertRaises(ValueError):
            home_work.finished_reports(events[4:5], run, start_sequence=5)
