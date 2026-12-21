"""Scoped checkpoint gate, project+report scoping, and end-to-end receipt reuse."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from house.integrate import check_plan, integrate
from house.testrun import SUITE_ARGS
from tests import test_integrate


ROOT = Path(__file__).resolve().parents[1]
RESTORE_CHECK = "scripts/restore_room_check.py"
RESTORE_PAGE = "site/restore-room.html"

FOUNDATION = ("foundation", [[sys.executable, *SUITE_ARGS]])
DIGEST_HEX = "a" * 64
ANCHOR_HEX = "1" * 40
HEAD_HEX = "2" * 40
BUNDLE_HEX = "3" * 64


def sample_checkpoint(*, events: int = 185773, **overrides) -> dict:
    payload = {
        "anchor": ANCHOR_HEX,
        "bundle": f".git/house-home/checkpoints/{DIGEST_HEX}/checkpoint.bundle",
        "bundle_bytes": 165826326,
        "bundle_sha256": BUNDLE_HEX,
        "events": events,
        "first_event_utc": "2026-11-13T00:29:53.005352+00:00",
        "head": HEAD_HEX,
        "house_id": "9c5a77af-0f1a-4995-8e52-e91c0d814569",
        "last_event_utc": "2026-12-21T18:00:00.000000+00:00",
        "name": "Emberhall",
        "note": "Verified fixed journal prefix.",
        "restore_receipt": {
            "anchor": ANCHOR_HEX,
            "events": events,
            "head": HEAD_HEX,
        },
        "restored_exact_state_and_events": True,
    }
    payload.update(overrides)
    return payload


def guide_for(payload: dict) -> str:
    """Minimal recovery guide that satisfies the scoped guide consistency check."""
    return (
        "# Wake in Emberhall\n\n"
        f"## Recovery checkpoint (2026-12-21, journal {payload['events']})\n\n"
        "In a fresh recovery clone with the retained bundle available, run:\n\n"
        "```sh\n"
        f"python3 -m house restore {payload['bundle']} --expect-anchor {payload['anchor']}\n"
        "```\n\n"
        "Never restore over a live house.\n\n"
        "## Restoring the house\n\n"
        "### Portable fallback from a source clone\n\n"
        f"python3 -m house restore evidence/checkpoint.bundle --expect-anchor {payload['anchor']}\n"
    )


class CheckpointAndProjectScopeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="house-checkpoint-scope-")
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Checkpoint scope test")
        self.git("config", "user.email", "test@local")
        self.git("config", "core.fileMode", "true")
        baseline_payload = sample_checkpoint(events=184250)
        self.write("docs/RESUME.md", guide_for(baseline_payload))
        for path in (RESTORE_CHECK, RESTORE_PAGE):
            self.write(path, (ROOT / path).read_text(encoding="utf-8"))
        self.write("evidence/checkpoint.json", json.dumps(baseline_payload, indent=2) + "\n")
        self.write(
            f"evidence/house-checkpoint-184250-{'0' * 64}.json",
            json.dumps(baseline_payload, indent=2) + "\n",
        )
        self.write("evidence/native-residents/existing-note.md", "Existing note.\n")
        self.write("evidence/keep-moving/owner-objective.md", "Owner policy.\n")
        self.base = self.commit("Baseline with prior checkpoint")

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=self.repo, capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()

    def write(self, rel: str, text: str) -> Path:
        target = self.repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("-c", "commit.gpgsign=false", "commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def test_daily_checkpoint_bundle_plans_checkpoint_scope_and_passes_metadata_check(self):
        payload = sample_checkpoint(events=185773)
        dated = f"evidence/house-checkpoint-185773-{DIGEST_HEX}.json"
        self.write("docs/RESUME.md", guide_for(payload))
        self.write("evidence/checkpoint.json", json.dumps(payload, indent=2) + "\n")
        self.write(dated, json.dumps(payload, indent=2) + "\n")
        self.write("evidence/native-residents/checkpoint-20261221.md", "Checkpoint exported.\n")
        head = self.commit("Refresh daily checkpoint")

        scope, commands = check_plan(self.repo, self.base, head)
        self.assertEqual(scope, "checkpoint")
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[0], [sys.executable, "-m", "unittest", "-v", "tests.test_resident_checkpoints"])
        self.assertIn("evidence/checkpoint.json", commands[1])
        self.assertIn(dated, commands[1])

        result = subprocess.run(commands[1], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("restore_room_check: all checks passed", result.stdout)

    def test_checkpoint_gate_rejects_stale_pointer_and_broken_guide(self):
        payload = sample_checkpoint()
        guide = guide_for(payload)
        command = f"python3 -m house restore {payload['bundle']} --expect-anchor {payload['anchor']}"
        dated = f"evidence/house-checkpoint-{payload['events']}-{DIGEST_HEX}.json"
        cases = (
            ("stale pointer", guide, False, "checkpoint files disagree"),
            ("stale top command", guide.replace(command, command.replace(payload["anchor"], "0" * 40))
             + f"\n## Older instructions\n{command}\n", True,
             "FAIL: current guide command matches the saved bundle and anchor"),
            ("duplicate top command", guide.replace(command, f"{command}\n{command}"), True,
             "FAIL: current guide command matches the saved bundle and anchor"),
            ("broken portable fallback", guide.replace("evidence/checkpoint.bundle", "missing.bundle"),
             True, "FAIL: page links directly to the source-clone fallback command"),
        )

        for name, resume, update_pointer, failure in cases:
            with self.subTest(name=name):
                self.git("reset", "--hard", self.base)
                self.write("docs/RESUME.md", resume)
                if update_pointer:
                    self.write("evidence/checkpoint.json", json.dumps(payload))
                self.write(dated, json.dumps(payload))
                head = self.commit(name)
                scope, commands = check_plan(self.repo, self.base, head)
                self.assertEqual(scope, "checkpoint")
                result = subprocess.run(commands[-1], cwd=self.repo, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(failure, result.stdout + result.stderr)

    def test_missing_checkpoint_check_inputs_keep_foundation_gate(self):
        payload = sample_checkpoint()
        dated = f"evidence/house-checkpoint-{payload['events']}-{DIGEST_HEX}.json"
        for path in ("evidence/checkpoint.json", "docs/RESUME.md", RESTORE_CHECK, RESTORE_PAGE):
            with self.subTest(path=path):
                self.git("reset", "--hard", self.base)
                (self.repo / path).unlink()
                base = self.commit(f"Base without {path}")
                self.write(dated, json.dumps(payload))
                head = self.commit("New dated checkpoint")
                self.assertEqual(check_plan(self.repo, base, head), FOUNDATION)

    def test_checkpoint_metadata_validator_rejects_bad_payloads(self):
        dated = f"evidence/house-checkpoint-185773-{DIGEST_HEX}.json"
        cases = (
            ("unverified-restore", sample_checkpoint(events=185773, restored_exact_state_and_events=False),
             sample_checkpoint(events=185773, restored_exact_state_and_events=False)),
            ("filename-event-mismatch", sample_checkpoint(events=185774), sample_checkpoint(events=185774)),
            ("checkpoint-dated-divergence", sample_checkpoint(events=185773),
             sample_checkpoint(events=185773, bundle_sha256="4" * 64)),
            ("bundle-path-divergence", sample_checkpoint(events=185773),
             sample_checkpoint(events=185773, bundle=".git/house-home/checkpoints/" + "b"*64 + "/checkpoint.bundle")),
            ("bad-anchor", sample_checkpoint(events=185773, anchor="not-hex"),
             sample_checkpoint(events=185773, anchor="not-hex")),
            ("naive-timestamp", sample_checkpoint(events=185773, last_event_utc="2026-12-21T18:00:00"),
             sample_checkpoint(events=185773, last_event_utc="2026-12-21T18:00:00")),
        )
        for name, current_doc, dated_doc in cases:
            with self.subTest(case=name):
                self.git("reset", "--hard", self.base)
                self.git("clean", "-fd")
                self.write("docs/RESUME.md", guide_for(current_doc))
                self.write("evidence/checkpoint.json", json.dumps(current_doc, indent=2) + "\n")
                self.write(dated, json.dumps(dated_doc, indent=2) + "\n")
                head = self.commit(f"Bad checkpoint: {name}")
                scope, commands = check_plan(self.repo, self.base, head)
                self.assertEqual(scope, "checkpoint")
                result = subprocess.run(commands[1], cwd=self.repo, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, f"{name} should fail validation")

    def test_unsafe_or_structural_checkpoint_changes_keep_foundation_gate(self):
        # 1. docs/RESUME.md alone without checkpoint metadata keeps foundation.
        self.write("docs/RESUME.md", guide_for(sample_checkpoint(events=184250)) + "\nEdit only.\n")
        head = self.commit("Edit RESUME only")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # 2. Modifying an existing dated checkpoint keeps foundation.
        self.git("reset", "--hard", self.base)
        self.write(
            f"evidence/house-checkpoint-184250-{'0' * 64}.json",
            json.dumps(sample_checkpoint(events=184250, note="Altered history"), indent=2) + "\n",
        )
        head = self.commit("Alter existing dated checkpoint")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # 3. Deleting evidence/checkpoint.json keeps foundation.
        self.git("reset", "--hard", self.base)
        (self.repo / "evidence/checkpoint.json").unlink()
        head = self.commit("Delete checkpoint.json")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # 4. Symlink or executable checkpoint.json keeps foundation.
        self.git("reset", "--hard", self.base)
        (self.repo / "evidence/checkpoint.json").chmod(0o755)
        head = self.commit("Executable checkpoint.json")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        self.git("reset", "--hard", self.base)
        (self.repo / "evidence/checkpoint.json").unlink()
        (self.repo / "evidence/checkpoint.json").symlink_to("../docs/RESUME.md")
        head = self.commit("Symlink checkpoint.json")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # 5. Mixing checkpoint files with house code keeps foundation.
        self.git("reset", "--hard", self.base)
        self.write("evidence/checkpoint.json", json.dumps(sample_checkpoint(events=185773), indent=2) + "\n")
        self.write("house/checkpoint.py", "# touched\n")
        head = self.commit("Checkpoint plus code")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # 6. Authoritative evidence filename or editing existing note keeps foundation.
        self.git("reset", "--hard", self.base)
        self.write("evidence/checkpoint.json", json.dumps(sample_checkpoint(events=185773), indent=2) + "\n")
        self.write("evidence/native-residents/AGENTS.md", "Not allowed.\n")
        head = self.commit("Checkpoint plus authoritative note")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        self.git("reset", "--hard", self.base)
        self.write("evidence/checkpoint.json", json.dumps(sample_checkpoint(events=185773), indent=2) + "\n")
        self.write("evidence/native-residents/existing-note.md", "Mutated existing note.\n")
        head = self.commit("Checkpoint plus edited existing note")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

    def test_project_plus_new_native_resident_note_keeps_project_scope(self):
        self.write("projects/demo/tool.py", "VALUE = 1\n")
        self.write("evidence/native-residents/demo-finish-20261221.md", "Finished demo.\n")
        head = self.commit("Project change with finish report")
        scope, commands = check_plan(self.repo, self.base, head)
        self.assertEqual(scope, "projects:projects/demo")
        self.assertEqual(len(commands), 2)
        self.assertIn("projects/demo", commands[0])
        self.assertEqual(commands[1][-1], "projects/demo/tool.py")

    def test_project_plus_unsafe_or_existing_evidence_keeps_foundation_gate(self):
        # Editing an existing native-residents note keeps foundation.
        self.write("projects/demo/tool.py", "VALUE = 1\n")
        self.write("evidence/native-residents/existing-note.md", "Edited.\n")
        head = self.commit("Project plus edited existing note")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # Authoritative filename in native-residents keeps foundation.
        self.git("reset", "--hard", self.base)
        self.write("projects/demo/tool.py", "VALUE = 1\n")
        self.write("evidence/native-residents/AGENTS.md", "Rule.\n")
        head = self.commit("Project plus AGENTS.md")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

        # Protected evidence directory outside native-residents keeps foundation.
        self.git("reset", "--hard", self.base)
        self.write("projects/demo/tool.py", "VALUE = 1\n")
        self.write("evidence/keep-moving/extra.md", "Note.\n")
        head = self.commit("Project plus protected category note")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)


class DisposableCheckpointAndScriptReuseTrialTests(unittest.TestCase):
    """End-to-end disposable integration trials for checkpoint and script receipt reuse."""

    def _fixture(self) -> test_integrate.IntegrationTests:
        fixture = test_integrate.IntegrationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        return fixture

    def _add_candidate(self, fixture: test_integrate.IntegrationTests, run: str, files: dict[str, str]) -> None:
        fixture.record.append("life", "watch-keeper", {
            "kind": "run-start", "run": run, "resident": f"author-{run}",
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": fixture.base,
            "workspace": "residents/" + run, "policy_revision": "fixture", "mode": "work",
        })
        fixture.record.append("arrive", f"author-{run}", {"name": f"Author {run}"})
        workspace = test_integrate.room(fixture.record, fixture.private, run, fixture.base)
        for rel, content in files.items():
            target = workspace / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        (fixture.private / run).mkdir(parents=True, exist_ok=True)
        test_integrate.contribution(
            workspace, fixture.base, fixture.private / run / "contribution.json",
            journal_artifacts={},
        )
        fixture.record.append("life", "watch-keeper", {
            "kind": "run-finish", "run": run, "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 1,
        })

    def test_checkpoint_review_seals_and_publish_reuses_restore_spot_check(self):
        fixture = self._fixture()
        for rel in (RESTORE_CHECK, RESTORE_PAGE):
            target = fixture.repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / rel).read_bytes())
        test_integrate.git(fixture.repo, "add", RESTORE_CHECK, RESTORE_PAGE)
        test_integrate.git(fixture.repo, "-c", "commit.gpgsign=false",
                           "-c", "user.name=Test", "-c", "user.email=test@local",
                           "commit", "-m", "Add restore checker and page")
        fixture.base = test_integrate.git(fixture.repo, "rev-parse", "HEAD")
        dated = f"evidence/house-checkpoint-185773-{DIGEST_HEX}.json"
        payload = json.dumps(sample_checkpoint(events=185773), indent=2) + "\n"
        self._add_candidate(fixture, "ckpt-run", {
            "docs/RESUME.md": guide_for(sample_checkpoint(events=185773)),
            "evidence/checkpoint.json": payload,
            dated: payload,
        })
        executed = []
        spot_checks = []

        def write_out(stream, text: str) -> None:
            if "b" in getattr(stream, "mode", ""):
                stream.write(text.encode("utf-8"))
            else:
                stream.write(text)

        def fake_sandbox(command, cwd, stdout, timeout, terminals=False):
            executed.append(list(command))
            if command[1:2] == ["-c"]:
                res = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
                spot_checks.append(res.stdout + res.stderr)
                write_out(stdout, spot_checks[-1])
                return subprocess.CompletedProcess(command, res.returncode)
            write_out(stdout, "Ran 14 tests in 0.1s\nOK\n")
            return subprocess.CompletedProcess(command, 0)

        with patch("house.test_sandbox.run", side_effect=fake_sandbox):
            reviewed = integrate(fixture.record, "ckpt-run", "alice")
            self.assertEqual(reviewed["status"], "reviewed")
            self.assertEqual(reviewed["test_scope"], "checkpoint")
            self.assertEqual(reviewed["verification"]["mode"], "full")
            self.assertEqual(len(executed), 2)

            published = integrate(fixture.record, "ckpt-run", "alice", publish=True)
            self.assertEqual(published["status"], "integrated")
            self.assertEqual(published["test_scope"], "checkpoint")
            self.assertEqual(published["verification"]["mode"], "reuse")
            self.assertEqual(len(executed), 3)
            self.assertEqual(executed[2], reviewed["test_commands"][-1])
            self.assertEqual(len(spot_checks), 2)
            for output in spot_checks:
                self.assertIn("Verified 2 checkpoint metadata file(s) OK", output)
                self.assertIn("restore_room_check: all checks passed", output)

    def test_script_change_seals_mirrored_spot_check_and_publish_reuses(self):
        fixture = self._fixture()
        # Seed a mirrored test module on base so the script change can mirror to it.
        test_path = fixture.repo / "tests/test_sample_tool.py"
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): pass\n")
        test_integrate.git(fixture.repo, "add", "tests/test_sample_tool.py")
        test_integrate.git(
            fixture.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Base",
            "-c", "user.email=base@local", "commit", "-m", "Add mirrored script test",
        )
        fixture.base = test_integrate.git(fixture.repo, "rev-parse", "HEAD")

        self._add_candidate(fixture, "script-run", {
            "scripts/sample_tool.py": "def run():\n    return 1\n",
            "evidence/native-residents/sample-tool-report.md": "Updated sample tool.\n",
        })
        executed = []

        def fake_sandbox(command, cwd, stdout, timeout, terminals=False):
            executed.append(list(command))
            msg = "Ran 1 test in 0.01s\nOK\n"
            stdout.write(msg.encode("utf-8") if "b" in getattr(stdout, "mode", "") else msg)
            return subprocess.CompletedProcess(command, 0)

        with patch("house.test_sandbox.run", side_effect=fake_sandbox):
            reviewed = integrate(fixture.record, "script-run", "alice")
            self.assertEqual(reviewed["status"], "reviewed")
            self.assertEqual(reviewed["test_scope"], "foundation")
            self.assertEqual(reviewed["verification"]["mode"], "full")
            self.assertEqual(len(executed), 1)

            published = integrate(fixture.record, "script-run", "alice", publish=True)
            self.assertEqual(published["status"], "integrated")
            self.assertEqual(published["verification"]["mode"], "reuse")
            self.assertEqual(published["verification"]["spot_check"],
                             [sys.executable, "-m", "unittest", "tests.test_sample_tool"])
            self.assertEqual(len(executed), 2)
            self.assertEqual(executed[1], [sys.executable, "-m", "unittest", "tests.test_sample_tool"])


if __name__ == "__main__":
    unittest.main()
