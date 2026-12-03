"""Independent publication, durable install requests, and the coordinator drain."""
import json
import subprocess
import uuid
from unittest.mock import patch

from house import council, integrate, maintenance, renovation, runtime, wake_policy
from house.governance import canonical
from house.home import Coordinator
from house.home_work import contribution, git, room
from house.life import CONTROLLER
from house.owner_upgrade import REQUEST, atomic_json
from house.providers import INSTALL_AFTER_REVIEW
from house.record import Record
from house.resident_actions import execute, known_result
from house.testrun import SUITE_ARGS
from house.watch_recovery import prepare_runtime
from tests.support import HouseCase
from tests.test_council import approval


class ReviewInstallTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.repo = self.new_repo("approved")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        self.record = Record(self.repo)
        with patch("house.record.uuid.uuid4", side_effect=[uuid.uuid4(), uuid.UUID(council.APPROVED_HOUSE)]):
            self.record.found("Review install fixture", "Initial rules")
        for actor in ("alice", "bob", CONTROLLER):
            self.record.append("arrive", actor, {"name": actor})
        for directory in ("house", "docs", "tests"):
            (self.repo / directory).mkdir()
        names = (wake_policy.PROTECTED_FILES | maintenance.OWNER_MODULES | maintenance.COURSE_MODULES
                 | {"house/view.py", "house/example.py", "docs/WATCH_PROMPT.md", "tests/test_fixture.py"})
        for name in names:
            (self.repo / name).write_text("# Fixture source\n")
        self.commit("Base runtime")
        self.snapshot = wake_policy.source_snapshot(self.repo)
        self.record.append("council-authorize", "alice", approval())
        self.record.append("council-wake-authorize", "alice", wake_policy.approval("Fixture", self.snapshot))
        self.private = self.record.common / "house-home"
        self.private.mkdir()
        self.active = prepare_runtime(self.record, self.private)
        atomic_json(self.private / "active-runtime.json", self.active)
        # The historical great-work amendment is outside this fixture's scope.
        historical = patch.object(maintenance, "enact_great_work")
        historical.start()
        self.addCleanup(historical.stop)
        self.migrate(maintenance.COURSE_SCOPE, maintenance.COURSE_SHA256,
                     extra=maintenance.OWNER_MODULES | maintenance.COURSE_MODULES)
        self.coordinator = object.__new__(Coordinator)
        self.coordinator.record, self.coordinator.private = self.record, self.private
        self.coordinator.running, self.coordinator.stopping = {}, False

    def commit(self, title):
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", title)

    def migrate(self, scope=INSTALL_AFTER_REVIEW, approval_hash="a" * 64, *, extra=()):
        state = self.record.read_state()
        old = maintenance.protected_manifest(state)
        manifest = old | {name: self.snapshot["files"][name] for name in extra}
        self.record.append("owner-migrate", "alice", {
            "scope": scope, "approval_sha256": approval_hash, "house": state["house_id"],
            "owner_id": council.OWNER_ID, "source_head": self.snapshot["source_head"],
            "source_sha256": self.snapshot["source_sha256"], "protected_files": manifest,
            "previous_manifest_sha256": maintenance.fingerprint(old),
            "previous_runtime_sha256": self.active["runtime_sha256"],
            "runtime_sha256": self.active["runtime_sha256"], "test_output_sha256": "b" * 64, "test_count": 1})

    def start(self, run, resident):
        head = git(self.repo, "rev-parse", "HEAD")
        self.record.append("life", CONTROLLER, {"kind": "run-start", "run": run,
            "resident": resident, "agent": "codex", "model": "gpt-6.1-sol", "source_head": head,
            "workspace": "residents/" + run, "policy_revision": "fixture", "mode": "work"})
        workspace = room(self.record, self.private, run, head)
        (self.private / run).mkdir()
        return head, workspace

    def finish(self, run):
        self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": run, "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def candidate(self, run="one", name="house/example.py", *, delete=False):
        author = "author-" + run
        head, workspace = self.start(run, author)
        self.record.append("arrive", author, {"name": author})
        if delete:
            (workspace / name).unlink()
        else:
            (workspace / name).write_text(f"# Contribution {run}\n")
        contribution(workspace, head, self.private / run / "contribution.json", journal_artifacts={})
        self.finish(run)

    def publish(self, run="one", *, publish=True):
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)):
            return integrate.integrate(self.record, run, "bob", publish=publish)

    def install(self, target, *, fail=False, drift=False):
        def suite(command, cwd, *, stdout, timeout):
            self.assertEqual(command[1:], SUITE_ARGS)
            self.assertEqual(git(cwd, "rev-parse", "HEAD"), target)
            if drift:
                (self.repo / "docs/later.md").write_text("New source after testing began\n")
                self.commit("Source drift")
            stdout.write(b"\nRan 1 test in 0.01s\n\nFAILED\n" if fail else b"\nRan 1 test in 0.01s\n\nOK\n")
            return subprocess.CompletedProcess(command, int(fail))

        with patch("house.test_sandbox.run", side_effect=suite) as run:
            held = self.coordinator.renovate()
        run.assert_called_once()
        return held

    def test_fixed_channel_integration_queues_and_installs_exact_commit_after_drain(self):
        self.migrate()
        self.candidate()
        _, workspace = self.start("reviewer", "fresh-reviewer")
        self.record.append("arrive", "fresh-reviewer", {"name": "Fresh reviewer"})
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": "reviewer", "pgid": 12345})
        before = self.record.read_state()["rule_revision"]
        argv = ["integrate", "one", "--as", "fresh-reviewer", "--publish"]
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)):
            receipt = execute(self.record, workspace, "fresh-reviewer", "reviewer", argv, "review")
        self.assertEqual(receipt["status"], "integrated")
        self.assertEqual(receipt["review_install"]["status"], "queued")
        self.assertEqual(known_result(self.record, "fresh-reviewer", "reviewer", argv, "review"), receipt)
        self.assertEqual(json.loads((self.private / "one/integration.json").read_text()), receipt)
        state, events, _ = self.record.read()
        request = events[state["receipts"][receipt["review_install"]["request"]] - 1]
        self.assertEqual((request["op"], request["actor"]), ("renovation-request", CONTROLLER))
        self.assertEqual((request["data"]["run"], request["data"]["author"], request["data"]["reviewer"],
                          request["data"]["contribution"], request["data"]["commit"]),
                         ("one", "author-one", "fresh-reviewer", receipt["contribution"], receipt["candidate_head"]))
        self.assertTrue(self.coordinator.renovate())
        self.assertEqual(runtime.selected(self.record), self.active)
        self.finish("reviewer")
        self.assertTrue(self.install(receipt["candidate_head"]))
        self.assertTrue(self.coordinator.stopping)
        self.assertEqual(runtime.selected(self.record)["source_head"], receipt["candidate_head"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        self.assertEqual(self.record.read_state()["rule_revision"], before)

    def test_only_independent_integrated_receipts_queue(self):
        self.migrate()
        self.candidate()
        self.record.append("wake", "author-one", {})
        with self.assertRaisesRegex(ValueError, "different, awake"):
            integrate.integrate(self.record, "one", "author-one", publish=True)
        reviewed = self.publish(publish=False)
        self.assertEqual(reviewed["status"], "reviewed")
        self.assertNotIn("review_install", reviewed)
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        self.assertFalse(any(event["op"] == "renovation-request" for event in self.record.read()[1]))

    def test_steward_only_delta_refuses_even_outside_the_protected_manifest(self):
        self.migrate()
        self.assertNotIn("house/view.py", maintenance.protected_manifest(self.record.read_state()))
        self.candidate(name="house/view.py")
        receipt = self.publish()
        outcome = receipt["review_install"]
        self.assertEqual((receipt["status"], outcome["status"]), ("integrated", "refused"))
        self.assertIn("Steward-only files differ from the active runtime: house/view.py", outcome["reason"])
        self.assertEqual(json.loads((self.private / "one/integration.json").read_text())["review_install"], outcome)
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_runtime_deletion_and_off_main_target_are_refused(self):
        self.migrate()
        self.candidate(delete=True)
        self.assertIn("unsupported runtime changes", self.publish()["review_install"]["reason"])
        git(self.repo, "switch", "-c", "side")
        self.candidate("side")
        self.assertIn("clean main tip", self.publish("side")["review_install"]["reason"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_docs_only_integration_leaves_the_install_queue_empty(self):
        self.migrate()
        self.candidate(name="docs/note.md")
        self.assertEqual(self.publish()["review_install"]["status"], "skipped")
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_target_made_dirty_after_the_fast_forward_is_refused(self):
        self.migrate()
        self.candidate()
        request = renovation.request_after_review

        def dirty(*args):
            (self.repo / "docs/local.md").write_text("Local work\n")
            return request(*args)

        with patch.object(renovation, "request_after_review", side_effect=dirty):
            outcome = self.publish()["review_install"]
        self.assertEqual(outcome["status"], "refused")
        self.assertIn("clean main tip", outcome["reason"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_newer_integration_coalesces_and_includes_all_changed_modules(self):
        self.migrate()
        self.candidate()
        first = self.publish()
        self.candidate("two", "house/another.py")
        second = self.publish("two")
        state = self.record.read_state()
        self.assertEqual(renovation.pending(state), [second["review_install"]["request"]])
        queued = renovation.pending_review(state)
        self.assertNotEqual(queued["commit"], first["candidate_head"])
        self.assertEqual(queued["commit"], second["candidate_head"])
        self.assertEqual(set(queued["files"]), {"house/another.py", "house/example.py"})
        self.assertTrue(self.install(second["candidate_head"]))

    def test_owner_upgrade_has_priority_over_a_review_install(self):
        self.migrate()
        self.candidate()
        self.publish()
        atomic_json(self.private / REQUEST, {"scope": "owner-priority"})
        with patch("house.owner_upgrade.install_requested", return_value={"installed": True}) as owner, \
                patch("house.renovation.install") as review:
            self.assertTrue(self.coordinator.renovate())
        owner.assert_called_once()
        review.assert_not_called()

    def assert_failed_install(self, reason):
        self.assertFalse(self.coordinator.stopping)
        self.assertEqual(runtime.selected(self.record), self.active)
        state, events, _ = self.record.read()
        self.assertEqual(renovation.pending(state), [])
        self.assertEqual(events[-1]["op"], "renovation-failed")
        self.assertIn(reason, events[-1]["data"]["reason"])
        self.assertFalse(self.coordinator.renovate())

    def test_failed_suite_installs_nothing_and_releases_admissions(self):
        self.migrate()
        self.candidate()
        receipt = self.publish()
        self.assertFalse(self.install(receipt["candidate_head"], fail=True))
        self.assert_failed_install("tests did not pass")

    def test_source_drift_during_the_suite_installs_nothing_and_releases_admissions(self):
        self.migrate()
        self.candidate()
        receipt = self.publish()
        self.assertFalse(self.install(receipt["candidate_head"], drift=True))
        self.assert_failed_install("clean main tip")

    def test_merge_interruption_is_recovered_by_the_coordinator(self):
        self.migrate()
        self.candidate()
        with patch("house.integrate.save_result", side_effect=OSError("interrupted before integrated receipt")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.publish()
        target = git(self.repo, "rev-parse", "HEAD")
        self.assertNotEqual(target, self.active["source_head"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        self.assertTrue(self.install(target))
        self.assertFalse((self.private / integrate.REVIEW_INSTALL_HANDOFF).exists())

    def test_lost_queue_reply_recovers_idempotently_and_replays_without_private_receipts(self):
        self.migrate()
        self.candidate()
        persist = integrate.persist_result

        def interrupted(path, receipt):
            if "review_install" in receipt:
                raise OSError("interrupted after the request")
            persist(path, receipt)

        with patch("house.integrate.persist_result", side_effect=interrupted):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.publish()
        state, _, head = self.record.read()
        recovered = self.publish()
        self.assertEqual(recovered["review_install"]["status"], "queued")
        self.assertEqual(self.record.read()[2], head)
        (self.private / "one/integration.json").unlink()
        (self.private / "one/contribution.json").unlink()
        self.assertEqual(canonical(Record(self.repo).read_state()), canonical(state))

    def test_before_migration_publication_keeps_legacy_receipt_and_creates_no_request(self):
        self.candidate()
        receipt = self.publish()
        self.assertEqual(receipt["status"], "integrated")
        self.assertNotIn("review_install", receipt)
        state, events, head = self.record.read()
        self.assertEqual(renovation.pending(state), [])
        self.assertEqual(events[-1]["op"], "say")
        self.assertTrue(events[-1]["data"]["text"].startswith("house-integration-v1 "))
        self.assertEqual(canonical(Record(self.repo).read_state()), canonical(state))
        request = {"run": "one", "author": "author-one", "reviewer": "bob", "commit": receipt["candidate_head"],
                   "contribution": receipt["contribution"], "status": "queued", "files": {"house/example.py": "c" * 64}}
        with self.assertRaisesRegex(ValueError, "not enabled"):
            self.record.append("renovation-request", CONTROLLER, request, renovation.review_request_id("one"))
        self.assertEqual(self.record.read()[2], head)
        self.migrate()
        self.assertEqual(self.publish(), receipt)
        self.assertEqual(renovation.pending(self.record.read_state()), [])
