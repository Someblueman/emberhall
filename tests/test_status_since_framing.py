import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.status_since_framing import canonical, frame, measure, reconstruct, wire


def snapshot(sequence, **sections):
    return {"house_id": "test-house", "sequence": sequence, **sections}


class StatusSinceFramingTests(unittest.TestCase):
    def test_reconstructs_canonical_output_after_wire_round_trip(self):
        before = snapshot(80, tasks={"kept": "élan", "gone": [], "typed": True},
                          old=None, changing={"row": 1})
        after = snapshot(282, tasks={"kept": "élan", "added": None, "typed": 1},
                         changing=[], added={"row": 2})
        delta = json.loads(wire(frame(before, after, horizon=80)))
        self.assertEqual(delta["rows"]["tasks"]["delete"], ["gone"])
        self.assertEqual(delta["rows"]["tasks"]["upsert"], {"added": None, "typed": 1})
        self.assertEqual(reconstruct(before, delta), canonical(after))
        self.assertEqual(before["tasks"]["gone"], [])

    def test_invalid_and_expired_cursors_are_distinct(self):
        for value in (True, -1, 101, 1.0):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "cursor"):
                frame(snapshot(value), snapshot(100), horizon=20)
        with self.assertRaisesRegex(ValueError, "fallback horizon"):
            frame(snapshot(19), snapshot(100), horizon=20)
        self.assertEqual(frame(snapshot(20), snapshot(100), horizon=20)["since"], 20)

    def test_same_head_can_differ_when_a_lease_expires(self):
        before = snapshot(100, tasks={"one": {"available": False}})
        after = snapshot(100, tasks={"one": {"available": True}})
        delta = frame(before, after, horizon=100)
        self.assertEqual(reconstruct(before, delta), canonical(after))
        with self.assertRaisesRegex(ValueError, "saved snapshot"):
            reconstruct(after, delta)
        delta["rows"]["tasks"]["upsert"]["one"]["available"] = False
        with self.assertRaisesRegex(ValueError, "target snapshot"):
            reconstruct(before, delta)

    def test_updates_only_changed_run_in_a_large_life_map(self):
        runs = {str(i): {"outcome": "success"} for i in range(100)}
        before = snapshot(49, life={"runs": runs})
        after = snapshot(50, life={"runs": runs | {"1": {"outcome": "failed"}}})
        delta = frame(before, after, horizon=0)
        self.assertEqual(delta["rows"]["life"]["rows"]["runs"]["upsert"],
                         {"1": {"outcome": "failed"}})
        self.assertEqual(reconstruct(before, delta), canonical(after))

    def test_measures_three_gaps_including_multiple_read_pages(self):
        with TemporaryDirectory() as directory:
            paths = []
            tasks = {str(i): {"status": "finished", "title": "A retained task"} for i in range(900)}
            for seq in (500, 499, 290, 80):
                path = Path(directory) / str(seq)
                path.write_bytes(canonical(snapshot(seq, tasks=tasks | {"new": {"at": seq}})))
                paths.append(path)
            report = measure(paths[0], paths[1:], horizon=80)
            self.assertEqual([s["events"] for s in report["samples"]], [1, 210, 420])
            self.assertEqual(report["median_full_bytes"], paths[0].stat().st_size)
            self.assertLess(report["median_delta_bytes"], report["median_full_bytes"] / 2)
            with self.assertRaisesRegex(ValueError, "duplicate base"):
                measure(paths[0], paths[1:2] * 3, horizon=80)

    def test_refuses_noncanonical_input(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "target"
            target.write_text(json.dumps(snapshot(5)))
            with self.assertRaisesRegex(ValueError, "not canonical"):
                measure(target, [], horizon=0)


if __name__ == "__main__":
    unittest.main()
