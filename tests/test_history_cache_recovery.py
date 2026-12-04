"""Private publisher data must repair itself against the same public inputs."""
import array
import fcntl
import hashlib
import json
import marshal
import sqlite3
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from contextlib import closing
from unittest.mock import patch

from house import craft_outcomes, history_companion_ranges as ranges, history_journal, publish
from house.history_cache import KEY_NAME, seal
from house.history_companion_publish import read_private_state, save_private_state
from house.history_portions import json_bytes
from house.history_portion_publish import FileBlob, RunPortionArchive, file_stamp
from house.history_source import SegmentedViews
from house.history_writer_store import InvalidWriterCache, WriterStore, fingerprint, read_checkpoint, write_checkpoint
from house.home_work import git
from house.public_history import Encoder, decode
from tests import test_history_memory
from tests.support import HouseCase


BOUNDED_RENDERER = ('"history-portions.json"; "history-companion-ranges.json"; '
                    '"history-runs/"; historyContractVersion===3; "archive.json";')


def committed_site(repo, renderer="fixture"):
    (repo / "site").mkdir()
    for name in ("index.html", "house.js", "house.css"):
        (repo / "site" / name).write_text(renderer if name == "house.js" else "fixture")
    git(repo, "add", "site")
    git(repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
        "commit", "-m", "Publication fixture")


