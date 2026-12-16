"""Reedbank's real checkpoint, local setup and simulated coordinator admissions."""
import copy
import unittest
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time
from unittest.mock import patch
import uuid

from house import (coordinator_timing, council, daughter, daughter_home, daughter_policy, home, integrate, life, maintenance,
                   owner_upgrade, providers, renovation, resident_actions, runtime, steward, wake_policy, watch)
from house.files import artifact, workspace_path
from house.home_work import git, room
from house.model import apply_event
from house.record import ANCHOR, REF, Record
from house.record_archive import prepare_archive
from house.record_cut import select_cut
from tests.support import HouseCase, SOURCE
from tests.test_council import approval
from tests.test_daughter import door


class DaughterHomeTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.parent = self.record
        self.repo = self.repo.resolve()
        # The real owner ID and house ID are kept. Only the fixture's parent
        # foundation differs, since a miniature journal has its own Git history.
        self.parent = Record(self.new_repo("emberhall"))
        with patch("house.record.uuid.uuid4", return_value=uuid.UUID(council.APPROVED_HOUSE)):
            self.parent.found("Emberhall", "Fixture charter")
        anchor = patch.object(steward, "FOUNDATION", self.parent.ref(ANCHOR))
        anchor.start()
        self.addCleanup(anchor.stop)
        self.parent.append("arrive", "steward", {"name": "Steward"})
        self.parent.append("arrive", life.CONTROLLER, {"name": "Watch keeper"})

        repo = self.parent.root
        (repo / "house").mkdir()
        (repo / "tests").mkdir()
        (repo / "docs").mkdir()
        for path in (SOURCE / "house").glob("*.py"):
            (repo / "house" / path.name).write_bytes(path.read_bytes())
        (repo / "tests/test_small.py").write_text("# source snapshot fixture\n")
        (repo / "docs/WATCH_PROMPT.md").write_text("Emberhall-only historical prompt\n")
        self.commit(repo, "Fixture source")
        self.snapshot = wake_policy.source_snapshot(repo)
        self.parent.append("council-authorize", "steward", approval())
        self.parent.append("council-wake-authorize", "steward", wake_policy.approval(
            "Fixture owner approval", self.snapshot))
        with patch.object(maintenance, "enact_great_work"):
            self.parent_migration(maintenance.COURSE_SCOPE)
            self.parent_migration(life.QUOTA_REST)
            self.parent_migration(providers.INSTALL_AFTER_REVIEW)
            self.parent_migration(maintenance.GROWTH_SCOPE)
            self.parent_migration(maintenance.COUNCIL_STALLS)
            self.parent_migration(maintenance.BACKLOG_SCOPE)
            self.parent_migration(maintenance.DELIVERY_SCOPE)
            self.parent_migration(providers.REVIEW_LOOP)

        # Keep the course fixture consistent during any fresh parent replay.
        correction = patch.object(maintenance, "enact_great_work")
        correction.start()
        self.addCleanup(correction.stop)
        self.bundle = SOURCE / "evidence/daughter-exchange/supervised-wake/reedbank.bundle"
        self.target = self.root.resolve() / "reedbank"

    def commit(self, repo, message):
        git(repo, "add", ".")
        git(repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c",
            "user.email=test@local", "commit", "--quiet", "-m", message)

    def parent_migration(self, scope):
        old = maintenance.protected_manifest(self.parent.read_state())
        names = old.keys() | maintenance.OWNER_MODULES
        if scope == maintenance.COURSE_SCOPE:
            names |= maintenance.COURSE_MODULES
        if scope == maintenance.GROWTH_SCOPE:
            names |= {"house/building.py"}
        if scope == maintenance.DELIVERY_SCOPE:
            names |= {"house/source_delivery.py"}
        self.parent.append("owner-migrate", "steward", {
            "scope": scope, "approval_sha256": maintenance.SOURCES.get(scope, "0" * 64),
            "house": council.APPROVED_HOUSE, "owner_id": council.OWNER_ID,
            "source_head": self.snapshot["source_head"], "source_sha256": self.snapshot["source_sha256"],
            "protected_files": {name: self.snapshot["files"][name] for name in names},
            "previous_manifest_sha256": maintenance.fingerprint(old), "previous_runtime_sha256": "1" * 64,
            "runtime_sha256": "2" * 64, "test_output_sha256": "3" * 64, "test_count": 1,
        })

    def restore_checkout(self):
        git(self.parent.root, "clone", "--quiet", "--no-local", str(self.parent.root), str(self.target))
        record = Record(self.target)
        record.restore(str(self.bundle), daughter.FOUNDATION)
        return record

    def setup_home(self):
        with patch.object(steward, "github", return_value=({"id": council.OWNER_ID}, time.time())) as github:
            receipt = daughter_home.setup(self.parent.root, self.bundle, self.target)
        github.assert_called_once_with("user")
        return Record(self.target), receipt

    def test_bootstrap_appends_once_and_preserves_verified_history(self):
        record = self.restore_checkout()
        before, events, head = record.read()
        self.assertEqual((23, daughter_home.CHECKPOINT_HEAD), (len(events), head))
        historical = Record(self.new_repo("historical"))
        historical.restore(str(SOURCE / "evidence/daughter-exchange/reedbank.bundle"), daughter.FOUNDATION)
        _, prefix, _ = historical.read()
        self.assertEqual(15, len(prefix))
        self.assertEqual(prefix, events[:len(prefix)])
        with patch.object(owner_upgrade, "authenticate_owner") as authenticate:
            receipt = daughter_home.bootstrap(record, self.parent)
            authenticate.assert_called_once_with(check_bell=False)
            with self.assertRaisesRegex(ValueError, "already bootstrapped"):
                daughter_home.bootstrap(record, self.parent)
        self.assertEqual(24, receipt["sequence"])
        fresh = Record(self.target)
        after, updated, final = fresh.read()
        self.assertEqual(daughter.FOUNDATION, fresh.ref(ANCHOR))
        self.assertEqual(head, git(self.target, "rev-parse", final + "^"))
        self.assertEqual(events, updated[:-1])
        self.assertEqual(before["rule_revision"], after["rule_revision"])
        self.assertEqual(set(before["residents"]) | {daughter_policy.OPERATOR}, set(after["residents"]))
        self.assertEqual(self.parent.read_state()["maintenance"]["migrations"].keys(),
                         after["maintenance"]["migrations"].keys())
        self.assertEqual({}, after["project_run_tasks"])
        self.assertEqual({}, after["project_integrated_runs"])
        self.assertEqual(self.parent.ref(REF), updated[-1]["data"]["parent_head"])
        self.assertEqual(daughter_policy.BRIEF, wake_policy.active_policy(after)["text"])
        self.assertEqual(after, fresh.read_state())
        exported = self.root / "after.bundle"
        fresh.bundle(str(exported))
        restored = Record(self.new_repo("restored"))
        restored.restore(str(exported), daughter.FOUNDATION)
        self.assertEqual((after, updated, final), restored.read())

    def test_bootstrap_rejects_non_owner_wrong_identity_and_foundation(self):
        record = self.restore_checkout()
        state = record.read_state()
        with patch.object(steward, "github", return_value=({"id": 1}, time.time())) as github:
            with self.assertRaisesRegex(ValueError, "authenticated Steward account"):
                daughter_home.bootstrap(record, self.parent)
        github.assert_called_once_with("user")
        self.assertEqual(daughter_home.CHECKPOINT_HEAD, record.ref(REF))
        with patch.object(owner_upgrade, "authenticate_owner"):
            daughter_home.bootstrap(record, self.parent)
        event = record.read()[1][-1]
        for identity in (council.APPROVED_HOUSE, str(uuid.uuid4())):
            with self.assertRaisesRegex(ValueError, "listed daughter and parent"):
                apply_event(copy.deepcopy(state) | {"house_id": identity}, event)
        with self.assertRaisesRegex(ValueError, "requires the owner operator"):
            apply_event(copy.deepcopy(state), {**event, "actor": next(iter(state["residents"]))})
        with self.assertRaisesRegex(ValueError, "23-event checkpoint"):
            apply_event(copy.deepcopy(state) | {"sequence": 22}, event)
        third = Record(self.new_repo("wrong-anchor"))
        with patch("house.record.uuid.uuid4", return_value=uuid.UUID(daughter.IDENTITY)):
            third.found("Lookalike Reedbank", "Some other founding charter")
        with self.assertRaisesRegex(ValueError, "foundation differs"):
            third.append(event["op"], event["actor"], event["data"])
        with self.assertRaisesRegex(ValueError, "reserved daughter owner operator"):
            third.append("arrive", daughter_policy.OPERATOR, {"name": "Steward"})

    def test_current_brief_can_change_after_bootstrap(self):
        record, _ = self.setup_home()
        with patch.object(daughter_policy, "BRIEF", "Revised resident guidance."):
            state = Record(record.root).read_state()
            self.assertEqual("Revised resident guidance.", wake_policy.active_policy(state)["text"])
            self.assertEqual(wake_policy.digest(daughter_policy.BOOTSTRAP_BRIEF), state["wake_policy"]["prompt_sha256"])

    def test_setup_retires_old_door_and_initializes_a_verified_launcher(self):
        base = daughter.home(self.parent)
        prior = base / "house"
        prior.mkdir(parents=True)
        git(prior, "init", "-q")
        archived = Record(prior)
        archived.restore(str(SOURCE / daughter.BUNDLE), daughter.FOUNDATION)
        old_head = archived.ref(REF)
        record, receipt = self.setup_home()
        self.assertEqual("main", git(self.target, "branch", "--show-current"))
        self.assertEqual(self.snapshot["source_head"], git(self.target, "rev-parse", "HEAD"))
        self.assertEqual("", git(self.target, "remote"))
        self.assertEqual(self.target / ".git", record.common)
        self.assertEqual(daughter.FOUNDATION, receipt["foundation"])
        self.assertEqual(receipt["runtime"], runtime.selected(record)["entry"])
        self.assertFalse(runtime.recover_install(record))
        with open(receipt["plist"], "rb") as stream:
            config = plistlib.load(stream)
        self.assertEqual("local.reedbank.watch", config["Label"])
        self.assertTrue(config["RunAtLoad"])
        self.assertEqual([path for path in os.get_exec_path() if Path(path).is_absolute()],
                         config["EnvironmentVariables"]["PATH"].split(os.pathsep))
        self.assertIn(str(record.common / "house-home"), config["StandardOutPath"])
        with open(config["ProgramArguments"][-1]) as stream:
            launcher = stream.read()
        self.assertIn("--parent-journal", launcher)
        self.assertIn(str(self.parent.root), launcher)
        self.assertNotIn("--publish", launcher)
        status = daughter.act(self.parent, "visitor", "run", door("status"), "status")
        self.assertEqual((str(self.target), record.ref(REF)), (status["home"], status["head"]))
        for command in (door("arrive", "--name", "Visitor"), door("say", "Hello")):
            with self.assertRaisesRegex(ValueError, "Reedbank now lives at"):
                daughter.act(self.parent, "visitor", "run", command, "write")
        self.assertEqual(old_head, archived.ref(REF))
        self.assertEqual(receipt, self.setup_home()[1])

    def test_current_source_can_be_upgraded_by_the_same_owner(self):
        record, _ = self.setup_home()
        path = record.root / "house/model.py"
        path.write_text(path.read_text() + "\n# Reedbank upgrade fixture.\n")
        self.commit(record.root, "Reedbank source change")
        scope = "upgrade-20261216-reedbank-test"
        with patch.object(steward, "github", return_value=({"id": council.OWNER_ID}, time.time())) as github:
            owner_upgrade.request_install(record, daughter_policy.OPERATOR, scope, "Update local runtime")
        github.assert_called_once_with("user")
        result = owner_upgrade.install_requested(record, record.common / "house-home")
        self.assertTrue(result["installed"])
        self.assertEqual(git(record.root, "rev-parse", "HEAD"), runtime.selected(record)["source_head"])
        self.assertEqual(daughter_policy.OPERATOR, record.read_state()["maintenance"]["migrations"][scope]["actor"])

    def coordinator(self):
        record, receipt = self.setup_home()
        record.append("arrive", life.CONTROLLER, {"name": "Watch keeper"})
        coordinator = home.Coordinator(record, Path(receipt["runtime"]), publish=True,
                                       parent_journal=self.parent.root)
        return record, coordinator

    def start_event(self, record, index, agent="codex"):
        state = record.read_state()
        run = f"{index:032x}"
        record.append("life", life.CONTROLLER, {"kind": "run-start", "run": run,
            "resident": f"resident-{run}", "agent": agent, "model": providers.default(state, agent),
            "source_head": self.snapshot["source_head"], "workspace": f"residents/{run}",
            "policy_revision": wake_policy.active_policy(state)["revision"], "mode": "work"})
        return run

    def test_coordinator_and_journal_enforce_concurrent_and_rolling_run_limits(self):
        record, coordinator = self.coordinator()
        with self.assertRaisesRegex(ValueError, "agent family"):
            self.start_event(record, 1, "opencode")
        self.assertIsNone(coordinator.start("opencode"))
        now = time.time() + 1
        with patch("house.record.time.time", return_value=now):
            for index in range(1, 51):
                run = self.start_event(record, index)
                if index == 1:
                    self.assertIsNone(coordinator.start("codex"))
                    with self.assertRaisesRegex(ValueError, "concurrent"):
                        self.start_event(record, 100)
                record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
                    "outcome": "interrupted", "exit_code": None, "usage": {}, "elapsed_seconds": 0})
            self.assertIsNone(coordinator.start("codex"))
            with self.assertRaisesRegex(ValueError, "daily"):
                self.start_event(record, 51)
        with patch("house.record.time.time", return_value=now + daughter_policy.DAY):
            self.start_event(record, 51)

    def test_tick_only_selects_codex_and_skips_external_work(self):
        record, coordinator = self.coordinator()
        state = record.read_state()
        self.assertEqual("codex", home.choose_provider(state, time.time(), preferred="muse"))
        self.assertIsNone(coordinator.home_focus(state))
        self.assertIsNone(coordinator.start("codex", focus=home.COUNCIL_FOCUS))
        self.assertEqual("use-reedbank-coordinator", watch.admission_state(record, state, [], time.time())[0])
        with (patch.object(coordinator, "disk_low", return_value=False),
              patch.object(coordinator, "swap_high"),
              patch.object(coordinator, "start", return_value=None) as start,
              patch("house.inbox.poll") as inbox, patch("house.source_delivery.deliver") as deliver,
              patch("house.publication_worker.tick") as publish, patch("house.providers.read_muse_allowance") as muse):
            coordinator.tick()
        self.assertEqual("codex", start.call_args.args[0])
        for operation in (inbox, deliver, publish, muse):
            operation.assert_not_called()
        run = self.start_event(record, 1)
        prompt = coordinator.prompt(record.read_state(), run, f"resident-{run}", self.target,
                                    self.target / ".house-client", None)
        self.assertIn(daughter_policy.BRIEF, prompt)
        for stale in ("STEWARD_ORDERS", "Emberhall-only", "Gallery", "public site"):
            self.assertNotIn(stale, prompt)

    def test_coordinator_timing_is_recorded_in_the_daughter_journal(self):
        record, coordinator = self.coordinator()
        parent_head = self.parent.ref(REF)
        now = 1000
        coordinator._coordinator_timing = coordinator_timing.Timing(lambda: now)
        coordinator.tick(start=False, poll=False)
        now += coordinator_timing.WINDOW_SECONDS
        coordinator.tick(start=False, poll=False)

        event = record.read()[1][-1]
        self.assertEqual(("say", life.CONTROLLER), (event["op"], event["actor"]))
        self.assertTrue(event["data"]["text"].startswith(coordinator_timing.PREFIX))
        self.assertEqual(parent_head, self.parent.ref(REF))

    def test_parent_family_and_model_rests_defer_a_start_without_writing_parent(self):
        record, coordinator = self.coordinator()
        model = providers.default(record.read_state(), "codex")
        now = time.time() + 1
        for fields in ({}, {"model": model}):
            with patch("house.record.time.time", return_value=now):
                self.parent.append("life", life.CONTROLLER, {"kind": "budget", "agent": "codex",
                    "reason": "quota", "until": now + 10, **fields})
                parent_head, local_head = self.parent.ref(REF), record.ref(REF)
                self.assertIsNone(coordinator.start("codex"))
                self.assertEqual((parent_head, local_head), (self.parent.ref(REF), record.ref(REF)))
            now += 10
        with patch("house.record.time.time", return_value=now):
            self.assertTrue(coordinator.parent_allows("codex", model))

    def test_parent_tail_caches_same_head_and_follows_new_writer(self):
        record, receipt = self.setup_home()
        with patch.object(Record, "read_state", autospec=True, side_effect=lambda opened:
                          self.fail("constructor replayed Emberhall") if opened.root == self.parent.root else
                          Record._verified_state(opened)[0]):
            coordinator = home.Coordinator(record, Path(receipt["runtime"]), parent_journal=self.parent.root)
        model = providers.default(record.read_state(), "codex")
        with patch.object(daughter_home, "parent_quota_tail", wraps=daughter_home.parent_quota_tail) as scan:
            self.assertTrue(coordinator.parent_allows("codex", model))
            self.assertTrue(coordinator.parent_allows("codex", model))
            self.assertEqual(1, scan.call_count)
            expiry = coordinator.parent_quota_cache[1]
            with patch("house.home.time.monotonic", return_value=expiry):
                self.assertTrue(coordinator.parent_allows("codex", model))
            self.assertEqual(2, scan.call_count)
        bundle = self.root / "parent.bundle"
        checkpoint = self.parent.bundle(str(bundle))
        cuts = self.parent.common / "house-home" / "journal-cuts"
        cuts.mkdir(parents=True)
        prepare_archive(bundle, cuts / "first", expected_anchor=checkpoint["anchor"], expected_head=checkpoint["head"])
        writer = select_cut(cuts, "first", expected_anchor=checkpoint["anchor"], expected_head=checkpoint["head"])
        attached = Record(self.parent.root)
        attached.append("life", life.CONTROLLER, {"kind": "budget", "agent": "codex", "model": model,
            "reason": "quota", "until": time.time() + 600})
        with patch.object(Record, "read_state", side_effect=AssertionError("tail replayed the state")):
            self.assertFalse(coordinator.parent_allows("codex", model))
            self.assertEqual(writer, coordinator.parent_quota_cache[0][0])
        with patch.object(steward, "FOUNDATION", "0" * 40):
            self.assertFalse(coordinator.parent_allows("codex", model))
        with patch.object(daughter_home, "parent_quota_tail", side_effect=ValueError("bad blob")):
            self.assertFalse(coordinator.parent_allows("codex", model))

    def test_parent_tail_stops_at_age_and_count_and_records_maximum(self):
        now = time.time() + daughter_home.QUOTA_TAIL_SECONDS + 10

        def rest(at, until, **extra):
            with patch("house.record.time.time", return_value=at):
                self.parent.append("life", life.CONTROLLER, {"kind": "budget", "agent": "codex",
                    "reason": "quota", "until": until, **extra})

        model = providers.default(self.parent.read_state(), "codex")
        rest(now - daughter_home.QUOTA_TAIL_SECONDS - 1, now + 1000)
        rest(now - 90, now + 60, model=model)
        rest(now - 80, now + 20, model=model)
        head = self.parent.ref(REF)
        self.assertEqual({("codex", model): now + 60}, daughter_home.parent_quota_tail(self.parent, head, now))
        with patch.object(daughter_home, "QUOTA_TAIL_EVENTS", 1):
            with self.assertRaisesRegex(ValueError, "exceeds the bounded scan"):
                daughter_home.parent_quota_tail(self.parent, head, now)

    def finish_event(self, record, run):
        record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
            "outcome": "interrupted", "exit_code": None, "usage": {}, "elapsed_seconds": 0})

    def test_idle_gap_and_ready_task_priority(self):
        record, coordinator = self.coordinator()
        with (patch.object(coordinator, "disk_low", return_value=False), patch.object(coordinator, "swap_high"),
              patch.object(coordinator, "start", return_value=None) as start):
            coordinator.tick(poll=False)
            start.assert_called_once_with("codex", scheduled=True, focus=daughter_policy.IDLE_FOCUS)
            run = self.start_event(record, 1)
            start.reset_mock()
            coordinator.tick(poll=False)
            start.assert_not_called()
            self.finish_event(record, run)
            started = record.read_state()["life"]["runs"][run]["started_at"]
            with patch("house.home.time.time", return_value=started + daughter_policy.IDLE_SECONDS - 1):
                coordinator.tick(poll=False)
            start.assert_not_called()
            with patch("house.home.time.time", return_value=started + daughter_policy.IDLE_SECONDS):
                coordinator.tick(poll=False)
            start.assert_called_once_with("codex", scheduled=True, focus=daughter_policy.IDLE_FOCUS)
            start.reset_mock()
            actor = daughter_policy.OPERATOR
            record.append("task", actor, {"task": "ready", "title": "Ready", "description": "Own house/example.py",
                                          "ready": True})
            with patch("house.home.time.time", return_value=started + daughter_policy.IDLE_SECONDS):
                coordinator.tick(poll=False)
            start.assert_called_once_with("codex", backlog=True, scheduled=True, task_id="ready", task_generation=0)

    def inert_turn(self, coordinator):
        with (patch.object(coordinator, "disk_low", return_value=False), patch.object(coordinator, "swap_high"),
              patch("house.providers.command", return_value=([sys.executable, "-c", "pass"], dict(os.environ)))):
            result = coordinator.tick(poll=False)
        self.assertEqual(1, len(result["started"]), result)
        run = result["started"][0]
        self.assertEqual(0, coordinator.running.pop(run).process.wait(timeout=30))
        return run

    def test_idle_contribution_is_reviewed_in_a_later_run_and_installed_locally(self):
        record, coordinator = self.coordinator()
        self.parent.append("learn", "steward", {"lesson": "parent-advice", "key": "recovery",
            "claim": "Check a restore.", "evidence": "A witnessed restore."})
        run = self.inert_turn(coordinator)
        state = record.read_state()
        author = state["life"]["runs"][run]["resident"]
        workspace = workspace_path(record, run, state)
        prompt = (coordinator.private / run / "prompt.txt").read_text()
        for phrase in ("--ready", "exact files", "Claim it", "finish with evidence", "later Reedbank run", "reedbank --as"):
            self.assertIn(phrase, prompt)
        record.append("arrive", author, {"name": "Builder"})
        self.parent.append("say", "steward", {"text": "Only lessons cross this door."})
        head = self.parent.ref(REF)
        lessons = resident_actions.execute(record, workspace, author, run,
                                          ["reedbank", "--as", author, "read"], "lessons")
        self.assertEqual((head, ["parent-advice"]),
                         (lessons["head"], [e["data"]["lesson"] for e in lessons["events"]]))
        self.assertEqual(head, self.parent.ref(REF))
        with self.assertRaisesRegex(ValueError, "only available in Emberhall"):
            resident_actions.execute(record, workspace, author, run, ["reedbank", "--as", author, "status"], "status")

        record.append("task", author, {"task": "improve", "title": "Improve", "description": "Own house/example.py",
                                       "ready": True})
        record.append("claim", author, {"task": "improve", "expect": 0, "token": "lease", "seconds": 300})
        (workspace / "house/example.py").write_text("# Reedbank's independently reviewed improvement\n")
        record.append("finish", author, {"task": "improve", "token": "lease", "result": "Checked the example.",
                                         "artifacts": {"house/example.py": artifact(workspace, "house/example.py")}})
        record.append("sleep", author, {"through": record.read_state()["sequence"], "note": "Ready for review."})
        outcome = {"outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1}
        coordinator.finish(run, outcome)
        record.append("task", daughter_policy.OPERATOR, {"task": "next", "title": "Next",
            "description": "Own docs/next.md", "ready": True})
        reviewer_run = self.inert_turn(coordinator)
        state = record.read_state()
        item = state["life"]["runs"][reviewer_run]
        self.assertEqual(("completed", "review", run),
                         (state["life"]["runs"][run]["status"], item["mode"], item["review"]["target"]))
        reviewer = item["resident"]
        self.assertNotEqual(author, reviewer)
        self.assertIn(f"integrate {run} --publish", (coordinator.private / reviewer_run / "prompt.txt").read_text())
        record.append("arrive", reviewer, {"name": "Reviewer"})
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)) as checks:
            result = resident_actions.execute(record, workspace_path(record, reviewer_run, state), reviewer, reviewer_run,
                                              ["integrate", run, "--as", reviewer, "--publish"], "review")
        checks.assert_called()
        self.assertEqual("integrated", result["status"])
        self.assertEqual("queued", result["review_install"]["status"])
        self.assertEqual(result["candidate_head"], git(record.root, "rev-parse", "main"))
        self.assertEqual("", git(record.root, "remote"))
        self.assertFalse(coordinator.publish)
        coordinator.finish(reviewer_run, outcome)
        due = state["maintenance"]["at"] + renovation.INSTALL_INTERVAL_SECONDS
        with patch("house.home.time.time", return_value=due):
            self.assertTrue(coordinator.renovate())
        installed = runtime.selected(record)
        self.assertEqual(result["candidate_head"], installed["source_head"])
        restarted = home.Coordinator(record, Path(installed["entry"]), parent_journal=self.parent.root)
        next_run = self.inert_turn(restarted)
        self.assertEqual("next", record.read_state()["life"]["runs"][next_run]["task"])

    def test_daughter_owner_files_refused_before_integration_and_review_install(self):
        record, coordinator = self.coordinator()
        run = self.start_event(record, 1)
        state = record.read_state()
        (coordinator.private / run).mkdir()
        workspace = room(record, coordinator.private, run, self.snapshot["source_head"])
        for name in daughter_policy.REVIEW_PROTECTED:
            with (workspace / name).open("a") as changed:
                changed.write("\n# attempted resident change\n")
        coordinator.finish(run, {"outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        before = git(record.root, "rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "require a Reedbank owner upgrade") as error:
            integrate.integrate(record, run, daughter_policy.OPERATOR, publish=True)
        for name in daughter_policy.REVIEW_PROTECTED:
            self.assertIn(name, str(error.exception))
        self.assertEqual(before, git(record.root, "rev-parse", "HEAD"))
        with self.assertRaisesRegex(ValueError, "require a Reedbank owner upgrade"):
            record.append("renovation-request", life.CONTROLLER, {"run": run, "author": state["life"]["runs"][run]["resident"],
                "reviewer": daughter_policy.OPERATOR, "contribution": "1" * 40, "commit": "2" * 40,
                "status": "queued", "files": {"house/home.py": "3" * 64}}, renovation.review_request_id(run))

    def test_emberhall_can_still_validate_its_original_renovation_paths(self):
        files = {"house/home.py": "a" * 64, "house/life.py": "b" * 64}
        state = self.parent.read_state()
        before = state["maintenance"]["migrations"][providers.INSTALL_AFTER_REVIEW]["sequence"] - 1
        _, _, _, historical = self.parent.read_with_replay_base(before)
        value = {"source_commit": "0" * 40, "files": files, "summary": "Review source paths"}
        event = {"op": "council-propose", "actor": "steward", "at": historical["at"], "id": "source-paths",
                 "data": {"proposal": "source-paths", "mode": "renovation", "title": "Source paths",
                          "text": json.dumps(value), "reason": "Historical check", "base": historical["rule_revision"]}}
        proposal = apply_event(historical, event)["proposals"]["source-paths"]
        self.assertEqual(files, proposal["renovation"]["files"])
        for name in ("house/daughter.py", "house/daughter_home.py", "house/daughter_policy.py"):
            with self.assertRaisesRegex(ValueError, "Steward-only"):
                renovation.descriptor(json.dumps(value | {"files": {name: "a" * 64}}))


class ReviewProtectedTests(unittest.TestCase):
    def test_review_protected_covers_the_wake_policy_runtime(self):
        from house import daughter_policy, wake_policy
        self.assertLessEqual(wake_policy.PROTECTED_FILES, daughter_policy.REVIEW_PROTECTED)
