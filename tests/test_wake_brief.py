import json
import shlex
import subprocess
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from house import mailbox
from house.home_work import client, room
from house.life import CONTROLLER
from tests import test_mailbox

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import wake_brief  # noqa: E402


def ev(seq, op="say", actor="resident-abcdef1234567890", **data):
    return {"sequence": seq, "op": op, "actor": actor, "data": data}


def page(through, latest, events, has_more=None):
    return {"through": through, "latest": latest,
            "has_more": (through < latest) if has_more is None else has_more,
            "events": events}


def journal_fetch(latest, calls):
    """Dense journal 1..latest; fetch honours after/limit like `read`."""

    def fetch(after, limit):
        calls.append((after, limit))
        seqs = list(range(after + 1, min(latest, after + limit) + 1))
        return page(seqs[-1] if seqs else after, latest,
                    [ev(s, text=f"event {s}") for s in seqs])

    return fetch


class LiveWakeBriefTests(unittest.TestCase):
    def test_requests_a_complete_page_from_a_compact_default_client(self):
        argv = ["./.house-client", "read", "--as", "alice", "--after", "100", "--limit", "2", "--raw"]
        complete = page(101, 101, [ev(101, text="first wake entry")])
        accepted = subprocess.CompletedProcess(argv, 0, json.dumps(complete), "")
        with patch.object(subprocess, "run", return_value=accepted) as run:
            fetch = wake_brief.fetch_via_client("./.house-client", "alice")
            output = wake_brief.run(fetch, 100, 40, 2, 1)
        self.assertIn("first wake entry", output)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], argv)


class RecentWindowTests(unittest.TestCase):
    def test_default_shows_recent_window_not_oldest(self):
        calls = []
        out = wake_brief.run(journal_fetch(34663, calls), None,
                             window=40, limit=20, max_pages=10)
        lines = out.splitlines()
        self.assertIn("journal latest 34663", lines[0])
        self.assertIn("window through 34663", lines[0])
        self.assertTrue(lines[1].startswith("34624 "), lines[1])
        self.assertEqual(calls[0], (0, 1))  # probe only reads latest
        self.assertEqual(calls[1][0], 34663 - 40)
        self.assertNotIn("\n1 say", out)

    def test_default_window_clamps_at_journal_start(self):
        calls = []
        out = wake_brief.run(journal_fetch(5, calls), None,
                             window=40, limit=20, max_pages=10)
        self.assertIn("showing 5 event(s) 1..5", out.splitlines()[0])

    def test_explicit_after_still_works_and_skips_probe(self):
        calls = []
        out = wake_brief.run(journal_fetch(105, calls), 100,
                             window=40, limit=20, max_pages=10)
        self.assertEqual(calls[0], (100, 20))
        self.assertIn("showing 5 event(s) 101..105", out.splitlines()[0])


class LatestVsThroughTests(unittest.TestCase):
    """Regression: latest greater than through must never read as head."""

    def test_saved_page_with_latest_above_through(self):
        saved = page(18329, 34663,
                     [ev(18328, text="old"), ev(18329, text="older")])
        lines, through, latest = wake_brief.brief_pages([saved])
        self.assertEqual((through, latest), (18329, 34663))
        self.assertIn("journal latest 34663", lines[0])
        self.assertIn("window through 18329", lines[0])
        self.assertIn("window ends before latest", lines[0])
        self.assertNotIn("head", lines[0].lower().replace("ahead", ""))

    def test_page_bound_stops_before_latest_and_says_next(self):
        calls = []
        out = wake_brief.run(journal_fetch(500, calls), 0,
                             window=40, limit=10, max_pages=2)
        lines = out.splitlines()
        self.assertIn("journal latest 500", lines[0])
        self.assertIn("window through 20", lines[0])
        self.assertIn("480 newer", lines[0])
        self.assertEqual(lines[-1],
                         "next: read --after 20 "
                         "(reading has acknowledged nothing)")

    def test_caught_up_window_has_no_next_line(self):
        out = wake_brief.run(journal_fetch(3, []), 0,
                             window=40, limit=20, max_pages=10)
        self.assertNotIn("next: read", out)
        self.assertNotIn("window ends before latest", out)

    def test_empty_window_still_reports_latest(self):
        out = wake_brief.run(journal_fetch(7, []), 7,
                             window=40, limit=20, max_pages=10)
        self.assertIn("journal latest 7; showing 0 event(s) none",
                      out.splitlines()[0])


