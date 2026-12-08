"""Check that offline selection preserves a verified journal at rollover."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from house.record import Record
from house.record_archive import advance_archive, prepare_archive
from house.record_cut import advance_selected_cut, select_cut, selected_writer
from scripts.narrow_ledger_trial import new_record


class RecordCutTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        stock = new_record(self.root / "stock.git")
        stock.found("Archive fixture", "Disposable journal for testing cut selection.")
        stock.append("arrive", "oak", {"name": "Oak"}, "oak-arrive")
        seed = self.root / "seed.bundle"
        cut = stock.bundle(str(seed))
        self.anchor = cut["anchor"]
        self.head = cut["head"]
        self.first = self.root / "first"
        self.next = self.root / "next"
        prepare_archive(seed, self.first, expected_anchor=self.anchor, expected_head=self.head)

    def select_first(self):
        return select_cut(self.root, "first", expected_anchor=self.anchor, expected_head=self.head)

    def append(self, writer, request):
        return writer.append("say", "oak", {"text": request}, request)

    def prepare_next(self, writer):
        head = self.append(writer, "between cuts")["head"]
        advance_archive(self.first, self.next, expected_anchor=self.anchor, expected_head=head)
        return head

    def test_cli_selects_and_reports_a_writer_that_preserves_history(self):
        command = [sys.executable, "-m", "house.record_cut", str(self.root)]
        process = subprocess.run(
            [*command, "select", "first", "--anchor", self.anchor, "--head", self.head],
            check=True, capture_output=True, text=True,
        )
        self.assertEqual(Path(process.stdout.strip()), self.first / "cut" / "hot.git")
        original = Record(selected_writer(self.root), checkpoint_dir=None)
        head = self.prepare_next(original)
        stock_bundle = self.root / "stock.bundle"
        original.bundle(str(stock_bundle))
        stock = new_record(self.root / "comparison.git")
        stock.restore(str(stock_bundle), self.anchor)

        later_path = select_cut(self.root, "next", expected_anchor=self.anchor, expected_head=head)
        show = subprocess.run([*command, "show"], check=True, capture_output=True, text=True)
        self.assertEqual(Path(show.stdout.strip()), later_path)
        self.assertEqual(later_path, self.next / "cut" / "hot.git")
        later = Record(later_path, checkpoint_dir=None)
        self.assertEqual(later.read(), stock.read())
        self.assertTrue(self.append(later, "between cuts")["replayed"])
        self.assertEqual(self.append(later, "after selection")["sequence"], 4)
        self.assertEqual(later.read()[1][:-1], stock.read()[1])
        self.assertEqual(original.read(), stock.read())

    def test_stale_candidate_does_not_replace_selection(self):
        original_path = self.select_first()
        original = Record(original_path, checkpoint_dir=None)
        stale_head = self.prepare_next(original)
        head = self.append(original, "arrived before the switch")["head"]
        with self.assertRaisesRegex(ValueError, "previously selected writer differs"):
            select_cut(self.root, "next", expected_anchor=self.anchor, expected_head=stale_head)
        with self.assertRaisesRegex(ValueError, "candidate repositories differ"):
            select_cut(self.root, "next", expected_anchor=self.anchor, expected_head=head)
        self.assertEqual(selected_writer(self.root), original_path)
        self.assertEqual(original.read()[2], head)

    def test_cli_advance_seals_later_entries_and_resumes_on_the_new_writer(self):
        original = Record(self.select_first(), checkpoint_dir=None)
        head = self.append(original, "before advance")["head"]
        state, events, _ = original.read()

        result = subprocess.run(
            [sys.executable, "-m", "house.record_cut", str(self.root), "advance", "next",
             "--anchor", self.anchor, "--head", head],
            check=True, capture_output=True, text=True,
        )
        writer = selected_writer(self.root)
        self.assertEqual(Path(result.stdout.strip()), writer)
        self.assertEqual(writer, self.next / "cut" / "hot.git")
        cold = Record(self.next / "cut" / "cold.git", checkpoint_dir=None)
        self.assertFalse((cold.common / "objects" / "info" / "alternates").exists())
        self.assertEqual(cold.read(), (state, events, head))

        resumed = Record(writer, checkpoint_dir=None)
        object_counts = resumed.journal_git("count-objects", "-v").decode().splitlines()
        self.assertIn("count: 0", object_counts)
        self.assertIn("in-pack: 0", object_counts)
        self.assertTrue(self.append(resumed, "before advance")["replayed"])
        self.assertEqual(self.append(resumed, "after advance")["sequence"], len(events) + 1)
        self.assertEqual(resumed.read()[1][:-1], events)
        self.assertEqual(original.read(), (state, events, head))
        self.assertEqual(cold.read(), (state, events, head))

    def test_advance_reuses_the_prepared_cut_after_interrupted_selection(self):
        original_path = self.select_first()
        original = Record(original_path, checkpoint_dir=None)
        head = self.append(original, "before interrupted advance")["head"]
        with patch("house.record_cut._save_selection", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                advance_selected_cut(self.root, "next", expected_anchor=self.anchor, expected_head=head)
        self.assertEqual(selected_writer(self.root), original_path)
        self.assertTrue(self.next.is_dir())

        with patch("house.record_cut.advance_archive", side_effect=AssertionError("cut already prepared")):
            writer = advance_selected_cut(self.root, "next", expected_anchor=self.anchor, expected_head=head)
            self.assertEqual(writer, selected_writer(self.root))
            self.assertEqual(writer, advance_selected_cut(
                self.root, "next", expected_anchor=self.anchor, expected_head=head))

    def test_advance_rechecks_the_selected_head_after_preparation(self):
        original_path = self.select_first()
        original = Record(original_path, checkpoint_dir=None)
        captured = self.append(original, "before preparation")["head"]

        def prepare_then_append(*args, **kwargs):
            archive = advance_archive(*args, **kwargs)
            self.append(original, "before selection")
            return archive

        with patch("house.record_cut.advance_archive", side_effect=prepare_then_append):
            with self.assertRaisesRegex(ValueError, "previously selected writer differs"):
                advance_selected_cut(self.root, "next", expected_anchor=self.anchor, expected_head=captured)
        self.assertEqual(selected_writer(self.root), original_path)
        self.assertNotEqual(original.read()[2], captured)
        self.assertTrue(self.next.is_dir())

    def test_wrong_companion_does_not_replace_selection(self):
        original_path = self.select_first()
        original = Record(original_path, checkpoint_dir=None)
        head = self.prepare_next(original)
        alternate = self.next / "cut" / "hot.git" / "objects" / "info" / "alternates"
        alternate.write_text(str(original_path / "objects") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "companion cold repository"):
            select_cut(self.root, "next", expected_anchor=self.anchor, expected_head=head)
        self.assertEqual(selected_writer(self.root), original_path)

    def test_interrupted_publication_leaves_previous_selection(self):
        original_path = self.select_first()
        original = Record(original_path, checkpoint_dir=None)
        head = self.prepare_next(original)
        with patch("house.record_cut.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                select_cut(self.root, "next", expected_anchor=self.anchor, expected_head=head)
        self.assertEqual(selected_writer(self.root), original_path)
        self.assertFalse(list(self.root.glob(".select-*")))
