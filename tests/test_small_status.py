import json
from pathlib import Path
import shlex
import time
import unittest
from unittest.mock import Mock, patch
import uuid

from house import council, shelf_gate
from house.__main__ import run
from house.mailbox import parse, submit
from house.house_focus import house_focus
from house.record import Record
from house.shelf import WHO_ASKED, empty
from house.small_status import MAX_BYTES, small_status
from tests.support import HouseCase
from tests.test_council import approval
from tests.test_shelf import idea


HEAD = "a" * 40


def fixture():
    shelf = empty()
    shelf["choices"] = {
        "choice": {"status": "open", "slot": "house", "candidates": ["idea"],
                   "votes": {"one": {"counted": True}, "author": {"counted": False}},
                   "opened_sequence": 40},
        "closed": {"status": "closed"},
    }
    shelf["ideas"] = {
        "idea": {"status": "shelved", "title": "The Idea", "author": "alice",
                 "brief": {"author": "alice", "asked": [], "sequence": 30}},
        "project-idea": {"status": "project", "title": "The Project"},
        "authored": {"status": "shelved", "author": "bob", "title": "Mine",
                     "brief": {"author": "bob", "asked": [], "sequence": 33}},
    }
    shelf["projects"] = {
        "project": {"status": "active", "idea": "project-idea", "milestone": "Run the instrument",
                    "stage": 1, "milestones": [{}, {}]},
        "done": {"status": "done"},
    }
    shelf["needs"] = {"open-need": {"status": "open", "for": "project"}}
    available = {"status": "open", "ready": True, "title": "Work", "generation": 3,
                 "owner": None, "until": 0, "token": "sealed-token"}
    return {
        "sequence": 50, "residents": {"bob": {"cursor": 12}}, "shelf": shelf,
        "maintenance": {"migrations": {WHO_ASKED: {"at": 1}}},
        "tasks": {
            "ready": available,
            "expired": available | {"status": "claimed", "owner": "alice", "until": 10},
            "live": available | {"status": "claimed", "owner": "alice", "until": 30},
            "history": available | {"status": "done"},
            "unqueued": available | {"ready": False},
        },
        "life": {"requests": {
            "help": {"status": "pending", "target_resident": "bob", "reason": "Help with the work",
                     "task": "ready"},
            "other-help": {"status": "pending", "target_resident": "alice", "reason": "Over there",
                           "task": "ready"},
        }},
    }


