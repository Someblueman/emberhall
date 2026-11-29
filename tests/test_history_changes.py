import copy
import gzip
import hashlib
import itertools
from pathlib import Path
import random
import shutil
import tempfile
import json
import unittest
from unittest.mock import patch

from house.history_changes import build, javascript_oracle, open_index, packed, query, seal, validate, write_bundle
from house.public_history import encode

SOURCE = Path(__file__).resolve().parents[1]/"site/house.js"


def fixture(count=80):
    rng = random.Random(982)
    frames = []
    for i in range(count):
        seq = 2*i+1
        rooms = [{"id": "door", "name": "Door", "status": "open"}]
        if i % 9 not in (2, 3):
            rooms.append({"id": "parlor", "name": "Old name" if i < 40 else "New name",
                          "status": "closed" if i % 17 == 0 else "open"})
        projects = [{"id": "p", "title": "Project", "status": "active" if i < 60 else "done",
                     "milestones": [{"milestone": "First"}, {"milestone": "Second"}],
                     "completed": ([{"stage": 0, "sequence": 41}] if i >= 20 else [])+
                                  ([{"stage": 1, "sequence": 121}] if i >= 60 else [])}]
        if i % 11 < 5:
            projects.append({"id": "fallback", "title": "fallback", "status": "active"})
        frames.append({"seq": seq, "at": i, "rooms": rooms,
                       "tasks": [{"id": "t", "plain": "Earlier words" if i < 40 else "Later words"}],
                       "event": {"op": "finish" if rng.random() < .3 else "task", "title": "t"},
                       "shelf": {"projects": projects}})
    return {"version": 1, "journal_head": "public-journal", "source_head": "public-source",
            "frames": frames, "scars": {}}