class BatchedFetchTests(unittest.TestCase):
    def run_batched(self, latest, after=100, limit=2, max_pages=20):
        batches = []

        def reply(argv, **kwargs):
            self.assertEqual(argv[:5], ["./.house-client", "batch",
                                        "--as", "alice", "--request"])
            self.assertEqual(argv[6], "--data")
            calls = json.loads(argv[7])
            batches.append(calls)
            slots = []
            for call in calls:
                read = call["argv"]
                self.assertEqual(read[-1], "--raw")
                start, size = int(read[4]), int(read[6])
                seqs = list(range(start + 1,
                                  min(latest, start + size) + 1))
                slots.append({
                    "label": call["label"], "status": "ok",
                    "response": {"ok": True,
                                 "result": page(seqs[-1] if seqs else start,
                                                latest,
                                                [ev(s, text=f"event {s}")
                                                 for s in seqs])}})
            body = json.dumps({"slots": slots, "results_omitted": False})
            return subprocess.CompletedProcess(argv, 0, body)

        with patch.object(wake_brief.subprocess, "run", side_effect=reply):
            fetch = wake_brief.fetch_batched_via_client(
                "./.house-client", "alice", max_pages + 1)
            out = wake_brief.run(fetch, after, 40, limit, max_pages)
        return out, batches

    def test_twenty_pages_return_all_twenty_and_match_sequential(self):
        batched, batches = self.run_batched(140, limit=2, max_pages=20)
        sequential = wake_brief.run(journal_fetch(140, []), 100,
                                    40, 2, 20)
        self.assertEqual(batched, sequential)
        self.assertIn("showing 40 event(s) 101..140", batched.splitlines()[0])
        self.assertNotIn("next: read", batched)
        self.assertEqual([len(batch) for batch in batches], [16, 5])

    def test_second_batch_continues_at_right_cursor(self):
        _, batches = self.run_batched(134, limit=2, max_pages=17)
        self.assertEqual([len(batch) for batch in batches], [16, 2])
        self.assertEqual(batches[1][0]["label"], "page-132")

    def test_probe_then_window_refetches_at_new_cursor(self):
        batches = []
        latest = 34663

        def reply(argv, **kwargs):
            calls = json.loads(argv[7])
            batches.append(calls)
            slots = []
            for call in calls:
                read = call["argv"]
                start, size = int(read[4]), int(read[6])
                seqs = list(range(start + 1,
                                  min(latest, start + size) + 1))
                slots.append({
                    "label": call["label"], "status": "ok",
                    "response": {"ok": True,
                                 "result": page(seqs[-1] if seqs else start,
                                                latest,
                                                [ev(s, text=f"event {s}")
                                                 for s in seqs])}})
            body = json.dumps({"slots": slots, "results_omitted": False})
            return subprocess.CompletedProcess(argv, 0, body)

        with patch.object(wake_brief.subprocess, "run", side_effect=reply):
            fetch = wake_brief.fetch_batched_via_client(
                "./.house-client", "alice", 11)
            out = wake_brief.run(fetch, None, 40, 20, 10)
        self.assertIn("journal latest 34663", out.splitlines()[0])
        self.assertIn("showing 40 event(s)", out.splitlines()[0])
        self.assertEqual(batches[0][0]["label"], "page-0")
        self.assertEqual(batches[-1][0]["label"], "page-34623")
        self.assertEqual(len(batches), 2)

    def test_failed_slot_surfaces_as_value_error(self):
        def reply(argv, **kwargs):
            calls = json.loads(argv[7])
            slots = [{"label": call["label"], "status": "rejected",
                      "response": {"ok": False, "error": "cannot read page"}}
                     for call in calls]
            body = json.dumps({"slots": slots, "results_omitted": False})
            return subprocess.CompletedProcess(argv, 0, body)

        with patch.object(wake_brief.subprocess, "run", side_effect=reply):
            fetch = wake_brief.fetch_batched_via_client(
                "./.house-client", "alice", 5)
            with self.assertRaises(ValueError) as ctx:
                fetch(100, 2)
        self.assertIn("batch page failed at cursor 100", str(ctx.exception))
        self.assertIn("cannot read page", str(ctx.exception))


