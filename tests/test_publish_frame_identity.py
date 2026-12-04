"""The history cache survives code changes that do not change a frame (29 November)."""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from house import publish as publisher
from house.history_writer_store import WriterStore
from tests.support import HouseCase
from tests.test_history_memory import writer_state


def sources(**changed):
    base = {name: name.encode() for name in publisher.FRAME_MODULES + ("home.py", "mailbox_jobs.py")}
    return sorted((base | {name: body.encode() for name, body in changed.items()}).items())


class FrameIdentityTests(HouseCase):
    def test_only_frame_modules_and_the_format_change_the_identity(self):
        with patch("house.publish._house_sources", return_value=sources()):
            base, full = publisher.code_identity(), publisher.full_code_identity()
        with patch("house.publish._house_sources", return_value=sources(**{"home.py": "x", "mailbox_jobs.py": "y"})):
            self.assertEqual(base, publisher.code_identity(), "coordinator and mailbox changes keep the history")
            self.assertNotEqual(full, publisher.full_code_identity())
        with patch("house.publish._house_sources", return_value=sources(**{"body.py": "changed"})):
            self.assertNotEqual(base, publisher.code_identity())
        with patch("house.publish._house_sources", return_value=sources()), \
                patch("house.publish.CACHE_FORMAT", publisher.CACHE_FORMAT + 1):
            self.assertNotEqual(base, publisher.code_identity())

    def test_the_installed_runtime_archive_is_read_when_running_from_it(self):
        import zipfile
        archive = Path(tempfile.mkdtemp(dir=self.root)) / "runtime-x.pyz"
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("house/body.py", b"one")
            zipped.writestr("house/sub/skip.py", b"no")
            zipped.writestr("__main__.py", b"no")
        with patch("house.watch_recovery.RUNTIME", archive):
            self.assertEqual([("body.py", b"one")], publisher._house_sources())


class FrameCheckTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.private = Path(tempfile.mkdtemp(dir=self.root))
        for number in range(6):
            self.record.append("say", "alice", {"text": f"said {number}"})

    def build(self, full, notes=None):
        with patch("house.publish.code_identity", return_value="frames"), \
                patch("house.publish.full_code_identity", return_value=full):
            return publisher._history_with_cache(self.record, self.private, 1_800_000_000.0, notes=notes)

    def cached(self):
        return writer_state(self.private)

    def test_other_code_changes_keep_the_cache_once_its_first_frames_agree(self):
        self.build("code-1")
        self.assertEqual("code-1", self.cached()["checked"])
        self.record.append("say", "bob", {"text": "after the upgrade"})
        notes = {}
        with patch("house.publish.frames_agree", wraps=publisher.frames_agree) as agree:
            _, summary, _, _ = self.build("code-2", notes)
            self.build("code-2")
        self.assertFalse(notes["stale"], "no rebuild for a change that leaves the frames alone")
        self.assertEqual(1, agree.call_count, "checked once per code change, then remembered")
        self.assertEqual("code-2", self.cached()["checked"])
        self.assertEqual(len(self.record.read()[1]), summary["seq"])

    def test_first_frames_that_differ_make_the_cache_stale_until_the_rebuild_replaces_it(self):
        self.build("code-1")
        notes = {}
        with patch("house.publish.frames_agree", return_value=False) as agree:
            self.build("code-2", notes)
            self.assertTrue(notes["stale"])
            self.assertEqual("frames-differ:frames", self.cached()["code"])
            notes = {}
            self.build("code-2", notes)
        self.assertTrue(notes["stale"])
        self.assertEqual(1, agree.call_count, "a failed check is not repeated on every publication")
        with patch("house.publish.code_identity", return_value="frames"), \
                patch("house.publish.full_code_identity", return_value="code-2"):
            result = publisher._advance(self.record, time.monotonic() + 60, private=self.private)
        self.assertTrue(result["promoted"])
        self.assertEqual(("frames", "code-2"), (self.cached()["code"], self.cached()["checked"]))

    def test_a_rebuild_whose_first_frames_differ_starts_again(self):
        self.build("code-1")
        shutil.copyfile(self.private / WriterStore.NAME, self.private / WriterStore.REBUILD_NAME)
        self.record.append("say", "bob", {"text": "after"})
        with patch("house.publish.code_identity", return_value="frames"), \
                patch("house.publish.full_code_identity", return_value="code-2"), \
                patch("house.publish.frames_agree", return_value=False) as agree, \
                patch("house.publish.new_cache", wraps=publisher.new_cache) as fresh:
            result = publisher._advance(self.record, time.monotonic() + 60, private=self.private)
        self.assertEqual(1, agree.call_count)
        self.assertEqual(1, fresh.call_count, "the partial rebuild is discarded")
        self.assertTrue(result["promoted"])
        self.assertEqual("code-2", self.cached()["checked"])

    def test_going_back_to_the_first_code_does_not_make_a_mixed_history_current(self):
        with patch("house.publish.code_identity", return_value="frames-a"), \
                patch("house.publish.full_code_identity", return_value="code-a"):
            publisher._history_with_cache(self.record, self.private, 1_800_000_000.0)
        self.record.append("say", "bob", {"text": "added by B"})
        with patch("house.publish.code_identity", return_value="frames-b"), \
                patch("house.publish.full_code_identity", return_value="code-b"):
            publisher._history_with_cache(self.record, self.private, 1_800_000_000.0)
        self.assertEqual("mixed:frames-a", self.cached()["code"])
        notes = {}
        with patch("house.publish.code_identity", return_value="frames-a"), \
                patch("house.publish.full_code_identity", return_value="code-a"):
            publisher._history_with_cache(self.record, self.private, 1_800_000_000.0, notes=notes)
        self.assertTrue(notes["stale"], "B's frames stay behind until a fresh rebuild")

    def test_the_verdict_is_kept_when_the_publication_then_fails(self):
        self.build("code-1")
        self.record.append("say", "bob", {"text": "after"})
        with patch("house.publish.frames_agree", return_value=False), \
                patch("house.publish.extend_cache", side_effect=KeyError("boom")):
            with self.assertRaises(KeyError):
                self.build("code-2")
        self.assertEqual("frames-differ:frames", self.cached()["code"])
        with patch("house.publish.frames_agree", wraps=publisher.frames_agree) as agree:
            notes = {}
            self.build("code-2", notes)
        self.assertEqual(0, agree.call_count)
        self.assertTrue(notes["stale"])

    def test_frames_agree_tells_true_from_one_and_counts_key_order(self):
        def fresh_with(frames, nodes):
            def extend(cache, events, **options):
                cache["frames"], cache["nodes"] = frames, nodes
            return extend
        cache = {"code": "frames", "context": {"replayed": 1}, "frames": [1], "nodes": [{"a": 1, "b": 2}]}
        with patch("house.publish.extend_cache", side_effect=fresh_with([True], [{"a": 1, "b": 2}])):
            self.assertFalse(publisher.frames_agree(cache, [{}]))
        with patch("house.publish.extend_cache", side_effect=fresh_with([1], [{"b": 2, "a": 1}])):
            self.assertFalse(publisher.frames_agree(cache, [{}]))
        with patch("house.publish.extend_cache", side_effect=fresh_with([1], [{"a": 1, "b": 2}])):
            self.assertTrue(publisher.frames_agree(cache, [{}]))

    def test_frames_agree_finds_a_changed_frame(self):
        self.build("code-1")
        _, events, *_ = publisher.export_inputs(self.record)
        cache = self.cached()
        self.assertTrue(publisher.frames_agree(cache, events))
        cache["frames"][0] = "tampered"
        self.assertFalse(publisher.frames_agree(cache, events))
