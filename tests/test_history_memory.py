"""The disk-backed path keeps closed history out of an append's builders."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from house import history_companion_ranges as ranges, publish
from house.history_portion_publish import RunPortionArchive, blob_signature
from house.history_source import SegmentedViews
from house.history_writer_store import WriterStore
from house.history_journal import VerifiedJournal
from house.public_history import Encoder
from house.record import REF
from tests.support import HouseCase
from tests.test_history_runs import IDENTITY, fixture
from house.public_history import decode


def writer_state(private, **changes):
    with WriterStore(private) as writer:
        cache = writer.load()
        if changes:
            cache.update(changes)
            writer.save(cache)
        return {**cache, "nodes": cache["nodes"][:]}


class HistoryMemoryTests(unittest.TestCase):
    def source(self, count, private, cache=None):
        if cache is None:
            cache = {}
        identity = {**IDENTITY, "journal_head": f"{count:040x}"}
        encoder = Encoder(chunked=True)
        refs = []
        for frame in decode(fixture(count))["frames"]:
            frame["at"] = 4000+frame["seq"]
            refs.append(encoder.value(frame))
            encoder.appended(refs)
        encoder.temporary()
        root = encoder.intern({"version": 1, **identity, "frames": encoder.sequence(refs)})
        body, parts, _ = publish.seal_history_parts(private, cache, encoder.nodes, encoder.mark, root, disk=True)
        return body, parts, identity

    def prepare(self, count, private, cache=None):
        body, parts, identity = self.source(count, private, cache)
        files, checkpoint, visit = publish.prepare_history_fragments(
            body, parts, None, identity, count, private, ranged=True, archive_requested=True, bounded_runs=True, disk=True)
        publish.save_companion_checkpoint(private, checkpoint)
        return {name: blob_signature(value) for name, value in {**files, **parts, "history.json": body}.items()}, visit

    def test_part_and_range_boundary_reuse_matches_cold(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(publish, "PART_TARGET", 1500), \
                patch.object(ranges, "RANGE_FRAMES", 256), patch.object(ranges, "LOOKBACK", 2):
            root = Path(folder)
            cache = {}
            self.prepare(255, root / "warm", cache)
            self.prepare(260, root / "warm", cache)
            self.assertGreater(len(cache["parts"]), 1)
            original = RunPortionArchive.encode
            intervals = []

            def encode(archive, first, stop):
                intervals.append((first, stop))
                return original(archive, first, stop)

            with patch.object(RunPortionArchive, "encode", encode), \
                    patch.object(ranges, "open_range", wraps=ranges.open_range) as opened:
                warm = self.prepare(280, root / "warm", cache)
            self.assertEqual(intervals, [(256, 280)])
            self.assertEqual(opened.call_count, 2)
            self.assertEqual(warm, self.prepare(280, root / "cold"))

            blocks = root / "warm" / "history-run-blocks"
            next(blocks.iterdir()).write_bytes(b"corrupt")
            for path in (root / "warm" / "history-portion-cache").glob("*.entry.json"):
                path.unlink()
            self.assertEqual(self.prepare(280, root / "warm", cache), warm)

    def test_sealed_receipts_reuse_ordered_index_and_refuse_changed_bytes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(publish, "PART_TARGET", 1500):
            root = Path(folder)
            body, parts, _ = self.source(256, root)
            first = SegmentedViews(body, parts, root / "segments")
            again = SegmentedViews(body, parts, root / "segments")
            self.assertEqual(first.prefix_digest(255), again.prefix_digest(255))
            self.assertEqual(again.nodes.decoded, 0)
            self.assertEqual(again.nodes.reused, len(parts))
            blob = next(iter(parts.values()))
            blob.path.write_bytes(b"x"*len(blob))
            with self.assertRaisesRegex(ValueError, "blob changed|does not match"):
                SegmentedViews(body, parts, root / "segments")

    def test_disk_writer_keeps_node_order_and_retires_temporary_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cache = publish.new_cache("writer")
            with WriterStore(root) as disk:
                disk.initialize(cache)
                current = Encoder(disk.nodes, disk.seen, chunked=True)
                expected = current.value({"z": 1, "a": [2, 3]})
                self.assertEqual(current.value({"a": [2, 3], "z": 1}), expected)
                current.temporary()
                current.value({"tail": "temporary"})
                current.forget()
                disk.save(cache)
            with WriterStore(root) as disk:
                restored = disk.load()
                self.assertEqual(list(restored["nodes"][expected["ref"]]), ["z", "a"])
                self.assertIsNone(restored["seen"].get('{"tail":"temporary"}'))
                disk.db.execute("UPDATE state SET digest=? WHERE id=0", (b"wrong",))
                self.assertIsNone(disk.load())


class PublicationJournalTests(HouseCase):
    def test_verified_spool_replays_only_the_suffix_and_resets_on_rewind(self):
        original = self.record.ref(REF)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "verified.sqlite3"
            with VerifiedJournal(path, self.record, "revision") as journal:
                _, events, _ = journal.read()
                previous = len(events)
            self.record.append("say", "bob", {"text": "append"})
            with (VerifiedJournal(path, self.record, "revision") as journal,
                  patch.object(self.record, "_replay_from", wraps=self.record._replay_from) as replay):
                state, events, _ = journal.read()
                self.assertEqual(len(replay.call_args.args[0]), 2)
                self.assertEqual(replay.call_args.args[1], 1)
                self.assertEqual(state["sequence"], previous+1)
                self.assertEqual(events[-1]["data"]["text"], "append")

            ref = self.record.ref
            with (VerifiedJournal(path, self.record, "revision") as journal,
                  patch.object(self.record, "ref", side_effect=lambda name: original if name == REF else ref(name)),
                  patch.object(self.record, "_replay_from", wraps=self.record._replay_from) as replay):
                state, events, head = journal.read()
                self.assertEqual(head, original)
                self.assertEqual(replay.call_args.args[1], 0)
                self.assertEqual(state["sequence"], previous)
                self.assertEqual(len(events), previous)
