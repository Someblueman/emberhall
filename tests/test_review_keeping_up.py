"""Reviews keep up (Steward, 30 November): everything is gated on the owner migration providers.ROUTES."""
import fcntl
import hashlib
import json
import subprocess
import tempfile
import time
import types
import unittest

from house.life import CONTROLLER
from pathlib import Path
from unittest.mock import patch

from house import home, home_work, maintenance, providers, source_delivery, staffing
from house.body import export
from tests.support import HouseCase
from tests.test_project_work import projects, start_data

GIT = ("git", "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local")


def migrations(*scopes) -> dict:
    return {"migrations": {scope: {"at": 0, "sequence": 1} for scope in scopes}}


def staffing_state(*, after: bool, requests=None, runs=None, extra_scopes=()) -> dict:
    scopes = ([providers.ROUTES] if after else []) + list(extra_scopes)
    return {"maintenance": migrations(*scopes), "at": 0, "tasks": {}, "residents": {},
            "life": {"runs": runs or {}, "requests": requests or {}, "rooms": {}}}


def review(status="pending", run=None, target="x"):
    item = {"status": status, "review_run": target, "resident": CONTROLLER}
    if run:
        item["run"] = run
    return item


def WIDE(*args):
    return home_work.recorded_report_changes(*args, True)


class ReviewRoomTests(unittest.TestCase):
    def test_no_extra_before_the_migration_however_many_reviews_wait(self):
        requests = {f"q{n}": review() for n in range(5)}
        state = staffing_state(after=False, requests=requests)
        self.assertEqual(0, staffing.review_room(state))
        plain = staffing_state(after=False)
        self.assertEqual(staffing.capacity(plain), staffing.capacity(state))

    def test_one_place_per_pending_review_after_the_migration(self):
        self.assertEqual(0, staffing.review_room(staffing_state(after=True)))
        for count in (1, 2, 3):
            requests = {f"q{n}": review() for n in range(count)}
            self.assertEqual(count, staffing.review_room(staffing_state(after=True, requests=requests)))

    def test_an_assigned_review_counts_only_while_its_run_is_active(self):
        runs = {"live": {"status": "active", "agent": "codex", "model": "gpt-6.2-sol"},
                "done": {"status": "completed", "agent": "codex", "model": "gpt-6.2-sol"}}
        state = staffing_state(after=True, runs=runs, requests={
            "a": review("assigned", "live"), "b": review("assigned", "done"),
            "c": review("assigned", "missing"), "d": review("assigned")})
        self.assertEqual(1, staffing.review_room(state))

    def test_resolved_or_other_requests_do_not_count(self):
        runs = {"live": {"status": "active", "agent": "codex", "model": "gpt-6.2-sol"}}
        state = staffing_state(after=True, runs=runs, requests={
            "resolved": review("resolved"),
            "note": {"status": "pending", "target_resident": "bob"},
            "help": {"status": "pending", "task": "t1"},
            "assigned-help": {"status": "assigned", "run": "live", "task": "t1"}})
        self.assertEqual(0, staffing.review_room(state))

    def test_the_lighter_load_upgrade_brings_the_extra_back_to_three(self):
        requests = {f"q{n}": review() for n in range(10)}
        queue = staffing_state(after=True, requests=requests, extra_scopes=(providers.REVIEW_QUEUE,))
        lighter = staffing_state(after=True, requests=requests,
                                 extra_scopes=(providers.REVIEW_QUEUE, providers.REVIEW_LOAD))
        self.assertEqual(8, staffing.review_room(queue))
        self.assertEqual(3, staffing.review_room(lighter))
        for limit in ("total_limit", "regular_limit", "helper_limit"):
            self.assertEqual(staffing.capacity(queue)[limit] - 5, staffing.capacity(lighter)[limit])

    def test_the_extra_is_capped_at_the_review_slots(self):
        requests = {f"q{n}": review() for n in range(10)}
        before = staffing_state(after=True, requests=requests)
        after = staffing_state(after=True, requests=requests, extra_scopes=(providers.REVIEW_QUEUE,))
        self.assertEqual(3, staffing.review_room(before))
        self.assertEqual(8, staffing.review_room(after))
        for limit in ("total_limit", "regular_limit", "helper_limit"):
            self.assertEqual(staffing.capacity(before)[limit] + 5, staffing.capacity(after)[limit])

    def test_every_limit_rises_by_the_extra_and_nothing_else_changes(self):
        runs = {"live": {"status": "active", "agent": "codex", "model": "gpt-6.2-sol"}}
        requests = {"a": review("assigned", "live"), "b": review(), "c": review()}
        for scopes in ((), (staffing.SCOPE,), (staffing.SCOPE, staffing.MOMENTUM)):
            with self.subTest(scopes=scopes):
                before = staffing.capacity(staffing_state(after=False, runs=runs, extra_scopes=scopes))
                plain = staffing.capacity(staffing_state(after=True, runs=runs, extra_scopes=scopes))
                after = staffing.capacity(staffing_state(after=True, runs=runs, requests=requests,
                                                         extra_scopes=scopes))
                self.assertEqual(before, plain, "the migration alone changes no limit")
                for limit in ("total_limit", "regular_limit", "helper_limit"):
                    self.assertEqual(before[limit] + 3, after[limit], limit)
                for same in ("baseline", "regular", "helpers", "total"):
                    self.assertEqual(before[same], after[same], same)