class ValidationTests(unittest.TestCase):
    def test_missing_latest_is_an_error_not_a_guess(self):
        bad = {"through": 2, "has_more": False,
               "events": [ev(1, text="x"), ev(2, text="y")]}
        with self.assertRaises(ValueError):
            wake_brief.brief_pages([bad])

    def test_overlapping_pages_rejected(self):
        pages = [page(102, 105, [ev(101), ev(102)]),
                 page(103, 105, [ev(102), ev(103)])]
        with self.assertRaises(ValueError):
            wake_brief.brief_pages(pages)

    def test_negative_after_rejected(self):
        with self.assertRaises(ValueError):
            wake_brief.run(journal_fetch(9, []), -1, 40, 20, 10)


class FullModeTests(unittest.TestCase):
    def test_full_counts_reconcile(self):
        calls = []
        out = wake_brief.run_full(journal_fetch(105, calls), 100,
                                  limit=20, max_pages=10,
                                  resident="resident-abcdef1234567890",
                                  max_bytes=8192)
        lines = out.splitlines()
        self.assertIn("after 100 through 105", lines[0])
        self.assertIn("total 5", lines[0])
        self.assertIn("journal latest 105", lines[0])
        self.assertIn("caught up", lines[0])
        self.assertIn("counts by operation: say=5", out)
        self.assertIn("all substantive listed: True", out)
        self.assertNotIn("next: read", out)
        self.assertEqual(calls[0], (100, 20))

    def test_full_footer_names_latest_vs_through(self):
        calls = []
        out = wake_brief.run_full(journal_fetch(500, calls), 0,
                                  limit=10, max_pages=2,
                                  resident="resident-abcdef1234567890",
                                  max_bytes=8192)
        lines = out.splitlines()
        self.assertIn("after 0 through 20", lines[0])
        self.assertIn("journal latest 500", lines[0])
        self.assertIn("window ends before latest (480 newer)", lines[0])
        self.assertEqual(lines[-1],
                         "next: read --after 20 "
                         "(reading has acknowledged nothing)")

    def test_full_short_gap_covered(self):
        out = wake_brief.run_full(journal_fetch(3, []), 0,
                                  limit=20, max_pages=10,
                                  resident="resident-abcdef1234567890",
                                  max_bytes=8192)
        self.assertIn("total 3", out.splitlines()[0])
        self.assertIn("caught up", out.splitlines()[0])
        self.assertIn("3 say", out)

    def test_full_needs_after(self):
        with self.assertRaises(ValueError):
            wake_brief.run_full(journal_fetch(9, []), None, 20, 10,
                                "resident-abcdef1234567890", 8192)

    def test_full_budget_refusal(self):
        with self.assertRaises(ValueError):
            wake_brief.run_full(journal_fetch(9, []), 0, 20, 10,
                                "resident-abcdef1234567890", 1)


class MainTests(unittest.TestCase):
    def test_page_mode_from_file(self):
        import contextlib
        import io
        import json
        import tempfile

        saved = page(18329, 34663, [ev(18329, text="seen at wake")])
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False) as fh:
            json.dump(saved, fh)
            path = fh.name
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wake_brief.main(["--page", path])
        self.assertEqual(rc, 0)
        self.assertIn("journal latest 34663", buf.getvalue())
        self.assertIn("next: read --after 18329", buf.getvalue())

    def test_live_mode_needs_resident(self):
        self.assertEqual(wake_brief.main([]), 2)

    def test_full_page_mode_from_list(self):
        import contextlib
        import io
        import json
        import tempfile

        pages = [page(102, 105, [ev(101, text="a"), ev(102, text="b")]),
                 page(104, 105, [ev(103, text="c"), ev(104, text="d")])]
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False) as fh:
            json.dump(pages, fh)
            path = fh.name
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wake_brief.main(["--page", path, "--mode", "full",
                                  "--after", "100"])
        self.assertEqual(rc, 0)
        self.assertIn("wake brief full: after 100 through 104", buf.getvalue())
        self.assertIn("journal latest 105", buf.getvalue())
        self.assertIn("next: read --after 104", buf.getvalue())

    def test_full_live_mode_needs_after(self):
        self.assertEqual(
            wake_brief.main(["--as", "resident-abcdef1234567890",
                             "--mode", "full"]), 2)


