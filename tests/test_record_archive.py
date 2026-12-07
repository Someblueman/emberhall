"""Check a prepared writer and standalone cold cut against stock recovery."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from house.governance import canonical
from house.record import REF, Record
from house.record_archive import advance_archive, prepare_archive
from scripts.narrow_ledger_trial import new_record


class RecordArchiveTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = new_record(self.root / "source.git")
        self.source.found("Archive fixture", "Disposable house for archive verification.")
        self.source.append("arrive", "oak", {"name": "Oak"}, "oak-arrive")
        self.source.append("say", "oak", {"text": "First entry"}, "first")
        self.bundle = self.root / "seed.bundle"
        self.seed = self.source.bundle(str(self.bundle))
        self.destination = self.root / "prepared"

    def prepare(self, *, anchor=None, head=None):
        return prepare_archive(
            self.bundle, self.destination, expected_anchor=anchor or self.seed["anchor"],
            expected_head=head or self.seed["head"],
        )

    def assert_matches(self, reader, stock):
        state, events, head = reader.read()
        expected_state, expected_events, expected_head = stock.read()
        self.assertEqual(canonical(state), canonical(expected_state))
        self.assertEqual([canonical(event) for event in events],
                         [canonical(event) for event in expected_events])
        self.assertEqual(head, expected_head)

    def test_command_prepares_relocatable_cut_and_writer_can_extend_it(self):
        original_hash = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
        process = subprocess.run(
            [sys.executable, "-m", "house.record_archive", str(self.bundle), str(self.destination),
             "--anchor", self.seed["anchor"], "--head", self.seed["head"]],
            check=True, capture_output=True, text=True,
        )
        report = json.loads(process.stdout)
        self.assertEqual(report["events"], 3)
        cold_path = Path(report["cold"])
        hot_path = Path(report["hot"])
        self.assertEqual(
            {path.relative_to(hot_path).as_posix()
             for path in (hot_path / "objects").rglob("*") if path.is_file()},
            {"objects/info/alternates"},
        )

        stock = new_record(self.root / "stock.git")
        stock.restore(str(self.bundle), self.seed["anchor"])
        moved = self.destination.rename(self.root / "moved") / "cut"
        cold = Record(moved / cold_path.name, checkpoint_dir=None)
        hot = Record(moved / hot_path.name, checkpoint_dir=None)
        self.assertFalse((cold.common / "objects" / "info" / "alternates").exists())
        self.assert_matches(cold, stock)
        self.assert_matches(hot, stock)

        old = hot.append("say", "oak", {"text": "First entry"}, "first")
        self.assertTrue(old["replayed"])
        self.assertEqual(old["sequence"], 3)
        later = hot.append("say", "oak", {"text": "Later entry"}, "later")
        self.assertEqual(later["sequence"], 4)
        self.assertFalse(later["replayed"])
        retry = hot.append("say", "oak", {"text": "Later entry"}, "later")
        self.assertEqual(retry, {"request": "later", "sequence": 4, "replayed": True})
        self.assertEqual(hot.ref(REF), later["head"])
        self.assert_matches(cold, stock)
        self.assert_matches(self.source, stock)
        self.assertEqual(hashlib.sha256(self.bundle.read_bytes()).hexdigest(), original_hash)

        final_bundle = self.root / "extended.bundle"
        hot.bundle(str(final_bundle))
        extended = new_record(self.root / "extended.git")
        extended.restore(str(final_bundle), self.seed["anchor"])
        self.assert_matches(hot, extended)

    def test_bad_cut_never_publishes_a_writer(self):
        with self.assertRaisesRegex(ValueError, "trust anchor mismatch"):
            self.prepare(anchor="f" * 40)
        self.assertFalse(self.destination.exists())
        with self.assertRaisesRegex(ValueError, "head differs"):
            # A correct foundation is insufficient to authenticate the intended cut.
            self.prepare(head=self.seed["anchor"])
        self.assertFalse(self.destination.exists())

    def test_existing_destination_cannot_be_replaced(self):
        report = self.prepare()
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assert_matches(Record(report["hot"], checkpoint_dir=None), self.source)

    def test_failure_before_publication_leaves_no_partial_cut(self):
        with patch("house.record_archive.os.rename", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.prepare()
        self.assertFalse(self.destination.exists())
        self.prepare()

    def test_advance_command_seals_two_independent_cuts_and_keeps_receipts(self):
        report = self.prepare()
        prepared = self.destination
        anchor = self.seed["anchor"]
        retired = []
        for number in range(1, 3):
            old_cold = Record(report["cold"], checkpoint_dir=None)
            old_hot = Record(report["hot"], checkpoint_dir=None)
            old_head = old_cold.ref(REF)
            data = {"text": f"Later entry {number}"}
            request = f"later-{number}"
            appended = old_hot.append("say", "oak", data, request)
            destination = self.root / f"next-{number}"
            process = subprocess.run(
                [sys.executable, "-m", "house.record_archive", str(prepared), str(destination),
                 "--from-prepared", "--anchor", anchor, "--head", appended["head"]],
                check=True, capture_output=True, text=True,
            )
            report = json.loads(process.stdout)
            self.assertEqual(report["events"], 3 + number)
            self.assertEqual(old_cold.ref(REF), old_head)
            self.assertEqual(old_hot.ref(REF), appended["head"])

            control = new_record(self.root / f"stock-{number}.git")
            bundle = self.root / f"stock-{number}.bundle"
            old_hot.bundle(str(bundle))
            control.restore(str(bundle), anchor)
            retired_path = prepared.rename(self.root / f"retired-{number}")
            retired.append(retired_path)
            cold = Record(report["cold"], checkpoint_dir=None)
            hot = Record(report["hot"], checkpoint_dir=None)
            self.assertFalse((cold.common / "objects" / "info" / "alternates").exists())
            self.assertEqual(
                {path.relative_to(hot.common).as_posix()
                 for path in (hot.common / "objects").rglob("*") if path.is_file()},
                {"objects/info/alternates"},
            )
            self.assert_matches(cold, control)
            self.assert_matches(hot, control)
            for receipt, payload, sequence in (("first", {"text": "First entry"}, 3),
                                               (request, data, 3 + number)):
                self.assertEqual(hot.append("say", "oak", payload, receipt),
                                 {"request": receipt, "sequence": sequence, "replayed": True})
            prepared = destination

        self.assertEqual(hot.append("say", "oak", {"text": "Still writing"}, "after")["sequence"], 6)
        self.assertEqual(cold.read_state()["sequence"], 5)
        self.assertEqual(Record(retired[0] / "cut" / "hot.git", checkpoint_dir=None)
                         .read_state()["sequence"], 4)

    def test_advance_rejects_a_writer_that_changes_during_capture(self):
        report = self.prepare()
        hot = Record(report["hot"], checkpoint_dir=None)
        head = hot.append("say", "oak", {"text": "Later entry"}, "later")["head"]
        destination = self.root / "not-published"
        bundle = Record.bundle

        def append_before_bundle(record, path):
            hot.append("say", "oak", {"text": "Concurrent entry"}, "concurrent")
            return bundle(record, path)

        with patch.object(Record, "bundle", append_before_bundle):
            with self.assertRaisesRegex(ValueError, "changed before the bundle was captured"):
                advance_archive(self.destination, destination,
                                expected_anchor=self.seed["anchor"], expected_head=head)
        self.assertFalse(destination.exists())
        self.assertFalse(list(self.root.glob(".advance-*")))
        self.assertEqual(hot.read_state()["sequence"], 5)
