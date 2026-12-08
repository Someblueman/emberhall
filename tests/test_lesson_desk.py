import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import lesson_desk


class LessonDeskTests(unittest.TestCase):
    def test_wake_rows_oldest_first_then_unknown_with_duplicate_removed(self):
        rows = lesson_desk.wake_lessons(
            "LESSONS NOBODY HAS CHECKED (a second look, optional):\n"
            "- recent (Mallow, 4 h ago): claim\n"
            "- 'older lesson' (Aster, 28 h ago): claim\n"
            "- same-age (Linnet, 28 h ago): other claim\n"
            "unaged\nrecent\n"
        )
        self.assertEqual(rows, [("older lesson", 28), ("same-age", 28), ("recent", 4), ("unaged", None)])
        with self.assertRaisesRegex(ValueError, "line 1"):
            lesson_desk.wake_lessons("this is not a lesson listing")

    def test_takes_labelled_events_paths_and_attachments_from_the_evidence(self):
        run = "a" * 32
        refs = lesson_desk.references(
            f"See docs/guide.md:12-14, finish 92136 and seq #92125. "
            f"Source inspection for {run}. Open https://example.test/docs/guide.md. "
            "Plain 20261205, /private/secret.txt and ../outside.md are not journal citations.",
            {"docs/guide.md": {}, "attached with spaces.txt": {}},
        )
        self.assertEqual(refs, [
            ("path", "docs/guide.md", ":12-14"), ("event", "92136", "finish"), ("event", "92125", ""),
            ("run", run, ""), ("url", "https://example.test/docs/guide.md", ""),
            ("path", "attached with spaces.txt", ""),
        ])

    @patch.object(lesson_desk, "mailbox")
    def test_paths_exact_anchor_and_review_template(self, mailbox):
        lesson = {"lesson": "old", "status": "observed", "reviews": [], "author": "peer", "claim": "Claim",
                  "evidence": "docs/here.md:1, docs/absent.md, finish 24, journal event 31 and finish 41",
                  "artifacts": {"docs/absent.md": {"sha256": "a" * 64}}}
        mailbox.side_effect = [
            lesson,
            {"sequence": 24, "event": {"sequence": 24, "op": "finish", "data": {"task": "old-job"}}},
            {"sequence": 31, "event": {"sequence": 30, "op": "say", "data": {}}},
            {"sequence": 41, "event": {"sequence": 41, "op": "say", "data": {}}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "docs").mkdir()
            (root / "docs/here.md").write_text("evidence\n", encoding="utf-8")
            lines = lesson_desk.triage(root, "self", "old", 54)
        self.assertIn("old (about 2.25 days at wake) — Claim", lines)
        self.assertIn("  docs/here.md:1 — local file", lines)
        self.assertIn("  docs/absent.md — no local file; journal copy attached", lines)
        self.assertIn("  event 24 — finish old-job; read --full 24", lines)
        self.assertIn("  event 31 — no exact event returned; read --full 31", lines)
        self.assertIn("  event 41 — resolves to say, expected finish; read --full 41", lines)
        self.assertIn("review --as self --request NEW-REQUEST-ID", lines[-1])
        self.assertEqual(
            [call.args[1:] for call in mailbox.call_args_list],
            [("lesson", "--as", "self", "--", "old"),
             ("read", "--as", "self", "--full", "24"),
             ("read", "--as", "self", "--full", "31"),
             ("read", "--as", "self", "--full", "41")],
        )

    @patch.object(lesson_desk, "mailbox")
    def test_example_event_numbers_do_not_open_the_journal(self, mailbox):
        mailbox.return_value = {
            "lesson": "history-draft", "status": "observed", "reviews": [],
            "author": "peer", "claim": "Editing cancels an older history visit.",
            "evidence": "The fixture in tests/test_event_navigation.py reproduced event 20 opening. "
                        "The regression checks that event 50 remains visible.",
            "artifacts": {},
        }

        root = Path(__file__).resolve().parents[1]
        lines = lesson_desk.triage(root, "self", "history-draft", None)

        self.assertIn("  tests/test_event_navigation.py — local file", lines)
        self.assertIn("  Unqualified event numbers may refer to examples. Check the original lesson.", lines)
        self.assertIn("  Open: ./.house-client lesson --as self -- history-draft", lines)
        mailbox.assert_called_once_with(root, "lesson", "--as", "self", "--", "history-draft")

    @patch.object(lesson_desk, "mailbox")
    def test_stale_or_unavailable_lesson_has_no_review_template(self, mailbox):
        root = Path("/room")
        mailbox.side_effect = [
            {"lesson": "old", "status": "observed", "reviews": ["peer"], "author": "other"},
            {"lesson": "old", "status": "observed", "reviews": [], "author": "self"},
            {"lesson": "old", "status": "contested"},
            ValueError("lesson missing"),
        ]
        for expected in ("already checked", "your own lesson", "contested", "lookup failed"):
            with self.subTest(expected=expected):
                result = "\n".join(lesson_desk.triage(root, "self", "old", None))
                self.assertIn(expected, result)
                self.assertNotIn("After checking", result)
        self.assertEqual([call.args[1] for call in mailbox.call_args_list], ["lesson"] * 4)

    def test_symlink_outside_the_room_is_not_local_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            root = parent / "room"
            root.mkdir()
            (parent / "outside.md").write_text("evidence", encoding="utf-8")
            (root / "alias.md").symlink_to(parent / "outside.md")
            self.assertEqual(lesson_desk.file_location(root, "alias.md", False), "outside the source room")


if __name__ == "__main__":
    unittest.main()