class QueueReviewTests(unittest.TestCase):
    """queue_review against a fake journal that records each help request it is given."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="review-queue-")
        self.addCleanup(directory.cleanup)
        self.private = Path(directory.name)

    def house(self, *, after, ended, requests=None, status="completed"):
        scopes = [maintenance.DELIVERY_SCOPE] + ([providers.ROUTES] if after else [])
        state = {"maintenance": migrations(*scopes), "life": {"requests": dict(requests or {}), "runs": {}}}
        for run, sequence in ended.items():
            state["life"]["runs"][run] = {"status": status, "ended_sequence": sequence}
            (self.private / run).mkdir(exist_ok=True)
            (self.private / run / "contribution.json").write_text(json.dumps(
                {"status": "pending-review", "commit": run * 40, "paths": ["src/" + run + ".py"]}))
        outer = state

        class Record:
            def read(self):
                return outer, [], "head"

            def read_state(self):
                return self.read()[0]

            def append(self, op, actor, data, request):
                assert op == "life" and data["kind"] == "help", (op, data)
                outer["life"]["requests"][request] = {"status": "pending", "review_run": data["review_run"], "resident": actor}
        self.state, self.record = state, Record()
        return state

    def opened(self):
        return [key for key, item in self.state["life"]["requests"].items()
                if item["status"] == "pending" and "review_run" in item]

    def hold_integration(self):
        lock = (self.private / "integration.lock").open("a+b")
        self.addCleanup(lock.close)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertTrue(source_delivery.integration_inflight(self.record, self.private))

    def test_a_huge_contribution_is_named_briefly_and_a_refusal_never_stops_the_queue(self):
        # Steward, 3 December: 2,758 paths made one request too long, and nothing behind it was queued for two days.
        self.house(after=True, ended={"a": 1, "b": 2, "c": 3, "d": 4})
        report = json.loads((self.private / "a" / "contribution.json").read_text())
        report["paths"] = [f"evidence/{n}.md" for n in range(2758)]
        (self.private / "a" / "contribution.json").write_text(json.dumps(report))
        reasons = {}
        append = self.record.append

        def recording(op, actor, data, request):
            reasons[data["review_run"]] = data["reason"]
            if data["review_run"] == "b":
                raise ValueError("invalid reason")
            return append(op, actor, data, request)
        self.record.append = recording
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-a", "source-review-c", "source-review-d"], self.opened())
        self.assertLess(len(reasons["a"]), 20000)
        self.assertIn("and 2733 more (inspect lists them all)", reasons["a"])
        self.assertEqual("b", json.loads((self.private / "source-review-error.json").read_text())["run"])

    def test_before_the_migration_one_review_at_a_time(self):
        self.house(after=False, ended={"a": 5, "b": 3, "c": 9})
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-a"], self.opened(), "run id order, as before")
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-a"], self.opened())

    def test_before_the_migration_an_integration_in_flight_pauses_it(self):
        self.house(after=False, ended={"a": 5, "b": 3})
        self.hold_integration()
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual([], self.opened())

    def test_after_the_migration_up_to_three_oldest_first(self):
        self.house(after=True, ended={"a": 50, "b": 40, "c": 30, "d": 20, "e": 10})
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-c", "source-review-d", "source-review-e"], sorted(self.opened()))
        self.assertNotIn("source-review-a", self.opened())
        self.assertNotIn("source-review-b", self.opened())
        self.assertEqual(["source-review-e", "source-review-d", "source-review-c"], self.opened(),
                         "opened oldest ended_sequence first")

    def test_after_the_migration_nothing_opens_once_three_are_open(self):
        self.house(after=True, ended={"a": 1, "b": 2, "c": 3, "d": 4})
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(3, len(self.opened()))
        source_delivery.queue_review(self.record, self.private)
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-a", "source-review-b", "source-review-c"], self.opened())

    def test_review_queue_migration_opens_eight_newest_first(self):
        self.house(after=True, ended=dict(zip("abcdefghij", (6, 1, 8, 2, 9, 3, 10, 4, 7, 5))))
        self.state["maintenance"]["migrations"][providers.REVIEW_QUEUE] = {}
        source_delivery.queue_review(self.record, self.private)
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual([f"source-review-{run}" for run in "geciajhf"], self.opened())

    def test_open_reviews_count_against_the_three_and_resolved_ones_do_not(self):
        requests = {"source-review-x": {"status": "assigned", "review_run": "x", "resident": CONTROLLER},
                    "source-review-y": {"status": "resolved", "review_run": "y"}}
        self.house(after=True, ended={"a": 1, "b": 2, "c": 3, "d": 4}, requests=requests)
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-a", "source-review-b"], self.opened(), "one assigned, two more fit")
        full = {f"source-review-{n}": {"status": "pending", "review_run": n, "resident": CONTROLLER} for n in "xyz"}
        self.house(after=True, ended={"a": 1}, requests=full)
        source_delivery.queue_review(self.record, self.private)
        self.assertNotIn("source-review-a", self.state["life"]["requests"])

    def test_after_the_migration_an_integration_in_flight_does_not_pause_it(self):
        self.house(after=True, ended={"a": 5, "b": 3})
        self.hold_integration()
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-b", "source-review-a"], self.opened())

    def test_never_a_second_request_for_the_same_run(self):
        requests = {"source-review-a": {"status": "resolved", "review_run": "a"}}
        self.house(after=True, ended={"a": 1, "b": 2}, requests=requests)
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-b"], self.opened())
        self.assertEqual("resolved", self.state["life"]["requests"]["source-review-a"]["status"])
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-b"], self.opened())

    def test_a_review_a_resident_asked_for_neither_fills_the_slots_nor_is_duplicated(self):
        theirs = {f"theirs-{n}": {"status": "pending", "review_run": n, "resident": "fern"} for n in "abc"}
        self.house(after=True, ended={"a": 1, "b": 2, "c": 3, "d": 4, "e": 5, "f": 6}, requests=theirs)
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(["source-review-d", "source-review-e", "source-review-f"],
                         [key for key in self.opened() if key.startswith("source-review-")])

    def test_unfinished_runs_are_not_reviewed(self):
        self.house(after=True, ended={"a": 1, "b": 2}, status="active")
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual([], self.opened())


class RecordedReportChangesTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="recorded-report-")
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        self.git("init", "-q")
        (self.repo / "docs").mkdir()
        (self.repo / "docs/OLD.md").write_text("old\n")
        (self.repo / "evidence").mkdir()
        (self.repo / "evidence/old.md").write_text("old\n")
        (self.repo / "source.py").write_text("x = 1\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        command = GIT + args if args[0] == "commit" else ("git",) + args
        return subprocess.run(command, cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def contribute(self, files: dict, modify=None, delete=()):
        for name, body in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        for name, body in (modify or {}).items():
            (self.repo / name).write_bytes(body)
        for name in delete:
            (self.repo / name).unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "contribution")
        return self.git("rev-parse", "HEAD")

    def artifacts(self, files: dict) -> dict:
        return {name: {"task": "t", "sequence": 1, "sha256": hashlib.sha256(body).hexdigest()}
                for name, body in files.items()}

    def changes(self, files, **options):
        head = self.contribute(files, **options)
        return WIDE(self.repo, self.base, head, self.artifacts(files))

    def test_a_new_report_under_docs_or_evidence_is_recorded(self):
        for name in ("docs/X_REVIEW.md", "docs/area/x.json", "docs/a/b/c-d_e.f.md",
                     "evidence/native-residents/r.md", "evidence/other/deep/x.json"):
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", self.base)
                files = {name: b"finished report\n"}
                self.assertEqual(self.artifacts(files), self.changes(files))

    def test_before_the_migration_only_native_resident_reports_are_recorded(self):
        for name, recorded in (("docs/X_REVIEW.md", False), ("evidence/other/x.json", False),
                               ("evidence/native-residents/r.md", True)):
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", self.base)
                files = {name: b"finished report\n"}
                head = self.contribute(files)
                found = home_work.recorded_report_changes(self.repo, self.base, head, self.artifacts(files))
                self.assertEqual(self.artifacts(files) if recorded else {}, found)

    def test_several_matching_reports_are_all_recorded(self):
        files = {"docs/A_REVIEW.md": b"a\n", "docs/area/b.json": b"{}\n", "evidence/c.md": b"c\n"}
        self.assertEqual(self.artifacts(files), self.changes(files))

    def test_a_modified_file_is_not_recorded(self):
        files = {"docs/OLD.md": b"new text\n"}
        head = self.contribute({}, modify=files)
        self.assertEqual({}, WIDE(
            self.repo, self.base, head, self.artifacts(files)))

    def test_a_deleted_file_is_not_recorded(self):
        head = self.contribute({}, delete=["docs/OLD.md"])
        self.assertEqual({}, WIDE(self.repo, self.base, head, {}))

    def test_paths_outside_docs_and_evidence_are_not_recorded(self):
        for name in ("notes/X_REVIEW.md", "src/x.json", "README.md", "mydocs/x.md", "docs.md", "x/docs/y.md"):
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", self.base)
                self.assertEqual({}, self.changes({name: b"report\n"}))

    def test_a_name_with_dotdot_is_not_recorded(self):
        self.assertTrue(home_work.RECORDED_REPORT.fullmatch("docs/a..b.md"),
                        "the pattern alone allows it; the explicit check refuses")
        self.assertEqual({}, self.changes({"docs/a..b.md": b"report\n"}))

    def test_other_extensions_are_not_recorded(self):
        for name in ("docs/x.txt", "docs/x.py", "docs/x.md.bak", "docs/x", "docs/x.MD", "evidence/x.yaml"):
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", self.base)
                self.assertEqual({}, self.changes({name: b"report\n"}))

    def test_a_file_not_in_the_journal_artifacts_is_not_recorded(self):
        head = self.contribute({"docs/X_REVIEW.md": b"report\n"})
        self.assertEqual({}, WIDE(self.repo, self.base, head, {}))
        other = self.artifacts({"docs/OTHER.md": b"report\n"})
        self.assertEqual({}, WIDE(self.repo, self.base, head, other))

    def test_bytes_that_differ_from_the_journal_are_not_recorded(self):
        head = self.contribute({"docs/X_REVIEW.md": b"report\n"})
        journal = self.artifacts({"docs/X_REVIEW.md": b"a different report\n"})
        self.assertEqual({}, WIDE(self.repo, self.base, head, journal))

    def test_any_mixed_contribution_is_not_recorded(self):
        report = {"docs/X_REVIEW.md": b"report\n"}
        for label, extra, modify in (("source", {"source2.py": b"y = 2\n"}, None),
                                     ("modified", {}, {"docs/OLD.md": b"changed\n"}),
                                     ("outside", {"notes/n.md": b"n\n"}, None),
                                     ("bad extension", {"docs/n.txt": b"n\n"}, None)):
            with self.subTest(label):
                self.git("reset", "-q", "--hard", self.base)
                files = report | extra
                head = self.contribute(files, modify=modify)
                self.assertEqual({}, WIDE(
                    self.repo, self.base, head, self.artifacts(files | (modify or {}))))


class ReclassifyRecordedTests(unittest.TestCase):
    """Coordinator.reclassify_recorded on a stub holding only record and private."""

    BODY = b"A finished report.\n"
    NAME = "docs/X_REVIEW.md"

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="reclassify-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.private = self.root / "house-home"
        self.private.mkdir()
        self.runs, self.requests, self.events = {}, {}, [{"op": "arrive", "actor": "x", "data": {}}]

    def git(self, repo, *args):
        command = GIT + args if args[0] == "commit" else ("git",) + args
        return subprocess.run(command, cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

    def waiting(self, run, files=None, *, resident=None, status="pending-review"):
        """A waiting contribution for run whose resident finished the files' artifacts."""
        files = {self.NAME: self.BODY} if files is None else files
        resident = resident or "res-" + run
        folder = self.private / run
        folder.mkdir()
        scratch = self.root / ("scratch-" + run)
        scratch.mkdir()
        self.git(scratch, "init", "-q")
        (scratch / "source.py").write_text("x = 1\n")
        self.git(scratch, "add", ".")
        self.git(scratch, "commit", "-q", "-m", "base")
        base = self.git(scratch, "rev-parse", "HEAD")
        for name, body in files.items():
            (scratch / name).parent.mkdir(parents=True, exist_ok=True)
            (scratch / name).write_bytes(body)
        self.git(scratch, "add", "-A")
        self.git(scratch, "commit", "-q", "-m", "contribution")
        commit = self.git(scratch, "rev-parse", "HEAD")
        scratch.rename(folder / ("source-" + commit + ".git"))
        item = {"status": status, "commit": commit, "base": base, "paths": sorted(files)}
        (folder / "contribution.json").write_text(json.dumps(item))
        launched = len(self.events)
        self.events.append({"op": "finish", "actor": resident, "data": {
            "task": "t", "artifacts": {name: {"sha256": hashlib.sha256(body).hexdigest()}
                                       for name, body in files.items()}}})
        self.events.append({"op": "say", "actor": resident, "data": {}})
        self.runs[run] = {"resident": resident, "launched_sequence": launched, "ended_sequence": launched + 3,
                          "status": "completed"}
        return item

    def reclassify(self, *, after=True):
        scopes = [providers.ROUTES] if after else []
        state = {"maintenance": migrations(*scopes), "life": {"runs": self.runs, "requests": self.requests}}
        stub = types.SimpleNamespace(private=self.private,
                                     record=types.SimpleNamespace(read_state=lambda: state,
                                         read_events_slice=lambda start, end=None: (state, self.events[start:end], "head")))
        return home.Coordinator.reclassify_recorded(stub)

    def stored(self, run):
        return json.loads((self.private / run / "contribution.json").read_text())

    def test_a_qualifying_contribution_becomes_journal_recorded(self):
        before = self.waiting("one")
        with patch("house.home.time.time", return_value=1234.5):
            report = self.reclassify()
        self.assertEqual({"recorded": ["one"], "errors": {}}, report)
        after = self.stored("one")
        self.assertEqual("journal-recorded", after["status"])
        self.assertEqual(before["commit"], after["commit"])
        self.assertEqual(1234.5, after["reclassified_at"])
        self.assertEqual({self.NAME}, set(after["journal_artifacts"]))
        self.assertEqual(hashlib.sha256(self.BODY).hexdigest(), after["journal_artifacts"][self.NAME]["sha256"])
        self.assertEqual([], home.pending_contributions(self.private))

    def test_nothing_is_rewritten_before_the_migration(self):
        before = self.waiting("one")
        self.assertIsNone(self.reclassify(after=False))
        self.assertEqual(before, self.stored("one"))

    def test_an_open_review_request_leaves_it_alone(self):
        for status in ("pending", "assigned"):
            with self.subTest(status=status):
                run = "open-" + status
                before = self.waiting(run)
                self.requests["source-review-" + run] = {"status": status, "review_run": run}
                self.assertEqual({"recorded": [], "errors": {}}, self.reclassify())
                self.assertEqual(before, self.stored(run))

    def test_an_open_review_under_another_request_id_leaves_it_alone(self):
        before = self.waiting("other")
        self.requests["fern-asks"] = {"status": "assigned", "review_run": "other", "resident": "fern"}
        self.assertEqual({"recorded": [], "errors": {}}, self.reclassify())
        self.assertEqual(before, self.stored("other"))

    def test_a_resolved_review_request_does_not_protect_it(self):
        self.waiting("done")
        self.requests["source-review-done"] = {"status": "resolved", "review_run": "done"}
        self.assertEqual(["done"], self.reclassify()["recorded"])

    def test_a_final_review_leaves_it_alone(self):
        before = self.waiting("final")
        (self.private / "final" / "integration.json").write_text(json.dumps(
            {"run": "final", "contribution": before["commit"], "status": "rejected"}))
        self.assertEqual({"recorded": [], "errors": {}}, self.reclassify())
        self.assertEqual(before, self.stored("final"))

    def test_other_contributions_are_left_alone(self):
        mixed = self.waiting("mixed", {self.NAME: self.BODY, "source2.py": b"y = 2\n"})
        self.runs["mixed"]["resident"] = "res-mixed"
        # the journal only vouches for the report, so the source file keeps it in review
        self.events[self.runs["mixed"]["launched_sequence"]]["data"]["artifacts"].pop("source2.py")
        recorded = self.waiting("recorded", status="journal-recorded")
        unknown = self.waiting("unknown")
        del self.runs["unknown"]
        nothing = self.waiting("nothing", status="no-changes")
        self.assertEqual({"recorded": [], "errors": {}}, self.reclassify())
        for run, item in (("mixed", mixed), ("recorded", recorded), ("unknown", unknown), ("nothing", nothing)):
            self.assertEqual(item, self.stored(run), run)

    def test_a_missing_source_or_bad_file_is_skipped_or_reported_not_fatal(self):
        gone = self.waiting("gone")
        for source in (self.private / "gone").glob("source-*.git"):
            subprocess.run(["rm", "-rf", str(source)], check=True)
        (self.private / "garbled").mkdir()
        (self.private / "garbled" / "contribution.json").write_text("{")
        self.waiting("fine")
        report = self.reclassify()
        self.assertEqual(["fine"], report["recorded"])
        self.assertEqual({"garbled"}, set(report["errors"]))
        self.assertEqual(gone, self.stored("gone"))


class ReclassifyOncePerStartTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch("house.inbox.poll", return_value={"accepted": []}))

    def test_it_runs_once_per_coordinator_start(self):
        runtime = self.root / "runtime.pyz"
        runtime.touch()
        calls = []
        with patch.object(home.Coordinator, "reclassify_recorded",
                          lambda self: calls.append(1) or {"recorded": [], "errors": {}}), \
                patch.object(home.Coordinator, "observe_allowance", lambda self: None), \
                patch.object(home.Coordinator, "reap", lambda self: []), \
                patch.object(home.Coordinator, "resolve_completed_help", lambda self: None), \
                patch.object(home.Coordinator, "service_mailboxes", lambda self: None), \
                patch.object(home.Coordinator, "renovate", lambda self: False), \
                patch("house.source_delivery.queue_review", lambda record, private: None), \
                patch("house.home.staffing.capacity", lambda state: {"total_limit": 0}):
            coordinator = home.Coordinator(self.record, runtime)
            self.addCleanup(coordinator.close)
            coordinator.private.mkdir(exist_ok=True)
            coordinator.tick(start=False)
            self.assertEqual([], calls, "a tick that starts nothing does not use up the check")
            coordinator.tick()
            coordinator.tick()
            self.assertEqual([1], calls)
            self.assertFalse((coordinator.private / "reclassified-reports.json").exists())
            restarted = home.Coordinator(self.record, runtime)
            self.addCleanup(restarted.close)
            restarted.tick()
            self.assertEqual([1, 1], calls, "a new coordinator checks again")

    def test_it_waits_for_the_migration_instead_of_using_up_the_check(self):
        runtime = self.root / "runtime.pyz"
        runtime.touch()
        answers = [None, None, {"recorded": [], "errors": {}}]
        calls = []
        with patch.object(home.Coordinator, "reclassify_recorded",
                          lambda self: calls.append(1) or answers.pop(0)), \
                patch.object(home.Coordinator, "observe_allowance", lambda self: None), \
                patch.object(home.Coordinator, "reap", lambda self: []), \
                patch.object(home.Coordinator, "resolve_completed_help", lambda self: None), \
                patch.object(home.Coordinator, "service_mailboxes", lambda self: None), \
                patch.object(home.Coordinator, "renovate", lambda self: False), \
                patch("house.source_delivery.queue_review", lambda record, private: None), \
                patch("house.home.staffing.capacity", lambda state: {"total_limit": 0}):
            coordinator = home.Coordinator(self.record, runtime)
            self.addCleanup(coordinator.close)
            coordinator.private.mkdir(exist_ok=True)
            for _ in range(5):
                coordinator.tick()
            self.assertEqual([1, 1, 1], calls, "checked each round until it ran once")