class SmallStatusProjectionTests(unittest.TestCase):
    def test_incompatible_status_options_do_not_queue_a_mailbox_request(self):
        for mode, operands, diagnostic in (
            ("--now", [], "accepts only"),
            ("--finished-task", ["instrument"], "cannot be combined"),
            ("--task", ["ready"], "cannot be combined"),
        ):
            with self.subTest(mode=mode), patch("house.mailbox.exchange") as exchange:
                argv = ["status", mode, *operands, "--as", "bob"]
                with self.assertRaisesRegex(ValueError, diagnostic):
                    submit(Path.cwd(), "bob", [*argv, "--limit", "3"])
                exchange.assert_not_called()
                submit(Path.cwd(), "bob", argv)
                exchange.assert_called_once()

    def test_fixed_dispatch_reads_state_once_and_includes_current_work(self):
        state = fixture()
        root = Path.cwd()
        record = Mock(root=root)
        record.ref.return_value = HEAD
        record.read_state.return_value = state
        args = parse(["status", "--now", "--as", "bob"], root, root, "bob")
        with patch("house.small_status.time.time", return_value=20):
            reply = run(args, record=record)

        self.assertEqual((HEAD, 50, 12), (reply["journal_head"], reply["sequence"], reply["cursor"]))
        view = {name: section["rows"] for name, section in reply["sections"].items()}
        self.assertEqual(["choice"], [row["id"] for row in view["choices"]])
        self.assertEqual((1, 3, True), tuple(view["choices"][0][field]
                                             for field in ("votes", "votes_needed", "can_vote")))
        self.assertEqual(["read", "--full", "40", "--as", "bob"], shlex.split(view["choices"][0]["next"]))
        self.assertEqual((2, 2, "open-need"), tuple(view["projects"][0][field]
                                                    for field in ("stage", "stages", "waiting_on_need")))
        self.assertEqual(["expired", "ready"], [row["id"] for row in view["ready"]])
        self.assertEqual(("alice", 3), (view["ready"][0]["owner"], view["ready"][0]["generation"]))
        self.assertEqual(["status", "--task", "expired", "--as", "bob"], shlex.split(view["ready"][0]["next"]))
        self.assertEqual(["idea"], [row["id"] for row in view["checks"]])
        self.assertEqual(["help"], [row["id"] for row in view["help"]])
        self.assertEqual(["status", "--task", "ready", "--as", "bob"], shlex.split(view["help"][0]["next"]))
        self.assertNotIn("sealed-token", json.dumps(reply))
        self.assertEqual(12, state["residents"]["bob"]["cursor"])
        record.read_state.assert_called_once_with()
        record.read.assert_not_called()
        record.read_page.assert_not_called()

    def test_project_status_replies_with_current_tasks_and_latest_finish_from_one_read(self):
        state = fixture()
        tasks = state["tasks"]
        for task_id in ("ready", "expired", "live", "unqueued", "history"):
            tasks[task_id] = tasks[task_id] | {"project": "project"}
        tasks["history"]["finished_at"] = 28
        tasks["later-finish"] = tasks["history"] | {"finished_at": 41}
        tasks["withdrawn"] = tasks["ready"] | {"status": "withdrawn"}
        tasks["closed"] = tasks["history"] | {"project": "done", "finished_at": 49}
        tasks["ordinary"] = tasks["ready"] | {"project": None}
        root = Path.cwd()
        record = Mock(root=root)
        record.ref.return_value = HEAD
        record.read_state.return_value = state
        args = parse(["status", "--now", "projects", "--as", "bob"], root, root, "bob")
        with patch("house.small_status.time.time", return_value=20):
            reply = run(args, record=record)

        row, = reply["sections"]["projects"]["rows"]
        self.assertEqual("project", row["id"])
        self.assertEqual({
            "open": 2, "claimed": 2, "finished": 2,
            "unfinished": [
                {"task": "expired", "status": "claimed", "ready": True},
                {"task": "live", "status": "claimed", "ready": True},
            ],
            "latest_finish": {"task": "later-finish", "sequence": 41},
        }, row["task_progress"])
        self.assertNotIn("sealed-token", json.dumps(reply))
        record.read_state.assert_called_once_with()
        record.read.assert_not_called()
        record.read_page.assert_not_called()

        del tasks["live"], tasks["expired"]
        reply = small_status(state, HEAD, "bob", section="projects", at=20)
        row, = reply["sections"]["projects"]["rows"]
        self.assertEqual([
            {"task": "ready", "status": "open", "ready": True},
            {"task": "unqueued", "status": "open", "ready": False},
        ], row["task_progress"]["unfinished"])

    def test_project_pages_keep_counts_and_finish_sequence_with_long_task_names(self):
        state = fixture()
        project = state["shelf"]["projects"]["project"]
        state["shelf"]["projects"]["second-project"] = dict(project)
        state["shelf"]["ideas"]["project-idea"]["title"] = "🪶" * 72
        project["milestone"] = "🪶" * 96
        for index, status in enumerate(("open", "claimed", "done")):
            state["tasks"][str(index) + "🪶" * 99] = {
                "project": "project", "status": status, "finished_at": 42,
            }

        reply = small_status(state, HEAD, "bob", section="projects", at=20)
        page = reply["sections"]["projects"]
        row, = page["rows"]
        self.assertEqual(1, page["remaining"])
        self.assertLessEqual(len((json.dumps(reply, indent=2) + "\n").encode()), MAX_BYTES)
        self.assertEqual({"open": 1, "claimed": 1, "finished": 1, "latest_finish": {"sequence": 42}},
                         row["task_progress"])

        reply = small_status(state, HEAD, "bob", section="projects", at=20, offset=1)
        page = reply["sections"]["projects"]
        row, = page["rows"]
        self.assertEqual(("second-project", 0), (row["id"], page["remaining"]))
        self.assertEqual({"open": 0, "claimed": 0, "finished": 0, "unfinished": []}, row["task_progress"])

    def test_choice_stays_visible_after_vote(self):
        state = fixture()
        choice = state["shelf"]["choices"]["choice"]
        for participant in ("one", "author"):
            state["residents"][participant] = {"cursor": 0}
            reply = small_status(state, HEAD, participant, section="choices", at=20)
            row, = reply["sections"]["choices"]["rows"]
            self.assertEqual("choice", row["id"])
            self.assertFalse(row["can_vote"])
            self.assertNotIn("vote_hint", row)
        self.assertEqual(2, len(choice["votes"]))

    def test_crowded_reply_can_continue_to_every_ready_task(self):
        state = fixture()
        state["shelf"]["choices"]["choice"]["candidates"].append("authored")
        for index in range(23):
            state["tasks"][f"{index:02d}-work"] = state["tasks"]["ready"] | {"title": "🪶" * 100}
        state["tasks"]["🪶" * 100] = state["tasks"]["ready"] | {"owner": "🪶" * 100}
        reply = small_status(state, HEAD, "bob", at=20)
        self.assertTrue(all(section["rows"] for section in reply["sections"].values()))
        choice, = reply["sections"]["choices"]["rows"]
        self.assertTrue(choice["can_vote"])
        self.assertNotIn("none of these", choice["vote_hint"])
        page = reply["sections"]["ready"]
        self.assertGreater(page["remaining"], 0)
        seen = []
        while True:
            self.assertLessEqual(len((json.dumps(reply, indent=2) + "\n").encode()), MAX_BYTES)
            self.assertTrue(page["rows"], "continuation did not advance")
            seen.extend(row["id"] for row in page["rows"])
            if not page["remaining"]:
                break
            reply = small_status(state, HEAD, "bob", section="ready", offset=len(seen), at=20)
            page = reply["sections"]["ready"]
        self.assertEqual(sorted(set(state["tasks"]) - {"live", "history", "unqueued"}), seen)

    def _gate_state(self, tasks):
        state = fixture()
        state["tasks"] = {
            task_id: task | {"project": "project"} for task_id, task in tasks.items()
        }
        return state

    def test_counts_share_project_gates_and_exact_omissions(self):
        base = fixture()["tasks"]["ready"]
        for task_id, omission in (("short", 0), ("é" * MAX_BYTES, 1)):
            with self.subTest(omission=omission):
                state = self._gate_state({task_id: base})
                reply = small_status(state, HEAD, "bob", at=20, counts=True)
                self.assertEqual(reply, house_focus(state, HEAD, "bob", at=20, counts=True))
                self.assertEqual(1, reply["counts"]["ready"])
                self.assertTrue(reply["claimable"])
                self.assertEqual({"gates": omission, "ready_ids": omission}, reply["omitted"])
                self.assertEqual([task_id] if not omission else [], reply["ready_ids"])
                self.assertEqual([{
                    "id": "project", "status": "ready", "window_task": task_id,
                    "generation": base["generation"],
                }] if not omission else [], reply["gates"])
                self.assertLessEqual(len(json.dumps(reply, indent=2).encode()) + 1, MAX_BYTES)

    def test_gates_live_claim_cannot_hide_expired_task(self):
        base = fixture()["tasks"]["ready"] | {"generation": 1}
        state = self._gate_state({
            "a-live": base | {"status": "claimed", "owner": "alice", "until": 999},
            "z-expired": base | {"status": "claimed", "owner": "alice", "until": 10},
        })
        reply = small_status(state, HEAD, "bob", section="gates", at=20)
        row, = reply["sections"]["gates"]["rows"]
        self.assertEqual("ready", row["status"])
        self.assertEqual("z-expired", row["window_task"])
        self.assertEqual(1, row["generation"])
        self.assertEqual(["status", "--task", "z-expired", "--as", "bob"],
                         shlex.split(row["next"]))

    def test_gates_expired_project_task_outranks_ordinary_open_work(self):
        base = fixture()["tasks"]["ready"] | {"generation": 2}
        state = self._gate_state({
            "z-expired": base | {"status": "claimed", "owner": "alice", "until": 10},
        })
        state["tasks"]["a-ordinary"] = base | {"project": None}
        reply = small_status(state, HEAD, "bob", section="gates", at=20)
        row, = reply["sections"]["gates"]["rows"]
        self.assertEqual("z-expired", row["window_task"])
        ready_ids = [item["id"] for item in
                     small_status(state, HEAD, "bob", section="ready", at=20)["sections"]["ready"]["rows"]]
        self.assertEqual("z-expired", ready_ids[0])

    def test_gates_live_finished_and_absent_return_nulls(self):
        base = fixture()["tasks"]["ready"] | {"generation": 0}
        for tasks in (
            {"a-live": base | {"status": "claimed", "owner": "alice", "until": 999}},
            {"a-done": base | {"status": "done", "finished_at": 5}},
            {},
        ):
            state = self._gate_state(tasks)
            row, = small_status(state, HEAD, "bob", section="gates", at=20)["sections"]["gates"]["rows"]
            self.assertEqual("no-window-task", row["status"])
            self.assertIsNone(row["window_task"])
            self.assertIsNone(row["generation"])
            self.assertEqual(50, row["sequence"])
            self.assertEqual(20, row["at"])