class GapDigestWakeBriefTests(test_mailbox.MailboxCase):
    def test_crowded_digest_counts_151_significant_events(self):
        events = [ev(seq, text="message " + "x" * 80) for seq in range(1, 151)]
        events += [
            ev(151, "life", "watch-keeper", kind="budget", note="PRIVATE_BUDGET"),
            ev(152, text='house-integration-v1 {"status":"integrated","private":"PRIVATE_SUCCESS"}'),
            ev(153, "life", "watch-keeper", kind="run-finish", outcome="failed",
               note="PRIVATE_FAILURE"),
        ]

        class StagedReader:
            def read_page(self, resident, *, after, limit):
                return {"events": events, "through": 153, "has_more": False}, "head"

        result = mailbox.attach_gap_digest({"cursor": 0, "head_sequence": 153, "gap": 153},
                                           StagedReader(), self.resident)
        digest = result["gap_digest"]
        self.assertEqual(digest["total"], 153)
        self.assertEqual(len(digest["significant"]) + digest["omitted"], 151)
        self.assertGreater(digest["omitted"], 0)
        self.assertLessEqual(len(json.dumps(digest, indent=2).encode()), 8192)
        self.assertEqual(digest["significant"][-1]["sequence"], 153)
        self.assertNotIn("PRIVATE_", json.dumps(digest))
        preview = {
            "cursor": {"through": 153}, "source": {"after": 152},
            "lines": ["153 | life | watch-keeper | kind=run-finish | recorded failure"],
        }
        merged = mailbox.merge_wake_brief(self.resident, 0, result, preview)
        self.assertEqual(merged["significant_count"], 151)
        self.assertNotIn(153, {row["sequence"] for row in
                               merged["brief"]["gap_digest"]["significant"]})

    def test_full_gap_digest_in_one_wake_brief(self):
        self.arrive()
        cursor = self.record.read_state()["sequence"]
        self.call("sleep", "--as", self.resident, "--through", str(cursor),
                  "--note", "Away for the backlog.")
        for number in range(766):
            if number % 2:
                self.record.append("say", "watch-keeper",
                                   {"text": 'house-mailbox-time-v1 {"seconds": 1}'})
            else:
                self.record.append("say", "alice", {"text": f"Backlog entry {number}."})
        self.record.append("say", "watch-keeper",
                           {"text": 'house-home-result-v1 {"outcome": "failed"}'})
        failure = self.record.read_state()["sequence"]
        self.record.append("say", "alice", {"text": "Back at the hearth."})
        self.call("wake", "--as", self.resident, "--request", "digest-wake")
        head = self.record.read_state()["sequence"]

        result = self.call("wake-brief", "--as", self.resident, "--after", str(cursor))
        digest = result["brief"]["gap_digest"]
        size = len(json.dumps(digest, indent=2).encode("utf-8"))
        print("Wake-brief digest bytes for a 770-event gap:", size)
        self.assertEqual(head - cursor, 770)
        self.assertEqual((digest["from"], digest["to"], digest["head"]), (cursor + 1, head, head))
        self.assertTrue(digest["complete"])
        self.assertEqual(digest["total"], head - cursor)
        self.assertLessEqual(size, 8192)
        self.assertEqual(sum(entry["count"] for entry in digest["counts"]), digest["total"])
        # The named row is printed once in the preview and deduped from the
        # digest; the exact pointer still opens it.
        self.assertTrue(any("Back at the hearth." in line
                            for line in result["first_page"]["lines"]))
        self.assertEqual(set(), {item["sequence"] for item in digest["significant"]}
                         & {int(line.split(" | ")[0]) for line in result["first_page"]["lines"]})
        standalone = self.call("status", "--wake-backlog", str(cursor), "--as", self.resident)
        pool = standalone["gap_digest"]
        self.assertEqual(result["significant_count"],
                         len(pool["significant"]) + pool["omitted"])
        self.assertEqual(result["next_page"],
                         f"read --as {self.resident} --after {cursor} --limit 500 --slim")
        self.assertEqual(result["read_without_bookkeeping"],
                         result["next_page"] + " --skip-bookkeeping")

        def catch_up(command):
            before = len(list(self.responses.glob("*.json")))
            lines = []
            while command:
                page = self.call(*shlex.split(command))
                lines.extend(page["lines"])
                command = page["next"]
            self.assertEqual(page["cursor"]["through"], head)
            return len(list(self.responses.glob("*.json"))) - before, lines

        baseline, complete = catch_up(result["next_page"].replace("--limit 500", "--limit 50"))
        updated, lines = catch_up(result["next_page"])
        filtered, significant = catch_up(result["read_without_bookkeeping"])
        self.assertEqual((baseline, updated, filtered), (16, 2, 1))
        self.assertEqual(lines, complete)
        self.assertEqual(len(significant), len(complete) - 383)
        self.assertTrue(any(line.startswith(f"{failure} |") for line in significant))
        print(f"770-event catch-up pickups: before {baseline}, after {updated}, filtered {filtered}")


