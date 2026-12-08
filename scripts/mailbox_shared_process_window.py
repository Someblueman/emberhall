#!/usr/bin/env python3
"""Measure a disposable coordinator and its real action workers in one window."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

if sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

if __package__:
    from . import mailbox_worker_process_fixture as worker
else:
    import mailbox_worker_process_fixture as worker

profile, _, _ = worker.load_profiles()
require = profile.require
TOOL = Path(__file__).resolve()
SUCCESS = "action"
REFUSAL = "worker-refusal"
TICKS = 4

# Keep the production launch, OS gate, job ownership, main and result writing.
# Pause the action at execute entry and exit to match pending work across sides.
RENDEZVOUS = """
original_execute=jobs.execute
def await_marker(name):
 deadline=time.monotonic()+20
 while not Path(name).exists():
  if time.monotonic()>=deadline:
   raise TimeoutError('fixture rendezvous: '+name)
  time.sleep(.001)
def execute(*args,**kwargs):
 Path('entered').write_text(str(time.monotonic_ns()))
 await_marker('execute')
 try:
  return original_execute(*args,**kwargs)
 finally:
  Path('executed').write_text(str(time.monotonic_ns()))
  await_marker('publish-result')
jobs.execute=execute
"""
BOOT = worker.WORKER_BOOT.replace(
    "profile_path=Path", """import time