class FrameCopyTests(HouseCase):
    def test_the_marshal_copy_gives_the_same_frames_as_deepcopy(self):
        self.record.append("say", "alice", {"text": "Hello"})
        self.task()
        self.record.append("say", "bob", {"text": "Second ✓ thought"})
        self.record.append("arrive", "watch-keeper", {"name": "Watch keeper"})
        fast = export(self.record)["frames"]
        with patch("house.body.marshal.dumps", side_effect=ValueError("unmarshallable")) as dumps:
            slow = export(self.record)["frames"]
        self.assertGreaterEqual(dumps.call_count, len(slow), "every frame took the deepcopy fallback")
        self.assertGreater(len(fast), 3)
        self.assertEqual(json.dumps(fast), json.dumps(slow))
        self.assertEqual(fast, slow)


class ReviewAdmissionTests(HouseCase):
    """The real admission loop of Coordinator.tick with native starts replaced.

    The journal is real (three or fewer ordinary runs, a ready project task); the migration and the review
    requests are laid over each state read, because a review request needs a stopped contribution to be
    admitted by the reducer. The start stub records its arguments and "starts" a fake active run that the
    next read shows, so the loop sees the places it has used.
    """

    def setUp(self):
        super().setUp()
        self.record = projects(self)
        self.runtime = self.root / "fixture.pyz"
        self.runtime.write_bytes(b"inert")
        self.coordinator = home.Coordinator(self.record, self.runtime)
        self.addCleanup(self.coordinator.close)
        self.addCleanup(self.coordinator.running.clear)    # the fake runs have no process or log to reap
        self.coordinator.private.mkdir(exist_ok=True)
        self.requests, self.fake_runs, self.calls = {}, {}, []
        self.real_read = self.record.read

    def regulars(self, count):
        """Ordinary runs, each holding a task claim, so none is idle to cover the ready project task."""
        for n in range(count):
            resident = f"resident-busy{n}"
            self.record.append("life", CONTROLLER, start_data(f"busy{n}"))
            self.record.append("arrive", resident, {"name": resident})
            self.record.append("task", "alice", {"task": f"busy-task{n}", "title": "Busy", "description": "Held"})
            self.record.append("claim", resident, {"task": f"busy-task{n}", "expect": 0,
                                                   "token": f"busy{n}", "seconds": 36000})

    def offer(self):
        self.record.append("task", "alice", {"task": "project-work", "title": "Project work",
                                             "description": "One owned fixture", "ready": True,
                                             "project": "earlier"})

    def review(self, key, *, at, resident=CONTROLLER):
        self.requests[key] = {"status": "pending", "review_run": "done-" + key, "resident": resident,
                              "reason": "Review", "at": float(at)}

    def read(self, after):
        real = self.real_read()
        state = json.loads(json.dumps(real[0]))
        if after:
            state.setdefault("maintenance", {}).setdefault("migrations", {})[providers.ROUTES] = {
                "at": 0, "sequence": 1}
        for key, item in self.requests.items():
            state["life"]["requests"][key] = dict(item)
            state["life"]["runs"].setdefault("done-" + key, {"status": "completed", "agent": "codex",
                "model": "gpt-6.1-sol", "resident": "author-" + key, "ended_sequence": 1,
                "started_sequence": 1, "mode": "work"})
        state["life"]["runs"].update({key: dict(item) for key, item in self.fake_runs.items()})
        return (state,) + tuple(real[1:])

    def start(self, kind, help_id=None, **kwargs):
        self.calls.append((kind, help_id, kwargs))
        run = f"fake-{len(self.calls)}"
        self.fake_runs[run] = {"status": "active", "agent": kind, "model": providers.DEFAULTS[kind],
                               "resident": "resident-" + run, "started_sequence": 100 + len(self.calls), "started_at": time.time(),
                               "mode": "work", **({"help_request": help_id} if help_id else {}),
                               **({"task": kwargs["task_id"], "task_generation": kwargs["task_generation"]}
                                  if kwargs.get("task_id") else {})}
        if help_id in self.requests:
            self.requests[help_id].update(status="assigned", run=run)
        self.coordinator.running[run] = None
        return run

    def tick(self, *, after=True):
        with patch.object(self.record, "read", side_effect=lambda: self.read(after)), \
                patch.object(self.record, "read_state", side_effect=lambda: self.read(after)[0]), \
                patch.object(self.coordinator, "start", side_effect=self.start), \
                patch.object(self.coordinator, "reap", return_value=[]), \
                patch("house.source_delivery.queue_review"):
            return self.coordinator.tick(poll=False)

    def started_for(self):
        return [(help_id, kwargs.get("task_id")) for _, help_id, kwargs in self.calls]

    def test_reviews_start_beyond_the_usual_limit_oldest_first_and_never_the_project_task(self):
        self.regulars(3)
        self.offer()
        self.review("source-review-late", at=300)
        self.review("source-review-early", at=100)
        state = self.read(True)[0]
        limits = staffing.capacity(state)
        self.assertEqual((3, 2), (limits["regular"], staffing.review_room(state)))
        self.assertEqual(limits["regular_limit"] - 2, limits["regular"])
        result = self.tick()
        self.assertEqual([("source-review-early", None), ("source-review-late", None)], self.started_for())
        self.assertEqual(2, len(result["started"]))
        self.assertTrue(all(kwargs["scheduled"] and not kwargs["backlog"] for _, _, kwargs in self.calls))
        self.assertNotIn("project-work", [task for _, task in self.started_for()])
        self.assertEqual(5, staffing.capacity(self.read(True)[0])["regular"], "the usual three plus the two reviews")

    def test_before_the_migration_nothing_starts_beyond_the_usual_limit(self):
        self.regulars(3)
        self.offer()
        self.review("source-review-a", at=100)
        self.review("source-review-b", at=200)
        self.assertEqual(0, staffing.review_room(self.read(False)[0]))
        result = self.tick(after=False)
        self.assertEqual([], self.calls)
        self.assertEqual([], result["started"])

    def test_a_review_a_resident_filed_adds_no_place_and_starts_nothing_beyond_the_limit(self):
        self.regulars(3)
        self.offer()
        self.review("filed-by-fern", at=100, resident="fern")
        self.assertEqual(0, staffing.review_room(self.read(True)[0]))
        result = self.tick()
        self.assertEqual([], self.calls)
        self.assertEqual([], result["started"])

    def test_a_resident_filed_review_does_not_use_the_places_the_coordinators_add(self):
        self.regulars(3)
        self.review("filed-by-fern", at=1, resident="fern")
        self.review("source-review-a", at=500)
        self.tick()
        self.assertEqual(["source-review-a"], [help_id for _, help_id, _ in self.calls])

    def test_below_the_usual_limit_the_project_task_still_starts_as_before(self):
        self.regulars(2)
        self.offer()
        for after in (False, True):
            with self.subTest(after=after):
                self.calls.clear()
                self.fake_runs.clear()
                self.coordinator.running.clear()
                self.tick(after=after)
                self.assertEqual([(None, "project-work")], self.started_for(),
                                 "one place left under the usual limit, and the project task takes it")

    def test_below_the_limit_the_project_task_takes_the_usual_place_and_the_review_the_extra_one(self):
        self.regulars(2)
        self.offer()
        self.review("source-review-a", at=100)
        self.tick()
        self.assertEqual([(None, "project-work"), ("source-review-a", None)], self.started_for())
        self.assertEqual(4, staffing.capacity(self.read(True)[0])["regular"])