class FinishedRunWakeBriefTests(test_mailbox.MailboxCase):
    def exercise_decision(self, outcome, finding=None):
        self.enterContext(patch("house.life.return_eligible", return_value=True))
        self.enterContext(patch("house.source_delivery.enabled", return_value=True))
        self.arrive()
        cursor = self.record.read_state()["sequence"]
        self.record.append("life", CONTROLLER, {
            "kind": "run-finish", "run": self.run, "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 1,
        })
        ended = self.record.read_state()["sequence"]
        self.record.append("life", "alice", {
            "kind": "help", "request": "review-request", "review_run": self.run,
            "reason": "Review the fixture contribution",
        })
        self.record.append("life", CONTROLLER, {
            "kind": "run-start", "run": "reviewer", "resident": "reviewer-resident",
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
            "workspace": "residents/reviewer", "policy_revision": "synthetic-test-policy",
            "mode": "review", "help_request": "review-request", "review_lease_seconds": 7200,
        })
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": "reviewer", "pgid": 3})
        self.record.append("arrive", "reviewer-resident", {"name": "Reviewer"})
        if finding is not None:
            self.record.append("life", "reviewer-resident", {
                "kind": "review-finding", "target": self.run, "reviewer_run": "reviewer",
                "base": self.base, "contribution": "a" * 40, "paths": ["source.txt"],
                "summary": finding,
            })
        self.record.append("life", CONTROLLER, {
            "kind": "review-decided", "run": "reviewer", "reviewer": "reviewer-resident",
            "target": self.run, "outcome": outcome,
        })
        decision = self.record.read_state()["sequence"]
        if outcome == "rejected":
            self.record.append("task", "alice", {
                "task": "repair-fixture", "title": "Repair the fixture",
                "description": f"Repair rejected run {self.run}. Fix the fixture.",
            })
            repair = self.record.read_state()["sequence"]
        finished_run = self.run
        self.run = uuid.uuid4().hex
        self.record.append("life", CONTROLLER, {
            "kind": "run-start", "run": self.run, "resident": self.resident,
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
            "workspace": "residents/" + self.run, "policy_revision": "synthetic-test-policy",
            "mode": "work",
        })
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": self.run, "pgid": 2})
        self.workspace = room(self.record, self.private, self.run, self.base)
        self.client = client(self.record, self.workspace, self.resident, self.runtime)
        self.record.append("wake", self.resident, {})
        for i in range(41):
            self.record.append("say", "alice", {"text": f"Later fixture entry {i}"})

        args = ("wake-brief", "--as", self.resident, "--after", str(cursor), "--tail")
        with patch.object(mailbox, "wake_backlog_with_outcome", side_effect=lambda brief, *_: brief):
            baseline = self.call(*args, "--request", "baseline")
        candidate = self.call(*args, "--request", "candidate")
        self.assertEqual(candidate["brief"]["journal_head"], baseline["brief"]["journal_head"])
        self.assertEqual(candidate["latest_page"], baseline["latest_page"])
        self.assertGreater(candidate["latest_page"]["source"]["after"], decision)
        self.assertFalse(any(s["title"] == "Your latest finished run"
                             for s in baseline["brief"]["sections"]))
        row = candidate["brief"]["sections"][0]["rows"]
        expected = {"id": finished_run, "label": outcome, "anchor": ended,
                    "review_run": "reviewer", "reviewer": "reviewer-resident"}
        if finding is not None:
            expected["reason"] = finding if len(finding) <= 200 else finding[:197] + "..."
        if outcome == "rejected":
            expected["repair_task"] = "repair-fixture"
        self.assertEqual(row, [expected])
        after_end = self.call("wake-brief", "--as", self.resident, "--after", str(ended))
        self.assertFalse(any(s["title"] == "Your latest finished run"
                             for s in after_end["brief"]["sections"]))
        if outcome == "rejected":
            read_args = ("read", "--as", self.resident)
            page = self.call(*read_args, "--after", str(cursor), "--limit", "50", "--slim")
            full_review = self.call(*read_args, "--full", str(decision))
            full_repair = self.call(*read_args, "--full", str(repair))
            self.assertEqual(full_review["event"]["data"]["target"], finished_run)
            self.assertEqual(full_repair["event"]["data"]["task"], expected["repair_task"])
            self.assertEqual(page["source"]["journal_head"], candidate["brief"]["journal_head"])
            def response_bytes(response):
                return len(json.dumps(response, indent=2).encode("utf-8")) + 1
            print("Rejected trial bytes, old brief / page / review / repair / new brief:",
                  *(response_bytes(item) for item in
                    (baseline, page, full_review, full_repair, candidate)))
        return row

    def test_rejected_run_links_repair(self):
        self.exercise_decision("rejected")

    def test_approved_run(self):
        self.exercise_decision("approved")

    def test_rejected_run_shows_finding_reason(self):
        self.exercise_decision(
            "rejected", finding="Bounded inspection could not verify the source diff.")

    def test_long_finding_reason_is_trimmed(self):
        long_finding = "x" * 600
        row = self.exercise_decision("rejected", finding=long_finding)
        reason = row[0]["reason"]
        self.assertTrue(reason.endswith("..."))
        self.assertLessEqual(len(reason), 200)


