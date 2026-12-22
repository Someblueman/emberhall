#!/usr/bin/env python3
"""Measure prompt and finish on a disposable real-Git journal without running a model."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import checks, course, home, home_work
from house.files import artifact
from house.governance import canonical
from house.home import Coordinator
from house.life import CONTROLLER
from house.record import REF, Record

CLOCK = 1_795_000_000
RUN = "benchmark-run"
RESIDENT = "benchmark-resident"
HELP = "benchmark-help"


def digest(value) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def fixture(root: Path, event_count: int):
    repo = root / "house"
    subprocess.run(["git", "init", "-q", "--object-format=sha1", str(repo)], check=True)
    record = Record(repo, checkpoint_dir=None)
    tree = record.git("mktree", data=b"").decode().strip()
    identity = {
        "GIT_AUTHOR_NAME": "Benchmark", "GIT_COMMITTER_NAME": "Benchmark",
        "GIT_AUTHOR_EMAIL": "benchmark@local", "GIT_COMMITTER_EMAIL": "benchmark@local",
        "GIT_AUTHOR_DATE": f"{CLOCK} +0000", "GIT_COMMITTER_DATE": f"{CLOCK} +0000",
    }
    base = subprocess.check_output(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", "commit-tree", tree, "-m", "Fixture"],
        env={**os.environ, **identity}, text=True,
    ).strip()
    record.git("update-ref", "HEAD", base)
    record.found("Replay benchmark", "Disposable measurement fixture")
    record.append("arrive", CONTROLLER, {"name": "Clock"}, "benchmark-clock")
    record.append("arrive", "author", {"name": "Author"}, "benchmark-author")
    for lesson in range(12):
        key = f"lesson-{lesson}"
        record.append("learn", "author", {
            "lesson": key, "key": key, "claim": f"Fixture observation {lesson}",
            "evidence": "Fixture journal",
        }, key)

    # Seed packed Git history in one process. A fresh Record below verifies and
    # applies every commit before the timed operations.
    first = record.read_state()["sequence"] + 1
    stream = bytearray()
    for sequence in range(first, event_count + 1):
        raw = canonical({
            "op": "say", "id": f"history-{sequence}", "at": CLOCK, "actor": "author",
            "data": {"text": f"Historical message {sequence} for the disposable coordinator."},
        })
        stream.extend(f"commit {REF}\ncommitter Benchmark <benchmark@local> {CLOCK} +0000\n"
                      "data 7\nhistory\n".encode())
        if sequence == first:
            stream.extend(f"from {record.ref(REF)}\n".encode())
        stream.extend(f"M 100644 inline event.json\ndata {len(raw)}\n".encode())
        stream.extend(raw)
        stream.extend(b"\n\n")
    if stream:
        record.git("fast-import", "--quiet", data=bytes(stream))
    runtime = root / "inert-runtime.pyz"
    runtime.touch()
    record = Record(repo, checkpoint_dir=None)
    coordinator = Coordinator(record, runtime)
    record.append("life", "author", {
        "kind": "help", "request": HELP, "reason": "Complete fixture work and hand off",
    }, HELP)
    coordinator.life("run-start", RUN, resident=RESIDENT, agent="codex", model="gpt-6.1-sol",
                     source_head=base, workspace=f"residents/{RUN}", policy_revision="fixture",
                     mode="work", help_request=HELP)
    (coordinator.private / RUN).mkdir()
    workspace = home_work.room(record, coordinator.private, RUN, base)
    return coordinator, workspace


def complete_work(coordinator: Coordinator, workspace: Path) -> None:
    record = coordinator.record
    coordinator.life("run-launched", RUN, pgid=2)  # Recorded only. No child is started or signalled.
    record.append("arrive", RESIDENT, {"name": "Worker"}, "benchmark-worker")
    record.append("task", RESIDENT, {
        "task": "work", "title": "Fixture contribution", "description": "Write a proof file",
    }, "benchmark-task")
    record.append("claim", RESIDENT, {
        "task": "work", "expect": 0, "token": "benchmark", "seconds": 60,
    }, "benchmark-claim")
    (workspace / "proof.txt").write_text("Durable fixture output\n", encoding="utf-8")
    record.append("finish", RESIDENT, {
        "task": "work", "token": "benchmark", "result": "Built",
        "artifacts": {"proof.txt": artifact(workspace, "proof.txt")},
    }, "benchmark-complete")
    record.append("sleep", RESIDENT, {
        "through": record.read_state()["sequence"], "note": "Fixture handoff",
    }, "benchmark-sleep")


def measure(root: Path, event_count: int) -> dict:
    with patch("time.time", lambda: CLOCK):
        coordinator, workspace = fixture(root, event_count)
        record = coordinator.record
        state = record.read_state()
        calls = 0
        read = Record.read
        full_replay_sizes = []
        outputs = {}
        finished_reports = home_work.finished_reports
        finished_titles = home_work.finished_titles

        def counted_read(reader):
            nonlocal calls
            calls += 1
            return read(reader)

        def retained_events():
            events = record._replay["events"]
            return None if events is None else len(events)

        def observed_reports(*args, **kwargs):
            outputs["reports"] = finished_reports(*args, **kwargs)
            return outputs["reports"]

        def observed_titles(*args, **kwargs):
            outputs["titles"] = finished_titles(*args, **kwargs)
            return outputs["titles"]

        # Give the disposable house fixed wake prose and exercise live lesson rendering
        # without changing durable policy. Capture the actual finish helper outputs.
        with (patch.object(Record, "read", counted_read),
              patch.object(checks, "enabled", lambda _: True),
              patch.object(course, "enabled", lambda _: True),
              patch.object(home, "active_prompt", lambda _: "Disposable benchmark wake policy.\n"),
              patch.object(home_work, "finished_reports", observed_reports),
              patch.object(home_work, "finished_titles", observed_titles)):
            tracemalloc.start()
            try:
                started = time.perf_counter()
                prompt = coordinator.prompt(state, RUN, RESIDENT, workspace, workspace / ".house-client",
                                            state["life"]["requests"][HELP])
                prompt_time = time.perf_counter() - started
                full_replay_sizes.append(retained_events())
                prompt_calls = calls
                _, prompt_peak = tracemalloc.get_traced_memory()

                complete_work(coordinator, workspace)
                tracemalloc.reset_peak()
                started = time.perf_counter()
                coordinator.finish(RUN, {"outcome": "success", "exit_code": 0,
                                         "usage": {}, "elapsed_seconds": 1})
                finish_time = time.perf_counter() - started
                full_replay_sizes.append(retained_events())
                _, finish_peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

        final = record.read_state()
        item = final["life"]["runs"][RUN]
        contribution = json.loads((coordinator.private / RUN / "contribution.json").read_text())
        title = home_work.git(workspace, "log", "-1", "--format=%s")
        reports = outputs["reports"]
        titles = outputs["titles"]
        help_outcome = final["life"]["requests"][HELP]["status"]
        if (help_outcome != "resolved" or contribution["paths"] != ["proof.txt"]
                or title != home_work.contribution_message(titles) or list(reports) != ["proof.txt"]
                or "Fixture observation" not in prompt):
            raise RuntimeError(f"incomplete fixture outputs: help={help_outcome!r}, "
                               f"paths={contribution['paths']!r}, title={title!r}, "
                               f"reports={list(reports)!r}, titles={titles!r}, "
                               f"lesson_rendered={'Fixture observation' in prompt}")
        return {
            "history_events": event_count,
            "record_read_calls": {"prompt": prompt_calls, "finish": calls - prompt_calls, "total": calls},
            "retained_events": {"after_prompt": full_replay_sizes[0], "after_finish": full_replay_sizes[1]},
            "wall_seconds": {"prompt": prompt_time, "finish": finish_time, "total": prompt_time + finish_time},
            "tracemalloc_peak_bytes": max(prompt_peak, finish_peak),
            "output_sha256": {
                "prompt": digest(prompt.replace(str(root), "<fixture>")),
                "reports": digest(reports), "titles": digest(titles), "help_outcome": digest(help_outcome),
                "contribution_paths": digest(contribution["paths"]), "run_outcome": digest(item["outcome"]),
            },
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=20_000, help="number of events before run admission")
    args = parser.parse_args()
    if args.events < 15:
        parser.error("--events must be at least 15")
    with tempfile.TemporaryDirectory(prefix="coordinator-event-replay-") as directory:
        print(json.dumps(measure(Path(directory).resolve(), args.events), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
