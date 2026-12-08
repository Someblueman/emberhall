"""Exercise a prepared journal writer alongside a disposable source checkout."""

import fcntl
from pathlib import Path

from house import watch
from house.mailbox_jobs import ReaderRecord
from house.record import REF, Record
from house.record_archive import prepare_archive
from house.record_cut import SELECTION, select_cut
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


class SelectedWriterTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.cuts = self.record.common / "house-home" / "journal-cuts"

    def select(self):
        bundle = self.root / "selected.bundle"
        seed = self.record.bundle(str(bundle))
        self.cuts.mkdir(parents=True)
        identity = {"expected_anchor": seed["anchor"], "expected_head": seed["head"]}
        prepare_archive(bundle, self.cuts / "first", **identity)
        return select_cut(self.cuts, "first", **identity)

    def stock_head(self):
        return self.record.git("rev-parse", "--verify", REF).decode().strip()

    def test_plain_record_and_standalone_say_follow_the_selection(self):
        hot = self.select()
        original = self.stock_head()
        self.assertEqual(Record(self.repo).journal_root, hot)
        self.assertEqual(Record(self.repo, journal_root=hot).journal_root, hot)

        receipt = self.cli("say", "--as", "alice", "--request", "after-cut", "A hot entry")
        self.assertNotEqual(receipt["head"], original)
        self.assertEqual(Record(hot).ref(REF), receipt["head"])
        self.assertEqual(Record(hot.with_name("cold.git")).ref(REF), original)
        self.assertEqual(self.stock_head(), original)
        reader = ReaderRecord(self.repo)
        self.assertEqual(reader.journal_root, hot)
        self.assertEqual(reader.read()[1][-1]["data"]["text"], "A hot entry")

    def test_watch_admission_appends_to_the_selected_writer(self):
        prompt = self.record.root / "watch-prompt.md"
        prompt.write_text("An inert prompt.\n")
        self.record.git("add", prompt.name)
        self.record.git("-c", "commit.gpgsign=false", "commit", "-m", "Watch fixture")
        self.record.append("arrive", watch.ACTOR, {"name": "Watch keeper"})
        hot = self.select()
        original = self.stock_head()
        admitted = watch.admit(Record(self.repo), "test-run", 5, prompt, "inert")
        self.assertEqual(admitted["kind"], "start")
        self.assertEqual(Record(hot).read()[1][-1]["id"], "watch-test-run-start")
        self.assertEqual(self.stock_head(), original)

    def test_missing_selection_fails_closed(self):
        self.cuts.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "no cut has been selected"):
            Record(self.repo)

    def test_linked_selection_fails_closed(self):
        hot = self.select()
        selection = self.cuts / SELECTION
        target = selection.rename(self.cuts / "other-selection.json")
        selection.symlink_to(target)
        for writer in (None, hot):
            with self.subTest(writer=writer):
                with self.assertRaisesRegex(ValueError, "unlinked selection"):
                    Record(self.repo, journal_root=writer)

    def test_linked_store_fails_closed(self):
        self.select()
        target = self.cuts.rename(self.cuts.with_name("linked-cuts"))
        self.cuts.symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "real directory"):
            Record(self.repo)

    def test_explicit_writer_must_match_the_selection(self):
        hot = self.select()
        with self.assertRaisesRegex(ValueError, "explicit writer differs"):
            Record(self.repo, journal_root=hot.with_name("cold.git"))

    def test_without_a_store_plain_record_keeps_using_stock(self):
        record = Record(self.repo)
        self.assertEqual(record.journal_root, record.root)
        receipt = record.append("say", "alice", {"text": "A stock entry"})
        self.assertEqual(self.stock_head(), receipt["head"])

    def test_light_upkeep_packs_the_selected_writer_without_touching_cold(self):
        from house.housekeeping import _light_upkeep

        hot = self.select()
        cold = hot.with_name("cold.git")
        for number in range(5):
            Record(self.repo).append("say", "alice", {"text": f"Hot entry {number}"})

        def loose(path):
            return sum(1 for folder in (path / "objects").glob("[0-9a-f][0-9a-f]")
                       for _ in folder.iterdir())

        cold_packs = sorted(path.name for path in (cold / "objects/pack").iterdir())
        self.assertGreater(loose(hot), 0)
        steps = []
        with (self.record.common / "house-home" / "integration.lock").open("a+b") as lock:
            _light_upkeep(Record(self.repo), lock.fileno(), steps)
        self.assertIn("packed the selected journal writer", steps)
        self.assertEqual(loose(hot), 0)
        self.assertEqual(sorted(path.name for path in (cold / "objects/pack").iterdir()), cold_packs)
        state = Record(self.repo).read_state()
        self.assertEqual(Record(self.repo).read()[1][-1]["data"]["text"], "Hot entry 4")
        self.assertGreater(state["sequence"], 0)