class JournalRecoveryTests(HouseCase):
    def test_unsigned_legacy_and_writer_signed_by_old_importer_are_ignored(self):
        committed_site(self.repo)
        self.record.append("learn", "bob", {"lesson": "verified", "key": "verified",
                                           "claim": "Verified in Git", "evidence": "Recorded"})
        private = self.record.common / "house-home"
        private.mkdir()
        _, events, head = self.record.read()
        cache = publish.new_cache(publish.code_identity())
        publish.extend_cache(cache, events)
        cache.update(head=head, checked=publish.full_code_identity())
        node = next(node for node in cache["nodes"] if isinstance(node, dict) and node.get("claim") == "Verified in Git")
        node["claim"] = "Forged outside Git"
        cache["seen"] = {json.dumps(node, sort_keys=True, separators=(",", ":")): i
                         for i, node in enumerate(cache["nodes"])}
        legacy = private / "history-cache.marshal"
        legacy.write_bytes(marshal.dumps(cache))
        with WriterStore(private) as writer:
            # Simulate the old importer signing its copy of the forged nodes.
            writer.initialize(publish.new_cache("empty"))
            writer.db.executemany("INSERT INTO nodes VALUES (?, ?, ?, ?)", (
                writer.row(i, fingerprint(key), cache["nodes"][i]) for key, i in cache["seen"].items()))
            state = {k: v for k, v in cache.items() if k not in ("nodes", "seen")}
            info = legacy.stat()
            body = marshal.dumps((state, len(cache["nodes"]),
                                  (info.st_ino, info.st_size, info.st_mtime_ns), writer.generation))
            write_checkpoint(writer.db, "state", body, key=writer.key)
            writer.db.commit()
        commit = publish.publish(self.record)["commit"]
        read = lambda name: self.record.git("show", commit+":"+name)
        history = decode(json.loads(read("history.json")), read)
        self.assertEqual(history["frames"][-1]["archive"][-1]["claim"], "Verified in Git")

    def test_state_with_only_a_recomputed_checksum_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "journal.sqlite3"
            with history_journal.VerifiedJournal(path, self.record, "test") as journal:
                original, _, _ = journal.read()
                head, state = read_checkpoint(journal.db, "checkpoint", key=journal.key, context=journal.scope)
                state["name"] = "Not written in Git"
                write_checkpoint(journal.db, "checkpoint", marshal.dumps((head, state)))
                journal.db.commit()
                self.assertEqual(journal.read()[0], original)

    def test_event_with_only_a_recomputed_checksum_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "journal.sqlite3"
            with history_journal.VerifiedJournal(path, self.record, "test") as journal:
                journal.read()
                expected = journal[-1]
                body = marshal.dumps({**expected, "actor": "forged"})
                journal.db.execute("UPDATE events SET digest=?,body=? WHERE seq=?",
                                   (hashlib.sha256(body).digest(), body, len(journal)))
                journal.db.commit()
                journal.read()
                self.assertEqual(journal[-1], expected)
                # Replacing only the body leaves the Git metadata intact, but
                # decoding a requested event must still check its digest.
                journal.db.execute("UPDATE events SET body=? WHERE seq=?", (body, len(journal)))
                with self.assertRaises(InvalidWriterCache):
                    journal[-1]

    def test_cold_stop_commits_batches_and_resumes_from_the_verified_prefix(self):
        for i in range(6):
            self.record.append("say", "bob", {"text": str(i)})
        with tempfile.TemporaryDirectory() as folder, patch.object(history_journal, "VERIFY_BATCH", 2):
            path = Path(folder) / "journal.sqlite3"
            original = self.record._replay_from
            attempts = []

            def stop(commits, done, state, events):
                attempts.append(list(commits))
                if len(attempts) == 2:
                    # Write one pending event to prove even a partial batch
                    # cannot get ahead of the committed Git prefix.
                    original(commits[:done+1], done, state, events)
                    raise InterruptedError("publisher stopped")
                return original(commits, done, state, events)

            with (history_journal.VerifiedJournal(path, self.record, "test") as journal,
                  patch.object(self.record, "_replay_from", side_effect=stop)):
                with self.assertRaises(InterruptedError):
                    journal.read()
            with (history_journal.VerifiedJournal(path, self.record, "test") as journal,
                  patch.object(self.record, "_replay_from", wraps=original) as replay):
                final, events, _ = journal.read()
                self.assertEqual(final["sequence"], len(events))
                self.assertEqual(replay.call_args_list[0].args[0], attempts[1])
                self.assertEqual(replay.call_args_list[0].args[1], 1)

    def test_warm_spool_checks_missing_earlier_git_objects(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "journal.sqlite3"
            with history_journal.VerifiedJournal(path, self.record, "test") as journal:
                journal.read()
                blob, = journal.db.execute("SELECT blob FROM events WHERE seq=1").fetchone()
                oid = blob.hex()
                loose = self.record.common / "objects" / oid[:2] / oid[2:]
                fixture = loose.read_bytes()
                loose.unlink()
                try:
                    with self.assertRaisesRegex(ValueError, "missing journal object"):
                        journal.read()
                finally:
                    loose.write_bytes(fixture)
                self.assertEqual(len(journal.read()[1]), len(self.record.read()[1]))

    def test_publisher_accepts_surrogate_in_private_lesson_id(self):
        committed_site(self.repo, BOUNDED_RENDERER)
        self.record.append("learn", "bob", {"lesson": "\ud800", "key": "private-id",
                                           "claim": "Public words", "evidence": "Recorded"})
        result = publish.publish(self.record)
        self.assertTrue(result["changed"])
        projection = decode(json.loads(self.record.git("show", result["commit"]+":history.json")),
                            lambda name: self.record.git("show", result["commit"]+":"+name))
        lesson = projection["frames"][-1]["archive"][-1]
        self.assertEqual(lesson["id"], projection["frames"][-1]["seq"])
        self.assertEqual(lesson["claim"], "Public words")

    def test_requested_event_with_damaged_body_rebuilds_in_normal_publish(self):
        committed_site(self.repo, BOUNDED_RENDERER)
        publish.publish(self.record)
        private = self.record.common / "house-home"
        path = private / "history-verified.sqlite3"
        with history_journal.VerifiedJournal(path, self.record, publish.full_code_identity()) as journal:
            journal.read()
            journal.db.execute("UPDATE events SET body=? WHERE seq=?", (b"damaged", len(journal)))
            journal.db.commit()
        self.record.append("say", "bob", {"text": "next"})
        result = publish.publish(self.record)
        self.assertTrue(result["changed"])
        self.assertEqual(json.loads(self.record.git("show", result["commit"]+":head.json"))["seq"], 4)

    def test_integer_body_in_checkpointed_craft_window_recovers(self):
        committed_site(self.repo, '"craft.json";')
        publish.publish(self.record)
        spool = self.record.common / "house-home" / "history-verified.sqlite3"
        with closing(sqlite3.connect(spool)) as db, db:
            db.execute("UPDATE events SET body=42 WHERE seq=(SELECT MAX(seq) FROM events)")
        self.record.append("say", "bob", {"text": "append"})
        result = publish.publish(self.record)
        craft = json.loads(self.record.git("show", result["commit"]+":craft.json"))
        self.assertEqual((craft["first"], craft["through"]), (1, 4))
        with closing(sqlite3.connect(spool)) as db:
            self.assertEqual(db.execute("SELECT typeof(body) FROM events WHERE seq=3").fetchone(), ("blob",))

    def test_craft_is_loaded_only_when_requested_and_has_a_byte_bound(self):
        committed_site(self.repo)
        with patch.object(history_journal.VerifiedJournal, "recent", side_effect=AssertionError("Craft disabled")):
            publish.publish(self.record)
        (self.repo / "site/house.js").write_text('"craft.json";')
        git(self.repo, "add", "site/house.js")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", "Enable Craft")
        self.record.append("say", "bob", {"text": "older "+500*"x"})
        self.record.append("say", "bob", {"text": "latest"})
        with patch.object(craft_outcomes, "PUBLIC_WINDOW_BYTES", 400):
            result = publish.publish(self.record)
        craft = json.loads(self.record.git("show", result["commit"]+":craft.json"))
        self.assertEqual((craft["first"], craft["through"]), (5, 5))

    def test_replay_reads_the_lesson_prefix_only_once(self):
        for seq in range(5):
            lesson = f"lesson-{seq}"
            self.record.append("learn", "bob", {"lesson": lesson, "key": lesson,
                                                "claim": "Claim", "evidence": "Recorded"})
        with tempfile.TemporaryDirectory() as folder:
            with history_journal.VerifiedJournal(Path(folder) / "journal.sqlite3", self.record, "test") as journal:
                _, events, _ = journal.read()
                cache = publish.new_cache("test")
                publish.extend_cache(cache, events[:4])
                with patch.object(journal, "update_lessons", wraps=journal.update_lessons) as update:
                    publish.extend_cache(cache, events, batch=2)
                self.assertEqual([call.args[1:] for call in update.call_args_list], [(0, 4), (4, 6), (6, 8)])
                cache_labels = update.call_args.args[0]
                self.assertEqual(cache_labels, {f"lesson-{i}": i+4 for i in range(5)})


class DerivativeRecoveryTests(unittest.TestCase):
    source = test_history_memory.HistoryMemoryTests.source
    prepare = test_history_memory.HistoryMemoryTests.prepare

    def test_tampered_offset_receipt_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(publish, "PART_TARGET", 1500):
            root = Path(folder)
            body, parts, _ = self.source(256, root)
            directory = root / "history-segment-cache"
            first = SegmentedViews(body, parts, directory)
            ref = first.frame_refs[0]
            index = next(i for i, stop in enumerate(first.nodes.starts[1:]) if stop > ref)
            path = directory / first.nodes.entries[index]["sha256"]
            payload = read_private_state(path, 16_000_000, key=first.key)
            receipt = list(marshal.loads(payload[32:]))
            positions = array.array("I")
            positions.frombytes(receipt[-1])
            i = 2*(ref-first.nodes.starts[index])
            positions[i+1] = positions[i]
            receipt[-1] = positions.tobytes()
            save_private_state(path, payload[:32]+marshal.dumps(tuple(receipt)))
            rebuilt = SegmentedViews(body, parts, directory)
            self.assertEqual(rebuilt.nodes.decoded, 1)
            self.assertEqual(rebuilt.nodes[ref], first.nodes[ref])
            self.assertEqual(rebuilt.prefix_digest(256), first.prefix_digest(256))

    def test_tampered_closed_range_run_block_and_portion_recover(self):
        with (tempfile.TemporaryDirectory() as folder, patch.object(ranges, "RANGE_FRAMES", 256),
              patch.object(ranges, "LOOKBACK", 2)):
            root = Path(folder)
            expected = self.prepare(280, root / "cold")
            warm = root / "warm"
            self.prepare(280, warm)
            checkpoint = publish.read_companion_checkpoint(warm)
            saved = marshal.loads(checkpoint[65+len(ranges.CHECKPOINT_TAG):])
            rooms, summary = saved["segments"][0]
            prefix, size, crc = rooms
            saved["segments"][0] = ((b"\xff"+prefix[1:], size, crc), summary)
            payload = ranges.CHECKPOINT_TAG+marshal.dumps(saved)
            inner = hashlib.sha256(payload).hexdigest().encode()+b"\n"+payload
            save_private_state(warm / publish.HISTORY_COMPANION_CACHE, inner)

            runs = next((warm / "history-run-blocks").iterdir())
            save_private_state(runs, marshal.dumps([None]*256))
            descriptor = next((warm / "history-portion-cache").glob("*.entry.json"))
            value = json.loads(descriptor.read_bytes())
            gzip = descriptor.with_name(descriptor.name.replace(".entry.json", ".json.gz"))
            bogus = b"not gzip"
            gzip.write_bytes(bogus)
            value["entry"]["bytes"] = len(bogus)
            value["entry"]["sha256"] = hashlib.sha256(bogus).hexdigest()
            value["blob_stat"] = file_stamp(gzip)
            value["blob_oid"] = history_journal.git_object(b"blob", bogus).hex()
            value.pop("checksum")
            value["checksum"] = seal(json_bytes(value)).hex()
            descriptor.write_bytes(json.dumps(value).encode())
            with patch.object(RunPortionArchive, "encode", autospec=True, side_effect=RunPortionArchive.encode) as repaired:
                self.assertEqual(self.prepare(280, warm), expected)
            self.assertIn((0, 256), [call.args[1:] for call in repaired.call_args_list])
            self.assertEqual(self.prepare(280, warm), expected)


class GitBlobRecoveryTests(HouseCase):
    def setUp(self):
        super().setUp()
        committed_site(self.repo)

    def test_forged_legacy_receipt_and_missing_previous_blob_do_not_block_publish(self):
        with patch.object(publish, "PART_TARGET", 800):
            for i in range(5):
                self.record.append("say", "bob", {"text": str(i)})
            previous = publish.publish(self.record)["commit"]
            body = json.loads(self.record.git("show", previous+":history.json"))
            entry = body["parts"][0]
            name, digest = entry["path"], entry["sha256"]
            oid = self.record.git("rev-parse", previous+":"+name).decode().strip()
            wrong = self.record.git("rev-parse", previous+":head.json").decode().strip()
            private = self.record.common / "house-home"
            receipt = private / "history-git-blobs"
            save_private_state(receipt, json.dumps([previous, {name: [digest, wrong]}]).encode())
            path = private / publish.PARTS_DIR / name.rsplit("/", 1)[-1]
            cached = FileBlob(path, path.stat().st_size, digest, file_stamp(path), oid)
            self.assertEqual(publish.verified_previous_blobs(self.record, previous, {name: cached}), {name: oid})
            self.assertEqual(publish.verified_previous_blobs(self.record, previous, {"head.json": cached}), {})
            loose = self.record.common / "objects" / oid[:2] / oid[2:]
            loose.unlink()
            self.assertEqual(publish.verified_previous_blobs(self.record, previous, {name: cached}), {})
            orphan = private / publish.PARTS_DIR / ".portion-deadbeef"
            orphan.write_bytes(b"interrupted")
            unrelated = private / publish.PARTS_DIR / "other.tmp"
            unrelated.write_bytes(b"keep")
            self.record.append("say", "bob", {"text": "append"})
            current = publish.publish(self.record)["commit"]
            actual = self.record.git("show", current+":"+name)
            self.assertEqual(hashlib.sha256(actual).hexdigest(), digest)
            self.assertFalse(receipt.exists())
            self.assertFalse(orphan.exists())
            self.assertEqual(unrelated.read_bytes(), b"keep")

    def test_tree_retries_if_object_disappears_after_check(self):
        with patch.object(publish, "PART_TARGET", 800):
            for i in range(4):
                self.record.append("say", "bob", {"text": str(i)})
            publish.publish(self.record)
            self.record.append("say", "bob", {"text": "append"})
            original = publish.publication_tree
            retries = []
            def disappear(git, contents, temp, reused):
                retries.append(bool(reused))
                if reused:
                    raise subprocess.CalledProcessError(1, "write-tree")
                return original(git, contents, temp, reused)

            with patch.object(publish, "publication_tree", side_effect=disappear):
                self.assertTrue(publish.publish(self.record)["changed"])
            self.assertEqual(retries, [True, False])

    def test_same_head_repairs_a_missing_blob_even_when_all_listings_exist(self):
        for i in range(5):
            self.record.append("say", "bob", {"text": str(i)})
        with patch.object(publish, "PART_TARGET", 900):
            first = publish.publish(self.record)["commit"]
            body = json.loads(self.record.git("show", first+":history.json"))
            path = body["parts"][0]["path"]
            oid = self.record.git("rev-parse", first+":"+path).decode().strip()
            loose = self.record.common / "objects" / oid[:2] / oid[2:]
            loose.unlink()
            repaired = publish.publish(self.record)["commit"]
            self.assertTrue(loose.is_file())
            actual = self.record.git("show", repaired+":"+path)
            self.assertEqual(hashlib.sha256(actual).hexdigest(), body["parts"][0]["sha256"])

    def test_abandoned_staging_is_cleaned_and_a_locked_stage_survives(self):
        private = self.record.common / "house-home"
        private.mkdir()
        worker = self.script("""
import os
import sys
from house.publish import public_staging
from house.record import Record
with public_staging(Record(sys.argv[1]).common / "house-home") as (stage, _):
    (stage / "blob-1").write_bytes(b"abandoned")
    print(stage, flush=True)
    os._exit(0)
""")
        output, err = worker.communicate(timeout=10)
        self.assertEqual((worker.returncode, err), (0, ""))
        abandoned = Path(output.strip())
        self.assertTrue(abandoned.is_dir())
        live = private / "house-public-index-livefile"
        live.mkdir()
        unrelated = private / "house-public-index-old"
        unrelated.mkdir()
        with (live / "lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            publish.publish(self.record)
            self.assertFalse(abandoned.exists())
            self.assertTrue(live.exists())
            self.assertTrue(unrelated.exists())
        publish.publish(self.record)
        self.assertFalse(live.exists())

    def test_cleanup_waits_for_the_exclusive_publisher(self):
        private = self.record.common / "house-home"
        private.mkdir()
        orphan = private / ".portion-deadbeef"
        orphan.write_bytes(b"interrupted")
        with (private / "publisher.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            peer = self.script("""
import sys
from house.publish import publish
from house.record import Record
try:
    publish(Record(sys.argv[1]))
except BlockingIOError:
    print("publisher busy")
""")
            out, error = peer.communicate(timeout=10)
            self.assertEqual((peer.returncode, out.strip(), error), (0, "publisher busy", ""))
            self.assertTrue(orphan.exists())
        publish.publish(self.record)
        self.assertFalse(orphan.exists())


class PublisherRecoveryTests(HouseCase):
    def setUp(self):
        super().setUp()
        committed_site(self.repo, BOUNDED_RENDERER)
        self.private = self.record.common / "house-home"
        self.private.mkdir()

    def test_rebuild_retry_uses_a_fresh_writer_lookup(self):
        original = publish.advance_rebuild
        writers = []

        def fail_after_interning(*args, writer, **kwargs):
            writers.append(writer)
            if len(writers) == 1:
                writer.initialize(publish.new_cache("interrupted"))
                Encoder(writer.nodes, writer.seen, chunked=True).intern({"stale": 1})
                self.assertEqual(writer.seen.get('{"stale":1}'), 0)
                raise InvalidWriterCache("Failed after interning")
            self.assertIsNone(writer.seen.get('{"stale":1}'))
            return original(*args, writer=writer, **kwargs)

        with patch.object(publish, "advance_rebuild", side_effect=fail_after_interning):
            self.assertTrue(publish._advance(self.record, time.monotonic()+60)["promoted"])
        self.assertIsNot(*writers)
        with WriterStore(self.private) as writer:
            cache = writer.load()
            self.assertEqual(cache["context"]["replayed"], 3)
            self.assertGreater(len(cache["nodes"]), 0)

    def test_unusable_key_publishes_cold_and_matches_the_warm_git_tree(self):
        from house.body import export_inputs

        ref = "refs/heads/"+publish.BRANCH
        def fixed_inputs(record, observed_at=None, **kwargs):
            return export_inputs(record, 1_800_000_000.0, **kwargs)

        with patch.object(publish, "export_inputs", side_effect=fixed_inputs):
            prior = publish.publish(self.record)["commit"]
            self.record.append("say", "bob", {"text": "appended"})
            warm = publish.publish(self.record)["commit"]
            self.record.git("update-ref", ref, prior, warm)
            key_path = self.private / KEY_NAME
            key_path.unlink()
            key_path.mkdir()
            with (tempfile.TemporaryDirectory() as scratch, patch.object(tempfile, "tempdir", scratch),
                  patch.object(publish, "prepare_history_fragments", wraps=publish.prepare_history_fragments) as prep):
                cold = publish.publish(self.record)
                self.assertFalse(list(Path(scratch).glob("house-public-staging-*/house-public-index-*")))
                self.assertFalse(list(Path(scratch).glob("house-public-staging-*/rebuild")))
            self.assertTrue(prep.call_args.kwargs["cold"])
        self.assertEqual(cold["cache"], "cold")
        self.assertTrue(key_path.is_dir())
        self.assertFalse(list(self.private.glob("house-public-index-*")))
        self.assertEqual(self.record.git("rev-parse", warm+"^{tree}"),
                         self.record.git("rev-parse", cold["commit"]+"^{tree}"))

    def test_unusable_key_can_resume_an_interrupted_cold_build(self):
        (self.private / KEY_NAME).mkdir()
        for n in range(8):
            self.record.append("say", "bob", {"text": str(n)})
        replay = publish.replay

        def stopped(events, context, **options):
            if len(events) > 8:
                raise KeyboardInterrupt
            return replay(events, context, **options)

        with tempfile.TemporaryDirectory() as scratch, patch.object(tempfile, "tempdir", scratch):
            with (patch.object(publish, "CHECKPOINT_SECONDS", 0),
                  patch.object(publish, "replay", side_effect=stopped), self.assertRaises(KeyboardInterrupt)):
                publish.publish(self.record)
            work, = Path(scratch).glob("house-public-staging-*/rebuild")
            with WriterStore(work) as writer:
                self.assertEqual(writer.load()["context"]["replayed"], 8)
            with patch.object(publish, "replay_context", side_effect=AssertionError("must resume")):
                self.assertEqual(publish.publish(self.record)["cache"], "cold")
            self.assertFalse(work.exists())

    def test_optional_rebuild_lock_contention_keeps_a_successful_result(self):
        original = publish._publish

        def stale(*args, notes, **kwargs):
            result = original(*args, notes=notes, **kwargs)
            notes["stale"] = True
            return result

        with (patch.object(publish, "_publish", side_effect=stale),
              patch.object(publish, "_advance", side_effect=BlockingIOError("publisher busy"))):
            result = publish.publish(self.record)
        self.assertTrue(result["changed"])
        self.assertEqual(self.record.ref("refs/heads/"+publish.BRANCH), result["commit"])
        self.assertEqual(result["rebuild"], {"promoted": False, "error": "publisher busy"})


class CompanionRetentionRecoveryTests(HouseCase):
    def setUp(self):
        super().setUp()
        committed_site(self.repo, BOUNDED_RENDERER)
        for i in range(8):
            self.record.append("say", "bob", {"text": str(i)})

    def test_rebinds_closed_ranges_without_reopening_them_at_retention(self):
        with patch.object(ranges, "RANGE_FRAMES", 5):
            first = publish.publish(self.record)["commit"]
            previous = json.loads(self.record.git("show", first+":"+ranges.LISTING))
            self.record.append("say", "bob", {"text": "append"})
            with patch.object(ranges, "open_range", wraps=ranges.open_range) as opened:
                next_head = publish.publish(self.record)["commit"]
            self.assertEqual(len(opened.call_args_list), 2)
            for _, *companions in previous["ranges"]:
                for kind, descriptor in zip(ranges.KINDS, companions):
                    path = ranges.seal_listing(kind, descriptor, previous)["path"]
                    self.assertEqual(self.record.git("show", next_head+":"+path),
                                     self.record.git("show", first+":"+path))

    def test_late_retention_rejection_retries_with_cold_fragments(self):
        with patch.object(ranges, "RANGE_FRAMES", 5):
            publish.publish(self.record)
            self.record.append("say", "bob", {"text": "append"})
            original = publish.retain_history_companions
            calls = []

            def reject_once(contents, previous, **kwargs):
                calls.append(True)
                if len(calls) == 1:
                    raise ValueError("prepared cache failed retention")
                return original(contents, previous, **kwargs)

            with (patch.object(publish, "retain_history_companions", side_effect=reject_once),
                  patch.object(publish, "prepare_history_fragments", wraps=publish.prepare_history_fragments) as prepare):
                self.assertTrue(publish.publish(self.record)["changed"])
            self.assertEqual([call.kwargs["cold"] for call in prepare.call_args_list], [False, True])
