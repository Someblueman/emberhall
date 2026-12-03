"""Lossless independent portions, bounded reads and publication fencing."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import random
import unittest
from unittest.mock import patch

from house.history_portions import Archive, MAX_VISIT, decoded_work, json_bytes, read_portion, validate_listing
from house.public_history import decode, encode


def fixture(count=517):
    shared = {"rooms": [{"id": "archive", "history": [{"sequence": 1, "text": "earlier words"}]}],
              "literal": {"ref": 7}, "values": [False, None, 1.5, "é", ""]}
    return {"version": 1, "house_id": "house", "journal_head": "journal", "source_head": "source",
            "observed_at": 1000, "scars": {"a": {"title": "Not erased"}},
            "frames": [{"seq": i + 1, "at": i, **shared, "task": {"title": f"wording at {i + 1}"}}
                       for i in range(count)]}


class HistoryPortionTests(unittest.TestCase):
    def export(self, projection=None):
        archive = Archive(encode(projection or fixture(), chunked=True))
        files = {}
        listing = archive.export(files.__setitem__)
        return archive, listing, files

    def test_every_frame_and_metadata_survive_boundaries_exactly(self):
        original = fixture()
        archive, listing, files = self.export(original)
        self.assertEqual([(p["first"], p["last"]) for p in listing["portions"]], [(1, 256), (257, 512), (513, 517)])
        rebuilt = []
        for entry in listing["portions"]:
            projection = read_portion(listing, entry["first"], archive.identity, files.__getitem__)
            rebuilt.extend(projection["frames"])
            self.assertEqual({k: v for k, v in projection.items() if k != "frames"},
                             {k: v for k, v in original.items() if k != "frames"})
        self.assertEqual(rebuilt, original["frames"])
        self.assertEqual(self.export(original)[1:], (listing, files))

    def test_checked_in_public_projection_matches_existing_decoder(self):
        original = json.loads((Path(__file__).resolve().parents[1] / "site/history.json").read_bytes())
        archive, listing, files = self.export(original)
        rebuilt = []
        for entry in listing["portions"]:
            rebuilt.extend(read_portion(listing, entry["first"], archive.identity, files.__getitem__)["frames"])
        self.assertEqual(rebuilt, original["frames"])

    def test_repacked_portion_keeps_frames_and_allocation_count(self):
        original = fixture(12)
        rng = random.Random(0)
        phrase, story = (rng.randbytes(7000).hex() for _ in range(2))
        for frame in original["frames"]:
            frame["note"] = {"phrase": phrase, "id": frame["seq"]}
            frame["story"] = {"body": story, "id": frame["seq"]}
            frame["other"] = {"padding": rng.randbytes(16000).hex()}

        _, original_listing, _ = self.export(original)
        with patch("house.history_portions.REPACK_MIN_BYTES", 0):
            archive, listing, files = self.export(original)
            self.assertEqual(self.export(original)[1:], (listing, files))

        baseline, repacked = original_listing["portions"][0], listing["portions"][0]
        self.assertLess(repacked["bytes"], baseline["bytes"])
        self.assertEqual(repacked["slots"], baseline["slots"])
        self.assertEqual(listing["metadata"], original_listing["metadata"])
        self.assertEqual(read_portion(listing, 12, archive.identity, files.__getitem__), original)

    def test_missing_corrupt_oversized_and_mixed_publications_fail(self):
        archive, listing, files = self.export()
        with self.assertRaises(KeyError):
            read_portion(listing, 1, archive.identity, {}.__getitem__)
        with self.assertRaises(ValueError):
            read_portion(listing, 1, archive.identity, lambda path: b"broken")
        for key, value in [("bytes", 3_500_001), ("decoded_bytes", 32_000_001), ("first", 0),
                           ("last", 257), ("path", "../private"), ("bytes", True)]:
            altered = copy.deepcopy(listing)
            altered["portions"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                read_portion(altered, 1, archive.identity, files.__getitem__)
        for sequence in (0, 518, True):
            with self.assertRaises(ValueError):
                read_portion(listing, sequence, archive.identity, files.__getitem__)
        with self.assertRaises(ValueError):
            read_portion(listing, 1, {**archive.identity, "journal_head": "later"}, files.__getitem__)

    def replace_body(self, listing, files, raw, declared=None, metadata=False):
        listing = copy.deepcopy(listing)
        entry = listing["metadata"] if metadata else listing["portions"][0]
        body = gzip.compress(raw, mtime=0)
        digest = hashlib.sha256(body).hexdigest()
        entry.update(path=f"history-portions/{digest}.json.gz", sha256=digest, bytes=len(body),
                     decoded_bytes=len(raw) if declared is None else declared)
        return listing, {**files, entry["path"]: body}

    def test_hash_correct_but_wrong_interval_or_identity_is_rejected(self):
        archive, listing, files = self.export()
        entry = listing["metadata"]
        wire = json.loads(gzip.decompress(files[entry["path"]]))
        root = wire["nodes"][wire["root"]["ref"]]
        root["journal_head"] = "different"
        changed, changed_files = self.replace_body(listing, files, json_bytes(wire), metadata=True)
        with self.assertRaisesRegex(ValueError, "Mixed"):
            read_portion(changed, 1, archive.identity, changed_files.__getitem__)
        entry = listing["portions"][0]
        wire = json.loads(gzip.decompress(files[entry["path"]]))
        root = wire["nodes"][wire["root"]["ref"]]
        frame_ref = wire["nodes"][root["frames"]["ref"]][0]["ref"]
        for wrong_sequence in (99, True):
            wire["nodes"][frame_ref]["seq"] = wrong_sequence
            changed, changed_files = self.replace_body(listing, files, json_bytes(wire))
            with self.assertRaisesRegex(ValueError, "Wrong historical"):
                read_portion(changed, 1, archive.identity, changed_files.__getitem__)

    def test_decompression_limit_and_trailing_gzip_are_rejected(self):
        archive, listing, files = self.export()
        changed, changed_files = self.replace_body(listing, files, b" " * 100_000, declared=100)
        with self.assertRaises(ValueError):
            read_portion(changed, 1, archive.identity, changed_files.__getitem__)
        entry = listing["portions"][0]
        body = files[entry["path"]] + gzip.compress(b"trailing")
        digest = hashlib.sha256(body).hexdigest()
        entry.update(path=f"history-portions/{digest}.json.gz", sha256=digest, bytes=len(body))
        with self.assertRaises(ValueError):
            read_portion(listing, 1, archive.identity, {**files, entry["path"]: body}.__getitem__)

    def test_completed_portions_reuse_bytes_when_publication_advances(self):
        original = fixture()
        _, before, before_files = self.export(original)
        later = fixture(518)
        later.update(journal_head="new journal", source_head="new source", observed_at=2000)
        archive, after, after_files = self.export(later)
        self.assertEqual(before["portions"][:2], after["portions"][:2])
        self.assertNotEqual(before["metadata"], after["metadata"])
        for entry in before["portions"][:2]:
            self.assertEqual(before_files[entry["path"]], after_files[entry["path"]])
        self.assertEqual(read_portion(after, 256, archive.identity, after_files.__getitem__)["journal_head"], "new journal")
        mixed = {**after, "metadata": before["metadata"]}
        with self.assertRaisesRegex(ValueError, "Mixed"):
            read_portion(mixed, 256, archive.identity, {**after_files, **before_files}.__getitem__)

    def test_byte_budget_splits_and_single_frame_failure_is_explicit(self):
        original = fixture(40)
        # Force a size split without depending on compression ratios or timing.
        real = Archive.portion

        def limited(archive, first, stop):
            if stop - first > 10:
                raise ValueError("Portion exceeds byte budget")
            return real(archive, first, stop)

        with patch.object(Archive, "portion", limited):
            archive, listing, files = self.export(original)
        self.assertEqual(len(listing["portions"]), 4)
        validate_listing(listing, archive.identity)
        with patch("house.history_portions.MAX_COMPRESSED", 1), self.assertRaisesRegex(ValueError, "byte budget"):
            self.export(fixture(1))

    def test_invalid_dag_is_not_repaired_or_silently_substituted(self):
        wire = encode(fixture(2), chunked=True)
        wire["nodes"][0] = {"future": {"ref": 1}}
        with self.assertRaises(ValueError):
            Archive(wire)
        original = fixture(3)
        original["frames"][1]["seq"] = 9
        with self.assertRaises(ValueError):
            self.export(original)

    def test_tiny_exponential_concat_is_rejected_before_decoding(self):
        nodes = [[0]]
        for i in range(30):
            nodes.append([[i, i]])
        with self.assertRaisesRegex(ValueError, "allocation budget"):
            decoded_work({"version": 4, "parts": [], "nodes": nodes})

    def test_combined_cold_visit_budget_includes_metadata_and_listing(self):
        archive, listing, _ = self.export()
        listing["metadata"]["bytes"] = MAX_VISIT // 2
        listing["portions"][0]["bytes"] = MAX_VISIT // 2
        with self.assertRaisesRegex(ValueError, "Cold visit"):
            validate_listing(listing, archive.identity)

    def test_export_splits_for_combined_metadata_allocation(self):
        archive = Archive(encode(fixture(40), chunked=True))
        entry, _ = archive.portion(0, 40)
        metadata, _ = archive.metadata()
        limit = entry["slots"] + metadata["slots"] - 1
        with patch("house.history_portions.MAX_SLOTS", limit):
            listing = archive.export(lambda path, body: None)
        self.assertGreater(len(listing["portions"]), 1)


if __name__ == "__main__":
    unittest.main()