class KeepDocsPromptTests(unittest.TestCase):
    def prompt(self, after: bool) -> str:
        state = {"maintenance": migrations(*([providers.ROUTES] if after else [])), "at": 0,
                 "life": {"runs": {"run1": {"agent": "codex", "model": "gpt-6.1-sol", "status": "active",
                                            "resident": "newbie"}}, "requests": {}, "rooms": {}},
                 "tasks": {}, "residents": {}, "wake_policy": None}
        stub = types.SimpleNamespace(record=types.SimpleNamespace(read=lambda: (state, [], 0), read_state=lambda: state), focus=None,
                                     running={}, private=Path(tempfile.mkdtemp()))
        with tempfile.TemporaryDirectory() as folder, patch("house.home.active_prompt", lambda state: ""):
            return home.Coordinator.prompt(stub, state, "run1", "newbie", Path(folder),
                                           Path(folder) / "client", None)

    def test_the_docs_rule_is_in_the_prompt_only_after_the_migration(self):
        self.assertNotIn("KEEP docs/ ORGANISED", self.prompt(False))
        self.assertNotIn(home.KEEP_DOCS, self.prompt(False))
        after = self.prompt(True)
        self.assertIn(home.KEEP_DOCS, after)
        for words in ("KEEP docs/ ORGANISED", "evidence/native-residents/", "Never put one in docs/",
                      "docs/README.md"):
            self.assertIn(words, after)


