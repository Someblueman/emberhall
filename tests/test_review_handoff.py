"""Exercise findings and terminal decisions through the resident action worker."""
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

from house import resident_actions
from house.files import workspace_path
from house.home_work import git
from house.life import CONTROLLER
from house.record import Record
from tests.support import HouseCase, SOURCE


CASES = {
    "bdc056a88c1e4e8593bce37ee02eed08": ("efe4cf4053a8987d1b6682f1d83a0e96bc130aab",
                                         "house/wake_backlog.py", "def gap_digest("),
    "c7d7461ee26c4b6eb124f525e2fe8e63": ("094e020641b9aa6467b2ce79061491883c7ca7a4",
                                         "house/__main__.py", 'rules.add_argument("--as"'),
}


class ReviewHandoffTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", CONTROLLER, {"name": "Clock"})
        (self.record.common / "house-home").mkdir(exist_ok=True)
        enabled = patch("house.source_delivery.enabled", return_value=True)
        enabled.start()
        self.addCleanup(enabled.stop)

    def life(self, kind, **fields):
        return self.record.append("life", CONTROLLER, {"kind": kind, **fields})

    def start(self, run, actor, target=None):
        options = {}
        if target:
            self.life("help", request=run, review_run=target, reason="Staged source review")
            options = {"help_request": run, "review_lease_seconds": 30}
        self.life("run-start", run=run, resident=actor, agent="codex", model="gpt-6.1-sol",
                  mode="review" if target else "work", source_head=self.base,
                  workspace="residents/" + run, policy_revision="fixture", **options)
        self.life("run-launched", run=run, pgid=2)
        self.record.append("arrive", actor, {"name": actor})
        return workspace_path(self.record, run)

    def stop(self, run):
        self.life("run-finish", run=run, outcome="interrupted", exit_code=None, usage={},
                  elapsed_seconds=1)

    def source(self, run, base, head):
        self.base = base
        git(self.repo, "update-ref", "HEAD", base)
        room = self.start(run, "writer")
        room.parent.mkdir(parents=True, exist_ok=True)
        git(self.repo, "init", "--bare", str(room))
        (room / "objects/info/alternates").write_text(str(self.record.common / "objects") + "\n")
        self.set_source(run, room, head)
        self.stop(run)
        return room

    def set_source(self, run, room, head):
        git(room, "update-ref", "HEAD", head)
        report = self.record.common / "house-home" / run / "contribution.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps({"base": self.base, "commit": head}))

    def action(self, reviewer, actor, target, *args, request=None):
        return resident_actions.execute(self.record, workspace_path(self.record, reviewer),
                                        actor, reviewer, ["integrate", target, "--as", actor, *args],
                                        request)

    def finding(self, reviewer, actor, target, base, head, path, summary="Checked the diff.",
                request=None):
        return self.action(reviewer, actor, target, "--finding", summary, "--finding-for",
                           f"{base}:{head}", "--paths", path, request=request)

    def commit_tree(self, text, parent=None):
        def git_input(args, content):
            return subprocess.run(["git", "-C", str(self.repo), *args], text=True, input=content,
                                  check=True, capture_output=True).stdout.strip()

        blob = git_input(["hash-object", "-w", "--stdin"], text)
        tree = git_input(["mktree"], f"100644 blob {blob}\tchange.txt\n")
        args = ["-c", "commit.gpgsign=false", "-c", "user.name=Test",
                "-c", "user.email=test@local", "commit-tree", tree, "-m", text]
        return git(self.repo, *args, *(["-p", parent] if parent else []))

    def test_binding_authority_and_replay(self):
        run = "source"
        base = self.commit_tree("base")
        head = self.commit_tree("changed", base)
        room = self.source(run, base, head)
        self.start("first", "first")
        with self.assertRaisesRegex(ValueError, "match the inspected"):
            self.finding("first", "first", run, base, base, "change.txt")
        with self.assertRaisesRegex(ValueError, "exact changed"):
            self.finding("first", "first", run, base, head, "other.txt")
        with self.assertRaisesRegex(ValueError, "fixed room"):
            self.finding("first", "writer", run, base, head, "change.txt")

        self.assertFalse(self.finding("first", "first", run, base, head, "change.txt",
                                      request="finding")["replayed"])
        self.assertTrue(self.finding("first", "first", run, base, head, "change.txt",
                                     request="finding")["replayed"])
        with self.assertRaisesRegex(ValueError, "different content"):
            self.finding("first", "first", run, base, head, "change.txt",
                         summary="Different finding.", request="finding")
        with self.assertRaisesRegex(ValueError, "different"):
            self.record.append("life", "writer", {
                "kind": "review-finding", "target": run, "reviewer_run": run, "base": base,
                "contribution": head, "paths": ["change.txt"], "summary": "Checked."})
        self.assertNotIn("review_findings", self.action("first", "first", run, "--inspect"))
        self.stop("first")
        self.start("next", "next", run)
        findings = self.action("next", "next", run, "--inspect")["review_findings"]
        self.assertEqual([(note["author"], note["paths"]) for note in findings],
                         [("first", ["change.txt"])])
        self.set_source(run, room, self.commit_tree("replacement", base))
        self.assertNotIn("review_findings", self.action("next", "next", run, "--inspect"))

    def staged_arm(self, target, base, head, path, marker, handoff):
        self.source(target, base, head)
        now = self.record.read_state()["at"] + 1
        with patch("house.record.time.time", side_effect=lambda: now):
            self.start("earlier", "earlier", target)
            self.action("earlier", "earlier", target, "--inspect")
            scoped = self.action("earlier", "earlier", target, "--inspect", "--path", path)
            self.assertIn(marker, scoped["diff"])
            now += 30
            for decision in (("--reject", "Staged only"), ("--publish",)):
                with self.assertRaisesRegex(ValueError, "no live assignment"):
                    self.action("earlier", "earlier", target, *decision)
            if handoff:
                self.finding("earlier", "earlier", target, base, head, path,
                             f"The changed lines contain {marker}.")
            self.stop("earlier")
            self.start("later", "later", target)
            overview = self.action("later", "later", target, "--inspect")
            findings = overview.get("review_findings", [])
            self.assertEqual(bool(findings), handoff)
            if handoff:
                self.assertEqual(findings[0]["author"], "earlier")
                self.assertEqual(findings[0]["paths"], [path])
                self.assertIn(marker, findings[0]["summary"])
                reply = self.action("later", "later", target, "--reject",
                                    "Staged only. The scoped change matches the trial exclusion.")
                self.assertEqual(reply["status"], "rejected")
            else:
                repeated = self.action("later", "later", target, "--inspect", "--path", path)
                self.assertIn(marker, repeated["diff"])
            _, events, _ = Record(self.repo).read()
            decisions = [event for event in events if event["op"] == "life"
                         and event["data"]["kind"] == "review-decided"]
            self.assertEqual(len(decisions), int(handoff))
            return {"repeat_inspections": 1 + int(not handoff), "terminal": len(decisions),
                    "follow_up_commands": 2, "total_review_commands": 4 + int(handoff),
                    "reused": bool(findings)}

    def test_staged_interruption(self):
        case = os.environ.get("EMBERHALL_HANDOFF_TRIAL_CASE")
        handoff = os.environ.get("EMBERHALL_HANDOFF_TRIAL_ARM") != "off"
        if case:
            target = next(run for run in CASES if run.startswith(case))
            head, path, marker = CASES[target]
            source_objects = Path(git(SOURCE, "rev-parse", "--path-format=absolute", "--git-path", "objects"))
            (self.record.common / "objects/info/alternates").write_text(str(source_objects) + "\n")
            base = git(self.repo, "rev-parse", head + "^")
        else:
            target, path, marker = "source", "change.txt", "new content"
            base = self.commit_tree("base")
            head = self.commit_tree(marker, base)
        result = self.staged_arm(target, base, head, path, marker, handoff)
        if case:
            print(json.dumps({"case": case, "arm": "on" if handoff else "off", **result}))
