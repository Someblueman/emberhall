#!/usr/bin/env python3
"""Observe every reader in real disposable action workers.

Cold and warm worker journals are byte-identical copies; the archived worker
main runs under an independent all-Record/apply observer. The coordinator
experiment remains separate, so the coupled gate and fixture ratio are withheld.
Everything here is synthetic local work, never canonical or historical live use.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import signal
import shutil
from functools import wraps
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TOOL_BYTES = Path(__file__).read_bytes()
LIMIT = 8_000_000
AUTHORITY_REFUSAL = "ValueError: this action belongs to another resident"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_profiles():
    profile = _load("runtime_pair_profile", ROOT / "scripts/mailbox_runtime_pair_profile.py")
    builder = _load("cold_archive_builder", ROOT / "scripts/build_cold_archive.py")
    witness = _load("mailbox_worker_witness", ROOT / "scripts/mailbox_worker_witness.py")
    return profile, builder, witness


WORKER_BOOT = """import hashlib,importlib.util,json,os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
profile_path=Path(os.environ['HOUSE_FIXTURE_PROFILE'])
if hashlib.sha256(profile_path.read_bytes()).hexdigest()!=os.environ['HOUSE_FIXTURE_PROFILE_SHA256']:
 raise ValueError('fixture observer support changed')
spec=importlib.util.spec_from_file_location('fixture_observer',profile_path)
profile=importlib.util.module_from_spec(spec);spec.loader.exec_module(profile)
from house import record as record_module,record_work,mailbox_jobs as jobs
observer=profile.RecordObserver(record_module.Record,record_work).start()
observer.begin_tick()
apply_calls=0
original_apply=record_module.apply_event
def counted_apply(*args,**kwargs):
 global apply_calls
 apply_calls+=1
 return original_apply(*args,**kwargs)
record_module.apply_event=counted_apply
retained=[]
if os.environ.get('HOUSE_FIXTURE_EXTRA_READER')=='1':
 original_execute=jobs.execute
 def extra_reader(primary,*args,**kwargs):
  other=record_module.Record(primary.root);retained.append(other);other.read()
  return original_execute(primary,*args,**kwargs)
 jobs.execute=extra_reader
code=None
try:
 code=jobs.main(sys.argv[2:])
finally:
 observation=observer.finish_tick();observer.stop()
 observation.update(independent_apply_calls=apply_calls,process_complete=code==0,
  scope='all-record-instances-in-process',pid=os.getpid())
 Path(os.environ['HOUSE_FIXTURE_OBSERVATION']).write_text(json.dumps(observation,allow_nan=False))
