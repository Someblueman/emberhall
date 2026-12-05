"""Compare disposable fresh workers with one process and Record reused across jobs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUN = "a" * 32
RESIDENT = "fixture-resident"
REFUSAL = "ValueError: action needs its assigned active, awake resident and fixed room"
CASES = (
    ("first", None),
    ("unchanged", None),
    ("advanced", "say"),
    ("asleep", "sleep"),
)


def execute_plan(repo, plan, retain):
    """Child harness. Only the worker's Record constructor is substituted."""
    from house import mailbox_jobs, record as records, record_work

    applied = []
    apply_event = records.apply_event

    def count_apply(state, event, **kwargs):
        applied.append((event["op"], event["id"]))
        return apply_event(state, event, **kwargs)

    retained = records.Record(repo) if retain else None
    setup = records.Record(repo)
    observed = []
    with patch.object(records, "apply_event", count_apply):
        for job, mutation in plan:
            if mutation is not None:
                data = {"text": "Fixture advanced"} if mutation == "say" else {
                    "through": setup.read_state()["sequence"], "note": "Fixture authority removed"}
                with patch("time.time", return_value=1700000001.0):
                    setup.append(mutation, RESIDENT, data, "fixture-" + mutation)
            path = setup.common / "house-home" / "jobs" / job
            item = mailbox_jobs.read(path / "job.json")
            item.update(status="running", pgid=os.getpid(), started_at=time.time())
            mailbox_jobs.write(path / "job.json", item)
            before = record_work.snapshot(retained) if retain else None
            head_before = setup.ref(records.REF)
            apply_before = len(applied)
            started = time.monotonic()
            reader, writer = os.pipe()
            with os.fdopen(writer, "wb") as gate:
                gate.write(b"go")
            # main owns and closes the read descriptor after checking its gate.
            args = ["--repo", str(repo), "--job", job, "--gate", str(reader)]
            if retain:
                def worker_record(worker_repo):
                    if Path(worker_repo) != repo:
                        raise ValueError("worker requested a different repository")
                    return retained

                with patch.object(mailbox_jobs, "Record", worker_record):
                    code = mailbox_jobs.main(args)
                work = record_work.difference(before, record_work.snapshot(retained))
            else:
                code = mailbox_jobs.main(args)
                work = mailbox_jobs.read(path / "record-work.json")["record_work"]
            elapsed = time.monotonic() - started
            if code != 0:
                raise RuntimeError(f"worker entry point exited with {code}")
            observed.append({
                "job": job, "pid": os.getpid(), "reply": mailbox_jobs.read(path / "result.json"),
                "work": work, "independent_applies": len(applied) - apply_before,
                "last_worker_apply": applied[-1] if len(applied) > apply_before else None,
                "head_before": head_before,
                "worker_seconds": elapsed, "head": setup.ref(records.REF),
            })
    return observed


def invoke(archive, repo, plan, retain, env):
    bootstrap = (
        "import importlib.util,json,sys;from pathlib import Path;"
        "sys.path.insert(0,sys.argv[1]);"
        "spec=importlib.util.spec_from_file_location('retained_trial',sys.argv[2]);"
        "trial=importlib.util.module_from_spec(spec);spec.loader.exec_module(trial);"
        "print(json.dumps(trial.execute_plan(Path(sys.argv[3]),json.loads(sys.argv[4]),"
        "sys.argv[5]=='True'),allow_nan=False))"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", bootstrap, str(archive), str(Path(__file__).resolve()),
         str(repo), json.dumps(plan), str(retain)],
        capture_output=True, text=True, timeout=60, env=env,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-2000:])
    return json.loads(result.stdout)