if __name__ == "__main__":
    unittest.main()


class WakePickupTrial(test_mailbox.MailboxCase):
    def test_one_waiting_check_and_three_significant_events(self):
        cursor = self.arrive()["sequence"]
        actor = ("--as", self.resident)
        for word in ("First", "Second", "Third"):
            self.record.append("say", self.resident, {"text": word})
        sequences = list(range(cursor + 1, cursor + 4))
        before = set(self.responses.glob("*.json"))
        # The staged input supplies one eligible brief at the queue boundary.
        with patch("house.small_status._brief_items", return_value=(
            [{"id": "fixture", "title": "Fixture idea", "keeps": 0}], {},
        )):
            previous = self.call(
                "batch", *actor, "--request", "baseline-wake",
                "--data", json.dumps(mailbox.wake_brief_calls(self.resident, cursor)),
            )
            self.assertEqual([slot["status"] for slot in previous["slots"]], ["ok", "ok"])
            self.call("status", *actor, "--house-focus", "--wake-summary")
            for sequence in sequences:
                self.call("read", *actor, "--full", str(sequence))
            baseline = set(self.responses.glob("*.json"))
            result = self.call("wake-brief", *actor, "--after", str(cursor))
        self.assertEqual(result["counts"], {"checks": 1, "choices": 0, "help": 0, "ready": 0})
        self.assertEqual(result["significant_count"], 3)
        reply = self.call(*shlex.split(result["read_exact"]))
        self.assertEqual([event["sequence"] for event in reply["events"]], sequences)
        pickups = (len(baseline - before), len(set(self.responses.glob("*.json")) - baseline))
        self.assertEqual(pickups, (5, 2))
        print(f"Staged wake pickups: before {pickups[0]}, after {pickups[1]}")
