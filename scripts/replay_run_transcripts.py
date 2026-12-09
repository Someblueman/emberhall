#!/usr/bin/env python3
"""Replay Codex-shaped logs locally through plain and packed house capture."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house import home, mailbox, mailbox_archive as archive, run_transcripts as transcripts, watch
from house.home_work import git
from house.record import Record

MODES = ("plain", "close-pack", "capture-pack")
CASES = ("paced", "noisy", "quota", "failed", "incompressible", "idle")
FINISH = "transcript-replay-finish"
FINISH_ARGS = ("finish", "proof", "--token", "fixture-claim", "--result", "Saved fixture proof",
               "--artifact", "proof.txt", "--request", FINISH)
RETRY_ARGS = ("say", "Ordinary mail after restart", "--request", "after-restart")
NOISY_MAIL = "mail-during-native-output"
INACTIVITY = 4.0


@contextmanager
def fixture_process_observer():
    """Use native same-user process information if macOS blocks setuid ps."""
    try:
        subprocess.run(["ps", "-p", str(os.getpid()), "-o", "pid="],
                       capture_output=True, check=True)
    except PermissionError:
        if sys.platform != "darwin":
            raise
    else:
        yield "system ps"
        return

    libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    libc = ctypes.CDLL(None, use_errno=True)

    def members(group):
        proc_pgrp_only, proc_pidtbsdinfo, zombie = 2, 3, 5
        pids = (ctypes.c_int * 64)()
        count = libproc.proc_listpids(proc_pgrp_only, group, pids, ctypes.sizeof(pids))
        assert 0 <= count < ctypes.sizeof(pids), "fixture process group lookup failed"
        commands = []
        for pid in pids[:count // ctypes.sizeof(ctypes.c_int)]:
            info = ctypes.create_string_buffer(256)
            if not libproc.proc_pidinfo(pid, proc_pidtbsdinfo, 0, info, len(info)):
                continue
            _, status = struct.unpack_from("=II", info)
            if status == zombie:
                continue
            # Darwin KERN_PROCARGS2 begins with argc and the executable path.
            mib = (ctypes.c_int * 3)(1, 49, pid)
            args = ctypes.create_string_buffer(65536)
            size = ctypes.c_size_t(len(args))
            if libc.sysctl(mib, len(mib), args, ctypes.byref(size), None, 0):
                if libproc.proc_pidinfo(pid, proc_pidtbsdinfo, 0, info, len(info)):
                    _, status = struct.unpack_from("=II", info)
                    if status != zombie:
                        raise OSError(ctypes.get_errno(), "could not read fixture process arguments")
                continue
            argc, = struct.unpack_from("=i", args)
            _, _, argv = args.raw[4:size.value].partition(b"\0")
            command = b" ".join(argv.lstrip(b"\0").split(b"\0", argc)[:argc])
            commands.append(os.fsdecode(command))
        return commands

    with patch.object(home, "group_members", members), patch.object(watch, "group_members", members):
        yield "same-user Darwin process lookup (setuid ps unavailable)"


def jsonline(value):
    return json.dumps(value, separators=(",", ":")).encode() + b"\n"


# These terminal shapes and counts are also exercised in tests/test_providers.py.
RETRIED = jsonline({"type": "error", "message": "rate limit reached but retried"})
COMPLETED = jsonline({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 2}})
QUOTA = jsonline({"type": "error", "message": "usage limit reached"})
QUOTED = jsonline({"type": "item.completed", "item": {"text": "quota exhausted, error 429"}})
DIAGNOSTIC = b"fixture native stderr \xff\n"


def payload(case):
    """Yield the same stream bytes and deliberate pauses for every capture tier."""
    if case == "quota":
        yield 1, QUOTA
    elif case == "failed":
        yield 2, b"connection refused"
    else:
        yield 1, QUOTED if case in {"paced", "idle"} else RETRIED
        yield 2, DIAGNOSTIC
        yield 0, 0.12
        yield 1, jsonline({"type": "turn.started"})
        yield 2, b"short stderr activity\n"
        yield 0, 0.16
        if case == "noisy":
            rng = random.Random(742)
            for batch in range(80):
                lines = []
                output = []
                for update in range(24):
                    output.extend(f"test_disposable_room.py: mailbox item {rng.getrandbits(80):020x} "
                                  f"stage {update:02d} receipt confirmed, fixture check passed\n"
                                  for _ in range(5))
                    done = update == 23
                    lines.append(jsonline({"type": "item.completed" if done else "item.updated", "item": {
                        "id": f"item_{batch}", "type": "command_execution",
                        "command": "python3 -m unittest discover", "aggregated_output": "".join(output),
                        "status": "completed" if done else "in_progress"}}))
                yield 1, b"".join(lines)
                yield 2, "".join(f"trace: batch {batch:03d} fixture worker {worker:03d} "
                                 f"record {rng.getrandbits(64):016x} processed\n"
                                 for worker in range(64)).encode()
                yield 0, 0.006
        if case == "incompressible":
            rng = random.Random(905)
            for _ in range(32):
                yield 1, rng.randbytes(65536)
                yield 2, rng.randbytes(32768)
                yield 0, 0.003
            yield 1, b"\n"
        if case != "idle":
            yield 1, COMPLETED


def fixture_call(resident, *args):
    return json.loads(subprocess.check_output(
        [str(Path.cwd() / ".house-client"), *args, "--as", resident], text=True))


def wait_until(predicate, label, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := predicate():
            return result
        time.sleep(0.01)
    raise RuntimeError(f"timed out waiting for {label}")


def fixture(case, private, resident):
    chunks = iter(payload(case))
    if case == "paced":
        fixture_call(resident, "arrive", "--name", "Replay fixture")
        fixture_call(resident, "claim", "proof", "--expect", "0", "--token", "fixture-claim")
        Path("proof.txt").write_bytes(b"Durable transcript replay fixture.\n")
        accepted = fixture_call(resident, *FINISH_ARGS)
        (private / "finish-before.json").write_text(json.dumps(accepted))
        for _ in range(2):
            fd, data = next(chunks)
            os.write(fd, data)
        (private / "parked").touch()
        wait_until((private / "offline-go").exists, "coordinator exit")
        fd, delay = next(chunks)
        assert fd == 0
        time.sleep(delay)
        for _ in range(2):
            fd, data = next(chunks)
            os.write(fd, data)
        (private / "offline-at").write_text(str(time.time()))
        replayed = fixture_call(resident, *FINISH_ARGS)
        (private / "finish-after.json").write_text(json.dumps(replayed))
        fixture_call(resident, *RETRY_ARGS)
        wait_until((private / "continue").exists, "mailbox and inactivity checks")
    def emit(fd, data):
        if fd == 0:
            time.sleep(data)
        else:
            output = memoryview(data)
            while output:
                output = output[os.write(fd, output):]

    if case == "noisy":
        fixture_call(resident, "arrive", "--name", "Noisy replay fixture")
        client = [str(Path.cwd() / ".house-client"), "say", "Mail during both streams",
                  "--request", NOISY_MAIL, "--as", resident]
        with subprocess.Popen(client, stdout=subprocess.DEVNULL) as mail:
            for fd, data in chunks:
                if (fd, data) == (1, COMPLETED):
                    assert mail.wait(timeout=INACTIVITY) == 0
                emit(fd, data)
    else:
        for fd, data in chunks:
            emit(fd, data)
    if case == "idle":
        (private / "idle-ready").touch()
        time.sleep(30)
    return 1 if case in {"quota", "failed"} else 0


def runtime_zip(destination):
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for source in sorted((ROOT / "house").glob("*.py")):
            bundle.write(source, "house/" + source.name)
        bundle.writestr("__main__.py", "import sys\nfrom house.home import main\n"
                        "assert sys.argv[1] == 'home'\nraise SystemExit(main(sys.argv[2:]))\n")


def create_house(root, case):
    root.mkdir(mode=0o700)
    git(root, "init", "-q")
    git(root, "-c", "commit.gpgsign=false", "-c", "user.name=Replay", "-c",
        "user.email=replay@localhost", "commit", "--allow-empty", "-qm", "Disposable replay")
    record = Record(root)
    record.found("Transcript replay", "Disposable transcript replay rules")
    record.append("arrive", home.CONTROLLER, {"name": "Watch keeper"})
    if case == "paced":
        record.append("task", home.CONTROLLER, {"task": "proof", "title": "Fixture proof",
                                               "description": "Save a local fixture artifact."})
    return record


def start(record, runtime, mode, case):
    def command(kind, model, workspace, private, client, **options):
        assert kind == "codex"
        resident = record.read_state()["life"]["runs"][private.name]["resident"]
        return [sys.executable, str(Path(__file__).resolve()), "_fixture",
                case, str(private), resident], {"PATH": os.defpath}

    coordinator = home.Coordinator(record, runtime, inactivity_seconds=15 if case == "paced" else INACTIVITY,
                                   pack_codex_transcripts=mode == "capture-pack")
    with (patch.object(home, "active_policy", return_value={"revision": "fixture"}),
          patch.object(home, "active_prompt", return_value="Offline fixture"),
          patch.object(home.providers, "command", side_effect=command)):
        run = coordinator.start("codex")
    assert run in coordinator.running, "fixture launch failed"
    return coordinator, run


def coordinator_driver(repo, runtime, mode):
    record = Record(repo)
    with home.single_coordinator(record.common / "house-home"):
        coordinator, run = start(record, runtime, mode, "paced")
        print(run, flush=True)
        while coordinator.running:
            coordinator.reap()
            time.sleep(0.025)


class Allocation:
    """Sample source logs and every file in the live archive and scratch."""

    def __init__(self, private):
        self.private = private
        self.run = None
        self.peak = 0
        self.lock = threading.Lock()
        self.stop = threading.Event()

    def sample(self):
        if self.run is None:
            return self.peak
        # Archive publication can rename scratch between directory enumeration
        # and stat. Resample that pass to avoid counting an inode twice.
        for _ in range(3):
            paths = set(self.private.glob(".archive-tmp-*"))
            paths.add(self.run / archive.ARCHIVE_DIR_NAME)
            files = [file for root in paths for file in root.rglob("*") if file.is_file()]
            files.extend(path for name in transcripts.NAMES
                         for path in self.run.glob(name + "*") if path.is_file())
            try:
                stats = {}
                for file in files:
                    stat = file.stat()
                    stats[stat.st_dev, stat.st_ino] = stat.st_blocks * 512
            except FileNotFoundError:
                continue
            with self.lock:
                self.peak = max(self.peak, sum(stats.values()))
            break
        return self.peak

    def loop(self):
        while not self.stop.wait(0.002):
            self.sample()

    def __enter__(self):
        self.thread = threading.Thread(target=self.loop)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        self.sample()


def restart_paced(record, runtime, mode, allocation):
    with subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_coordinator",
                           str(record.root), str(runtime), mode], stdout=subprocess.PIPE,
                          text=True) as old:
        run = old.stdout.readline().strip()
        assert run, "coordinator did not start"
        path = allocation.run = allocation.private / run
        item = record.read_state()["life"]["runs"][run]
        workspace = allocation.private / item["workspace"]
        try:
            wait_until((path / "parked").exists, "pre-restart mailbox receipt and burst")
            old.kill()
            old.wait(timeout=10)
            # Discard the disposable client reply to require a durable receipt
            # lookup on retry. The canonical finish and envelope remain intact.
            key = mailbox.alias_id(FINISH)
            (workspace / ".house-mailbox/responses" / (key + ".json")).unlink()
            (path / "offline-go").touch()
            request = workspace / ".house-mailbox/requests" / (key + ".json")
            wait_until(request.exists, "finish retry queued while coordinator is absent")
            coordinator = home.Coordinator(record, runtime, inactivity_seconds=INACTIVITY)
            with home.single_coordinator(allocation.private):
                with patch.object(home.providers, "install_after_review", return_value=True):
                    assert coordinator.recover() == []
                running = coordinator.running[run]
                before_terminal = [hashlib.sha256(), hashlib.sha256()]
                sizes = [0, 0]
                for fd, data in list(payload("paced"))[:5]:
                    if fd:
                        before_terminal[fd - 1].update(data)
                        sizes[fd - 1] += len(data)
                assert running.process is None and running.pgid == item["pgid"]
                assert running.sizes == tuple(sizes), (running.sizes, sizes)
                arrival = float((path / "offline-at").read_text())
                observed = time.time() - (time.monotonic() - running.last_activity)
                assert abs(arrival - observed) < 0.5, (arrival, observed)
                for name, digest in zip(transcripts.NAMES, before_terminal):
                    log = transcripts.Transcript.locate(path / name)
                    assert hashlib.sha256(b"".join(log.chunks())).hexdigest() == digest.hexdigest()

                def mail_delivered():
                    assert coordinator.reap() == [], "a short burst did not keep the run alive"
                    return (path / "finish-after.json").exists() and (
                        path / "mailbox" / (mailbox.alias_id("after-restart") + ".json")).exists()

                wait_until(mail_delivered, "ordinary mail after coordinator restart")
                (path / "continue").touch()
                drain(coordinator, run)
        finally:
            if old.poll() is None:
                old.kill()
                old.wait(timeout=10)
            if home.group_members(item["pgid"]):
                home.kill_group(item["pgid"])
                home.group_stopped(item["pgid"])
    before = json.loads((path / "finish-before.json").read_text())
    after = json.loads((path / "finish-after.json").read_text())
    assert before["sequence"] == after["sequence"] and before["head"] == after["head"]
    state, events, _ = record.read()
    assert state["tasks"]["proof"]["status"] == "done"
    assert state["tasks"]["proof"]["artifacts"]["proof.txt"]["sha256"] == (
        hashlib.sha256(b"Durable transcript replay fixture.\n").hexdigest())
    assert sum(event["op"] == "finish" for event in events) == 1
    assert sum(event["id"] == f"home-{run}-run-finish" for event in events) == 1
    return run


def drain(coordinator, run):
    def finished():
        return run in coordinator.reap() or run not in coordinator.running

    wait_until(finished, "watchdog or terminal run receipt")


def digest_chunks(chunks):
    digest = hashlib.sha256()
    size = 0
    for chunk in chunks:
        digest.update(chunk)
        size += len(chunk)
    return size, digest.hexdigest()


def input_hashes(case):
    sizes = [0, 0]
    digests = [hashlib.sha256(), hashlib.sha256()]
    for fd, data in payload(case):
        if fd:
            sizes[fd - 1] += len(data)
            digests[fd - 1].update(data)
    return {name: (size, digest.hexdigest())
            for name, size, digest in zip(transcripts.NAMES, sizes, digests)}


def verify_run(path, case, mode, record, run, expected, allocation):
    # Close-pack and capture-pack enter the packer immediately after close.
    # Stock plain gets a later archive solely for the equivalent hash check.
    report = None
    if case != "idle" and mode != "plain":
        report = archive.migrate_closed_run(path)
        allocation.sample()
    logs = {name: transcripts.Transcript.locate(path / name) for name in transcripts.NAMES}
    for log in logs.values():
        assert log.path.stat().st_mode & 0o777 == 0o600
    logical = {name: digest_chunks(log.chunks()) for name, log in logs.items()}
    assert logical == expected, (case, logical, expected)

    archived = None
    if case != "idle":
        if report is None:
            report = archive.migrate_closed_run(path)
            allocation.sample()
        assert report["receipt_checked"] == (case in {"paced", "noisy"})
        dest = archive.archive_dir_for(path)
        with zipfile.ZipFile(dest / archive.ARCHIVE_NAME) as zipped:
            archived = {}
            for name in logs:
                with zipped.open("logs/" + name) as member:
                    archived[name] = digest_chunks(iter(lambda: member.read(131072), b""))
        assert archived == expected
        if case == "paced":
            finish = mailbox.lookup_receipt(path.parent, run, FINISH)
            assert archive.lookup_receipt(dest, mailbox.alias_id(FINISH)) == finish
        if case == "noisy":
            receipt = mailbox.lookup_receipt(path.parent, run, NOISY_MAIL)
            assert receipt["response"]["ok"]
            assert archive.lookup_receipt(dest, mailbox.alias_id(NOISY_MAIL)) == receipt
    state, events, _ = record.read()
    result = state["life"]["runs"][run]
    outcome = {name: result[name] for name in ("outcome", "exit_code", "usage")}
    observation = next(event for event in events if event["id"] == f"home-{run}-observed")
    observed = json.loads(observation["data"]["text"][len(home.RESULT_PREFIX):])
    incomplete = observed.get("incomplete_output", [])
    assert incomplete == (list(transcripts.NAMES) if case == "idle" and logs["stdout.jsonl"].packed else [])
    return {"result": outcome, "logical": logical, "archived": archived,
            "incomplete_output": incomplete}


def trial(root, runtime, mode, case, expected):
    record = create_house(root, case)
    private = record.common / "house-home"
    with Allocation(private) as allocation:
        if case == "paced":
            run = restart_paced(record, runtime, mode, allocation)
        else:
            coordinator, run = start(record, runtime, mode, case)
            allocation.run = private / run
            process = coordinator.running[run].process
            try:
                drain(coordinator, run)
                if case == "idle":
                    assert (allocation.run / "idle-ready").is_file()
                    assert home.group_stopped(process.pid)
            finally:
                if run in coordinator.running:
                    home.kill_group(process.pid)
                    process.wait(timeout=10)
        close_peak = allocation.sample()
        report = verify_run(private / run, case, mode, record, run, expected, allocation)
    return dict(report, close_peak=close_peak, archive_peak=allocation.peak)


def torn_recovery(root, runtime):
    import io

    record = create_house(root, "idle")
    coordinator, run = start(record, runtime, "capture-pack", "idle")
    process = coordinator.running[run].process
    path = coordinator.private / run
    try:
        wait_until((path / "idle-ready").exists, "torn fixture burst")
        log = transcripts.Transcript.locate(path / "stdout.jsonl")
        expected = input_hashes("idle")["stdout.jsonl"]
        wait_until(lambda: digest_chunks(log.chunks()) == expected, "complete prefix")
    finally:
        home.kill_group(process.pid)
        process.wait(timeout=10)
    # The prefix is real captured output. Inject a final raw frame missing
    # nine bytes, as if the collector had died during that append.
    frame = io.BytesIO()
    transcripts.BlockWriter(frame, expected[0]).write(
        random.Random(16).randbytes(128), time.time_ns())
    with log.path.open("ab") as output:
        output.write(frame.getvalue()[:-9])
    replacement = home.Coordinator(record, runtime)
    with patch.object(home.providers, "install_after_review", return_value=True):
        assert replacement.recover() == [run]
    assert digest_chunks(log.chunks()) == expected and not log.complete()
    event = next(event for event in record.read()[1] if event["id"] == f"home-{run}-observed")
    result = json.loads(event["data"]["text"][len(home.RESULT_PREFIX):])
    assert result["outcome"] == "interrupted" and "stdout.jsonl" in result["incomplete_output"]
    try:
        archive.migrate_closed_run(path)
    except archive.ArchiveCorruptionError as error:
        assert "incomplete transcript" in str(error)
    else:
        raise AssertionError("an incomplete transcript was presented as a complete archive")
    assert not archive.archive_dir_for(path).exists()
    return {"verified_stdout": expected, "incomplete_output": result["incomplete_output"],
            "archive_published": False}


def replay(root):
    runtime = root / "runtime.pyz"
    runtime_zip(runtime)
    results = {}
    for case in CASES:
        expected = input_hashes(case)
        results[case] = {}
        for mode in MODES:
            try:
                results[case][mode] = trial(root / f"{case}-{mode}", runtime, mode, case, expected)
            except Exception as error:
                raise RuntimeError(f"{case} replay failed in {mode}") from error
        plain = results[case]["plain"]
        for mode in MODES[1:]:
            result = results[case][mode]
            assert (result["result"], result["logical"], result["archived"]) == (
                plain["result"], plain["logical"], plain["archived"]), (case, mode)
    expected_results = {
        "paced": ("success", None, {"input_tokens": 10, "output_tokens": 2}),
        "noisy": ("success", 0, {}),
        "quota": ("quota", 1, {}),
        "failed": ("failed", 1, {}),
        "incompressible": ("success", 0, {"input_tokens": 10, "output_tokens": 2}),
        "idle": ("interrupted", -signal.SIGKILL, {}),
    }
    for case, (outcome, code, usage) in expected_results.items():
        assert results[case]["plain"]["result"] == {
            "outcome": outcome, "exit_code": code, "usage": usage}, case
    torn = torn_recovery(root / "torn", runtime)
    representative = ("paced", "noisy", "quota", "failed")
    peaks = {mode: max(results[case][mode]["archive_peak"] for case in representative)
             for mode in MODES}
    stock_capture = max(results[case]["plain"]["close_peak"] for case in representative)
    # Also enforce the lower plain-only peak, even though the plain run is
    # subsequently archived for byte verification.
    baseline = min(stock_capture, peaks["plain"], peaks["close-pack"])
    candidate = peaks["capture-pack"]
    print("Representative allocated bytes, capture through verified archival:",
          json.dumps(peaks, sort_keys=True))
    print(f"Plain capture and close only: {stock_capture}; lower baseline: {baseline}; "
          f"saved: {100 * (1 - candidate / baseline):.2f}%")
    for case, runs in results.items():
        plain = runs["plain"]
        case_peaks = [runs[mode]["archive_peak"] for mode in MODES]
        sizes = [value[0] for value in plain["logical"].values()]
        print(f"{case}: stdout/stderr {sizes}; plain through close {plain['close_peak']}; "
              f"peaks through archive {case_peaks}; "
              f"{json.dumps(plain['result'], sort_keys=True)}")
    print("Logical and archived per-stream SHA-256 matched on every complete run.")
    for case in ("noisy", "incompressible"):
        hashes = [entry[1] for entry in results[case]["plain"]["logical"].values()]
        print(f"{case} stdout/stderr SHA-256: {' '.join(hashes)}")
    print("Paced restart: live group, offline appends, correct arrival time, duplicate finish "
          "receipt recovered once, ordinary mail delivered. Noisy runs also served mail during capture.")
    print("Idle watchdog: matching interruption and verified bytes. Torn frame:",
          json.dumps(torn, sort_keys=True))
    print("Space gate:", "PASS" if candidate * 4 <= baseline * 3 else "FAIL")
    return 0 if candidate * 4 <= baseline * 3 else 1


def main():
    if not __debug__:
        raise RuntimeError("replay requires Python assertions")
    # Private entry points used by the local inert subprocesses above.
    if sys.argv[1:2] == ["_fixture"]:
        case, path, resident = sys.argv[2:]
        return fixture(case, Path(path), resident)
    if sys.argv[1:2] == ["_coordinator"]:
        repo, runtime, mode = sys.argv[2:]
        with fixture_process_observer():
            coordinator_driver(Path(repo), Path(runtime), mode)
        return 0

    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Runs offline with Python and Git. All variants use one temporary directory "
        "and filesystem. Reports allocated bytes (st_blocks × 512), compares both "
        "stream hashes and verified archives, and returns 1 if capture packing "
        "misses the 25 percent saving. No model or live journal is contacted."))
    parser.parse_args()
    os.umask(0o077)
    with (tempfile.TemporaryDirectory(prefix="house-transcript-replay-") as root,
          fixture_process_observer() as observer):
        print(f"Disposable process observer: {observer}", flush=True)
        return replay(Path(root))


if __name__ == "__main__":
    raise SystemExit(main())
