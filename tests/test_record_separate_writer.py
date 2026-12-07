"""Exercise a prepared journal writer alongside a disposable source checkout."""

import fcntl
from pathlib import Path

from house.record import REF, Record
from house.record_archive import prepare_archive
from tests.support import HouseCase


class SeparateWriterTests(HouseCase):
    def prepare(self, source=None):
        source = source or self.record
        seed = source.bundle(str(self.root / "seed.bundle"))
        prepared = prepare_archive(self.root / "seed.bundle", self.root / "prepared",
                                   expected_anchor=seed["anchor"], expected_head=seed["head"])
        return Path(prepared["hot"]), Path(prepared["cold"])

    def test_verified_reads_and_writes_use_the_prepared_writer(self):
        data = {"text": "Before the cut"}
        first = self.record.append("say", "alice", data, "old-message")
        old_state, old_events, old_head = self.record.read()
        hot, cold = self.prepare()
        source_ref = "refs/heads/source-tip"
        self.record.git("update-ref", source_ref, old_head)
        source_refs = self.record.git("for-each-ref")

        attached = Record(self.repo, journal_root=hot)
        self.assertEqual(attached.root, self.record.root)
        self.assertEqual(attached.common, self.record.common)
        self.assertEqual(attached.git("rev-parse", "--show-toplevel"),
                         self.record.git("rev-parse", "--show-toplevel"))
        self.assertEqual(attached.ref(source_ref), old_head)
        self.assertEqual(attached.read(), (old_state, old_events, old_head))
        receipt = attached.append("say", "alice", data, "old-message")
        self.assertEqual(receipt, {"request": "old-message", "sequence": first["sequence"],
                                   "replayed": True})

        new_data = {"text": "After the cut"}
        appended = attached.append("say", "alice", new_data, "new-message")
        self.assertEqual(attached.ref(REF), appended["head"])
        self.assertEqual(Record(hot).ref(REF), appended["head"])
        self.assertEqual(Record(cold).read(), (old_state, old_events, old_head))
        self.assertEqual(self.record.git("for-each-ref"), source_refs)
        with self.assertRaises(ValueError):
            self.record.git("cat-file", "-e", appended["head"])

        bundle = self.root / "extended.bundle"
        attached.bundle(str(bundle))
        control = Record(self.new_repo("stock-restore"))
        control.restore(str(bundle), self.foundation["anchor"])
        restored = control.read()
        self.assertEqual(restored, attached.read())
        self.assertEqual(restored, Record(self.repo, journal_root=hot).read())
        self.assertEqual(restored[1][:-1], old_events)
        self.assertEqual(restored[1][-1]["data"], new_data)

    def test_writer_lock_belongs_to_the_journal_repository(self):
        hot, _ = self.prepare()
        attached = Record(self.repo, journal_root=hot)
        with attached.locked(), (hot / "house-writer.lock").open("rb") as writer_lock:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(writer_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with (self.record.common / "house-writer.lock").open("rb") as source_lock:
                fcntl.flock(source_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_refuses_a_writer_behind_the_source(self):
        hot, _ = self.prepare()
        self.record.append("say", "alice", {"text": "After the cut"})
        with self.assertRaisesRegex(ValueError, "does not contain the source journal prefix"):
            Record(self.repo, journal_root=hot)

    def test_refuses_a_writer_from_another_foundation(self):
        other = Record(self.new_repo("other"))
        other.found("Other house", "Other rules")
        hot, _ = self.prepare(other)
        with self.assertRaisesRegex(ValueError, "foundation differs from source"):
            Record(self.repo, journal_root=hot)

    def test_refuses_a_nonbare_journal_root(self):
        with self.assertRaisesRegex(ValueError, "separate bare SHA-1 repository"):
            Record(self.repo, journal_root=self.repo)
