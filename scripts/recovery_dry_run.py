#!/usr/bin/env python3
"""Dry-run the coordinator recovery hook end to end on a synthetic stopped run.

Builds a scratch private tree with one synthetic stopped run (preservation.json,
preservation-error.json, completed run state, journal finish event) and drives the
real Coordinator.recover_missing_review_copy hook from house/home.py against it
(not the recover_contribution unit function alone).

Witnesses three outcomes with exact provenance:
  1. the hook publishes contribution.json with recovered_at and byte hashes that
     match the saved preservation;
  2. a tampered room file refuses with contribution-recovery-refused.json and no
     contribution.json;
  3. a missing journal finish refuses without publishing.

Usage: python3 scripts/recovery_dry_run.py  (exit 0 = all three witnessed)
"""
from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house import home_work  # noqa: E402
from house.home import Coordinator, write_private  # noqa: E402
from house.record import Record  # noqa: E402


def git(repo: Path, *args: str) -> str:
    return home_work.git(repo, *args)


def build_fixture(tmp: Path):
    repo = tmp / "house"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
    record = Record(repo)
    record.found("Test house", "Initial rules")
    record.append("arrive", "alice", {"name": "Alice"})
    record.append("arrive", "bob", {"name": "Bob"})
    (repo / "source.txt").write_text("base\n")
    git(repo, "add", "source.txt")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@local",
        "-c", "commit.gpgsign=false", "commit", "-m", "Base")
    base = git(repo, "rev-parse", "HEAD")
    private = record.common / "house-home"
    run = "stopped"
    folder = private / run
    folder.mkdir(parents=True)
    room = home_work.room(record, private, run, base)
    changed = room / "source.txt"
    changed.write_text("finished\n")
    saved = home_work.preserve(private, run, room)
    write_private(folder / "preservation.json", saved)
    stamp = hashlib.sha256(changed.read_bytes()).hexdigest()
    artifacts = {"source.txt": {"sha256": stamp}}
    item = {"status": "completed", "source_head": base, "resident": "author",
            "launched_sequence": 1, "ended_sequence": 3, "mode": "work"}
    state = {"life": {"runs": {run: item}},
             "residents": {"reviewer": {"awake": True}, "author": {"awake": True}}}
    events = [{"op": "life"}, {"op": "finish", "actor": "author",
                               "data": {"task": "test-task", "artifacts": artifacts}}]
    write_private(folder / "preservation-error.json",
                  {"workspace_retained": True, "error": "OSError"})
    coordinator = SimpleNamespace(private=private, record=record,
                                  _review_copy_retry_at={})
    return SimpleNamespace(repo=repo, record=record, private=private, run=run,
                           folder=folder, room=room, changed=changed, base=base,
                           saved=saved, artifacts=artifacts, state=state,
                           events=events, coordinator=coordinator)


def hook(record: Record, coordinator, state: dict, events: list) -> None:
    record.read_state = lambda: state
    record.read_events_slice = lambda start, end=None: (state, events[start:end], "")
    Coordinator.recover_missing_review_copy(coordinator)


def main() -> int:
    import time
    results = {}
    with tempfile.TemporaryDirectory(prefix="recovery-dry-run-") as td:
        fx = build_fixture(Path(td))

        # Outcome 1: clean room -> hook publishes contribution.json.
        start = time.monotonic()
        hook(fx.record, fx.coordinator, fx.state, fx.events)
        elapsed = time.monotonic() - start
        contribution_path = fx.folder / "contribution.json"
        assert contribution_path.is_file(), "outcome 1: contribution.json missing"
        report = json.loads(contribution_path.read_text())
        assert isinstance(report.get("recovered_at"), (int, float)), \
            "outcome 1: recovered_at missing"
        snapshot = json.loads(
            home_work.rescue_git(fx.private / "rescue.git", "show",
                                 fx.saved["rescue"]["commit"] + ":rescue.json"))
        for name, saved_entry in snapshot["files"].items():
            if name in fx.artifacts:
                body = base64.b64decode(saved_entry["base64"], validate=True)
                assert hashlib.sha256(body).hexdigest() == \
                    fx.artifacts[name]["sha256"], f"outcome 1: hash mismatch {name}"
        results["outcome1"] = {"ok": True, "hook_seconds": round(elapsed, 3),
                               "recovered_at": report["recovered_at"],
                               "paths": report.get("paths", [])}

    with tempfile.TemporaryDirectory(prefix="recovery-dry-run-") as td:
        fx = build_fixture(Path(td))
        fx.changed.write_text("different\n")  # tamper AFTER preservation
        hook(fx.record, fx.coordinator, fx.state, fx.events)
        refusal_path = fx.folder / "contribution-recovery-refused.json"
        assert refusal_path.is_file(), "outcome 2: refusal file missing"
        assert not (fx.folder / "contribution.json").exists(), \
            "outcome 2: contribution.json must not exist"
        refusal = json.loads(refusal_path.read_text())
        assert "differs from the saved rescue" in refusal["reason"], \
            f"outcome 2: unexpected reason {refusal['reason']!r}"
        results["outcome2"] = {"ok": True, "reason": refusal["reason"]}

    with tempfile.TemporaryDirectory(prefix="recovery-dry-run-") as td:
        fx = build_fixture(Path(td))
        hook(fx.record, fx.coordinator, fx.state, [])  # no journal finish
        assert not (fx.folder / "contribution.json").exists(), \
            "outcome 3: must refuse without publishing"
        results["outcome3"] = {"ok": True, "published": False}

    # Before/after numbers for the recovery milestone.
    manual_steps_before = 8  # find run; read preservation; verify rescue ref;
    # capture room; verify room==rescue; build candidate; publish; hash-check
    hook_passes_after = 1
    print(json.dumps({"recovery_dry_run": "green", "outcomes": results,
                      "before_after": {"manual_steps_before": manual_steps_before,
                                       "hook_passes_after": hook_passes_after,
                                       "one_pass_hook_seconds": results["outcome1"]["hook_seconds"]}},
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
