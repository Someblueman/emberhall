#!/usr/bin/env python3
"""Rehearse publication and a scoped finish below the installed admission floor."""

import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import namedtuple
from contextlib import ExitStack
from unittest.mock import patch
import uuid


ARTIFACT = b"Resident work preserved during a publication run.\n"
TASK = "resident-closeout"
ACTOR = "fixture-resident"
GIT = shutil.which("git")


def git(repo, *args):
    return subprocess.check_output([GIT, "-C", str(repo), *args]).strip()


def bytes_on_disk(root):
    """Sample logical file lengths, counting directory entries once per path."""
    total = 0
    for directory, _, files in os.walk(root):
        for name in files:
            try:
                total += (Path(directory) / name).lstat().st_size
            except FileNotFoundError:
                pass  # A worker can replace a transient file between walk and stat.
    return total


def install_git_boundary(root):
    """Gate one publication commit, then refuse one commit before ref update."""
    binary = root / "bin"
    binary.mkdir()
    wrapper = binary / "git"
    wrapper.write_text(f"""#!{sys.executable}
import os
from pathlib import Path
import sys
import time

fixture = Path({str(root)!r})
args = sys.argv[1:]

def wait_for_release(marker, release):
    (fixture / marker).touch()
    deadline = time.monotonic() + 30
    while not (fixture / release).exists():
        if time.monotonic() >= deadline:
            sys.exit("fixture publication gate timed out")
        time.sleep(0.02)

if len(args) >= 3 and args[:2] == ["-C", str(fixture / "house")] and args[2] == "commit-tree":
    gate = fixture / "gate-commit"
    fault = fixture / "fail-commit"
    # Restrict injection to the publisher's temporary index.
    if "GIT_INDEX_FILE" in os.environ:
        if gate.exists():
            gate.unlink()
            wait_for_release("staged", "release-commit")
        elif fault.exists():
            fault.unlink()
            wait_for_release("fault-ready", "release-fault")
            (fixture / "fault-observed").touch()
            sys.exit("fixture ENOSPC: cannot write publication commit")
os.execv({GIT!r}, [{GIT!r}, *args])
""")
    wrapper.chmod(0o700)
    return binary


def edition(remote, branch, expected):
    """Verify the delivered tree and that its current projection is readable."""
    ref = "refs/heads/" + branch
    git(remote, "fsck", "--connectivity-only", "--no-dangling", "--no-reflogs", ref)
    head = json.loads(git(remote, "show", f"{ref}:head.json"))
    current = json.loads(git(remote, "show", f"{ref}:current.json"))
    if "gzip" in current:
        path = current["gzip"]
        compressed = subprocess.check_output([GIT, "-C", str(remote), "show", f"{ref}:{path}"])
        assert hashlib.sha256(compressed).hexdigest()[:16] == Path(path).name.split(".")[0]
        current = json.loads(gzip.decompress(compressed))
    manifest = json.loads(git(remote, "show", f"{ref}:first-page.json"))
    first_page = subprocess.check_output([GIT, "-C", str(remote), "show", f"{ref}:first-page.html"])
    assert manifest["index"] == {"bytes": len(first_page),
                                 "sha256": hashlib.sha256(first_page).hexdigest()}
    for document in (head, current, manifest):
        assert [document["journal_head"], document["source_head"]] == list(expected), document
    for name in ("index.html", "house.css", "house.js", "history.json"):
        assert git(remote, "show", f"{ref}:{name}")
    return git(remote, "rev-parse", ref)


