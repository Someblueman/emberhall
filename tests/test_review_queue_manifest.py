from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.review_queue_live_comparison import compare, read_manifest
from scripts.review_queue_manifest import export_manifest
from tests.test_review_queue_window import fixture


def fixture_with_journal(**options):
    data = fixture(**options)
    record, _, _, _ = data
    state, events, _ = record.read.return_value
    for event in events:
        payload = event["data"]
        if event["op"] == "life" and payload["kind"] == "run-start":
            state["life"]["runs"][payload["run"]]["started_sequence"] = event["sequence"]

    def stream(commits, start, through):
        return zip(commits[start:through], events[start:through])

    record._read_verified_commit_stream.side_effect = stream
    return data


class ReviewQueueManifestTests(unittest.TestCase):
    def export(self, directory, data):
        record, window, chunks, pickup = data
        with patch("scripts.review_queue_window.export_pickup_window", return_value=pickup):
            return export_manifest(record, Path("private-fixture"), window, iter(chunks), directory,
                                   runtime_sha256=chunks[0].runtime_sha256, source="fixture capture")

    def test_generated_pages_match_the_reader_and_look_back_to_earlier_starts(self):
        before = fixture_with_journal()
        after = fixture_with_journal(offset=100, archive="b" * 64, factor=0.3)
        with tempfile.TemporaryDirectory() as directory, patch("scripts.review_queue_manifest.PAGE_EVENTS", 10):
            before_path = self.export(directory, before)
            after_path = self.export(directory, after)
            for path, expected_wait in ((before_path, 10), (after_path, 3)):
                capture, runs, report = read_manifest(path)
                self.assertTrue(capture["complete"])
                self.assertTrue(capture["pickup_runtime"]["complete"])
                self.assertEqual(report["window"][1], capture["pickup_runtime"]["verified_through"])
                self.assertEqual(20, report["non_review_runs"])
                self.assertEqual([expected_wait] * 20, list(runs.values()))
            manifest = json.loads(after_path.read_text())
            pages = manifest["pages"]
            self.assertGreater(len(pages), 1)
            self.assertLess(pages[0]["after"], after[1][0] - 1)
            page = json.loads((after_path.parent / pages[0]["file"]).read_text())
            self.assertEqual(pages[1]["after"], page["through"])
            self.assertTrue(all(event["sequence"] < after[1][0] for event in page["events"]))
            witness = json.loads(after_path.with_name("witness.json").read_text())
            self.assertEqual(after[3]["verified_head"], witness["verified_window_head"])
            self.assertEqual(witness["verified_window_head"], manifest["capture"]["pickup_runtime"]["verified_head"])
            self.assertEqual("pass", compare(read_manifest(before_path), read_manifest(after_path))["verdict"])

    def test_export_identifies_pickup_runs_that_began_before_the_captured_process(self):
        before = fixture_with_journal()
        for readable, expected in ((True, "indeterminate"), (False, "fail")):
            with self.subTest(readable=readable), tempfile.TemporaryDirectory() as directory:
                after = fixture_with_journal(offset=100, archive="b" * 64, factor=0.3, readable=readable)
                _, _, chunks, pickup = after
                restarted = replace(chunks[0].process, started_at=111)
                first, second = chunks[0].review_phases
                chunks[0] = replace(chunks[0], process=restarted,
                                    review_phases=(replace(first, source_review_wall_start=112), second))
                chunks[1] = replace(chunks[1], process=restarted)

                before_manifest = read_manifest(self.export(directory, before))
                after_manifest = read_manifest(self.export(directory, after))
                result = compare(before_manifest, after_manifest)
                self.assertEqual(expected, result["verdict"])
                runtime = result["pickup_runtime"]["after"]
                self.assertFalse(runtime["complete"])
                self.assertEqual(dict.fromkeys(pickup["pickup"], "run began before coordinator start"),
                                 runtime["outside_process"])

    def test_changed_prefix_rejects_the_export_before_writing(self):
        data = fixture_with_journal()
        record, _, _, _ = data
        state, commits, head = record._verified_state.return_value
        record._verified_state.side_effect = [
            (state, commits, head),
            (state, [*commits[:-1], "replacement"], "replacement"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "journal prefix changed"):
                self.export(directory, data)
            self.assertEqual([], list(Path(directory).iterdir()))

    def test_incomplete_export_preserves_a_verified_safety_failure(self):
        before = fixture_with_journal()
        after = fixture_with_journal(offset=100, archive="b" * 64, factor=0.3, readable=False)
        after[2].pop(0)
        with tempfile.TemporaryDirectory() as directory:
            before_manifest = read_manifest(self.export(directory, before))
            after_manifest = read_manifest(self.export(directory, after))
        self.assertFalse(after_manifest[0]["complete"])
        self.assertEqual(1, after_manifest[0]["safety"]["unreadable_reviews_admitted"])
        self.assertEqual("fail", compare(before_manifest, after_manifest)["verdict"])