os.environ['HOUSE_FIXTURE_OBSERVATION']=str(Path.cwd()/'all-readers.json')
window_started=time.monotonic_ns()
profile_path=Path""",
).replace("code=None", RENDEZVOUS + "\ncode=None").replace(
    "scope='all-record-instances-in-process',pid=os.getpid())",
    """scope='all-record-instances-in-process',pid=os.getpid(),
  window=[window_started,time.monotonic_ns()])""",
)


def wait_marker(path, child):
    deadline = time.monotonic() + 20
    while not path.exists():
        require(child.poll() is None and time.monotonic() < deadline,
                f"worker missed rendezvous: {path.name}")
        time.sleep(.001)


def read_optional(path):
    return json.loads(path.read_text()) if path.is_file() else None


def trial(root, token, side, pair):
    root, config = profile.fixture_context(root, token)
    archive = root / f"runtime-{side}.pyz"
    require(profile.sha(archive.read_bytes()) == config["installations"][side]["runtime_sha256"],
            "fixture archive changed")
    require(not any(n == "house" or n.startswith("house.") for n in sys.modules),
            "house modules already imported")
    sys.path.insert(0, str(archive))
    from house import home, mailbox, mailbox_jobs as jobs, record as record_module, record_work

    repo = root / f"shared-{pair}-{side}"
    require(repo.is_dir() and (repo / ".git").is_dir() and not repo.is_symlink()
            and not (repo / ".git").is_symlink(), "invalid trial repository")
    run = profile.run_id(0)
    actor = profile.actor_id(0)
    apply_calls = 0
    original_apply = record_module.apply_event

    def counted_apply(*args, **kwargs):
        nonlocal apply_calls
        apply_calls += 1
        return original_apply(*args, **kwargs)

    with ExitStack() as stack:
        started = time.monotonic_ns()
        observer = profile.RecordObserver(record_module.Record, record_work).start()
        stack.callback(observer.stop)
        observer.begin_tick()
        stack.enter_context(patch.object(record_module, "apply_event", counted_apply))
        record = record_module.Record(repo)
        state, events, initial_head = record.read()
        sequence = state["sequence"]
        coordinator = home.Coordinator(record, archive, publish=True)
        private = coordinator.private
        mailbox_root = private / "residents" / run / ".house-mailbox"
        job_root = private / "jobs"
        coordinator.running[run] = home.Running(
            SimpleNamespace(poll=lambda: None), run, time.monotonic(), (0, 0))
        startup_applies = apply_calls
        stack.enter_context(patch.dict(os.environ, worker.worker_environment(repo)))
        stack.enter_context(patch.object(jobs, "BOOT", BOOT))
        stack.enter_context(patch.object(coordinator, "start", side_effect=AssertionError("resident launch")))

        requests, ticks, children, exited = {}, [], {}, {}
        action_argv = ["council", "--as", actor, "status"]
        refusal_argv = ["council", "--as", "intruder", "status"]

        def job_id(label):
            request = f"mailbox-{run}-{mailbox.alias_id(label)}"
            return profile.sha(request.encode())

        def enqueue(label, argv):
            key = mailbox.alias_id(label)
            with mailbox.directory(mailbox_root, "requests") as directory:
                mailbox.write_json(directory, key + ".json",
                                   dict(version=1, id=key, argv=argv), mailbox.MAX_REQUEST)
            requests[label] = dict(key=key, argv=argv, queued=time.monotonic_ns())

        def read_request(label):
            enqueue(label, ["read", "--as", actor, "--after", str(sequence), "--limit", "1"])

        def stop_children():
            for child in getattr(record, "_mailbox_processes", {}).values():
                worker.wait_worker(child, timeout=30)

        def completed_fixture_group(pid):
            # ps is denied in the resident sandbox. The only groups that can
            # reach this boundary are our own, already waited-for workers.
            require(any(child.pid == pid and child.returncode == 0
                        for child in children.values()), "unexpected worker group lookup")
            try:
                os.killpg(pid, 0)
            except ProcessLookupError:
                return []
            raise ValueError("fixture worker group is still present")

        stack.enter_context(patch.object(jobs, "group_members", completed_fixture_group))
        stack.enter_context(patch.object(jobs, "group_stopped",
                                        lambda pid: not completed_fixture_group(pid)))
        stack.callback(stop_children)
        enqueue(SUCCESS, action_argv)
        for index in range(TICKS):
            def background():
                if index == 0:
                    launch = job_id(SUCCESS)
                    children[SUCCESS] = record._mailbox_processes[launch]
                    wait_marker(job_root / launch / "entered", children[SUCCESS])
                    enqueue("mailbox-refusal", ["say", "--as", "intruder", "Must be refused"])
                if index == 1:
                    (job_root / job_id(SUCCESS) / "execute").touch()
                if index == 2:
                    # Directly exercise the worker's own identity check. Normal
                    # mailbox admission would already refuse the mismatched actor.
                    launch = jobs.enqueue(record, run, refusal_argv,
                                          f"mailbox-{run}-{mailbox.alias_id(REFUSAL)}")
                    require(launch == job_id(REFUSAL), "refusal job identity changed")
                    require(jobs.launch(record, jobs.read(job_root / launch / "job.json"),
                                         job_root / "worker.lock", record._mailbox_processes),
                            "worker refusal control did not launch")
                    children[REFUSAL] = record._mailbox_processes[launch]
                    wait_marker(job_root / launch / "entered", children[REFUSAL])
                    (job_root / launch / "execute").touch()
                read_request(f"during-{index}")
                value = b"shared mailbox background"
                for _ in range(config["rounds"]):
                    value = hashlib.sha256(value).digest()
                active = {1: SUCCESS, 2: REFUSAL}.get(index)
                if active:
                    wait_marker(job_root / job_id(active) / "executed", children[active])
                if active == REFUSAL:
                    # This control entered below mailbox admission. Collect it
                    # before returning to the coordinator, which can poll jobs
                    # again before this tick ends and recheck their identities.
                    path = job_root / job_id(REFUSAL)
                    child = children[REFUSAL]
                    (path / "publish-result").touch()
                    worker.wait_worker(child)
                    exited[REFUSAL] = time.monotonic_ns()
                    completed_fixture_group(child.pid)
                    jobs.complete(record, jobs.read(path / "job.json"), jobs.read(path / "result.json"))
                    record._mailbox_processes.pop(path.name)
                background_hashes.append(value.hex())

            background_hashes = []
            read_request(f"before-{index}")
            pending = sorted(label for label, request in requests.items()
                             if not (mailbox_root / "responses" / (request["key"] + ".json")).exists())
            pending_jobs = sorted((item["id"], item["status"])
                                  for item in map(jobs.read, job_root.glob("*/job.json")))
            tick_start = time.monotonic_ns()
            applies_before_tick = apply_calls
            with patch.object(coordinator, "resolve_completed_help", background), \
                    patch("house.publication_worker.tick"):
                tick_result = coordinator.tick(start=False, poll=False)
            tick_end = time.monotonic_ns()
            ticks.append(dict(window=[tick_start, tick_end], pending=pending,
                              pending_jobs=pending_jobs, background=background_hashes,
                              result=tick_result, applies=apply_calls - applies_before_tick,
                              replies=sorted(
                                  label for label, request in requests.items()
                                  if (mailbox_root / "responses" / (request["key"] + ".json")).exists())))
            if index == 1:
                path = job_root / job_id(SUCCESS)
                (path / "publish-result").touch()
                worker.wait_worker(children[SUCCESS])
                exited[SUCCESS] = time.monotonic_ns()

        rows = {}
        for label, request in requests.items():
            name = request["key"] + ".json"
            response = read_optional(mailbox_root / "responses" / name)
            receipt = read_optional(private / run / "mailbox" / name)
            wait = None
            if (receipt and receipt.get("response") == response
                    and receipt.get("request") == dict(version=1, id=request["key"], argv=request["argv"])
                    and all(profile.valid_timing(receipt.get(key))
                            for key in ("queued_at", "first_seen", "response_ready_at"))
                    and receipt["queued_at"] <= receipt["first_seen"] <= receipt["response_ready_at"]):
                wait = receipt["response_ready_at"] - receipt["queued_at"]
            rows[label] = dict(argv=request["argv"], response=response, wait=wait,
                               queued=request["queued"])
        workers = {}
        for label, child in children.items():
            path = job_root / job_id(label)
            result = read_optional(path / "result.json")
            official = jobs.worker_work(record, path.name)
            workers[label] = dict(pid=child.pid, exit_code=child.returncode,
                                  worker_record_work=official["record_work"] if official else None,
                                  all_readers=read_optional(path / "all-readers.json"), result=result,
                                  entered=int((path / "entered").read_text()),
                                  executed=int((path / "executed").read_text()),
                                  exited=exited[label],
                                  error=(result or {}).get("error"), result_ok=(result or {}).get("ok"),
                                  refused=result == {"ok": False, "error": worker.AUTHORITY_REFUSAL})
        unchanged = record.read()[2] == initial_head
        workers[REFUSAL]["journal_unchanged"] = unchanged
        observation = observer.finish_tick()
        observation.update(scope="all-record-instances-in-process", pid=os.getpid(),
                           independent_apply_calls=apply_calls, process_complete=True,
                           window=[started, time.monotonic_ns()])
    return dict(side=side, pair=pair, pid=os.getpid(), coordinator=observation,
                startup_applies=startup_applies,
                seed=dict(journal_head=initial_head, sequence=sequence,
                          events_sha256=profile.sha(profile.canonical(events))),
                journal_unchanged=unchanged, ticks=ticks, workers=workers, requests=rows)


def valid_window(window):
    return (isinstance(window, list) and len(window) == 2
            and all(type(value) is int and value > 0 for value in window)
            and window[0] < window[1])


def inside(outer, inner):
    return valid_window(outer) and valid_window(inner) and outer[0] <= inner[0] < inner[1] <= outer[1]


def valid_observation(observed, pid, primary):
    return (type(pid) is int and pid > 0 and isinstance(observed, dict)
            and type(observed.get("pid")) is int and observed["pid"] == pid
            and valid_window(observed.get("window"))
            and worker.valid_worker_counts(observed, primary, profile)
            and observed["work"]["append_apply_attempts"] == 0)


def check_trial(row, seed, rounds):
    coordinator = row["coordinator"]
    primary = coordinator.get("work") if isinstance(coordinator, dict) else None
    if not valid_observation(coordinator, row["pid"], primary):
        return "coordinator observation missing or invalid"
    window = coordinator["window"]
    ticks, requests, workers = row["ticks"], row["requests"], row["workers"]
    if row["seed"] != seed or row["journal_unchanged"] is not True:
        return "seed or final journal differs"
    if len(ticks) != TICKS or set(workers) != {SUCCESS, REFUSAL}:
        return "incomplete tick or worker roster"
    measured_parts = [row["startup_applies"], *(tick["applies"] for tick in ticks)]
    if (any(type(value) is not int or value < 0 for value in measured_parts)
            or sum(measured_parts) > coordinator["independent_apply_calls"]):
        return "coordinator applies do not reconcile"
    reads = {f"{phase}-{index}" for phase in ("before", "during") for index in range(TICKS)}
    if set(requests) != reads | {SUCCESS, "mailbox-refusal"}:
        return "incomplete request roster"
    expected = dict(events=[], has_more=False, latest=seed["sequence"], through=seed["sequence"])
    value = b"shared mailbox background"
    for _ in range(rounds):
        value = hashlib.sha256(value).digest()
    previous_end = window[0]
    for index, tick in enumerate(ticks):
        if (not inside(window, tick["window"]) or tick["window"][0] < previous_end
                or tick["background"] != [value.hex()]
                or tick["result"] != dict(started=[], finished=[], active=[profile.run_id(0)])
                or f"during-{index}" not in tick["replies"]
                or f"before-{index}" not in tick["replies"]):
            return "tick failed to complete scheduled work"
        previous_end = tick["window"][1]
        if not (requests[f"before-{index}"]["queued"] <= tick["window"][0] <
                requests[f"during-{index}"]["queued"] < tick["window"][1]):
            return "requests did not arrive at scheduled boundaries"
    for label, row_request in requests.items():
        reply = row_request["response"]
        if not isinstance(reply, dict):
            return "missing response"
        if label == "mailbox-refusal":
            if (reply.get("ok") is not False
                    or reply.get("error") != "ValueError: this mailbox belongs to another resident"):
                return "mailbox identity refusal failed"
            continue
        if reply.get("ok") is not True or not profile.valid_timing(row_request["wait"]):
            return "missing successful response or valid receipt timing"
        if label in reads and reply.get("result") != expected:
            return "read output differs from the frozen journal"
    for label, index in ((SUCCESS, 1), (REFUSAL, 2)):
        child = workers[label]
        observed = child["all_readers"]
        primary = child["worker_record_work"] if label == SUCCESS else (observed or {}).get("work")
        tick_start, tick_end = ticks[index]["window"]
        if (type(child["exit_code"]) is not int or child["exit_code"] != 0
                or not valid_observation(observed, child["pid"], primary)
                or not inside(window, observed["window"])
                or not observed["window"][1] <= child["exited"] <= window[1]
                or not (observed["window"][0] <= child["entered"] <= child["executed"]
                        <= observed["window"][1])
                or not tick_start < child["executed"] < tick_end
                or (label == SUCCESS and not tick_end < observed["window"][1])
                or (label == REFUSAL and not tick_start <= observed["window"][0]
                    < child["exited"] <= tick_end)):
            return "worker observation is incomplete or did not overlap its scheduled tick"
    action = workers[SUCCESS]
    if (not ticks[0]["window"][0] < action["entered"] < ticks[0]["window"][1]
            or SUCCESS not in ticks[0]["pending"] or SUCCESS not in ticks[1]["pending"]
            or SUCCESS in ticks[1]["replies"] or SUCCESS not in ticks[2]["replies"]
            or action["result"] != {"ok": True, "result": requests[SUCCESS]["response"].get("result")}):
        return "action launch, pending work or response did not match the schedule"
    if not worker.verified_authority_refusal(workers[REFUSAL]):
        return "worker identity refusal failed"
    return None


def workload(row):
    return dict(seed=row["seed"], ticks=[
        {key: value for key, value in tick.items() if key not in {"window", "applies"}}
        for tick in row["ticks"]],
        requests={label: (request["argv"], request["response"])
                  for label, request in row["requests"].items()},
        workers={label: child["result"] for label, child in row["workers"].items()})


def summarize(seed, trials, pairs, rounds):
    from statistics import median

    report = dict(comparison=None, faults=[], fixture_only=True)
    indexed = {(row["pair"], row["side"]): row for row in trials}
    keys = {(pair, side) for pair in range(pairs) for side in ("cold", "warm")}
    if set(indexed) != keys or len(trials) != len(keys):
        report["faults"].append("missing, extra or duplicate trial")
        return report
    for key, row in sorted(indexed.items()):
        try:
            fault = row.get("error") or check_trial(row, seed, rounds)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            fault = "missing or malformed trial fields"
        if fault:
            report["faults"].append(f"{key}: {fault}")
    if report["faults"]:
        return report
    workloads = {profile.sha(profile.canonical(workload(row))) for row in trials}
    if len(workloads) != 1:
        report["faults"].append("workload or outputs differ across trials")
        return report

    sides = {}
    for side in ("cold", "warm"):
        rows = [indexed[pair, side] for pair in range(pairs)]
        sides[side] = dict(
            completed_ticks=sum(len(row["ticks"]) for row in rows),
            coordinator_replay_applies=[row["coordinator"]["work"]["replay_apply_attempts"] for row in rows],
            coordinator_startup_applies=[row["startup_applies"] for row in rows],
            coordinator_tick_applies=[[tick["applies"] for tick in row["ticks"]] for row in rows],
            worker_replay_applies={label: [
                row["workers"][label]["all_readers"]["work"]["replay_apply_attempts"] for row in rows]
                for label in (SUCCESS, REFUSAL)},
            inline_wait_median_seconds=median(
                request["wait"] for row in rows for label, request in row["requests"].items()
                if label.startswith(("before-", "during-"))),
            action_wait_median_seconds=median(row["requests"][SUCCESS]["wait"] for row in rows),
            tick_median_seconds=median((tick["window"][1] - tick["window"][0]) / 1e9
                                       for row in rows for tick in row["ticks"]),
            mailbox_identity_refusals=len(rows), worker_identity_refusals=len(rows))
    report["comparison"] = dict(workload_sha256=workloads.pop(), sides=sides)
    return report


@worker.isolated_git_environment
def run_fixture(events, pairs, rounds, cold_rev, modern_rev):
    require(0 <= events <= 500 and 2 <= pairs <= 5 and 1 <= rounds <= 250000,
            "events must be 0–500, pairs 2–5 and rounds 1–250000")
    with tempfile.TemporaryDirectory(prefix="house-runtime-pair-") as temporary:
        root = Path(temporary).resolve()
        archives = worker.build_fixture_archives(root, cold_rev, modern_rev)
        identities = {side: profile.authenticate(item["archive"], item["event"])
                      for side, item in archives.items()}
        token = os.urandom(16).hex()
        (root / "fixture.json").write_text(json.dumps(dict(
            token=token, events=events, rounds=rounds, rooms=1, installations=identities)))
        seed = profile.run_child(Path(profile.__file__), "seed", root, token, "warm")
        trials = []
        for pair in range(pairs):
            for side in (("cold", "warm") if pair % 2 == 0 else ("warm", "cold")):
                shutil.copytree(root / "template", root / f"shared-{pair}-{side}")
                try:
                    child = subprocess.run(
                        [sys.executable, "-I", str(TOOL), "--internal", str(root), token, side, str(pair)],
                        cwd=root, capture_output=True, text=True, timeout=120, check=True)
                    trials.append(json.loads(child.stdout))
                except (subprocess.SubprocessError, ValueError) as error:
                    detail = getattr(error, "stderr", "") or str(error)
                    trials.append(dict(pair=pair, side=side, error=detail.strip().splitlines()[-1]))
        return dict(**summarize(seed, trials, pairs, rounds), seed=seed, trials=trials,
                    events=events, pairs=pairs, rounds=rounds,
                    source_digests={name: profile.sha(path.read_bytes()) for name, path in (
                        ("shared_window", TOOL), ("worker_fixture", Path(worker.__file__)),
                        ("runtime_pair_profile", Path(profile.__file__)))},
                    archives={side: dict(sha256=identity["runtime_sha256"],
                                         canonical_installation=False)
                              for side, identity in identities.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=10)
    parser.add_argument("--pairs", type=int, default=2)
    parser.add_argument("--rounds", type=int, default=2000)
    parser.add_argument("--cold-rev", default="35ad0bb6")
    parser.add_argument("--modern-rev", default="HEAD")
    parser.add_argument("--capture", type=Path, help="write detailed observations to a fresh file")
    parser.add_argument("--internal", nargs=4, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.internal:
        root, token, side, pair = args.internal
        require(side in {"cold", "warm"} and pair in {str(index) for index in range(5)},
                "invalid child trial")
        print(json.dumps(trial(root, token, side, int(pair)), allow_nan=False))
        return 0
    report = run_fixture(args.events, args.pairs, args.rounds, args.cold_rev, args.modern_rev)
    trials = report.pop("trials")
    if args.capture:
        with args.capture.open("x") as stream:
            json.dump(dict(report, trials=trials), stream, sort_keys=True, allow_nan=False)
    print(json.dumps(report, indent=2, allow_nan=False))
    return int(report["comparison"] is None)


if __name__ == "__main__":
    raise SystemExit(main())
