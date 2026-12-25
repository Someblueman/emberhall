"""The inbox fetch runs off the coordinator thread; state writes stay on it."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from house import inbox, inbox_worker as worker
from house.council import OWNER_ID, REPOSITORY
from house.life import CONTROLLER
from tests.support import HouseCase


REAL_POPEN = subprocess.Popen


class FakeProcess:
    def __init__(self, pid=4242):
        self.pid = pid
        self.waited = None
        self.killed = False
        self.returncode = 0

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.waited = timeout
        return 0

    def kill(self):
        self.killed = True


def popen_scope():
    """Fake only the worker spawn; let git and other subprocesses through."""
    def route(argv, **options):
        if "--job" in argv:
            return FakeProcess()
        return REAL_POPEN(argv, **options)
    return patch.object(worker.subprocess, "Popen", side_effect=route)


def root_of(record):
    return worker._root(record)


class WorkerSpawnTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", CONTROLLER, {"name": "Watch keeper"})

    def test_spawn_carries_only_public_inputs_and_session(self):
        spawned = {}

        def fake_popen(argv, **options):
            spawned["argv"] = argv
            spawned["options"] = options
            return FakeProcess()

        with patch.object(worker.subprocess, "Popen", side_effect=lambda argv, **o: fake_popen(argv, **o) if "--job" in argv else REAL_POPEN(argv, **o)):
            status, payload, state = worker.tick(self.record, stamp="2026-12-25T00:00:00Z",
                                                 started_at=100.0)
        self.assertEqual(status, "spawned")
        self.assertEqual(state["status"], "running")
        argv = spawned["argv"]
        self.assertEqual(argv[0], sys.executable)
        self.assertIn("--repo", argv)
        self.assertEqual(argv[argv.index("--repo") + 1], REPOSITORY)
        self.assertEqual(argv[argv.index("--since") + 1], "2026-12-25T00:00:00Z")
        job = argv[argv.index("--job") + 1]
        self.assertIsNotNone(worker.JOB_ID.fullmatch(job))
        out = Path(argv[argv.index("--out") + 1])
        self.assertEqual(out, root_of(self.record) / job)
        self.assertTrue(spawned["options"]["start_new_session"])
        self.assertEqual(spawned["options"]["cwd"], out)
        self.assertEqual(spawned["options"]["stdin"], subprocess.DEVNULL)
        # Fixed shape: exe, -I, -c, boot, source-root, then five flagged pairs.
        self.assertEqual(len(argv), 15)
        gate_fd = int(argv[argv.index("--gate") + 1])
        self.assertEqual(spawned["options"]["pass_fds"], (gate_fd,))
        self.assertEqual(argv[4], str(Path(worker.__file__).resolve().parents[1]))
        for entry in argv:
            self.assertNotIn("journal", entry)
            self.assertNotIn("token", entry.lower())
        self.assertEqual(json.loads((root_of(self.record) / "state.json").read_text())["job_id"], job)

    def test_second_tick_while_running_is_pending_and_spawns_once(self):
        with popen_scope() as popen:
            first, _, _ = worker.tick(self.record, stamp="s1", started_at=time.time())
            second, _, _ = worker.tick(self.record, stamp="s2", started_at=time.time())
        self.assertEqual(first, "spawned")
        self.assertEqual(second, "pending")
        self.assertEqual(popen.call_count, 1)

    def test_result_is_consumed_with_spawn_time_and_job_dir_removed(self):
        fake = FakeProcess()
        with patch.object(worker.subprocess, "Popen", return_value=fake):
            _, _, state = worker.tick(self.record, stamp="s1", started_at=123.0)
            job_dir = root_of(self.record) / state["job_id"]
            worker._write(job_dir / "result.json", {
                "job": state["job_id"], "ok": True,
                "issues": [{"id": 7, "number": 2, "title": "t", "user": {"id": OWNER_ID},
                            "body": "b", "html_url": "u"}],
                "comments": []})
            with patch.object(worker, "_stop_owned") as stop_owned:
                status, payload, _ = worker.tick(self.record, stamp="s2", started_at=200.0)
            self.assertEqual(status, "result")
            self.assertEqual(payload["started_at"], 123.0)
            self.assertEqual(len(payload["issues"]), 1)
            stop_owned.assert_not_called()
            self.assertFalse(job_dir.exists())
            self.assertEqual(worker.read_state(self.record)["status"], "idle")
            self.assertIsNone(fake.waited)

    def test_worker_error_result_reports_error(self):
        with popen_scope():
            _, _, state = worker.tick(self.record, stamp="s1", started_at=time.time())
            worker._write(root_of(self.record) / state["job_id"] / "result.json",
                          {"job": state["job_id"], "ok": False, "error": "boom"})
            with patch.object(worker, "_stop_owned"):
                status, payload, _ = worker.tick(self.record, stamp="s2", started_at=time.time())
        self.assertEqual(status, "error")
        self.assertIn("boom", payload)
        self.assertEqual(worker.read_state(self.record)["status"], "idle")

    def test_timeout_kills_group_then_spawns_fresh(self):
        with popen_scope() as popen:
            _, _, state = worker.tick(self.record, stamp="old", started_at=time.time() - 200)
            with patch.object(worker, "_stop_owned") as stop_owned:
                status, _, fresh = worker.tick(self.record, stamp="new", started_at=time.time())
            self.assertEqual(status, "spawned")
            self.assertEqual(fresh["stamp"], "new")
            self.assertNotEqual(fresh["job_id"], state["job_id"])
            stop_owned.assert_called_once()
            self.assertEqual(popen.call_count, 2)

    def _make_marker_gh(self, marker: Path) -> Path:
        bindir = self.root / "fake-bin"
        bindir.mkdir(exist_ok=True)
        gh = bindir / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            f"printf called >> {str(marker)!r}\n"
            "sleep 30\n"
        )
        gh.chmod(0o755)
        return bindir

    def _assert_spawn_write_failure_stops_and_reaps_live_child(self, fail_filename: str):
        marker = self.root / f"gh-marker-{fail_filename}.txt"
        bindir = self._make_marker_gh(marker)
        spawned: list[subprocess.Popen] = []
        real_write = worker._write

        def capture_popen(argv, **options):
            proc = REAL_POPEN(argv, **options)
            if "--job" in argv:
                spawned.append(proc)
            return proc

        def failing_write(path: Path, value: dict):
            if path.name == fail_filename:
                raise OSError(f"injected failure writing {fail_filename}")
            return real_write(path, value)

        env_path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
        try:
            with patch.dict(os.environ, {"PATH": env_path}), \
                 patch.object(worker.subprocess, "Popen", side_effect=capture_popen), \
                 patch.object(worker, "_write", side_effect=failing_write):
                with self.assertRaisesRegex(OSError, fail_filename):
                    worker.tick(self.record, stamp="2026-12-25T00:00:00Z", started_at=100.0)

            self.assertEqual(len(spawned), 1)
            child = spawned[0]
            # The live child must already be stopped AND reaped before _spawn returns.
            self.assertIsNotNone(child.poll(), "live child was not stopped and reaped")
            with self.assertRaises(ProcessLookupError):
                os.kill(child.pid, 0)
            self.assertFalse(marker.exists(), "child ran gh before metadata writes succeeded")
            self.assertEqual(worker.read_state(self.record)["status"], "idle")
            self.assertEqual(getattr(self.record, "_inbox_processes", {}), {})
            job_dirs = [p for p in root_of(self.record).iterdir()
                        if worker.JOB_ID.fullmatch(p.name)]
            self.assertEqual(job_dirs, [])

            # A replacement spawn now succeeds cleanly without any prior orphan.
            with popen_scope():
                status, _, fresh = worker.tick(self.record, stamp="2026-12-25T00:01:00Z",
                                               started_at=160.0)
            self.assertEqual(status, "spawned")
            self.assertEqual(fresh["status"], "running")
        finally:
            for proc in spawned:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

    def test_job_json_write_failure_stops_and_reaps_live_child(self):
        self._assert_spawn_write_failure_stops_and_reaps_live_child("job.json")

    def test_state_json_write_failure_stops_and_reaps_live_child(self):
        self._assert_spawn_write_failure_stops_and_reaps_live_child("state.json")

    def test_post_persist_gate_release_failure_retains_ownership(self):
        marker = self.root / "gh-marker-gate.txt"
        bindir = self._make_marker_gh(marker)
        spawned: list[subprocess.Popen] = []

        def capture_popen(argv, **options):
            proc = REAL_POPEN(argv, **options)
            if "--job" in argv:
                spawned.append(proc)
            return proc

        real_os_write = os.write

        def fail_gate_write(fd, data):
            if data == b"go":
                raise OSError("gate write failed")
            return real_os_write(fd, data)

        env_path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
        try:
            with patch.dict(os.environ, {"PATH": env_path}), \
                 patch.object(worker.subprocess, "Popen", side_effect=capture_popen), \
                 patch.object(worker.os, "write", side_effect=fail_gate_write):
                with self.assertRaisesRegex(OSError, "gate write failed"):
                    worker.tick(self.record, stamp="2026-12-25T00:00:00Z", started_at=time.time())

            self.assertEqual(len(spawned), 1)
            child = spawned[0]
            state = worker.read_state(self.record)
            self.assertEqual(state["status"], "running")
            self.assertEqual(state["pgid"], child.pid)
            self.assertIs(self.record._inbox_processes[state["job_id"]], child)
            self.assertTrue((root_of(self.record) / state["job_id"]).is_dir())
            # No replacement spawn is allowed while ownership is retained.
            with popen_scope() as popen:
                status, _, again = worker.tick(self.record, stamp="2026-12-25T00:01:00Z",
                                               started_at=time.time())
            self.assertEqual(status, "pending")
            self.assertEqual(again["job_id"], state["job_id"])
            popen.assert_not_called()
        finally:
            for proc in spawned:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)


class GroupStopTests(HouseCase):
    def test_stop_signals_descendants_before_tagged_keeper(self):
        job = "a" * 64
        tagged = {101: f"python -I -c boot --repo {REPOSITORY} --since s --job {job} --out /tmp/x"}
        both = {**tagged, 102: "gh api repos/x/issues?state=all"}
        killed = []

        def fake_members(pgid):
            if 102 not in killed:
                return both
            if 101 not in killed:
                return tagged
            return {}

        with patch.object(worker, "_members", side_effect=fake_members), \
             patch("os.getpgid", return_value=555), \
             patch("os.kill", side_effect=lambda pid, sig: killed.append(pid)):
            worker._stop_owned(555, job)
        self.assertEqual(killed, [102, 101])

    def test_untagged_group_is_never_signalled(self):
        with patch.object(worker, "_members", return_value={101: "python -I -c other"}), \
             patch("os.kill") as kill:
            with self.assertRaisesRegex(ValueError, "unidentified"):
                worker._stop_owned(555, "b" * 64)
        kill.assert_not_called()

    def test_unverified_cleanup_preserves_state_and_tracking(self):
        with popen_scope() as popen:
            _, _, state = worker.tick(self.record, stamp="old", started_at=time.time() - 200)
            job = state["job_id"]
            tracked = self.record._inbox_processes[job]
            tracked.returncode = None
            with patch.object(worker, "_members", side_effect=PermissionError("ps denied")), \
                 patch.object(worker.os, "kill") as kill:
                for cleanup in (worker.stop, worker.recover):
                    with self.assertRaises(PermissionError):
                        cleanup(self.record)
                with self.assertRaises(PermissionError):
                    worker.tick(self.record, stamp="new", started_at=time.time())
            kill.assert_not_called()
            self.assertEqual(popen.call_count, 1)
            self.assertEqual(worker.read_state(self.record), state)
            self.assertTrue((root_of(self.record) / job).is_dir())
            self.assertIs(self.record._inbox_processes[job], tracked)
            # A later coordinator lacks the Popen handle and still needs proof.
            self.record._inbox_processes.clear()
            with patch.object(worker, "_members", return_value={101: f"other --job {job}0"}), \
                 patch.object(worker.os, "kill") as kill:
                with self.assertRaisesRegex(ValueError, "unidentified"):
                    worker.recover(self.record)
            kill.assert_not_called()
            self.assertEqual(worker.read_state(self.record), state)

    def test_stop_is_noop_when_idle_and_clears_running(self):
        self.assertEqual(worker.stop(self.record)["status"], "idle")
        with popen_scope():
            _, _, state = worker.tick(self.record, stamp="s", started_at=time.time())
            with patch.object(worker, "_stop_owned"):
                stopped = worker.stop(self.record)
        self.assertEqual(stopped["status"], "idle")
        self.assertFalse((root_of(self.record) / state["job_id"]).exists())
        self.assertEqual(worker.recover(self.record)["status"], "idle")


class WorkerMainTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.out = self.root / "out"
        self.out.mkdir()

    def lead(self):
        return patch("os.getpgrp", return_value=os.getpid())

    def test_main_writes_only_raw_result_file(self):
        job = "c" * 64
        issues = [{"id": 1, "number": 2}]
        comments = [{"id": 2}]
        with self.lead(), patch("house.inbox.pages", side_effect=[issues, comments]) as pages:
            code = worker.main(["--repo", REPOSITORY, "--since", "2026-12-25T00:00:00Z",
                                "--job", job, "--out", str(self.out)])
        self.assertEqual(code, 0)
        self.assertEqual(pages.call_count, 2)
        self.assertEqual(sorted(entry.name for entry in self.out.iterdir()), ["result.json"])
        value = json.loads((self.out / "result.json").read_text())
        self.assertEqual(value, {"job": job, "ok": True, "issues": issues, "comments": comments})

    def test_main_records_fetch_error_and_exits_one(self):
        job = "d" * 64
        with self.lead(), patch("house.inbox.pages", side_effect=OSError("no gh")):
            code = worker.main(["--repo", REPOSITORY, "--since", "s",
                                "--job", job, "--out", str(self.out)])
        self.assertEqual(code, 1)
        value = json.loads((self.out / "result.json").read_text())
        self.assertEqual(value["ok"], False)
        self.assertIn("OSError", value["error"])

    def test_main_rejects_foreign_job_id(self):
        with patch("house.inbox.pages") as pages:
            code = worker.main(["--repo", REPOSITORY, "--since", "s",
                                "--job", "not-a-job", "--out", str(self.out)])
        self.assertEqual(code, 2)
        pages.assert_not_called()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_main_requires_session_leadership(self):
        with patch("os.getpgrp", return_value=1), patch("house.inbox.pages") as pages:
            code = worker.main(["--repo", REPOSITORY, "--since", "s",
                                "--job", "e" * 64, "--out", str(self.out)])
        self.assertEqual(code, 2)
        pages.assert_not_called()

    def test_main_exits_without_fetching_when_gate_closes(self):
        read_fd, write_fd = os.pipe()
        os.close(write_fd)
        with self.lead(), patch("house.inbox.pages") as pages:
            code = worker.main(["--repo", REPOSITORY, "--since", "s",
                                "--job", "f" * 64, "--out", str(self.out),
                                "--gate", str(read_fd)])
        self.assertEqual(code, 2)
        pages.assert_not_called()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_main_runs_when_gate_releases_go(self):
        read_fd, write_fd = os.pipe()
        os.write(write_fd, b"go")
        os.close(write_fd)
        with self.lead(), patch("house.inbox.pages", side_effect=[[], []]) as pages:
            code = worker.main(["--repo", REPOSITORY, "--since", "s",
                                "--job", "f" * 64, "--out", str(self.out),
                                "--gate", str(read_fd)])
        self.assertEqual(code, 0)
        self.assertEqual(pages.call_count, 2)
        self.assertTrue((self.out / "result.json").is_file())


class PollFlowTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", CONTROLLER, {"name": "Watch keeper"})

    def test_poll_spawns_returns_fast_and_consumes_without_pages(self):
        issue = {"id": 9, "number": 2, "title": "Wake", "user": {"id": OWNER_ID},
                 "body": "please work", "html_url": "https://github.com/x/y/issues/2"}
        with popen_scope() as popen, \
             patch("house.inbox.pages") as pages:
            first = inbox.poll(self.record)
            started = time.perf_counter()
            for _ in range(5):
                self.assertEqual(inbox.poll(self.record), {"accepted": []})
            elapsed = time.perf_counter() - started
            state = worker.read_state(self.record)
            worker._write(root_of(self.record) / state["job_id"] / "result.json",
                          {"job": state["job_id"], "ok": True, "issues": [issue], "comments": []})
            with patch.object(worker, "_stop_owned"):
                third = inbox.poll(self.record)
        self.assertEqual(first, {"accepted": []})
        self.assertLess(elapsed, 0.5)
        pages.assert_not_called()
        self.assertEqual(len(third["accepted"]), 1)
        known = self.record.read_state()["life"]["requests"]
        self.assertIn(third["accepted"][0], known)
        receipt = self.record.read_last_event(
            lambda event: event["op"] == "say" and event["actor"] == CONTROLLER
            and event["data"]["text"].startswith("house-inbox-v1 "))
        self.assertIsNotNone(receipt)
        body = json.loads(receipt["data"]["text"].split(" ", 1)[1])
        self.assertEqual(body["accepted"], third["accepted"])

    def test_completed_workers_deliver_and_advance_cursor_without_census(self):
        receipts = []
        with popen_scope(), \
             patch.object(worker, "_members", side_effect=PermissionError("ps denied")) as census, \
             patch.object(worker.os, "kill") as kill:
            for number in (7, 8):
                self.assertEqual(inbox.poll(self.record), {"accepted": []})
                state = worker.read_state(self.record)
                child = self.record._inbox_processes[state["job_id"]]
                child.returncode = None
                issue = {"id": number, "number": number, "title": "Wake",
                         "user": {"id": OWNER_ID}, "body": "please work",
                         "html_url": f"https://github.com/x/y/issues/{number}"}
                worker._write(root_of(self.record) / state["job_id"] / "result.json",
                              {"job": state["job_id"], "ok": True, "issues": [issue], "comments": []})
                self.assertEqual(inbox.poll(self.record), {"accepted": []})
                child.returncode = 0
                accepted = inbox.poll(self.record)["accepted"]
                self.assertEqual(len(accepted), 1)
                receipt = self.record.read_last_event(
                    lambda event: event["op"] == "say" and event["actor"] == CONTROLLER
                    and event["data"]["text"].startswith("house-inbox-v1 "))
                body = json.loads(receipt["data"]["text"].split(" ", 1)[1])
                self.assertEqual(body["accepted"], accepted)
                self.assertEqual(body["checked_through"], state["started_at"])
                self.assertEqual(worker.read_state(self.record)["status"], "idle")
                receipts.append(body)
        census.assert_not_called()
        kill.assert_not_called()
        self.assertGreater(receipts[1]["checked_through"], receipts[0]["checked_through"])
        self.assertNotEqual(receipts[0]["accepted"], receipts[1]["accepted"])

    def test_poll_raises_worker_error_so_caller_records_it(self):
        with popen_scope():
            inbox.poll(self.record)
            state = worker.read_state(self.record)
            worker._write(root_of(self.record) / state["job_id"] / "result.json",
                          {"job": state["job_id"], "ok": False, "error": "gh down"})
            with patch.object(worker, "_stop_owned"):
                with self.assertRaisesRegex(ValueError, "gh down"):
                    inbox.poll(self.record)

    def test_real_gated_worker_delivers_and_cleans_up_without_census(self):
        bindir = self.root / "real-gh-bin"
        bindir.mkdir()
        gh = bindir / "gh"
        issue = json.dumps([[{
            "id": 42, "number": 42, "title": "Steward ping",
            "user": {"id": OWNER_ID}, "body": "real worker check",
            "html_url": "https://github.com/Someblueman/emberhall/issues/42",
        }]])
        gh.write_text(
            "#!/bin/sh\n"
            "case \"$*\" in\n"
            "  *issues/comments*) printf '[[]]' ;;\n"
            f"  *) printf '%s' {issue!r} ;;\n"
            "esac\n"
        )
        gh.chmod(0o755)
        env_path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
        with patch.dict(os.environ, {"PATH": env_path}), \
             patch.object(worker, "_members", side_effect=PermissionError("ps denied")) as census:
            self.assertEqual(inbox.poll(self.record), {"accepted": []})
            state = worker.read_state(self.record)
            self.assertEqual(state["status"], "running")
            child = self.record._inbox_processes[state["job_id"]]
            self.assertEqual(child.wait(timeout=15), 0)
            delivered = inbox.poll(self.record)
        self.assertEqual(len(delivered["accepted"]), 1)
        self.assertEqual(worker.read_state(self.record)["status"], "idle")
        self.assertFalse((root_of(self.record) / state["job_id"]).exists())
        census.assert_not_called()


if __name__ == "__main__":
    raise SystemExit(unittest.main())