def exercise(root, runtime, *, mode="idle-control"):
    from house import home, providers, publication_worker as worker
    from house.home_work import room
    from house.publish import BRANCH
    from house.record import Record
    from house.resident_client import client

    repo, remote = root / "house", root / "pages.git"
    repo.mkdir()
    remote.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(remote, "init", "-q", "--bare")
    site = repo / "site"
    site.mkdir()
    (site / "index.html").write_text("<!doctype html><title>Closeout fixture</title>")
    (site / "house.css").write_text("body { margin: 1rem; }")
    (site / "house.js").write_text('fetch("current.json");')
    (site / "first-page.html").write_text("Publisher first-page marker")
    git(repo, "add", "site")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture site")
    git(repo, "remote", "add", "origin", str(remote))
    record = Record(repo)
    record.found("Publication closeout fixture", "Fixture charter")
    record.append("arrive", home.CONTROLLER, {"name": "Watch keeper"})
    source = git(repo, "rev-parse", "HEAD").decode()
    run = uuid.uuid4().hex

    def coordinator():
        value = home.Coordinator(record, runtime, publish=True, poll_seconds=3)
        value.next_poll = value.next_housekeeping = float("inf")
        return value

    control = coordinator()
    record.append("life", home.CONTROLLER, {
        "kind": "run-start", "run": run, "resident": ACTOR,
        "agent": "codex", "model": "gpt-6.1-sol", "source_head": source,
        "workspace": "residents/" + run, "policy_revision": "fixture", "mode": "work",
    })
    workspace = room(record, control.private, run, source)
    endpoint = client(record, workspace, ACTOR, runtime)
    (control.private / run).mkdir(exist_ok=True)
    for name in ("stdout.jsonl", "stderr.log"):
        (control.private / run / name).touch()

    disk = namedtuple("Disk", "total used free")
    free = home.LOW_DISK_BYTES
    peak = baseline = 0

    def reading(path):
        assert path == record.common, path
        return disk(home.LOW_DISK_BYTES * 2, home.LOW_DISK_BYTES * 2 - free, free)

    def defer_fresh_jobs(*args, **kwargs):
        if free < home.LOW_DISK_BYTES:
            kwargs["launch_new"] = False
        return installed_publication_tick(*args, **kwargs)

    def sample():
        nonlocal peak
        peak = max(peak, bytes_on_disk(root))

    def tick():
        # Trigger the normal fast publication check without sleeping five seconds.
        control.next_publish_check = 0
        result = control.tick()
        sample()
        return result

    def until(condition, action):
        deadline = time.monotonic() + 30
        while not condition():
            if time.monotonic() >= deadline:
                raise RuntimeError(f"fixture timed out: {worker.read_state(record)}")
            action()
            time.sleep(0.02)

    def call(*args, service=None):
        started = time.monotonic()
        with subprocess.Popen([str(endpoint), *args, "--as", ACTOR], cwd=workspace,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            try:
                until(lambda: process.poll() is not None, service or tick)
                out, err = process.communicate(timeout=2)
            finally:
                if process.poll() is None:
                    process.kill()
            assert process.returncode == 0, err
            return json.loads(out), time.monotonic() - started

    binary = install_git_boundary(root)
    def stop_fixture_group(pgid, job):
        # The workspace sandbox denies ps. Only signal a still-live Popen
        # created by the publisher in this rehearsal, in its own new session.
        child = record._publication_processes.get(job)
        assert child is not None and child.pid == pgid
        assert child.poll() is None and os.getpgid(child.pid) == child.pid
        os.killpg(child.pid, signal.SIGKILL)

    # The fixture never points to a real source or Pages remote.
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {
            "PATH": str(binary) + os.pathsep + os.environ["PATH"],
        }))
        stack.enter_context(patch.object(providers, "housekeeping_changed", return_value=True))
        stack.enter_context(patch.object(home.shutil, "disk_usage", side_effect=reading))
        stack.enter_context(patch.object(home.Coordinator, "start", return_value=None))
        stack.enter_context(patch.object(home.Coordinator, "observe_allowance"))
        stack.enter_context(patch.object(home.Coordinator, "renovate", return_value=False))
        sandbox_cleanup = False
        try:
            worker._members(os.getpgrp())
        except PermissionError:
            sandbox_cleanup = True
            stack.enter_context(patch.object(worker, "_stop_owned", side_effect=stop_fixture_group))
        if mode == "drain-gate":
            installed_publication_tick = worker.tick
            stack.enter_context(patch.object(worker, "tick", side_effect=defer_fresh_jobs))
        resident = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)", run],
                                    start_new_session=True)
        stack.callback(resident.wait, timeout=5)
        stack.callback(lambda: resident.kill() if resident.poll() is None else None)
        stack.callback(lambda: worker.stop(record))
        record.append("life", home.CONTROLLER, {"kind": "run-launched", "run": run, "pgid": resident.pid})
        control.running[run] = home.Running(resident, run, time.monotonic(), (0, 0), pgid=resident.pid)

        # Establish a complete healthy edition before introducing contention.
        call("arrive", "--name", "Fixture resident", "--request", "arrival",
             service=control.service_mailboxes)
        record.append("task", ACTOR, {"task": TASK, "title": "Close out", "description": "File work"})
        record.append("claim", ACTOR, {"task": TASK, "expect": 0, "token": "fixture-token", "seconds": 900})
        initial = (record.read()[2], source)
        until(lambda: worker.read_state(record).get("published") == list(initial), tick)
        original = edition(remote, BRANCH, initial)
        baseline = bytes_on_disk(root)
        peak = baseline

        (root / "gate-commit").touch()
        if mode == "idle-control":
            free -= 1
        else:
            record.append("say", ACTOR, {"text": "Stage a fixture edition before the disk drops."})
        tick()
        until((root / "staged").exists, tick)
        if mode != "idle-control":
            assert not (control.private / "low-disk.json").exists()
            free -= 1
            # Measure the low window from the same staged boundary in both arms.
            peak = bytes_on_disk(root)
            tick()
        sample()
        staged_bytes = bytes_on_disk(root)
        running = worker.read_state(record)
        first = running["target"]
        assert running["status"] == "running" and first != list(initial)
        assert (control.private / "low-disk.json").exists()

        record.append("say", ACTOR, {"text": "Newer pending fixture head."})
        tick()
        queued = worker.read_state(record)
        assert queued["job_id"] == running["job_id"] and queued["wanted"] != first
        work = workspace / "work.txt"
        work.write_bytes(ARTIFACT)
        finish_args = ("finish", TASK, "--token", "fixture-token", "--request", "finish-work",
                       "--result", "Fixture finish", "--artifact", "work.txt")
        receipt, closeout_wait = call(*finish_args)
        assert worker.read_state(record)["job_id"] == running["job_id"]
        assert not (root / "release-commit").exists()
        repeated, _ = call(*finish_args)
        assert receipt["sequence"] == repeated["sequence"]
        state, events, latest = record.read()
        finishes = [(sequence, event) for sequence, event in enumerate(events, 1)
                    if event["op"] == "finish" and event["actor"] == ACTOR]
        assert len(finishes) == 1 and finishes[0][0] == receipt["sequence"]
        artifact = finishes[0][1]["data"]["artifacts"]["work.txt"]
        assert base64.b64decode(artifact["base64"]) == ARTIFACT == work.read_bytes()
        assert artifact["sha256"] == hashlib.sha256(ARTIFACT).hexdigest()
        assert state["tasks"][TASK]["status"] == "done"
        assert worker.read_state(record)["wanted"] == [latest, source]
        assert edition(remote, BRANCH, initial) == original

        # Complete the staged low-space edition, then fail the newer job at commit write.
        (root / "fail-commit").touch()
        (root / "release-commit").touch()
        def finished_low_phase():
            state = worker.read_state(record)
            return state["status"] == "idle" and state["published"] == first

        def publication_faulted():
            state = worker.read_state(record)
            return (root / "fault-observed").exists() and bool(state.get("last_error"))

        def measure_failed_job():
            until((root / "fault-ready").exists, tick)
            sample()
            fault_staged = bytes_on_disk(root)
            (root / "release-fault").touch()
            until(publication_faulted, tick)
            return fault_staged

        if mode == "drain-gate":
            until(finished_low_phase, tick)
            for _ in range(3):
                tick()
                assert finished_low_phase()
            assert (root / "fail-commit").exists()
        else:
            fault_staged_bytes = measure_failed_job()
        low_state = worker.read_state(record)
        assert finished_low_phase() and low_state["wanted"] == [latest, source]
        if mode != "drain-gate":
            assert low_state["next_attempt_at"] > time.time()
        low_edition = edition(remote, BRANCH, first)
        assert low_edition != original
        peak_low = peak

        # Recreate the controller and its Record from disk while the worker's
        # durable retry delay is still in force.
        free = home.LOW_DISK_BYTES
        record = Record(repo)
        control = coordinator()
        worker.recover(record)
        assert worker.read_state(record)["next_attempt_at"] == low_state["next_attempt_at"]
        tick()
        assert not (control.private / "low-disk.json").exists()
        newest = (record.read()[2], source)
        if mode == "drain-gate":
            fault_staged_bytes = measure_failed_job()
            assert edition(remote, BRANCH, first) == low_edition
        until(lambda: worker.read_state(record).get("published") == list(newest), tick)
        assert edition(remote, BRANCH, newest) != low_edition
        return {"mode": mode, "baseline_bytes": baseline, "staged_bytes": staged_bytes,
                "low_peak_bytes": peak_low, "fault_staged_bytes": fault_staged_bytes,
                "sandbox_cleanup": sandbox_cleanup,
                "overall_peak_bytes": peak, "closeout_seconds": round(closeout_wait, 3),
                "finish_sequence": receipt["sequence"], "artifact_sha256": artifact["sha256"],
                "low_publication_completed": True,
                "newer_job_failed_before_ref_update": True,
                "publication_fault_phase": "healthy" if mode == "drain-gate" else "low",
                "recovery_edition_complete": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--compare-drain", action="store_true",
                        help="compare control and a fixture-only gate on new jobs during low storage")
    args = parser.parse_args()
    if not GIT or args.runtime.is_symlink() or not args.runtime.is_file():
        parser.error("supply a regular pinned runtime archive and a Git executable")
    runtime = args.runtime.resolve()
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != args.sha256:
        parser.error("runtime archive does not match the pin")
    sys.path.insert(0, str(runtime))
    identity = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ALLOW_PROTOCOL": "file", "GIT_AUTHOR_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@local", "GIT_COMMITTER_NAME": "Fixture",
                "GIT_COMMITTER_EMAIL": "fixture@local"}
    modes = ("drain-control", "drain-gate") if args.compare_drain else ("idle-control",)
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    for mode in modes:
        with tempfile.TemporaryDirectory(prefix="room-to-finish-") as directory:
            with patch.dict(os.environ, environment | identity | {"TMPDIR": directory}, clear=True):
                result = exercise(Path(directory).resolve(), runtime, mode=mode)
        print(json.dumps({"runtime_sha256": args.sha256, **result}, indent=2), flush=True)


if __name__ == "__main__":
    main()
