"""Replay compatibility and journal-backed artifact access across the owner upgrade."""
import base64
import hashlib
import json
import os
import uuid
from unittest.mock import patch

from house import council, maintenance, record_checkpoint
from house.__main__ import parser, run
from house.artifact_store import SCOPE, artifact_bytes
from house.record import Record
from tests.support import HouseCase
from tests.test_council import approval
from tests.test_wake_policy import approval as wake_approval


PATH = "reports/note.bin"
LEGACY = b"\x00old\xff"
NEW = b"new report\n"


def envelope(body):
    return {"sha256": hashlib.sha256(body).hexdigest(), "base64": base64.b64encode(body).decode()}


class ArtifactStoreTests(HouseCase):
    def setUp(self):
        ids = [uuid.UUID(int=1), uuid.UUID(council.APPROVED_HOUSE), uuid.UUID(int=2), uuid.UUID(int=3)]
        with patch("house.record.time.time", return_value=1797500000), patch(
                "house.record.uuid.uuid4", side_effect=ids):
            super().setUp()
            self.legacy_finish = self.finish("legacy", LEGACY)
            self.learn("old-lesson", LEGACY)

    def finish(self, task, body):
        self.record.append("task", "alice", {"task": task, "title": task, "description": "Fixture"},
                           request=f"create-{task}")
        self.record.append("claim", "alice", {"task": task, "token": task, "expect": 0, "seconds": 60},
                           request=f"claim-{task}")
        return self.record.append("finish", "alice", {"task": task, "token": task, "result": "Filed",
            "artifacts": {PATH: envelope(body), "empty": envelope(b"")}}, request=f"finish-{task}")["sequence"]

    def learn(self, lesson, body):
        return self.record.append("learn", "alice", {"lesson": lesson, "key": lesson, "claim": "Fixture",
            "evidence": "See file", "artifacts": {PATH: envelope(body)}}, request=f"learn-{lesson}")["sequence"]

    def migrate(self, scope, extra=()):
        state = self.record.read_state()
        old = maintenance.protected_manifest(state)
        manifest = {name: old.get(name, "1" * 64) for name in old.keys() | maintenance.OWNER_MODULES | set(extra)}
        return self.record.append("owner-migrate", "alice", {
            "scope": scope, "house": state["house_id"], "owner_id": council.OWNER_ID,
            "approval_sha256": maintenance.SOURCES.get(scope, "2" * 64), "source_head": "3" * 40,
            "source_sha256": "4" * 64, "protected_files": manifest,
            "previous_manifest_sha256": maintenance.fingerprint(old), "previous_runtime_sha256": "5" * 64,
            "runtime_sha256": "6" * 64, "test_output_sha256": "7" * 64, "test_count": 1},
            request=scope)["sequence"]

    def authorize_upgrade(self):
        # Use the real owner gates, with the earlier great-work rule transition
        # stubbed so this fixture needs no unrelated shelf history.
        course = patch.object(maintenance, "enact_great_work")
        course.start()
        self.addCleanup(course.stop)
        self.record.append("council-authorize", "alice", approval())
        self.record.append("council-wake-authorize", "alice", wake_approval())
        self.migrate(maintenance.COURSE_SCOPE, maintenance.COURSE_MODULES)

    def test_pre_migration_replay_matches_original_reducer_bytes(self):
        cold = Record(self.repo, checkpoint_dir=None)
        state = cold.read_state()
        actual = json.dumps(state, separators=(",", ":")).encode()
        # Compact state from replaying this exact journal with the original reducer at bacc98ef35.
        self.assertEqual(hashlib.sha256(actual).hexdigest(),
                         "09e7e90bbf3a5a94ff944dd7301689aeebcbc7d79bc911d6fab6841ba7569968")
        self.assertEqual(artifact_bytes(cold, state, "legacy", PATH), LEGACY)

    def test_migration_replays_from_checkpoint_and_resolves_old_and_new_artifacts(self):
        self.authorize_upgrade()
        folder = self.root / "checkpoint"
        folder.mkdir(mode=0o700)
        key = folder / record_checkpoint.KEY_NAME
        key.write_bytes(b"x" * 32)
        key.chmod(0o600)
        before = Record(self.repo, checkpoint_dir=folder).read_state()
        self.assertIn("base64", before["tasks"]["legacy"]["artifacts"][PATH])
        os.utime(folder / record_checkpoint.CHECKPOINT_NAME, (1, 1))
        migration = self.migrate(SCOPE)
        new_finish = self.finish("new", NEW)
        new_lesson = self.learn("new-lesson", NEW)

        cold = Record(self.repo, checkpoint_dir=folder)
        with patch.object(cold, "_read_verified_commit_stream", wraps=cold._read_verified_commit_stream) as stream:
            state = cold.read_state()
        stream.assert_called_once()
        self.assertEqual(stream.call_args.args[1], migration - 1)
        self.assertEqual(Record(self.repo, checkpoint_dir=None).read()[0], state)
        sealed = Record(self.repo, checkpoint_dir=folder)
        with patch.object(sealed, "_read_verified_commit_stream", side_effect=AssertionError("journal replay")):
            self.assertEqual(sealed.read_state(), state)
        self.assertNotIn('"base64"', json.dumps(state["tasks"]))
        self.assertNotIn('"base64"', json.dumps(state["lessons"]["new-lesson"]))
        for task, body, seq in (("legacy", LEGACY, self.legacy_finish), ("new", NEW, new_finish)):
            with self.subTest(task=task):
                self.assertEqual(state["tasks"][task]["artifacts"][PATH], {
                    "sha256": envelope(body)["sha256"], "size": len(body), "sequence": seq})
                with patch.object(cold, "_read_verified_events_slice", wraps=cold._read_verified_events_slice) as read:
                    self.assertEqual(artifact_bytes(cold, state, task, PATH), body)
                self.assertEqual(read.call_count, 1)
                self.assertEqual(read.call_args.args[1:], (seq - 1, seq))
                self.assertEqual(artifact_bytes(cold, state, task, "empty"), b"")
                page, _ = cold.read_page("alice", after=seq - 1, limit=1)
                self.assertEqual(page["events"][0]["data"]["artifacts"][PATH], {"sha256": envelope(body)["sha256"]})

        self.assertEqual(envelope(LEGACY), state["lessons"]["old-lesson"]["artifacts"][PATH],
                         "an earlier lesson keeps its inline bytes")
        self.assertEqual(state["lessons"]["new-lesson"]["artifacts"][PATH]["sequence"], new_lesson)
        for lesson, body in (("old-lesson", LEGACY), ("new-lesson", NEW)):
            args = parser().parse_args(["--repo", str(self.repo), "lesson", lesson, "--as", "alice",
                                        "--artifact", PATH, "--output", "unused"])
            self.assertEqual(run(args)["artifact"], {"name": PATH, **envelope(body)})
        dest = self.root / "extracted"
        run(parser().parse_args(["--repo", str(self.repo), "extract", "legacy", str(dest)]))
        self.assertEqual((dest / PATH).read_bytes(), LEGACY)

    def test_digest_size_and_event_binding_are_checked_on_read(self):
        self.authorize_upgrade()
        self.migrate(SCOPE)
        other = self.finish("other", LEGACY)
        for replacement, error in (({"sha256": "0" * 64}, "digest mismatch"),
                                   ({"size": 0}, "size mismatch"),
                                   ({"sequence": other}, "different journal event")):
            state = self.record.read_state()
            state["tasks"]["legacy"]["artifacts"][PATH].update(replacement)
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, error):
                artifact_bytes(self.record, state, "legacy", PATH)