raise SystemExit(code)
"""


def fixture_environment():
    return load_profiles()[0].fixture_environment()


def isolated_git_environment(function):
    @wraps(function)
    def run(*args, **kwargs):
        from unittest.mock import patch
        with patch.dict(os.environ, fixture_environment(), clear=True):
            return function(*args, **kwargs)
    return run


def worker_environment(root, *, extra_reader=False):
    support = root / 'observer-support.py'
    raw = (ROOT / 'scripts/mailbox_runtime_pair_profile.py').read_bytes()
    with support.open('xb') as stream:
        stream.write(raw)
    return fixture_environment() | {
        'HOUSE_FIXTURE_PROFILE': str(support.resolve()),
        'HOUSE_FIXTURE_PROFILE_SHA256': sha(raw),
        'HOUSE_FIXTURE_OBSERVATION': str((root / 'all-readers.json').resolve()),
        'HOUSE_FIXTURE_EXTRA_READER': '1' if extra_reader else '0'}


def wait_worker(process, timeout=60):
    try:
        return process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate(timeout=5)
        raise


def git(*args, cwd=ROOT):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True,
                          capture_output=True, text=True, env=fixture_environment()).stdout.strip()


def build_fixture_archives(work: Path, cold_rev: str, modern_rev: str):
    """Package labelled synthetic archives; fixture-only envelopes, never canonical.

    The cold archive reuses the accepted hybrid builder. The warm archive
    packages the modern revision tree with the same envelope shape. Both
    carry canonical_installation False.
    """
    _, builder, _ = load_profiles()
    from unittest.mock import patch
    cold_archive = work / "runtime-cold.pyz"
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        with patch.dict(os.environ, fixture_environment(), clear=True):
            manifest = builder.build_cold(cold_rev, modern_rev, cold_archive)
    finally:
        os.chdir(cwd)
    cold_event = cold_archive.with_suffix(".json")
    warm_archive = work / "runtime-warm.pyz"
    names = [line for line in git("ls-tree", "-r", "--name-only", modern_rev, "house/").splitlines()
             if line.endswith(".py")]
    require(names, "modern revision has no house modules")
    with warm_archive.open("xb") as stream, zipfile.ZipFile(stream, "w") as bundle:
        for name in names:
            bundle.writestr(name, subprocess.check_output(
                ["git", "-C", str(ROOT), "show", f"{modern_rev}:{name}"], env=fixture_environment()))
    warm_event = warm_archive.with_suffix(".json")
    with zipfile.ZipFile(warm_archive) as bundle:
        mods = {n: sha(bundle.read(n)) for n in bundle.namelist()}
    warm_manifest = {
        "cold_rev": cold_rev, "modern_rev": modern_rev,
        "archive_sha256": sha(warm_archive.read_bytes()), "modules": mods,
        "cold_signature_present": False, "warm_dispatch_present": True,
        "instrumentation_present": True, "runtime_compatibility_verified": False,
        "canonical_installation": False, "dispatch_files": [],
        "fixture_kind": "synthetic warm fixture from modern local source",
    }
    payload = {"fixture_only": True, "events": [{"op": "renovation-install", "sequence": 2,
               "data": {"runtime_sha256": warm_manifest["archive_sha256"],
                        "protected_files": mods, "proposal": "worker-process-fixture-warm"}}]}
    with warm_event.open("x") as stream:
        json.dump(payload, stream)
    return {
        "cold": {"archive": cold_archive, "event": cold_event,
                 "label": "synthetic hybrid cold fixture (pre-warm dispatch + modern instrumentation); not a historical installation",
                 "manifest": manifest},
        "warm": {"archive": warm_archive, "event": warm_event,
                 "label": "synthetic warm fixture (modern local source); not a historical installation",
                 "manifest": warm_manifest},
    }


@isolated_git_environment
def seed_worker_journal(root: Path, run: str, resident: str, events: int) -> dict:
    """Create an identical disposable journal; returns seed identity only."""
    from unittest.mock import patch
    from house.life import CONTROLLER
    from house.record import Record
    repo = root / "repo"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True, env=fixture_environment())
    (repo / "source.txt").write_text("Disposable worker fixture\n")
    subprocess.run(["git", "-C", str(repo), "add", "source.txt"], check=True, capture_output=True, env=fixture_environment())
    env = dict(fixture_environment(), GIT_AUTHOR_DATE="@1700000000 +0000",
               GIT_COMMITTER_DATE="@1700000000 +0000")
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false",
                    "-c", "user.name=Fixture", "-c", "user.email=fixture@local",
                    "commit", "-qm", "Fixture"], env=env, check=True, capture_output=True)
    record = Record(repo)
    with patch("time.time", return_value=1700000000.):
        record.found("Disposable worker fixture", "Synthetic fixture rules")
        record.append("arrive", CONTROLLER, {"name": "Fixture controller"})
        record.append("life", CONTROLLER, dict(kind="run-start", run=run, resident=resident,
            agent="codex", model="gpt-6.1-sol", source_head=git("rev-parse", "HEAD", cwd=repo),
            workspace="residents/" + run, policy_revision="synthetic-fixture", mode="work"))
        record.append("life", CONTROLLER, dict(kind="run-launched", run=run, pgid=12345))
        record.append("arrive", resident, {"name": "Fixture worker"})
        for index in range(events):
            record.append("say", resident, {"text": "Synthetic history " + str(index)})
    state, history, head = record.read()
    # Keep the legacy semantic digest for diagnostics. Pairing now uses the
    # exact event digest and copies the frozen journal, including ids and house_id.
    semantic = [{"op": e["op"], "actor": e["actor"],
                 "data": {k: v for k, v in e["data"].items() if k != "house_id"}}
                for e in history]
    return {"sequence": state["sequence"], "journal_head": head,
            "events_sha256": sha(json.dumps(semantic, sort_keys=True,
                           separators=(",", ":")).encode()),
            "event_count": len(history),
            "exact_events_sha256": sha(json.dumps(history, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())}


@isolated_git_environment
def run_real_worker(base: Path, side: str, archive: Path, run: str, resident: str,
                    events: int, witness_module, *, extra_reader=False, template=None):
    """Enqueue on a fresh journal, then observe the original archived worker main.

    Returns lifetime, independent apply match, and the reused witness verdict.
    A missing or failed worker stays unavailable, never zero.
    """
    from house import mailbox_jobs
    from house.record import Record

    root = base / side
    root.mkdir(exist_ok=True)
    if template is None:
        seed = seed_worker_journal(root, run, resident, events)
    else:
        shutil.copytree(template / 'repo', root / 'repo')
        seed = json.loads((template / 'seed.json').read_text())
    repo = root / "repo"
    record = Record(repo)
    _, copied_events, copied_head = record.read()
    copied_hash = sha(json.dumps(copied_events, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    require(copied_hash == seed['exact_events_sha256'] and copied_head == seed['journal_head']
            and len(copied_events) == seed['event_count'], 'worker seed copy differs from frozen template')
    record._mailbox_runtime = archive
    (record.common / "house-home").mkdir(parents=True, exist_ok=True)
    argv = ["council", "--as", resident, "status"]
    request_key = "a" * 64
    requestid = "mailbox-" + run + "-" + request_key
    job = mailbox_jobs.enqueue(record, run, argv, requestid)
    path = record.common / "house-home" / "jobs" / job
    item = mailbox_jobs.read(path / "job.json")
    expected_at_launch = len(record.read()[1])

    reader, writer = os.pipe()
    started_wall = time.monotonic()
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", WORKER_BOOT, str(archive),
         "--repo", str(repo), "--job", job, "--gate", str(reader)],
        pass_fds=(reader,), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True, env=worker_environment(root, extra_reader=extra_reader))
    try:
        item.update(status="running", pgid=process.pid, started_at=time.time())
        mailbox_jobs.write(path / "job.json", item)
        os.write(writer, b"go")
    finally:
        os.close(reader)
        os.close(writer)
    stdout, stderr = wait_worker(process)
    duration = time.monotonic() - started_wall
    lifetime = {"pid": process.pid, "started_at": item["started_at"],
                "duration_seconds": duration, "exit_code": process.returncode,
                "job": job, "side": side}
    require(process.returncode == 0, "worker subprocess failed: " + stderr.decode()[-800:])

    result = mailbox_jobs.read(path / "result.json")
    mailbox_jobs.complete(record, item, result)
    observation = mailbox_jobs.worker_work(record, job)
    if observation is None:
        return {"seed": seed, "lifetime": lifetime, "result_ok": bool(result.get("ok")),
                "worker_record_work": None, "all_readers": None, "independent_apply_match": None,
                "witness": None,
                "status": "unavailable: real worker observation missing or invalid"}
    counts = observation["record_work"]
    all_readers = json.loads((root / 'all-readers.json').read_text())
    profile, _, _ = load_profiles()
    match = (valid_worker_counts(all_readers, counts, profile)
             and type(all_readers.get("pid")) is int and all_readers["pid"] == process.pid)
    if result.get('ok') is not True:
        return dict(seed=seed, lifetime=lifetime, result_ok=False, worker_record_work=counts,
                    all_readers=all_readers, independent_apply_match=match,
                    expected_replay_at_launch=expected_at_launch, witness=None,
                    status='refused: real worker action failed')

    request = {"version": 1, "id": request_key, "argv": argv}
    response = {"id": request_key,
                "sha256": hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest(),
                "ok": True, "result": result["result"]}
    data = {"version": 1, "run": run, "attempts": [
        {"request": request, "response": response,
         "job": mailbox_jobs.read(path / "job.json"), "result": result,
         "observation": observation}]}
    verdict = witness_module.analyze(data, item["runtime_sha256"])
    return {"seed": seed, "lifetime": lifetime, "result_ok": bool(result["ok"]),
            "worker_record_work": counts, "all_readers": all_readers,
            "result_sha256": sha(profile.canonical(result)),
            "expected_replay_at_launch": expected_at_launch,
            "independent_apply_match": bool(match),
            "witness": {"observed": verdict["observed"], "unavailable": verdict["unavailable"],
                        "all_zero": verdict["all_selected_workers_observed_zero_apply"]},
            "status": "observed" if verdict["observed"] == 1 else "unavailable"}


@isolated_git_environment
def run_impersonation_worker(base: Path, side: str, archive: Path, run: str, resident: str):
    """A worker must refuse work for another resident; refusal is not a count."""
    from house import mailbox_jobs
    from house.record import Record

    root = base / (side + "-impersonation")
    root.mkdir(exist_ok=True)
    seed = seed_worker_journal(root, run, resident, 2)
    repo = root / "repo"
    record = Record(repo)
    record._mailbox_runtime = archive
    (record.common / "house-home").mkdir(parents=True, exist_ok=True)
    argv = ["council", "--as", "intruder", "status"]
    requestid = "mailbox-" + run + "-" + ("c" * 64)
    job = mailbox_jobs.enqueue(record, run, argv, requestid)
    path = record.common / "house-home" / "jobs" / job
    item = mailbox_jobs.read(path / "job.json")
    reader, writer = os.pipe()
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", WORKER_BOOT, str(archive),
         "--repo", str(repo), "--job", job, "--gate", str(reader)],
        pass_fds=(reader,), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True, env=worker_environment(root))
    try:
        item.update(status="running", pgid=process.pid, started_at=time.time())
        mailbox_jobs.write(path / "job.json", item)
        os.write(writer, b"go")
    finally:
        os.close(reader)
        os.close(writer)
    wait_worker(process)
    result = mailbox_jobs.read(path / "result.json")
    mailbox_jobs.complete(record, item, result)
    primary = mailbox_jobs.worker_work(record, job)
    return {"pid": process.pid, "worker_record_work": primary['record_work'] if primary else None,
            "exit_code": process.returncode, "result_ok": result.get("ok"),
            "error": result.get("error"),
            "refused": result == {"ok": False, "error": AUTHORITY_REFUSAL},
            "journal_unchanged": record.read()[2] == seed["journal_head"],
            "all_readers": json.loads((root / "all-readers.json").read_text())}


def valid_worker_counts(observed, primary, profile=None):
    if profile is None:
        profile, _, _ = load_profiles()
    if not isinstance(observed, dict) or observed.get('scope') != 'all-record-instances-in-process':
        return False
    total = observed.get('work')
    control = dict(all_record_work=total, coordinator_record_work=primary,
        all_record_instances=observed.get('instances'), new_tick_record_instances=observed.get('new_instances'),
        all_record_observer_faults=observed.get('faults'),
        all_record_observer_agrees=True,
        independently_counted_tick_applies=observed.get('independent_apply_calls'))
    return observed.get('process_complete') is True and profile.all_reader_control(control)


def verified_authority_refusal(probe):
    observation = probe.get('all_readers')
    pid = probe.get('pid')
    return (probe.get('refused') is True
            and probe.get('result_ok') is False
            and probe.get('error') == AUTHORITY_REFUSAL
            and probe.get('journal_unchanged') is True
            and type(probe.get('exit_code')) is int and probe['exit_code'] == 0
            and type(pid) is int and pid > 0
            # The official sidecar covers successful actions only.
            and probe.get('worker_record_work') is None
            and isinstance(observation, dict)
            and valid_worker_counts(observation, observation.get('work'))
            and type(observation.get('pid')) is int and observation['pid'] == pid
            and observation['work']['append_apply_attempts'] == 0)


def combine(coordinator: dict, workers: dict) -> dict:
    cold, warm = workers["cold"], workers["warm"]
    for side in ("cold", "warm"):
        require(workers[side]["seed"]["events_sha256"] is not None, "missing seed identity")
    matched = (workers["cold"]["seed"].get("exact_events_sha256") is not None
               and workers["cold"]["seed"].get("exact_events_sha256") == workers["warm"]["seed"].get("exact_events_sha256")
               and workers["cold"]["seed"]["events_sha256"] == workers["warm"]["seed"]["events_sha256"]
               and workers["cold"]["seed"]["event_count"] == workers["warm"]["seed"]["event_count"]
               and coordinator["matched_executable_workload"] is True)
    if not matched:
        raise ValueError("worker fixtures do not share identical seeded history; refusing comparison")
    sides_observed = all(workers[s].get("status") == "observed"
                         and workers[s].get('result_ok') is True
                         and workers[s].get('independent_apply_match') is True
                         and type(workers[s]['lifetime']['pid']) is int
                         and workers[s]['lifetime']['pid'] > 0
                         and workers[s].get('all_readers', {}).get('pid') == workers[s]['lifetime']['pid']
                         and load_profiles()[0].valid_work(workers[s].get('worker_record_work'))
                         and valid_worker_counts(workers[s].get('all_readers'), workers[s].get('worker_record_work'))
                         for s in ("cold", "warm"))
    authority_ok = all(verified_authority_refusal(workers['impersonation'][s])
                       for s in ('cold', 'warm'))
    outputs_match = (isinstance(cold.get('result_sha256'), str)
                     and cold.get('result_sha256') == warm.get('result_sha256')
                     and cold['lifetime']['job'] == warm['lifetime']['job'])
    controls = (sides_observed and authority_ok and outputs_match and coordinator["controls_pass"] is True
                and coordinator["phase_deadline_pass"] is True)
    ratio = coordinator.get("baseline_over_current") if controls else None
    if ratio is not None and not load_profiles()[0].valid_timing(ratio):
        ratio, controls = None, False
    return {
        "version": 1,
        "kind": "partial disposable worker lab; coordinator and workers measured separately",
        "fixture_labels": dict(workers["labels"]),
        "coordinator": {
            "matched_executable_workload": coordinator["matched_executable_workload"],
            "controls_pass": coordinator["controls_pass"],
            "phase_deadline_pass": coordinator["phase_deadline_pass"],
            "warm_tick_all_readers_zero_apply": coordinator["warm_tick_all_readers_zero_apply"],
            "median_response_seconds": coordinator["median_response_seconds"],
        },
        "worker_seeds_matched": True,
        "worker_seed_exact_sha256": cold["seed"]["exact_events_sha256"],
        "worker_results_matched": outputs_match,
        "workers": {
            side: {"lifetime": workers[side]["lifetime"],
                   "worker_record_work": workers[side]["worker_record_work"],
                   "all_readers": workers[side].get("all_readers"),
                   "result_sha256": workers[side].get("result_sha256"),
                   "expected_replay_at_launch": workers[side].get("expected_replay_at_launch"),
                   "independent_apply_match": workers[side].get("independent_apply_match"),
                   "witness": workers[side].get("witness"),
                   "status": workers[side]["status"]}
            for side in ("cold", "warm")},
        "impersonation": workers["impersonation"],
        "controls_pass": False,
        "fixture_ratio": None,
        "separate_coordinator_fixture_ratio": ratio,
        "component_controls_pass": bool(controls),
        "coupled_window_pass": False,
        "coupled_window_refusal": "Workers are still measured after coordinator trials; no shared complete process window.",
        "whole_system_zero_replay": None,
        "historical_speed_ratio": None, "milestone_acceptance": False,
        "live_acceptance": False,
        "limits": ("Coordinator pair reuses the accepted runtime pair profiler: matched histories, "
                   "cursor, requests and background schedule; long-job and failed-publication windows; "
                   "phase deadlines; authority refusal. Workers execute the archived main under an observation wrapper on "
                   "byte-identical copies of one seeded worker journal template. Every retained worker Record is observed "
                   "with an independent apply-event hook; journal length is diagnostic only. Coordinator and worker "
                   "Record lifetimes are separate and never summed. The worker all-reader observer and independent apply hook are separate from the primary sidecar. This is still two sequential experiments, not a coupled window. Separate coordinator ratios cannot prove "
                   "historical live speed. No canonical execution, installation, or authority change."),
    }


def run_fixture(work: Path, *, events=10, pairs=2, rounds=2000, rooms=2,
                cold_rev="35ad0bb6", modern_rev="HEAD"):
    profile, builder, witness_module = load_profiles()
    require(fresh_path(work), "use a fresh fixture work directory")
    work.mkdir(parents=True, exist_ok=True)
    archives = build_fixture_archives(work, cold_rev, modern_rev)
    coordinator = profile.profile(archives["cold"]["archive"], archives["cold"]["event"],
                                  archives["warm"]["archive"], archives["warm"]["event"],
                                  events=events, pairs=pairs, rounds=rounds, rooms=rooms)
    run = "f" * 32
    resident = "fixture-worker-resident"
    template = work / 'worker-template'; template.mkdir()
    seed = seed_worker_journal(template, run, resident, max(2, events // 2))
    (template / 'seed.json').write_text(json.dumps(seed, allow_nan=False))
    workers = {"labels": {"cold": archives["cold"]["label"], "warm": archives["warm"]["label"]}}
    for side in ("cold", "warm"):
        workers[side] = run_real_worker(work, side, archives[side]["archive"], run, resident,
                                        max(2, events // 2), witness_module, template=template)
    workers["impersonation"] = {
        side: run_impersonation_worker(work, side, archives[side]["archive"], run, resident)
        for side in ("cold", "warm")}
    with (work / 'coordinator-component.json').open('x') as stream:
        json.dump(coordinator, stream, sort_keys=True, allow_nan=False)
    report = combine(coordinator, workers)
    report['coordinator_component_sha256'] = sha(profile.canonical(coordinator))
    report['coordinator_component_capture'] = 'coordinator-component.json (temporary fixture work directory only)'
    report['predecessor'] = dict(finish=70368,
        tool_sha256='a11d4fe69b6dc6bce3ad2f2af4228c541a1baf4ea91e0e1fb7af7e31eb74914b',
        trial_sha256='8a451ddb56b9e03a5cb99969ee09ffb1e682cf1b61beb19292314ef434731442')
    report["tool_sha256"] = sha(TOOL_BYTES)
    report['source_revisions'] = {name: git('rev-parse', revision + '^{commit}')
                                  for name, revision in (('cold', cold_rev), ('modern', modern_rev))}
    report['observer_support_sha256'] = sha((ROOT / 'scripts/mailbox_runtime_pair_profile.py').read_bytes())
    report["workload"] = {"events": events, "pairs": pairs, "rounds": rounds, "rooms": rooms}
    report["fixture_archives"] = {
        side: {"archive_sha256": archives[side]["manifest"]["archive_sha256"],
               "canonical_installation": False,
               "module_manifest_sha256": sha(profile.canonical(archives[side]["manifest"]["modules"]))} for side in ("cold", "warm")}
    return report


def fresh_path(path: Path) -> bool:
    return not path.exists() and not path.is_symlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=None,
                        help="fresh temp work dir; default: mkdtemp under /tmp")
    parser.add_argument("--events", type=int, default=10)
    parser.add_argument("--pairs", type=int, default=2)
    parser.add_argument("--rounds", type=int, default=2000)
    parser.add_argument("--rooms", type=int, default=2)
    parser.add_argument("--cold-rev", default="35ad0bb6")
    parser.add_argument("--modern-rev", default="HEAD")
    args = parser.parse_args()
    try:
        require(fresh_path(args.output), "use a fresh output path")
        work = args.work or Path(tempfile.mkdtemp(prefix="house-worker-fixture-")) / "fixture"
        report = run_fixture(work, events=args.events, pairs=args.pairs, rounds=args.rounds,
                             rooms=args.rooms, cold_rev=args.cold_rev, modern_rev=args.modern_rev)
        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(json.dumps({k: report[k] for k in ("controls_pass", "fixture_ratio",
                                                 "whole_system_zero_replay", "live_acceptance")}))
        return 0 if report["controls_pass"] else 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(2, "worker fixture: " + str(error) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