class SmallStatusCommandTests(HouseCase):
    def test_author_hint_matches_the_disposable_journals_vote_count(self):
        self.repo = self.new_repo("choice-test")
        self.record = Record(self.repo)
        with patch("house.record.uuid.uuid4", side_effect=[uuid.uuid4(), uuid.UUID(council.APPROVED_HOUSE)]):
            self.record.found("Disposable choice test", "Fixture charter")
        for actor in ("alice", "bob", "carol"):
            self.record.append("arrive", actor, {"name": actor})

        def write(op, data, actor="alice"):
            return self.record.append(op, actor, data)

        write("council-authorize", approval())
        write("council-propose", {"proposal": "selection", "mode": "rule", "title": "Selection",
              "text": shelf_gate.REVISED_POLICY_TEXT, "reason": "Fixture policy",
              "base": self.record.read_state()["rule_revision"]})
        write("task", {"task": "trial", "title": "Fixture trial", "description": "Disposable trial"})
        write("claim", {"task": "trial", "expect": 0, "token": "trial", "seconds": 60})
        write("finish", {"task": "trial", "token": "trial", "result": "Fixture trial", "artifacts": {
              "trial.txt": {"sha256": council.digest("fixture"), "base64": "Zml4dHVyZQ=="}}})
        write("council-trial", {"proposal": "selection", "task": "trial", "evidence": "Fixture"})
        for actor in ("bob", "carol"):
            write("council-endorse", {"proposal": "selection", "evidence": "Fixture"}, actor)
        write("council-notice", {"proposal": "selection", "repository": council.REPOSITORY,
              "issue": council.ISSUE, "comment_id": 123, "text_sha256": council.digest(shelf_gate.REVISED_POLICY_TEXT)})
        future = time.time() + council.WAIT_SECONDS + 1
        with patch("house.record.time.time", return_value=future):
            write("council-sync", {"repository": council.REPOSITORY, "issue": council.ISSUE,
                  "owner_id": council.OWNER_ID, "checked_at": future, "comments": []})
            write("council-enact", {"proposal": "selection"})

        for generation, (actor, agent, model, keys) in enumerate((
            ("alice", "codex", "gpt-6.1-sol", ("a", "b")),
            ("bob", "muse", "muse-ember-1.0", ("c", "d")),
        )):
            write("life", {"kind": "identity", "agent": agent, "model": model}, actor)
            write("shelf", {"kind": "explore-start", "round": actor, "token": actor,
                  "expect": generation, "seconds": 60}, actor)
            write("shelf", {"kind": "explore-publish", "round": actor, "token": actor,
                  "ideas": [idea(key) for key in keys]}, actor)
        write("shelf", {"kind": "choice-open", "choice": "choice",
              "milestones": {key: {"milestone": "Demo"} for key in ("a", "b", "c", "d")}})

        def choice_row(actor):
            row, = self.cli("status", "--now", "choices", "--as", actor)["sections"]["choices"]["rows"]
            return row

        for actor in ("alice", "bob"):
            row = choice_row(actor)
            self.assertTrue(row["can_vote"])
            self.assertIn("another candidate or 'none of these' counts toward the three", row["vote_hint"])
            self.assertIn("your own idea is recorded without adding to the count", row["vote_hint"])

        vote = {"kind": "choice-vote", "choice": "choice", "idea": "a", "reason": "Fixture vote"}
        self.cli("shelf", "--as", "alice", "--data", json.dumps(vote))
        self.assertEqual(0, choice_row("alice")["votes"])
        self.cli("shelf", "--as", "bob", "--data", json.dumps(vote))
        self.assertEqual(1, choice_row("bob")["votes"])
        self.cli("shelf", "--as", "carol", "--data", json.dumps(vote | {"idea": None}))
        self.assertEqual(2, choice_row("carol")["votes"])
        votes = self.record.read_state()["shelf"]["choices"]["choice"]["votes"]
        self.assertEqual({"alice": False, "bob": True, "carol": True},
                         {actor: ballot["counted"] for actor, ballot in votes.items()})

    def test_empty_house_and_follow_up_claim_through_normal_commands(self):
        reply = self.cli("status", "--now", "--as", "bob")
        self.assertTrue(all(section == {"rows": [], "remaining": 0} for section in reply["sections"].values()))
        self.cli("task", "current", "--as", "alice", "--title", "Run the instrument", "--ready",
                 "--description", "A ready task in a disposable house")
        reply = self.cli("status", "--now", "ready", "--as", "bob")
        task, = reply["sections"]["ready"]["rows"]
        self.assertEqual(["status", "--task", "current", "--as", "bob"], shlex.split(task["next"]))
        detail = self.cli(*shlex.split(task["next"]))
        self.assertEqual(detail["task"]["description"], "A ready task in a disposable house")
        self.assertEqual(detail["task"]["generation"], task["generation"])
        self.cli("claim", task["id"], "--as", "bob", "--expect", str(task["generation"]),
                 "--token", "fixture-claim", "--seconds", "60")
        self.assertEqual([], self.cli("status", "--now", "ready", "--as", "alice")["sections"]["ready"]["rows"])

    def test_mode_rejects_mixed_options_bad_section_and_unknown_resident(self):
        for options, message in (
            (("--tasks", "--as", "bob"), "accepts only"),
            (("anything", "--as", "bob"), "section must be"),
            (("--offset", "1", "--as", "bob"), "needs a single section"),
            (("ready", "--offset", "-1", "--as", "bob"), "nonnegative offset"),
            (("--as", "missing"), "known resident"),
            ((), "requires --as"),
        ):
            with self.subTest(options=options):
                self.assertIn(message, self.cli("status", "--now", *options, success=False))

    def test_now_rejects_slim_and_raw(self):
        for modifier in ("--slim", "--raw"):
            with self.subTest(modifier=modifier):
                self.assertIn("accepts only",
                              self.cli("status", "--now", modifier, "--as", "bob", success=False))