class HistoryChangesTests(unittest.TestCase):
    def test_every_small_range_matches_actual_javascript(self):
        if not shutil.which("node"):
            self.skipTest("Node executes actual shipped reducer")
        full = fixture()
        value = build(full)
        validate(value, full["journal_head"], full["source_head"])
        queries = [(end, start) for end in range(80)
                   for start in (None, 0, 1, max(1, end*2-9), end*2, end*2+1, end*2+2, True)]
        expected = javascript_oracle(encode(full, chunked=True), queries, SOURCE)
        for args, result in zip(queries, expected):
            self.assertEqual(query(value, *args), result, args)

    def test_exhaustive_short_room_histories_match_actual_reducer(self):
        if not shutil.which("node"):
            self.skipTest("Node executes actual shipped reducer")
        full = {"version": 1, "journal_head": "j", "source_head": "s", "frames": [], "scars": {}}
        queries = []
        # Every five-frame history of absent / original / renamed room. This
        # covers sparse reappearance relative to every possible range baseline.
        for pattern in itertools.product((None, "Original", "Renamed"), repeat=5):
            first = len(full["frames"])
            for name in pattern:
                seq = len(full["frames"])+1
                full["frames"].append({"seq": seq, "tasks": [], "rooms":
                                       [] if name is None else [{"id": "r", "name": name}],
                                       "shelf": {"projects": []}})
            queries.extend((first+end, first+start+1) for end in range(5) for start in range(end+1))
        value = build(full)
        expected = javascript_oracle(encode(full, chunked=True), queries, SOURCE)
        self.assertEqual([query(value, *args) for args in queries], expected)

    def test_project_receipt_number_and_unicode_boundaries_match_javascript(self):
        if not shutil.which("node"):
            self.skipTest("Node executes actual shipped reducer")
        full = fixture(5)
        # JSON numbers with an integral decimal are still JavaScript integers;
        # booleans are not. A BOM-only title is whitespace to trim().
        full["frames"][0]["shelf"]["projects"] = []
        projects = [
            {"id": "p", "title": "\ufeff", "status": "active", "milestones": [{"milestone": None}],
             "completed": [{"stage": 0.0, "sequence": 3.0}]},
            {"id": "p", "title": "\x85", "status": "active", "milestones": [{}],
             "completed": [{"stage": False, "sequence": 5}]},
            {"id": "p", "title": "Valid", "status": "active", "milestones": [{}],
             "completed": [{"stage": 0, "sequence": True}]},
            {"id": "p", "title": "Valid", "status": "done", "milestones": [{}],
             "completed": [{"stage": 0, "sequence": 9}]},
        ]
        for frame, project in zip(full["frames"][1:], projects):
            frame["shelf"]["projects"] = [project]
        queries = [(i, start) for i in range(5) for start in (1, 1.0, 2.0, True, None)]
        value = build(full)
        validate(value, full["journal_head"], full["source_head"])
        expected = javascript_oracle(encode(full, chunked=True), queries, SOURCE)
        self.assertEqual([query(value, *args) for args in queries], expected)

    def test_room_reappearance_depends_on_range_baseline(self):
        full = fixture(4)
        room = {"id": "r", "name": "Same room"}
        for frame, rooms in zip(full["frames"], [[room], [], [], [room]]):
            frame["rooms"] = rooms
        value = build(full)
        # Seen before the gap: the old reducer does not forget the signature.
        self.assertEqual([r["seq"] for r in query(value, 3, 1)["rooms"]], [1])
        # Baseline was empty: the same reappearance must now be reported.
        self.assertEqual([r["seq"] for r in query(value, 3, 5)["rooms"]], [7])
        # Baseline contains room: a query crossing the gap still remembers it.
        self.assertEqual(query(value, 3, 3)["rooms"], [])

    def test_old_labels_and_dedup_are_scoped_to_range(self):
        full = fixture(8)
        for i, frame in enumerate(full["frames"]):
            frame["event"] = {"op": "finish", "title": "t"}
            frame["tasks"][0]["plain"] = f"Words at {i}"
        value = build(full)
        self.assertEqual(query(value, 7, 1)["tasks"], [{"title": "t", "seq": 1}])
        self.assertEqual(query(value, 7, 9)["tasks"], [{"title": "Words at 3", "seq": 9}])
        self.assertNotIn("Words at 7", str(query(value, 3, 1)))

    def test_empty_and_default_last_fifty_frames(self):
        full = fixture()
        value = build(full)
        self.assertEqual(query(value, 79)["count"], 50)
        self.assertEqual(query(value, 79)["startSeq"], 61)
        self.assertEqual(query(value, 79, 62)["startSeq"], 63)
        self.assertEqual(query(value, -1)["count"], 0)
        full["frames"] = []
        self.assertEqual(query(build(full), 0)["endSeq"], 0)

    def test_identity_corruption_and_byte_ceilings_fail_explicitly(self):
        full = fixture(4)
        value = build(full)
        for journal, source in (("other", "public-source"), ("public-journal", "other")):
            with self.assertRaises(ValueError):
                validate(value, journal, source)
        for change in (lambda v: v["sequences"].reverse(),
                       lambda v: v["rooms"][0].__setitem__(0, 100),
                       lambda v: v["rooms"][0].__setitem__(1, 100),
                       lambda v: v["rooms"][0][3].__setitem__("seq", 99)):
            broken = copy.deepcopy(value)
            change(broken)
            with self.assertRaises(ValueError):
                validate(broken, full["journal_head"], full["source_head"])
        with patch("house.history_changes.MAX_INDEX_BYTES", 10):
            with self.assertRaises(ValueError):
                build(full)
        with patch("house.history_changes.MAX_RESULT_BYTES", 10):
            with self.assertRaises(ValueError):
                query(value, 3)

    def test_sealed_index_roundtrip_and_determinism(self):
        value = build(fixture())
        listing, compressed = seal(value)
        self.assertEqual(seal(value), (listing, compressed))
        restored = open_index(listing, compressed, "public-journal", "public-source")
        self.assertEqual(restored, value)
        self.assertEqual(query(restored, 40, 3), query(value, 40, 3))

    def test_sealed_index_rejects_changed_source_path_bytes_and_size(self):
        listing, compressed = seal(build(fixture()))
        for change in (lambda v: v.__setitem__("source_head", "new-source"),
                       lambda v: v.__setitem__("journal_head", "new-journal"),
                       lambda v: v.__setitem__("path", "../other.json.gz"),
                       lambda v: v.__setitem__("compressed_bytes", len(compressed)+1),
                       lambda v: v.__setitem__("decoded_bytes", 1),
                       lambda v: v.__setitem__("decoded_bytes", 4_000_001)):
            bad = copy.deepcopy(listing)
            change(bad)
            with self.assertRaises(ValueError):
                open_index(bad, compressed, "public-journal", "public-source")
        with self.assertRaises(ValueError):
            open_index(listing, compressed[:-1], "public-journal", "public-source")
        bad_bytes = compressed[:10]+bytes([compressed[10]^1])+compressed[11:]
        with self.assertRaises(ValueError):
            open_index(listing, bad_bytes, "public-journal", "public-source")

    def test_bounded_decompression_rejects_bomb_and_trailing_members(self):
        value = build(fixture())
        listing, original = seal(value)
        for compressed, size in ((gzip.compress(b"x"*100000), 10),
                                 (original+original, listing["decoded_bytes"]),
                                 (gzip.compress(b"not json"), 8)):
            digest = hashlib.sha256(compressed).hexdigest()
            bad = {**listing, "path": f"history/changes-{digest}.json.gz", "sha256": digest,
                   "compressed_bytes": len(compressed), "decoded_bytes": size}
            with self.assertRaises(ValueError):
                open_index(bad, compressed, "public-journal", "public-source")

    def test_invalid_transport_shapes_fail_before_query(self):
        value = build(fixture())
        listing, compressed = seal(value)
        for bad in (None, [], "object", True):
            with self.assertRaises(ValueError):
                validate(bad, "public-journal", "public-source")
            with self.assertRaises(ValueError):
                open_index(bad, compressed, "public-journal", "public-source")
        for key in ("version", "compressed_bytes", "decoded_bytes"):
            with self.assertRaises(ValueError):
                open_index({**listing, key: True}, compressed, "public-journal", "public-source")
        with self.assertRaises(ValueError):
            validate({**value, "version": True}, "public-journal", "public-source")

    def test_export_is_complete_and_refuses_to_replace_existing_work(self):
        value = build(fixture())
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)/"bundle"
            files = write_bundle(value, output)
            listing = json.loads((output/"changes.json").read_bytes())
            restored = open_index(listing, (output/listing["path"]).read_bytes(),
                                  "public-journal", "public-source")
            self.assertEqual(restored, value)
            for path, receipt in files.items():
                body = (output/path).read_bytes()
                self.assertEqual(receipt["bytes"], len(body))
                self.assertEqual(receipt["sha256"], hashlib.sha256(body).hexdigest())
            (output/"unrelated").write_text("preserve")
            with self.assertRaises(FileExistsError):
                write_bundle(value, output)
            self.assertEqual((output/"unrelated").read_text(), "preserve")

    def test_query_answers_do_not_mutate_retained_index(self):
        value = build(fixture())
        before = packed(value)
        answer = query(value, 79, 1)
        for key in ("tasks", "rooms", "projects"):
            if answer[key]:
                answer[key][0]["seq"] = -1
        self.assertEqual(packed(value), before)

    def test_frame_sequence_order_and_deterministic_bytes(self):
        full = fixture(4)
        self.assertEqual(packed(build(full)), packed(build(copy.deepcopy(full))))
        for bad in (0, True, 1.5, 1):
            broken = copy.deepcopy(full)
            broken["frames"][1]["seq"] = bad
            with self.assertRaises(ValueError):
                build(broken)


if __name__ == "__main__":
    unittest.main()
