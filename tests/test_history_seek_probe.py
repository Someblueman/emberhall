import unittest
from unittest.mock import patch

from house.public_history import decode, encode
from scripts.history_seek_probe import (block_cost, blocks, dependency_moment, dependency_portion,
                                       moment_projection, packed)


class HistorySeekProbeTests(unittest.TestCase):
    def fixture(self):
        return {"version": 1, "journal_head": "journal", "source_head": "source",
                "commits": [{"message": "public"}],
                "frames": [{"seq": i+1, "scars": [{"id": "crack"}] if i else [],
                            "tasks": [{"title": "earlier" if i < 3 else "later"}],
                            "rooms": [{"history": list(range(i+1))}]} for i in range(8)],
                "scars": {"crack": {"description": "unchanging"},
                          "future": {"description": "not yet present"}}}

    def test_all_frames_equal_across_concat_boundaries(self):
        full = self.fixture()
        with patch("house.public_history.CHUNK", 2):
            wire = encode(full, chunked=True)
        for index in range(8):
            candidate, reachable = dependency_moment(wire, index)
            self.assertEqual(decode(candidate), moment_projection(full, index))
            self.assertLess(len(reachable), len(wire["nodes"]))
            self.assertNotIn("future", decode(candidate)["scars"])
            self.assertEqual(packed(candidate), packed(dependency_moment(wire, index)[0]))

    def test_portion_preserves_every_frame_and_union_of_scars(self):
        full = self.fixture()
        with patch("house.public_history.CHUNK", 2):
            wire = encode(full, chunked=True)
        portion, _ = dependency_portion(wire, [0, 1, 2, 3])
        self.assertEqual(decode(portion), {**full, "frames": full["frames"][:4],
                                          "scars": {"crack": full["scars"]["crack"]}})
        with self.assertRaises(ValueError):
            dependency_portion(wire, [])

    def test_historical_wording_is_not_filled_from_latest(self):
        full = self.fixture()
        wire = encode(full, chunked=True)
        old, _ = dependency_moment(wire, 0)
        self.assertEqual(decode(old)["frames"][0]["tasks"][0]["title"], "earlier")
        self.assertEqual(decode(old)["scars"], {})

    def test_extraction_never_calls_the_full_decoder(self):
        wire = encode(self.fixture(), chunked=True)
        with patch("scripts.history_seek_probe.decode", side_effect=AssertionError("full load")):
            portion, _ = dependency_portion(wire, [0, 4, 7])
        self.assertEqual([frame["seq"] for frame in decode(portion)["frames"]], [1, 5, 8])

    def test_missing_and_invalid_indices_fail(self):
        wire = encode(self.fixture(), chunked=True)
        for index in (-1, 8, True, 1.5):
            with self.assertRaises(ValueError):
                dependency_moment(wire, index)

    def test_forward_reference_rejected_even_when_index_exists(self):
        wire = encode(self.fixture(), chunked=True)
        root = wire["nodes"][wire["root"]["ref"]]
        frames = wire["nodes"][root["frames"]["ref"]]
        frame_index = frames[0]["ref"]
        wire["nodes"][frame_index]["tasks"] = {"ref": wire["root"]["ref"]}
        with self.assertRaises(ValueError):
            dependency_moment(wire, 0)

    def test_missing_scar_catalogue_is_not_silently_omitted(self):
        wire = encode(self.fixture(), chunked=True)
        root = wire["nodes"][wire["root"]["ref"]]
        del wire["nodes"][root["scars"]["ref"]]["crack"]
        with self.assertRaises(KeyError):
            dependency_moment(wire, 1)

    def test_block_boundaries_and_duplicate_dependencies(self):
        self.assertEqual(block_cost([(0, 2, 10), (2, 4, 20)], [0, 1, 2, 2]),
                         {"requests": 2, "bytes": 30})
        nodes = [["x"*100], ["a"], ["b"]]
        ranges = blocks(nodes, 20)
        self.assertEqual(ranges[0][:2], (0, 1))
        self.assertEqual(sum(end-start for start, end, _ in ranges), len(nodes))
        self.assertEqual(sum(size for _, _, size in ranges),
                         sum(len(packed(nodes[start:end])) for start, end, _ in ranges))


if __name__ == "__main__":
    unittest.main()
