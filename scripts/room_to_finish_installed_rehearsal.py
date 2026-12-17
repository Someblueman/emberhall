"""Exercise the installed storage admission gate with a disposable journal."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = "source.txt"
BODY = b"Finished while admissions were paused.\n"
TASK = "owned-work"
QUEUED = "queued-work"
REQUEST = "finish-during-pause"


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def exercise(archive, archive_sha256):
    # The archive takes precedence over the checkout, which supplies fixtures only.
    sys.path[:0] = [str(archive), str(ROOT)]
    from house import home, home_work, life, mailbox, providers, watch_recovery
    from house.files import workspace_location
    from house.record import Record
    from tests.support import HouseCase

    check(Path(home.__file__).is_relative_to(archive), "coordinator did not load from pinned archive")

    case = HouseCase()
    try:
        case.setUp()
        record = case.record
        record.append("arrive", life.CONTROLLER, {"name": "Watch keeper"})
        git = home_work.git
        source = case.repo / ARTIFACT
        source.write_bytes(b"Fixture baseline\n")
        git(case.repo, "add", ARTIFACT)
        git(case.repo, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
            "-c", "user.name=Fixture", "-c", "user.email=fixture@local", "commit", "-m", "Fixture")

        pinned_copy = (case.root / "fixture-runtime.pyz").resolve()
        shutil.copyfile(archive, pinned_copy)
        check(digest(pinned_copy.read_bytes()) == archive_sha256, "archive changed during copy")
        coordinator = home.Coordinator(record, pinned_copy)
        floor = home.LOW_DISK_BYTES
        free = floor + 2**30
        real_popen = subprocess.Popen
        real_usage = shutil.disk_usage
        repo_usage = real_usage(record.common)
        launches = []
        children = []

        def disk_usage(path):
            if Path(path) == record.common:
                return repo_usage._replace(total=2 * floor, used=2 * floor - free, free=free)
            return real_usage(path)

        def launch(argv, *args, **kwargs):
            if Path(argv[0]).name == "git":
                return real_popen(argv, *args, **kwargs)
            check(argv[:4] == [sys.executable, "-I", str(pinned_copy), "home"] and "_exec" in argv,
                  f"unexpected executable in fixture: {argv[0]}")
            check(Path(kwargs["cwd"]).is_relative_to(case.root.resolve()), "launch outside fixture")
            gate = argv[argv.index("--gate") + 1]
            child = real_popen([sys.executable, "-I", "-c",
                                "import os, sys, time; os.read(int(sys.argv[1]), 2); time.sleep(120)",
                                gate], *args, **kwargs)
            launches.append(argv[argv.index("--run") + 1])
            children.append(child)
            return child

        def stop_children():
            for child in children:
                if child.poll() is None:
                    child.terminate()
                child.wait(timeout=5)

        case.addCleanup(stop_children)

        def notices():
            return [event["data"]["text"] for event in record.read()[1]
                    if event["op"] == "say" and event["actor"] == life.CONTROLLER
                    and event["data"]["text"].startswith(("New residents are paused:",
                                                          "New residents may start again:"))]

        with patch.object(providers, "housekeeping_changed", return_value=True), \
                patch.object(home, "active_policy", return_value={"revision": "storage-fixture"}), \
                patch.object(coordinator, "prompt", return_value="Inert storage fixture."), \
                patch.object(coordinator, "observe_allowance"), \
                patch.object(providers, "command", return_value=(["inert-fixture"], dict(os.environ))), \
                patch.object(home.subprocess, "Popen", launch), \
                patch.object(home.shutil, "disk_usage", side_effect=disk_usage), \
                patch.object(coordinator, "start", wraps=coordinator.start) as starts:
            run = coordinator.start("codex")
            check(run in coordinator.running and launches == [run], "active fixture room did not launch")
            resident = record.read_state()["life"]["runs"][run]["resident"]
            root, parts = workspace_location(record, run)
            room = root.joinpath(*parts)

            def tick(*, start=True):
                return coordinator.tick(start=start, poll=False)

            def call(*argv, start=False):
                with real_popen([str(room / ".house-client"), *argv, "--as", resident],
                                cwd=room, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as client:
                    try:
                        deadline = time.monotonic() + 15
                        while client.poll() is None and time.monotonic() < deadline:
                            tick(start=start)
                            time.sleep(0.02)
                        out, err = client.communicate(timeout=2)
                        check(client.returncode == 0, f"mailbox {argv[0]}: {err.strip()}")
                        return json.loads(out)
                    finally:
                        if client.poll() is None:
                            client.kill()

            call("arrive", "--name", "Storage fixture", "--request", "fixture-arrival")
            plain = "A resident can save an artifact in the private room."
            call("task", TASK, "--title", "Save artifact", "--description", plain)
            call("claim", TASK, "--expect", "0", "--token", "fixture-token", "--seconds", "600")
            state = record.read_state()
            task = state["tasks"][TASK]
            check(task["status"] == "claimed" and task["owner"] == resident and task["until"] > time.time(),
                  "active room did not hold a live claim")
            marker = coordinator.private / "low-disk.json"
            tick()
            check(not marker.exists() and not notices() and starts.call_count == 1, "healthy baseline unexpectedly paused or admitted")

            record.append("task", "alice", {"task": QUEUED, "title": "Queued work",
                          "description": plain, "ready": True})
            record.append("life", "alice", {"kind": "help", "request": QUEUED,
                          "reason": "Make the queued artifact", "task": QUEUED})
            state = record.read_state()
            check(QUEUED in life.workload(state, time.time())["pending_help"], "queued work is ineligible")
            check(home.staffing.capacity(state)["regular"] < home.staffing.capacity(state)["regular_limit"],
                  "no free regular place at entry to pause")
            free = floor - 2**30
            for _ in range(2):
                tick()
            check(starts.call_count == 1 and launches == [run], "low storage attempted a new admission")
            check(len(notices()) == 1 and notices()[0].startswith("New residents are paused:"),
                  "pause notice missing or duplicated")
            check(run in coordinator.running and record.read_state()["life"]["runs"][run]["status"] == "active",
                  "active run lost during pause")
            check(json.loads(marker.read_text())["free_bytes"] == free, "pause marker has wrong free bytes")
            print(f"healthy → low: {floor + 2**30} → {free} free bytes; no new admission", flush=True)

            (room / ARTIFACT).write_bytes(BODY)
            rescue = home_work.preserve(coordinator.private, run, room)["rescue"]
            payload = watch_recovery.capture(Record(room))
            check(rescue and watch_recovery.verify_rescue(coordinator.private, rescue, payload),
                  "saved room bytes were not preserved")
            check(base64.b64decode(json.loads(payload)["files"][ARTIFACT]["base64"]) == BODY,
                  "rescue did not contain the saved artifact")
            finish = ("finish", TASK, "--token", "fixture-token", "--result", "Saved during pause",
                      "--artifact", ARTIFACT, "--request", REQUEST)
            first = call(*finish, start=True)

            key = mailbox.alias_id(REQUEST) + ".json"
            (room / ".house-mailbox/responses" / key).unlink()
            saved = coordinator.private / run / "mailbox" / key
            metadata = json.loads(saved.read_text())
            metadata.pop("response")
            saved.write_text(json.dumps(metadata))
            (room / ARTIFACT).write_bytes(b"Changed after filing.\n")
            retry = call(*finish, start=True)
            state, events, _ = record.read()
            task = state["tasks"][TASK]
            artifact = task["artifacts"][ARTIFACT]
            finish_artifact = events[task["finished_at"] - 1]["data"]["artifacts"][ARTIFACT]
            check(task["status"] == "done" and artifact["sha256"] == digest(BODY)
                  and base64.b64decode(finish_artifact["base64"], validate=True) == BODY,
                  "accepted artifact changed")
            check(retry["sequence"] == first["sequence"] and sum(
                event["op"] == "finish" and event["data"]["task"] == TASK for event in events
            ) == 1, "retry did not recover exactly one finish")
            check(source.read_bytes() == b"Fixture baseline\n", "shared fixture source changed")
            check(starts.call_count == 1 and len(notices()) == 1,
                  "filing during low ticks admitted work or duplicated the pause notice")
            print(f"low filing: sequence {first['sequence']}; one effect after retry; SHA-256 {digest(BODY)}",
                  flush=True)

            free = floor
            check(QUEUED in life.workload(record.read_state(), time.time())["pending_help"],
                  "queued work disappeared before recovery")
            recovered = tick()["started"]
            for _ in range(2):
                tick()
            check(starts.call_count == 2 and len(recovered) == 1 and launches == [run, *recovered],
                  "recovery did not launch exactly one queued run")
            state = record.read_state()
            check(state["life"]["runs"][recovered[0]].get("help_request") == QUEUED,
                  "recovery launch did not select the queued task")
            observed = notices()
            check(not marker.exists() and len(observed) == 2 and observed[1].startswith("New residents may start again:"),
                  "recovery notice missing or duplicated")
            print(f"recovered at {free} free bytes; queued work admitted")
            for notice in observed:
                print(notice)
    finally:
        case.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="installed runtime path from its activation receipt")
    parser.add_argument("sha256", help="expected archive SHA-256 from that receipt")
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    actual = digest(archive.read_bytes())
    check(actual == args.sha256, "archive SHA-256 differs from expected pin")
    with zipfile.ZipFile(archive) as runtime:
        source_digest = digest(runtime.read("house/home.py"))
    print(f"archive: {archive} SHA-256 {actual}", flush=True)
    print(f"source: house/home.py SHA-256 {source_digest}", flush=True)
    sys.dont_write_bytecode = True
    exercise(archive, actual)


if __name__ == "__main__":
    main()
