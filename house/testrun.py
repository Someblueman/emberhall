"""Run the house's unittest suite in parallel processes.

``python -m unittest discover -s tests -v`` runs every test one after another
and takes about fifteen minutes. This runner discovers the same tests, splits
them into batches (large classes in smaller pieces, small classes packed
together), runs the batches in separate processes and prints each batch's
verbose output followed by a standard unittest summary, so callers that parse
``Ran N tests`` and ``OK`` keep working. Exit status is 0 only if every batch
passed. Set EMBERHALL_TEST_JOBS to change the number of parallel workers.

The runner also keeps the house honest when a check runs out of time. Each
batch's output is written as soon as that batch finishes, so the retained log
shows the work that completed instead of nothing at all. A batch that is still
running is named while it runs, and a batch that outlives the runner's own
budget is killed, named and reported with the test it was running, so the
house records a decided result rather than a silent timeout. The budget
defaults to the acceptance deadline in house/integrate.py (900 seconds) less
its margin; set EMBERHALL_TEST_BUDGET to change it in seconds.
"""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import unittest

BATCH = 6
# The acceptance deadline in house/integrate.py is 900 seconds. The runner
# keeps its own work inside that budget so the house gets a decision.
BUDGET = 870
# A batch that is still running after this many seconds is named in the log.
SLOW = 300
# How often a slow batch is named again while it keeps running.
HEARTBEAT = 60
# A verbose unittest line: "test_name (module.Class) ... ok".
STARTED = re.compile(r"^(?P<name>\S+) \((?P<where>[^)]+)\)(?P<rest>.*)$")
# Batches now pack several small classes into one process (up to this many
# tests) so startup cost is paid about four times less often. The suite is
# already required to pass under plain discovery, which runs every class in
# one process, so sharing a process between small classes stays within the
# suite's own contract. Every discovered test still runs.
TARGET_BATCH = 12
# The command integration, owner upgrades and renovations run in a candidate:
# its own runner if it has one, otherwise plain discovery. (Historical runtime
# reports keep wake_policy.TEST_ARGS exactly.)
SUITE_BOOT = ("import importlib.util, runpy, sys\n"
              "try:\n    spec = importlib.util.find_spec('house.testrun')\n"
              "except ImportError:\n    spec = None\n"
              "if spec:\n    runpy.run_module('house.testrun', run_name='__main__')\n"
              "sys.argv = ['python -m unittest', *sys.argv[1:]]\n"
              "runpy.run_module('unittest', run_name='__main__')\n")
SUITE_ARGS = ["-c", SUITE_BOOT, "discover", "-s", "tests", "-v"]


def _ids(suite) -> list[str]:
    found = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            found.extend(_ids(item))
        else:
            found.append(item.id())
    return found


def batches(root: Path) -> list[list[str]]:
    loader = unittest.TestLoader()
    suite = loader.discover(str(root / "tests"), top_level_dir=str(root))
    if loader.errors:
        raise SystemExit("test discovery failed:\n" + "\n".join(loader.errors))
    classes: dict[str, list[str]] = {}
    for test_id in _ids(suite):
        classes.setdefault(test_id.rsplit(".", 1)[0], []).append(test_id)
    def size(batch: list[str]) -> int:
        return sum(len(classes.get(name, [name])) for name in batch)

    work = []
    for ids in classes.values():
        if len(ids) <= BATCH:
            # Name the discovered tests, not the class: a module's load_tests
            # may select only some of a class's methods (tests/
            # test_coordinator_baseline_pilot.py keeps one of 41), and naming
            # the class would run them all.
            work.append(list(ids))
        else:
            work.extend(ids[index:index + BATCH] for index in range(0, len(ids), BATCH))
    # Pack the small chunks into batches of about TARGET_BATCH tests. Biggest
    # chunks start alone so the slowest work does not queue behind packed work.
    # EMBERHALL_TEST_PACK changes the packing target (1 runs each chunk alone).
    try:
        target = int(os.environ.get("EMBERHALL_TEST_PACK") or TARGET_BATCH)
    except ValueError:
        target = TARGET_BATCH
    packed: list[list[str]] = []
    bins: list[int] = []
    for chunk in sorted(work, key=size, reverse=True):
        chunk_size = size(chunk)
        for index, filled in enumerate(bins):
            if filled + chunk_size <= target:
                packed[index].extend(chunk)
                bins[index] += chunk_size
                break
        else:
            packed.append(list(chunk))
            bins.append(chunk_size)
    # Bigger batches first so the slowest work does not start last.
    return sorted(packed, key=size, reverse=True)


def seconds(name: str, default: float) -> float:
    """Read a number of seconds from the environment, or keep the default."""
    try:
        value = float(os.environ.get(name) or default)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


class Live:
    """What a batch has printed so far, safe to read while it runs."""

    def __init__(self):
        self.chunks = bytearray()
        self.lock = threading.Lock()
        self.started: float | None = None

    def append(self, data: bytes) -> None:
        with self.lock:
            self.chunks.extend(data)

    def snapshot(self) -> bytes:
        with self.lock:
            return bytes(self.chunks)


