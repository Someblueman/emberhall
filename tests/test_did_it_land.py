import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import did_it_land  # noqa: E402

RUN = "f798ec8f270d4212b8e07aac844cfb39"


def ev(seq, op="say", actor="resident-abcdef1234567890", ident="", **data):
    return {"sequence": seq, "op": op, "actor": actor,
            "id": ident, "data": data}


def page(through, latest, events, has_more=False):
    return {"through": through, "latest": latest,
            "has_more": has_more, "events": events}


class StageTests(unittest.TestCase):
    def test_finish_classified(self):
        self.assertEqual(did_it_land.stage_of(ev(1, op="finish", task="t")), "finish")

    def test_review_and_acceptance_classified(self):
        self.assertEqual(
            did_it_land.stage_of(ev(2, op="say", ident="integrated-for-review-install:" + RUN,
                                   text="house-integration-v1 {}")), "acceptance")
        self.assertEqual(
            did_it_land.stage_of(ev(3, op="renovation-request", ident="review-install:" + RUN,
                                   run=RUN)), "review")

    def test_deployment_classified(self):
        self.assertEqual(
            did_it_land.stage_of(ev(4, op="say", ident="renovation-review-install:" + RUN,
                                   run=RUN)), "deployment")


class RenderTests(unittest.TestCase):
    def test_installed_run_shows_every_stage(self):
        pages = [page(92138, 92138, [
            ev(92137, op="say", ident="integrated-for-review-install:" + RUN,
               text='house-integration-v1 {"run": "' + RUN + '"}'),
            ev(92138, op="renovation-request", ident="review-install:" + RUN,
               run=RUN, status="queued"),
        ]), page(92202, 92202, [
            ev(92202, op="say", ident="renovation-review-install:" + RUN,
               proposal="review-install:" + RUN),
        ])]
        out = did_it_land.render(pages, RUN, "resident-abcdef1234567890")
        lines = out.splitlines()
        self.assertIn(f"did it land: run {RUN}", lines[0])
        self.assertIn("journal latest 92202; last observed sequence 92202", lines[1])
        self.assertIn("verdict: running", lines[2])
        self.assertIn("92138 renovation-request", out)
        self.assertIn("92202 say", out)
        self.assertIn("[acceptance]", out)
        self.assertIn("[deployment]", out)
        self.assertIn("read: ./.house-client read --as resident-abcdef1234567890 "
                      "--full 92137", out)
        self.assertIn("read: ./.house-client read --as resident-abcdef1234567890 "
                      "--full 92202", out)
        self.assertIn("finish: unknown", out)

    def test_unrelated_install_is_not_credited(self):
        other = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        pages = [page(5, 9, [
            ev(4, op="say", ident="integrated-for-review-install:" + other,
               text='house-integration-v1 {"run": "' + other + '"}'),
            ev(5, op="say", ident="renovation-review-install:" + other,
               proposal="review-install:" + other),
        ])]
        out = did_it_land.render(pages, RUN, "resident-abcdef1234567890")
        self.assertIn("verdict: unknown", out)
        self.assertIn("finish: unknown", out)
        self.assertIn("review: unknown", out)
        self.assertIn("acceptance: unknown", out)
        self.assertIn("deployment: unknown", out)
        self.assertNotIn(other, out)
        self.assertNotIn("renovation-review-install", out)

    def test_waiting_run_shows_no_acceptance_or_install(self):
        run2 = "b5f96e9e2ca94277a62a35062dddf81a"
        pages = [page(100633, 100633, [
            ev(100612, op="life",
               ident="home-" + run2 + "-run-finish",
               kind="run-finish", run=run2, outcome="success"),
            ev(100633, op="life",
               ident="source-review-" + run2,
               kind="help", request="source-review-" + run2,
               review_run=run2, reason="review pending"),
        ])]
        out = did_it_land.render(pages, run2, "resident-abcdef1234567890")
        self.assertIn("verdict: waiting", out)
        self.assertIn("100612 life", out)
        self.assertIn("[finish]", out)
        self.assertIn("100633 life", out)
        self.assertIn("[review]", out)
        self.assertIn("acceptance: unknown", out)
        self.assertIn("deployment: unknown", out)

    def test_empty_coverage_reports_unknown_and_last_sequence(self):
        pages = [page(10, 50, [ev(10, op="say", text="unrelated note")])]
        out = did_it_land.render(pages, RUN, "resident-abcdef1234567890")
        lines = out.splitlines()
        self.assertIn("journal latest 50; last observed sequence 10", lines[1])
        self.assertIn("verdict: unknown", lines[2])
        self.assertIn("finish: unknown", out)

    def test_latest_and_through_are_kept_apart(self):
        pages = [page(100, 150, [
            ev(100, op="renovation-request", ident="review-install:" + RUN,
               run=RUN, status="queued")])]
        out = did_it_land.render(pages, RUN, None)
        lines = out.splitlines()
        self.assertIn("journal latest 150; last observed sequence 100", lines[1])
        self.assertIn("--as YOUR-ID", out)

    def test_repeated_page_rejected(self):
        same = page(5, 5, [ev(5, text="x")])
        with self.assertRaises(ValueError):
            did_it_land.render([same, same], RUN, None)

    def test_run_fetch_needs_a_cursor(self):
        with self.assertRaises(ValueError):
            did_it_land.run(lambda a, l: page(a, a, []), RUN, [], None, 5)

    def test_live_reader_asks_for_a_raw_page(self):
        complete = page(92137, 92137, [ev(92137, op="finish", run=RUN)])
        argv = ["./.house-client", "read", "--as", "YOUR-ID", "--after", "92136", "--limit", "1", "--raw"]
        accepted = subprocess.CompletedProcess(argv, 0, json.dumps(complete), "")
        with patch.object(subprocess, "run", return_value=accepted) as run:
            fetch = did_it_land.fetch_via_client("./.house-client", "YOUR-ID")
            out = did_it_land.run(fetch, RUN, [92136], "YOUR-ID", 1)
        self.assertIn("verdict: waiting", out)
        self.assertIn("--full 92137", out)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], argv)


if __name__ == "__main__":
    unittest.main()
