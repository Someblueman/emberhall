"""Check every stored citation without treating an unread source as a match."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import check_idea_sources as verifier


def idea(asked=(), sources=()):
    return {
        "idea_id": "fixture",
        "brief_revision": 42,
        "idea": {
            "brief": {
                "sequence": 42,
                "asked": [{"where": where, "said": said} for where, said in asked],
            },
            "sources": list(sources),
        },
    }


class CheckIdeaSourcesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "docs").mkdir()
        (self.root / "docs/witness.md").write_text(
            "# Report\nThe `reader` opened all six\nquoted pages.\n", encoding="utf-8"
        )

    def findings(self, brief):
        rows, count = verifier.check(brief, self.root, "fern")
        return [(status, detail) for _, status, detail in rows], count

    def test_wrapped_quote_and_inline_code_with_distinct_claims_on_one_source(self):
        brief = idea([
            ("docs/witness.md", "The reader opened all six quoted pages."),
            ("docs/witness.md", "The reader opened all five quoted pages."),
            ("docs/witness.md", "opened all si"),
        ], ["docs/witness.md"])
        with patch.object(verifier, "open_source", wraps=verifier.open_source) as opened:
            findings, count = self.findings(brief)
        self.assertEqual(findings, [
            ("verified", "lines 2–3"),
            ("quote not found", "local source file"),
            ("quote not found", "local source file"),
            ("opened", "local source file"),
        ])
        opened.assert_called_once_with(self.root, "fern", "docs/witness.md")
        self.assertEqual(count, 1)

    def test_missing_file_and_unsafe_path_are_distinct(self):
        (self.root / ".house-client").write_text("private", encoding="utf-8")
        (self.root / "docs/escape").symlink_to("../.house-client")
        findings, _ = self.findings(idea([], [
            "docs/gone.md", "docs/../.house-client", "docs/escape",
        ]))
        self.assertEqual([status for status, _ in findings], ["missing", "unavailable", "unavailable"])

    def test_event_must_match_quote_in_one_body_field_and_open_once(self):
        brief = idea([("seq:19", quote) for quote in (
            "Words were present.", "private-author", "present. More words",
        )])
        with patch.object(verifier, "mailbox", return_value={
            "sequence": 19,
            "event": {
                "sequence": 19,
                "actor": "private-author",
                "data": {"notes": [{"text": "Words were\npresent."}, "More words here."]},
            },
        }) as mailbox:
            findings, _ = self.findings(brief)
        mailbox.assert_called_once_with(self.root, "read", "--as", "fern", "--full", "19")
        self.assertEqual([status for status, _ in findings], ["verified", "quote not found", "quote not found"])

    def test_absent_record_and_channel_failure_are_distinct(self):
        brief = idea([("seq:19", "A quoted record"), ("seq:20", "A quoted record"),
                      ("seq:21", "A quoted record")])
        with patch.object(verifier, "mailbox", side_effect=[
            ValueError("house mailbox: ValueError: invalid read cursor"),
            subprocess.TimeoutExpired("read", 130),
            {"sequence": 22, "event": {"sequence": 22, "data": {"quote": "A quoted record"}}},
        ]):
            findings, _ = self.findings(brief)
        self.assertEqual([status for status, _ in findings], ["missing", "unavailable", "unavailable"])

    def test_web_citations_are_listed_even_without_quotes(self):
        brief = idea([("https://example.org/a", "A quoted page")], ["HTTPS://example.org/b"])
        with patch.object(verifier, "mailbox") as mailbox:
            findings, count = self.findings(brief)
        mailbox.assert_not_called()
        self.assertEqual([status for status, _ in findings], ["web check needed"] * 2)
        self.assertEqual(count, 2)

    def test_rejects_compact_reply_and_revision_mismatch(self):
        with self.assertRaisesRegex(ValueError, "--raw"):
            self.findings(dict(idea(), truncated_fields=[]))
        with self.assertRaisesRegex(ValueError, "matching revision"):
            self.findings(dict(idea(), brief_revision=43))

    def test_web_observation_has_one_opening_and_a_verdict_per_citation(self):
        url = "https://example.org/source"
        brief = idea([(url, "The first passage."), (url, "ends. The second"),
                      (url, "The second starts.")], [url])
        with patch.object(verifier, "open_source") as opened:
            rows, count = verifier.check(brief, self.root, "fern", {url: {
                "status": "opened",
                "evidence": "Built-in reader returned excerpts",
                "excerpts": ["The first\npassage. It ends.", "The second starts."],
            }})
        opened.assert_not_called()
        self.assertEqual(count, 1)
        self.assertEqual([status for _, status, _ in rows],
                         ["verified", "quote inconclusive", "verified", "opened"])

    def test_complete_text_can_establish_a_web_quote_mismatch(self):
        url = "https://example.org/source"
        brief = idea([(url, "A different quote")])
        rows, _ = verifier.check(brief, self.root, "fern", {url: {
            "status": "opened", "evidence": "Built-in reader opened full body",
            "excerpts": ["The entire body is readable."], "complete": True,
        }})
        self.assertEqual(rows[0][1], "quote not found")

    def test_web_move_missing_and_inconclusive_stay_distinct(self):
        urls = [f"https://example.org/{part}" for part in ("moved", "gone", "blocked", "pending")]
        move, gone, blocked, pending = urls
        brief = idea([(move, "The quote"), (gone, "A quote"), (blocked, "A quote")], [pending])
        final_url = "https://example.org/new"
        rows, count = verifier.check(brief, self.root, "fern", {
            move: {"status": "moved", "evidence": "Reader observed redirect", "final_url": final_url,
                   "excerpts": ["The quote is at the destination."]},
            gone: {"status": "missing", "evidence": "Reader reported 404"},
            blocked: {"status": "inconclusive", "evidence": "Reader could not access the page"},
        })
        self.assertEqual(count, 4)
        self.assertEqual([status for _, status, _ in rows],
                         ["moved", "missing", "inconclusive", "web check needed"])
        self.assertIn(final_url, rows[0][2])
        self.assertIn("verified", rows[0][2])

    def test_malformed_observations_are_rejected(self):
        url = "https://example.org/source"
        brief = idea(sources=[url])
        opened = {"status": "opened", "evidence": "Built-in reader returned the page"}
        for observation in (
            {**opened, "complete": True},
            {**opened, "complete": True, "excerpts": ["First", "Second"]},
            {**opened, "complete": "false"},
            {**opened, "evidence": " "},
            {**opened, "final_url": "https://example.org/elsewhere"},
            {**opened, "status": "moved", "final_url": url},
            {**opened, "status": "moved", "final_url": "file:///tmp/test"},
            {**opened, "status": "inconclusive", "excerpts": ["Unverified words"]},
        ):
            with self.subTest(observation=observation), self.assertRaises(ValueError):
                verifier.check(brief, self.root, "fern", {url: observation})
        with self.assertRaisesRegex(ValueError, "uncited web location"):
            verifier.check(brief, self.root, "fern", {"https://example.org/elsewhere": opened})

    def test_plan_lists_verbatim_quotes_and_unique_web_urls(self):
        url = "https://example.org/source"
        command = [sys.executable, str(verifier.ROOT / "scripts/check_idea_sources.py"),
                   "-", "--as", "fern", "--plan"]
        brief = idea([(url, "A long quote with\nwrapping and [`formatting`].")], [url, "seq:19"])
        result = subprocess.run(command, input=json.dumps(brief), capture_output=True, text=True, check=True)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["brief_revision"], 42)
        self.assertEqual(plan["web_urls"], [url])
        self.assertEqual([row["where"] for row in plan["citations"]], [url, url, "seq:19"])
        self.assertEqual(plan["citations"][0]["quote"], brief["idea"]["brief"]["asked"][0]["said"])

    def test_cli_exit_codes(self):
        command = [sys.executable, str(verifier.ROOT / "scripts/check_idea_sources.py"), "-", "--as", "fern"]
        cases = [
            (idea([], ["docs/SHELF.md"]), 0, "opened"),
            (idea([], ["https://example.org"]), 1, "web check needed"),
            (dict(idea(), truncated_fields=[]), 2, "--raw"),
        ]
        for brief, expected, message in cases:
            with self.subTest(expected=expected):
                result = subprocess.run(command, input=json.dumps(brief),
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, expected)
                self.assertIn(message, result.stdout + result.stderr)