def compare(retained, fresh, initial_events, initial_head):
    expected = {
        "retained": [initial_events, 0, 1, 1],
        "fresh": [initial_events, initial_events, initial_events + 1, initial_events + 2],
    }
    checks = {}
    for kind, rows in (("retained", retained), ("fresh", fresh)):
        checks[kind + "_counts"] = (
            len(rows) == len(CASES)
            and all(row["work"] is not None and row["work"]["read_calls"] > 0
                    and row["work"]["ref_checks"] > 0
                    and row["work"]["append_apply_attempts"] == 0
                    and row["work"]["replay_apply_attempts"] == row["independent_applies"] == count
                    for row, count in zip(rows, expected[kind]))
        )
    checks["distinct_jobs"] = len({row["job"] for row in retained}) == len(CASES)
    checks["process_lifetimes"] = (len({row["pid"] for row in retained}) == 1
                                    and len({row["pid"] for row in fresh}) == len(CASES))
    checks["exact_reply_parity"] = (
        [normalized_reply(row) for row in retained] == [normalized_reply(row) for row in fresh]
    )
    checks["exact_catch_up"] = all(
        row["last_worker_apply"] == [mutation, "fixture-" + mutation]
        for rows in (retained, fresh)
        for row, (_, mutation) in zip(rows, CASES)
        if mutation is not None
    )
    heads = [row["head"] for row in retained]
    checks["matched_history"] = (
        heads == [row["head"] for row in fresh]
        and heads[:2] == [initial_head, initial_head]
        and len(set(heads)) == 3
        and all(row["head_before"] == row["head"] for row in retained + fresh)
    )
    checks["ordinary_jobs_succeeded"] = (
        len(retained) == len(CASES) and all(row["reply"]["ok"] is True for row in retained[:-1])
    )
    checks["revoked_authority_refused"] = (
        len(retained) == len(CASES) and retained[-1]["reply"] == {"ok": False, "error": REFUSAL}
    )
    return checks


def normalized_reply(row):
    return json.dumps(row["reply"], sort_keys=True, separators=(",", ":"), allow_nan=False)


def run_trial(events):
    from scripts.mailbox_worker_process_fixture import fixture_environment, seed_worker_journal
    from house import mailbox_jobs
    from house.record import Record

    env = dict(fixture_environment(), GIT_AUTHOR_DATE="@1700000001 +0000",
               GIT_COMMITTER_DATE="@1700000001 +0000")
    with tempfile.TemporaryDirectory(prefix="house-retained-worker-") as temp:
        root = Path(temp).resolve()
        archive = root / "fixture.pyz"
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted((ROOT / "house").rglob("*.py")):
                bundle.write(path, path.relative_to(ROOT))
        seed = seed_worker_journal(root, RUN, RESIDENT, events)
        repo = root / "repo"
        with patch.dict(os.environ, env, clear=True):
            record = Record(repo)
            record._mailbox_runtime = archive
            (record.common / "house-home").mkdir()
            plan = [
                (mailbox_jobs.enqueue(record, RUN, ["council", "--as", RESIDENT, "status"],
                                      f"mailbox-{RUN}-{hashlib.sha256(name.encode()).hexdigest()}"), mutation)
                for name, mutation in CASES
            ]
        fresh_repo = root / "fresh"
        shutil.copytree(repo, fresh_repo)
        retained = invoke(archive, repo, plan, True, env)
        fresh = [invoke(archive, fresh_repo, [entry], False, env)[0] for entry in plan]
        checks = compare(retained, fresh, seed["event_count"], seed["journal_head"])
        for rows in (retained, fresh):
            for (name, _), row in zip(CASES, rows):
                row["case"] = name
                row["reply_sha256"] = hashlib.sha256(normalized_reply(row).encode()).hexdigest()
                row["reply_error"] = row["reply"].get("error")
                row.pop("reply")
        return {
            "fixture_only": True, "initial_events": seed["event_count"],
            "checks": checks, "retained": retained, "fresh": fresh,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=30, choices=range(101), metavar="0..100")
    args = parser.parse_args()
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    report = run_trial(args.events)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
