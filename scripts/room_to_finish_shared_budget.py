#!/usr/bin/env python3
"""Compare closeout and publication under a shared logical write budget."""

import argparse
import base64
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from collections import namedtuple
from contextlib import ExitStack
from unittest.mock import patch
import uuid

from room_to_finish_publication_control import ACTOR, GIT, TASK, edition, git, install_git_boundary

CAPACITY = 4096
PUBLICATION_RESERVATION = 3072
ARTIFACT = b"0123456789abcdef" * 128
OLD_TOKEN = "first-fixture-lease"
TOKEN = "current-fixture-lease"
MODES = ("existing", "admission-only", "publication-drain")


class Budget:
    def __init__(self):
        self.staged = 0
        self.peak = 0
        self.denied = {}
        self.finish_charges = {}

    def commit(self, write, record, event, parent, canonical):
        # Rejected leases and history replays never reach this boundary.
        if event["op"] != "finish":
            return write(record, event, parent)
        charge = len(canonical(event))
        self.finish_charges[event["id"]] = charge
        demand = self.staged + charge
        if demand > CAPACITY:
            self.denied[event["id"]] = demand
            raise OSError(errno.ENOSPC, "fixture shared write budget")
        self.peak = max(self.peak, demand)
        return write(record, event, parent)


def initialize(root):
    repo, remote = root / "house", root / "pages.git"
    repo.mkdir()
    remote.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(remote, "init", "-q", "--bare")
    site = repo / "site"
    site.mkdir()
    for name, content in {
        "index.html": "<!doctype html><title>Closeout fixture</title>",
        "house.css": "body { margin: 1rem; }",
        "house.js": 'fetch("current.json");',
        "first-page.html": "Publication fixture",
    }.items():
        (site / name).write_text(content)
    git(repo, "add", "site")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture site")
    git(repo, "remote", "add", "origin", str(remote))
    return repo, remote, git(repo, "rev-parse", "HEAD").decode()