def last_started_test(output: bytes) -> str | None:
    """Name the test the output shows as started but not finished."""
    for line in reversed(output.decode("utf-8", errors="replace").split("\n")):
        line = line.strip()
        if not line:
            continue
        match = STARTED.match(line)
        if match:
            if match.group("rest").strip() in ("...", ""):
                return f"{match.group('name')} ({match.group('where')})"
            return None
    return None


def run_batch(root: Path, batch: list[str], deadline: float, live: Live):
    """Run one batch in its own process and keep what it printed."""
    # The child writes unbuffered so the test it is running right now is
    # visible in the log before that test finishes.
    command = [sys.executable, "-u", "-m", "unittest", *batch, "-v"]
    if time.monotonic() >= deadline:
        return None
    process = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    live.started = time.monotonic()

    def reader():
        while True:
            chunk = process.stdout.read1(65536)
            if not chunk:
                break
            live.append(chunk)

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    timed_out = False
    code = 0
    try:
        remaining = max(0.0, deadline - time.monotonic())
        code = process.wait(timeout=remaining)
    except subprocess.TimeoutExpired:
        timed_out = True
        code = 124
        process.kill()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    thread.join(timeout=10)
    output = live.snapshot()
    if timed_out:
        name = last_started_test(output) or "unknown"
        output += (b"\nERROR: batch did not finish before the runner's budget: "
                   + " ".join(batch).encode() + f" (last test: {name})".encode() + b"\n")
    return batch, code, output, timed_out


def main() -> int:
    root = Path.cwd()
    started = time.time()
    out = sys.stdout.buffer
    out.write(b"discovering tests...\n")
    out.flush()
    budget = seconds("EMBERHALL_TEST_BUDGET", BUDGET)
    deadline = time.monotonic() + budget
    if (root / "tests" / "__init__.py").is_file():
        work = batches(root)
    else:
        work = [["discover", "-s", "tests"]]
    out.write(f"prepared {len(work)} test batches\n".encode())
    out.flush()
    slow = seconds("EMBERHALL_TEST_SLOW", SLOW)
    # Use every CPU (capped) so the parallel run is not throttled on machines
    # with more cores; EMBERHALL_TEST_JOBS still overrides.
    jobs = int(os.environ.get("EMBERHALL_TEST_JOBS") or min(16, os.cpu_count() or 2))
    results = []
    worker_count = max(1, jobs)
    queued = []
    next_batch = 0
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        pending = {}
        reported = {}
        while pending or next_batch < len(work):
            while (len(pending) < worker_count and next_batch < len(work)
                   and time.monotonic() < deadline):
                batch = work[next_batch]
                next_batch += 1
                live = Live()
                pending[pool.submit(run_batch, root, batch, deadline, live)] = (batch, live)
            if not pending:
                break
            done, _ = wait(list(pending), timeout=1.0, return_when=FIRST_COMPLETED)
            for future in done:
                batch, live = pending.pop(future)
                reported.pop(future, None)
                result = future.result()
                if result is None:
                    queued.append(batch)
                    continue
                _, code, output, timed_out = result
                out.write(output)
                out.flush()
                results.append((batch, code, output, timed_out))
            now = time.monotonic()
            for future, (batch, live) in pending.items():
                if live.started is None:
                    continue
                elapsed = now - live.started
                if elapsed < slow or now - reported.get(future, 0.0) < HEARTBEAT:
                    continue
                reported[future] = now
                name = last_started_test(live.snapshot()) or "unknown"
                out.write(f"STILL RUNNING after {int(elapsed)}s: "
                          f"{' '.join(batch)} (last test: {name})\n".encode())
                out.flush()
    queued.extend(work[next_batch:])
    for batch in queued:
        out.write(f"NOT STARTED before the runner's budget: {' '.join(batch)}\n".encode())
    total = skipped = failures = errors = 0
    broken = []
    for batch, code, output, timed_out in results:
        ran = re.findall(rb"\nRan ([0-9]+) tests? in ", output)
        if timed_out or not ran:
            broken.append(batch)
            continue
        total += int(ran[-1])
        tail = output[output.rfind(b"\nRan "):]
        counts = {key.decode(): int(value) for key, value in re.findall(rb"(skipped|failures|errors)=([0-9]+)", tail)}
        skipped += counts.get("skipped", 0)
        failures += counts.get("failures", 0)
        errors += counts.get("errors", 0)
        if code != 0 and not counts.get("failures") and not counts.get("errors"):
            broken.append(batch)
    for batch in broken:
        out.write(b"\nERROR: batch did not complete: " + " ".join(batch).encode() + b"\n")
    errors += len(broken) + len(queued)
    for batch, code, output, timed_out in results:
        if timed_out:
            name = last_started_test(output) or "unknown"
            out.write(f"TIMED OUT: {' '.join(batch)} (last test: {name})\n".encode())
    out.write(b"\n" + b"-" * 70 + b"\n")
    out.write(f"Ran {total} tests in {time.time() - started:.3f}s\n\n".encode())
    if failures or errors:
        parts = [f"failures={failures}"] * bool(failures) + [f"errors={errors}"] * bool(errors)
        parts += [f"skipped={skipped}"] * bool(skipped)
        out.write(f"FAILED ({', '.join(parts)})\n".encode())
        return 1
    out.write((f"OK (skipped={skipped})\n" if skipped else "OK\n").encode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