if __name__ == "__main__":
    unittest.main()


class LowDiskTests(HouseCase):
    """Steward, 3 December: below 15 GB free no new resident starts, and the journal says so once."""

    def coordinator(self):
        runtime = self.root / "inert-runtime.pyz"
        runtime.touch()
        self.record.append("arrive", CONTROLLER, {"name": "Clock"})
        return home.Coordinator(self.record, runtime)

    def said(self):
        return [e["data"]["text"] for e in self.record.read()[1] if e["op"] == "say"]

    def test_pauses_and_resumes_once_each_way_only_after_the_migration(self):
        coordinator = self.coordinator()
        usage = lambda free: types.SimpleNamespace(total=200 * 2**30, used=0, free=free)
        with patch("house.home.shutil.disk_usage", return_value=usage(3 * 2**30)):
            self.assertFalse(coordinator.disk_low())
            with patch.object(providers, "housekeeping_changed", return_value=True):
                self.assertTrue(coordinator.disk_low())
                self.assertTrue(coordinator.disk_low())
        self.assertEqual(1, len(self.said()))
        self.assertIn("only 3.0 GB of disk is free", self.said()[0])
        with patch("house.home.shutil.disk_usage", return_value=usage(40 * 2**30)), \
                patch.object(providers, "housekeeping_changed", return_value=True):
            self.assertFalse(coordinator.disk_low())
            self.assertFalse(coordinator.disk_low())
        self.assertEqual(2, len(self.said()))
        self.assertIn("may start again", self.said()[1])

    def test_a_paused_tick_starts_no_one(self):
        coordinator = self.coordinator()
        with patch.object(coordinator, "disk_low", return_value=True), \
                patch.object(coordinator, "start", side_effect=AssertionError("started")) as start:
            coordinator.tick(poll=False)
        start.assert_not_called()