def exercise(root, runtime, mode):
    from house import home, mailbox, providers, publication_worker as worker
    from house.home_work import room
    from house.publish import BRANCH
    from house.record import REF, Record, canonical
    from house.resident_client import client

    repo, remote, source = initialize(root)
    record = Record(repo)
    record.found("Shared write budget fixture", "Fixture charter")
    record.append("arrive", home.CONTROLLER, {"name": "Watch keeper"})
    run = uuid.uuid4().hex
    resident_run = None

    def coordinator():
        value = home.Coordinator(record, runtime, publish=True, poll_seconds=3)
        value.next_poll = value.next_housekeeping = float("inf")
        if resident_run is not None:
            value.running[run] = resident_run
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

    low = False
    disk = namedtuple("Disk", "total used free")
    budget = Budget()
    installed_tick = worker.tick
    installed_commit = Record.commit

    def disk_reading(path):
        assert path == record.common
        floor = home.LOW_DISK_BYTES
        free = floor - int(low and mode != "existing")
        return disk(floor * 2, floor * 2 - free, free)

    def publication_tick(record, **kwargs):
        if low and mode == "publication-drain":
            kwargs["launch_new"] = False
        state = installed_tick(record, **kwargs)
        budget.staged = PUBLICATION_RESERVATION if state["status"] == "running" else 0
        budget.peak = max(budget.peak, budget.staged)
        return state

    def record_commit(record, event, parent):
        return budget.commit(installed_commit, record, event, parent, canonical)

    def tick():
        control.next_publish_check = 0
        control.tick()

    def until(condition, service):
        deadline = time.monotonic() + 25
        while not condition():
            if time.monotonic() >= deadline:
                raise RuntimeError(f"{mode} timed out with publication {worker.read_state(record)['status']}")
            service()
            time.sleep(0.02)

    def call(*args, error=None):
        with subprocess.Popen([str(endpoint), *args, "--as", ACTOR], cwd=workspace,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            try:
                until(lambda: process.poll() is not None, control.service_mailboxes)
                out, err = process.communicate(timeout=2)
            finally:
                if process.poll() is None:
                    process.kill()
        if error is not None:
            assert process.returncode != 0 and error in err, (args, out, err)
            return None
        assert process.returncode == 0, (args, out, err)
        return json.loads(out)

    def request_id(alias):
        return "mailbox-" + run + "-" + mailbox.alias_id(alias)

    def forget_response(alias, *, history_only=False):
        name = mailbox.alias_id(alias) + ".json"
        (workspace / ".house-mailbox" / "responses" / name).unlink()
        if history_only:
            (control.private / run / "mailbox" / name).unlink()

    def finish(alias, token=TOKEN, *, error=None):
        return call("finish", TASK, "--token", token, "--request", alias,
                    "--result", "Fixture finish", "--artifact", "work.txt", error=error)

    def stop_fixture_group(pgid, job):
        child = record._publication_processes[job]
        assert child.pid == pgid and child.poll() is None and os.getpgid(child.pid) == pgid
        os.killpg(pgid, signal.SIGKILL)

    binary = install_git_boundary(root)
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"PATH": str(binary) + os.pathsep + os.environ["PATH"]}))
        stack.enter_context(patch.object(providers, "housekeeping_changed", return_value=True))
        stack.enter_context(patch.object(home.shutil, "disk_usage", side_effect=disk_reading))
        stack.enter_context(patch.object(home.Coordinator, "start", return_value=None))
        stack.enter_context(patch.object(home.Coordinator, "observe_allowance"))
        stack.enter_context(patch.object(home.Coordinator, "renovate", return_value=False))
        stack.enter_context(patch.object(worker, "tick", side_effect=publication_tick))
        stack.enter_context(patch.object(Record, "commit", record_commit))
        try:
            worker._members(os.getpgrp())
        except PermissionError:
            stack.enter_context(patch.object(worker, "_stop_owned", side_effect=stop_fixture_group))
        resident = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)", run],
                                    start_new_session=True)
        stack.callback(resident.wait, timeout=5)
        stack.callback(lambda: resident.kill() if resident.poll() is None else None)
        stack.callback(lambda: worker.stop(record))
        record.append("life", home.CONTROLLER, {"kind": "run-launched", "run": run, "pgid": resident.pid})
        resident_run = home.Running(resident, run, time.monotonic(), (0, 0), pgid=resident.pid)
        control.running[run] = resident_run

        call("arrive", "--name", "Fixture resident", "--request", "arrival")
        record.append("task", ACTOR, {"task": TASK, "title": "Close out", "description": "File work"})
        call("claim", TASK, "--expect", "0", "--token", OLD_TOKEN, "--seconds", "900", "--request", "old")
        call("release", TASK, "--token", OLD_TOKEN, "--note", "Replace the fixture lease",
             "--request", "release-old")
        generation = record.read()[0]["tasks"][TASK]["generation"]
        call("claim", TASK, "--expect", str(generation), "--token", TOKEN, "--seconds", "900",
             "--request", "current")
        initial = (record.ref(REF), source)
        until(lambda: worker.read_state(record).get("published") == list(initial), tick)
        initial_ref = edition(remote, BRANCH, initial)
        (workspace / "work.txt").write_bytes(ARTIFACT)

        low = True
        healthy_peak = budget.peak
        budget.peak = budget.staged
        (root / "gate-commit").touch()
        record.append("say", ACTOR, {"text": "Queue a public edition while the resident files work."})
        tick()
        marker = control.private / "low-disk.json"
        assert marker.exists() == (mode != "existing")
        if mode == "publication-drain":
            for _ in range(3):
                tick()
                state = worker.read_state(record)
                assert state["status"] == "idle" and state["wanted"] != list(initial)
            assert not (root / "staged").exists()
        else:
            until((root / "staged").exists, tick)
            assert budget.staged == PUBLICATION_RESERVATION
        assert edition(remote, BRANCH, initial) == initial_ref

        before = record.ref(REF)
        finish("stale-finish", OLD_TOKEN, error="stale, expired, or foreign task lease")
        assert record.ref(REF) == before
        assert request_id("stale-finish") not in budget.finish_charges
        accepted_alias = "first-finish"
        receipt = None
        if mode == "publication-drain":
            receipt = finish(accepted_alias)
        else:
            finish(accepted_alias, error="fixture shared write budget")
            assert record.ref(REF) == before
            assert request_id(accepted_alias) not in record.read()[0]["receipts"]
            assert budget.denied.keys() == {request_id(accepted_alias)}

        low_peak = budget.peak
        assert edition(remote, BRANCH, initial) == initial_ref
        if mode != "publication-drain":
            # Let the old complete edition advance once, then reopen from disk.
            (root / "release-commit").touch()
            target = worker.read_state(record)["target"]
            until(lambda: worker.read_state(record)["published"] == target, tick)
            assert edition(remote, BRANCH, target) != initial_ref
        record = Record(repo)
        control = coordinator()
        worker.recover(record)
        low = False
        if receipt is None:
            forget_response(accepted_alias)
            finish(accepted_alias, error="fixture shared write budget")
            accepted_alias = "recovery-finish"
            receipt = finish(accepted_alias)
        assert receipt["request"] == request_id(accepted_alias) and not receipt["replayed"]
        assert finish(accepted_alias) == receipt

        # Drop both transport copies, reopen the verified record, and ask again.
        forget_response(accepted_alias, history_only=True)
        record = Record(repo)
        control = coordinator()
        replay = finish(accepted_alias)
        assert replay["replayed"] and replay["sequence"] == receipt["sequence"]
        assert replay["request"] == receipt["request"]
        state, events, _ = record.read()
        finishes = [(i, event) for i, event in enumerate(events, 1) if event["op"] == "finish"]
        assert len(finishes) == 1 and finishes[0][0] == receipt["sequence"]
        artifact = finishes[0][1]["data"]["artifacts"]["work.txt"]
        assert base64.b64decode(artifact["base64"], validate=True) == ARTIFACT
        assert artifact["sha256"] == hashlib.sha256(ARTIFACT).hexdigest()
        assert state["tasks"][TASK]["status"] == "done"

        (root / "release-commit").touch()
        tick()
        newest = (record.ref(REF), source)
        until(lambda: worker.read_state(record).get("published") == list(newest), tick)
        assert not marker.exists() and worker.drained(record)
        assert edition(remote, BRANCH, newest) != initial_ref
        return {
            "mode": mode, "capacity": CAPACITY, "publisher_charge": PUBLICATION_RESERVATION,
            "finish_charge": budget.finish_charges[request_id(accepted_alias)],
            "low_peak": low_peak, "overall_peak": max(healthy_peak, budget.peak),
            "denied_demand": next(iter(budget.denied.values()), None),
            "finish_during_pressure": mode == "publication-drain",
            "stale_lease_fenced": True, "finish_history_replayed": True,
            "recovered_edition_verified": True, "artifact_sha256": artifact["sha256"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    if not GIT or args.runtime.is_symlink() or not args.runtime.is_file():
        parser.error("supply a regular pinned runtime archive and a Git executable")
    runtime = args.runtime.resolve()
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != args.sha256:
        parser.error("runtime archive does not match the pin")
    sys.path.insert(0, str(runtime))
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    identity = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ALLOW_PROTOCOL": "file", "GIT_AUTHOR_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@local", "GIT_COMMITTER_NAME": "Fixture",
                "GIT_COMMITTER_EMAIL": "fixture@local"}
    for mode in MODES:
        with tempfile.TemporaryDirectory(prefix="room-shared-budget-") as directory:
            with patch.dict(os.environ, environment | identity | {"TMPDIR": directory}, clear=True):
                result = exercise(Path(directory).resolve(), runtime, mode)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
