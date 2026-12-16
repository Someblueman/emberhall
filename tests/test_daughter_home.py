"""Reedbank's real checkpoint, local setup and simulated coordinator admissions."""
import copy
import os
from pathlib import Path
import plistlib
import time
from unittest.mock import patch
import uuid

from house import (council, daughter, daughter_home, daughter_policy, home, life, maintenance,
                   owner_upgrade, providers, runtime, steward, wake_policy, watch)
from house.home_work import git
from house.model import apply_event
from house.record import ANCHOR, REF, Record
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
        third = Record(self.new_repo("wrong-anchor"))
        with patch("house.record.uuid.uuid4", return_value=uuid.UUID(daughter.IDENTITY)):
            third.found("Lookalike Reedbank", "Some other founding charter")
        with self.assertRaisesRegex(ValueError, "foundation differs"):
            third.append(event["op"], event["actor"], event["data"])
        with self.assertRaisesRegex(ValueError, "reserved daughter owner operator"):
            third.append("arrive", daughter_policy.OPERATOR, {"name": "Steward"})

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
