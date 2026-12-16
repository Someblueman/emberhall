"""Owner upgrades of the house's own code, never a resident action.

Normal use is one command from a clean checkout of main with the change committed:

    python3 -m house.owner_upgrade install --scope upgrade-YYYYMMDD-name --note "what and why"

It checks the Steward's GitHub login and queues the upgrade. The coordinator
records the migration, selects the new runtime and restarts. Before install
after review is enabled it first drains the house and runs the full suite.
See ``status`` for progress. ``prepare`` and ``apply`` remain for a manual
upgrade with the coordinator stopped.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

from . import daughter_policy, maintenance, runtime, steward, test_sandbox, wake_policy
from .home import single_coordinator
from .model import apply_event, require
from .providers import install_after_review
from .record import Record
from .watch_recovery import prepare_runtime


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    descriptor, name = tempfile.mkstemp(prefix=path.name + "-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w") as output:
            json.dump(value, output, sort_keys=True, indent=2)
            output.write("\n"); output.flush(); os.fsync(output.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


from .testrun import SUITE_ARGS


def authenticate_owner(*, check_bell: bool = True) -> None:
    if check_bell:
        steward.context()
    identity, _ = steward.github("user")
    require(identity.get("id") == steward.council.OWNER_ID, "authenticated Steward account required")


def passed_count(output: bytes, exit_code: int) -> int:
    counts = re.findall(rb"\nRan ([0-9]+) tests? in ", output)
    skipped = re.findall(rb"\nOK \(skipped=([0-9]+)\)", output)
    count = (int(counts[-1]) if counts else 0) - (int(skipped[-1]) if skipped else 0)
    require(exit_code == 0 and count > 0 and re.search(rb"\nOK(?: \(skipped=[0-9]+\))?\s*$", output),
            "owner upgrade tests did not execute and pass")
    return count


def prepare(record: Record, actor: str, scope: str, approval_file: Path, source_commit: str) -> Path:
    general = maintenance.UPGRADE.fullmatch(scope) is not None
    approval = sha(approval_file.read_bytes())
    require(general or (scope in maintenance.SOURCES and approval == maintenance.SOURCES[scope]),
            "wrong owner instruction bytes")
    snapshot = wake_policy.source_snapshot(record.root)
    require(snapshot["source_head"] == source_commit, "reviewed source commit changed")
    state, events, _ = record.read()
    live_install = install_after_review(state)
    if live_install:
        from .renovation import require_clean_main
        require_clean_main(record, source_commit)
    old = maintenance.protected_manifest(state)
    names = set(old) | maintenance.OWNER_MODULES
    if scope == maintenance.PROJECT_CONTINUATION_SCOPE:
        names.add("house/project_delivery.py")
    if scope == maintenance.COURSE_SCOPE:
        names.update(maintenance.COURSE_MODULES)
    if scope == maintenance.REVIEW_COMPLETION_SCOPE:
        names.add("house/review_completion.py")
    if scope == maintenance.LENS_SCOPE:
        names.add("house/hearth_lens.py")
    if scope == maintenance.BALLOT_SCOPE:
        names.add("house/ballot_work.py")
    if scope == maintenance.HELPER_SCOPE:
        names.add("house/staffing.py")
    if scope == maintenance.PROJECT_WORK_SCOPE:
        names.add("house/project_work.py")
    if scope == maintenance.PUBLICATION_SCOPE:
        names.add("house/publication_worker.py")
    if scope == maintenance.WORK_ACCOUNTING_SCOPE:
        names.update({"house/work_metrics.py", "house/public_history.py"})
    if scope == maintenance.DIGEST_SCOPE:
        names.add("house/digest.py")
    if scope == maintenance.CHECKPOINT_SCOPE:
        names.add("house/checkpoint.py")
    if scope == maintenance.DELIVERY_SCOPE:
        names.add("house/source_delivery.py")
    if scope == maintenance.GROWTH_SCOPE:
        names.add("house/building.py")
    if scope == maintenance.REPAIR_SCOPE:
        names.add("house/opencode_auth.py")
    if scope == maintenance.KEEP_MOVING_SCOPE:
        names.update({"house/shelf.py", "house/shelf_gate.py", "house/windows.py", "house/home_control.py"})
    if general:
        # A general upgrade pins every house module in the reviewed source.
        names.update(name for name in snapshot["files"] if maintenance.HOUSE_MODULE.fullmatch(name))
    require(names <= snapshot["files"].keys(), "required owner upgrade module is missing")
    previous = runtime.selected(record)
    private = record.common / "house-home"
    target = prepare_runtime(record, private)
    data = {"scope": scope, "house": state["house_id"], "owner_id": steward.council.OWNER_ID,
        "approval_sha256": approval, "source_head": source_commit,
        "source_sha256": snapshot["source_sha256"],
        "protected_files": {name: snapshot["files"][name] for name in sorted(names)},
        "previous_manifest_sha256": maintenance.fingerprint(old),
        "previous_runtime_sha256": previous["runtime_sha256"],
        "runtime_sha256": target["runtime_sha256"], "test_output_sha256": "0" * 64, "test_count": 1}
    if live_install:
        data.update(test_output_sha256=None, test_count=0)
    if scope == maintenance.SELECTION_SCOPE:
        data["rule_base"] = state["rule_revision"]
    # Validate scope on a discarded projection. Preparation may run while the
    # current service lives; actual migration separately requires every run stopped.
    preview = copy.deepcopy(state)
    if not live_install:
        for run in preview.get("life", {}).get("runs", {}).values():
            run["status"] = "completed"
    apply_event(preview, {"op": "owner-migrate", "actor": actor, "id": "owner-upgrade-preview",
                         "at": max(time.time(), state["at"]), "data": data}, prior_events=events)
    plan_path = private / f"owner-upgrade-{scope}-{source_commit}.json"
    if plan_path.exists():
        existing = json.loads(plan_path.read_text())
        require(existing["snapshot"] == snapshot and existing["target_runtime"] == target,
                "existing owner preparation differs; preserve it")
        validate_plan(record, existing)
        return plan_path
    output_path = None
    if not live_install:
        output_path = run_install_tests(record, private, plan_path, snapshot, data)
    plan = {"format": "emberhall-owner-upgrade-v1", "actor": actor, "snapshot": snapshot,
            "previous_runtime": previous, "target_runtime": target, "migration": data,
            "test_output": output_path, "prepared_at": time.time()}
    if live_install:
        validate_plan(record, plan)
    atomic_json(plan_path, plan)
    return plan_path


def run_install_tests(record: Record, private: Path, plan_path: Path, snapshot: dict, data: dict) -> str:
    with tempfile.TemporaryDirectory(prefix="emberhall-owner-tests-") as temporary, tempfile.TemporaryFile() as output:
        candidate = Path(temporary) / "source"
        subprocess.run(["git", "clone", "--quiet", "--no-local", "--single-branch", "--no-tags",
                        str(record.root), str(candidate)], check=True, capture_output=True)
        require(wake_policy.source_snapshot(candidate) == snapshot, "test copy differs from reviewed source")
        tested = test_sandbox.run([str(Path(sys.executable).resolve()), *SUITE_ARGS],
                                 cwd=candidate, stdout=output, timeout=1800)
        require(wake_policy.source_snapshot(candidate) == snapshot, "tests changed their source")
        output.seek(0); raw = output.read(800001)
    require(len(raw) <= 800000, "owner test evidence exceeds bound")
    descriptor, output_name = tempfile.mkstemp(prefix=plan_path.stem + "-", suffix=".tests.txt", dir=private)
    output_path = Path(output_name)
    with os.fdopen(descriptor, "wb") as output:
        output.write(raw); output.flush(); os.fsync(output.fileno())
    output_path.chmod(0o600)
    try:
        data.update(test_count=passed_count(raw, tested.returncode), test_output_sha256=sha(raw))
        require(wake_policy.source_snapshot(record.root) == snapshot, "source changed during owner tests")
    except ValueError as error:
        raise ValueError(f"{error}; retained output: {output_path}") from error
    return str(output_path)


def validate_plan(record: Record, plan: dict) -> None:
    require(plan.get("format") == "emberhall-owner-upgrade-v1", "wrong owner plan format")
    private = record.common / "house-home"
    data, target = plan["migration"], plan["target_runtime"]
    path = Path(target["entry"])
    require(path.parent == private and path.name == "runtime-" + data["source_head"] + ".pyz"
            and not path.is_symlink(), "owner runtime outside immutable store")
    require(sha(path.read_bytes()) == target["runtime_sha256"] == data["runtime_sha256"],
            "owner runtime bytes changed")
    require(target["source_head"] == plan["snapshot"]["source_head"] == data["source_head"] and
            plan["snapshot"]["source_sha256"] == data["source_sha256"], "owner source binding changed")
    require(maintenance.fingerprint(plan["snapshot"]["files"]) == data["source_sha256"] and
            plan["previous_runtime"]["runtime_sha256"] == data["previous_runtime_sha256"],
            "owner plan fingerprint changed")
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("runtime-source.json"))
        require(manifest["source_head"] == data["source_head"] and manifest["sha256"] == target["files"],
                "owner archive source manifest differs")
        require(set(archive.namelist()) == set(target["files"]) | {"runtime-source.json"} and
                all(sha(archive.read(name)) == value for name, value in target["files"].items()),
                "owner archive contents differ")
    require(all(name == "__main__.py" or plan["snapshot"]["files"].get(name) == value
                for name, value in target["files"].items()), "owner archive differs from reviewed source")
    require(all(plan["snapshot"]["files"].get(name) == value
                for name, value in data["protected_files"].items()), "owner protected source binding changed")
    if type(data["test_count"]) is int and data["test_count"] == 0:
        require(plan["test_output"] is None and data["test_output_sha256"] is None,
                "untested owner install has no test output")
        return
    output = Path(plan["test_output"])
    require(output.parent == private and not output.is_symlink(), "owner test evidence outside private store")
    raw = output.read_bytes()
    require(sha(raw) == data["test_output_sha256"] and passed_count(raw, 0) == data["test_count"],
            "owner test evidence changed")


def apply(record: Record, plan_path: Path, *, coordinator: bool = False) -> dict:
    private = record.common / "house-home"
    require(plan_path.resolve().parent == private and not plan_path.is_symlink(), "owner plan outside private store")
    plan = json.loads(plan_path.read_text())
    validate_plan(record, plan)
    data, actor = plan["migration"], plan["actor"]
    request = "owner-migration-" + data["scope"]
    # This is a cold operator migration. The old imported coordinator must be
    # retired; switching its archive path would not replace its loaded code.
    # (When the coordinator installs a queued request, it already
    # holds the coordinator lock and the owner authenticated when queuing.)
    with (nullcontext() if coordinator else single_coordinator(private)), \
            (private / "runtime.lock").open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        state, events, _ = record.read()
        live_install = install_after_review(state)
        if not live_install:
            require(not any(run["status"] == "active" for run in state.get("life", {}).get("runs", {}).values()),
                    "drain native residents before owner migration")
            for job in (private / "jobs").glob("*/job.json"):
                require(json.loads(job.read_text()).get("status") == "done", "drain trusted actions before migration")
            from .publication_worker import drained
            require(drained(record), "drain pages publisher before migration")
        elif not coordinator:
            from .renovation import workers_idle
            require(workers_idle(record), "wait for running trusted actions and the pages publisher before migration")
        if request in state["receipts"]:
            event = events[state["receipts"][request] - 1]
            require(event["op"] == "owner-migrate" and event["actor"] == actor and event["data"] == data,
                    "accepted owner migration differs; preserve state")
        else:
            if not coordinator:
                if daughter_policy.profile(state) is not None:
                    authenticate_owner(check_bell=False)
                else:
                    authenticate_owner()
            if not live_install:
                require(wake_policy.source_snapshot(record.root) == plan["snapshot"], "prepared owner source changed")
        selected = runtime.selected(record)
        require(selected["runtime_sha256"] in {data["previous_runtime_sha256"], data["runtime_sha256"]},
                "runtime changed since owner preparation")
        if live_install and (request not in state["receipts"] or selected["runtime_sha256"] != data["runtime_sha256"]):
            from .renovation import require_clean_main
            require_clean_main(record, data["source_head"])
            require(wake_policy.source_snapshot(record.root) == plan["snapshot"], "prepared owner source changed")
        receipt = record.append("owner-migrate", actor, data, request)
        target = plan["target_runtime"] | {"attestation": {"owner_migration": data["scope"],
            "source_head": data["source_head"], "approval_sha256": data["approval_sha256"],
            "policy_revision": wake_policy.active_policy(record.read()[0])["revision"]}}
        atomic_json(private / "active-runtime.json", target)
        return {"receipt": receipt, "runtime": target}


REQUEST = "owner-install.json"
OUTCOMES = ("owner-install-result.json", "owner-install-error.json")


def request_install(record: Record, actor: str, scope: str, note: str) -> dict:
    """Queue a general owner upgrade of the committed main for the coordinator."""
    require(maintenance.UPGRADE.fullmatch(scope) is not None,
            "scope must look like upgrade-YYYYMMDD-short-name")
    require(bool(note.strip()) and len(note) <= 4000, "say briefly what the upgrade does")
    private = record.common / "house-home"
    require(not (private / REQUEST).exists(), "an owner install is already waiting; see status")
    state = record.read()[0]
    require(maintenance.general_upgrade(state, scope), "general owner upgrades are not installed yet")
    require(scope not in state.get("maintenance", {}).get("migrations", {}), "that upgrade name is already used")
    if daughter_policy.profile(state) is not None:
        require(actor == daughter_policy.OPERATOR, "daughter upgrade requires its owner operator")
        authenticate_owner(check_bell=False)
    else:
        authenticate_owner()
    snapshot = wake_policy.source_snapshot(record.root)
    if install_after_review(state):
        from .renovation import require_clean_main
        require_clean_main(record, snapshot["source_head"])
    note_path = private / f"owner-note-{scope}.txt"
    note_path.write_text(note.strip() + "\n")
    note_path.chmod(0o600)
    for name in OUTCOMES:
        (private / name).unlink(missing_ok=True)
    request = {"format": "emberhall-owner-install-v1", "actor": actor, "scope": scope,
               "note": str(note_path), "source_commit": snapshot["source_head"], "requested_at": time.time()}
    atomic_json(private / REQUEST, request)
    if install_after_review(state):
        return request | {"next": "the coordinator installs it on its next pass; see status"}
    return request | {"next": "the coordinator installs it once the house drains; see status"}


def pending_install(private: Path) -> dict | None:
    path = private / REQUEST
    return json.loads(path.read_text()) if path.is_file() else None


def changed_paths(record: Record, base: str, head: str, *paths: str) -> list[str]:
    """Every path a commit range adds, removes or changes; renames count at both ends."""
    out = record.git("diff", "--name-only", "-z", "--no-renames", base, head, "--", *paths)
    return [name for name in out.decode().split("\0") if name]


def install_requested(record: Record, private: Path) -> dict:
    """Run by the coordinator to migrate and select the new runtime.

    The request is consumed either way, so a failure never holds the house.
    """
    request = pending_install(private)
    live_install = False
    consume = True
    try:
        head = record.git("rev-parse", "--verify", "HEAD").decode().strip()
        base = request["source_commit"]
        require(subprocess.run(["git", "merge-base", "--is-ancestor", base, head], cwd=record.root,
                               capture_output=True).returncode == 0, "main no longer contains the requested commit")
        # Residents finishing during the drain often land reviewed work. It is
        # included (and re-tested below) unless it touches Steward-only files.
        from .renovation import STEWARD_ONLY, require_clean_main
        moved = changed_paths(record, base, head, "house")
        blocked = sorted(set(moved) & STEWARD_ONLY)
        require(not blocked, "Steward-only house code changed after the request (" + ", ".join(blocked) +
                "); review it and request the install again")
        live_install = install_after_review(record.read()[0])
        if live_install:
            # A live install skips the suite, so it installs exactly the requested runtime.
            # Residents often land site or docs work while it waits for running jobs; that is
            # included, but any runtime change after the request needs a new request.
            from .renovation import packaged_path
            runtime_changed = sorted(name for name in changed_paths(record, base, head) if packaged_path(name))
            require(not runtime_changed, "runtime code changed after the request (" +
                    ", ".join(runtime_changed[:5]) + "); request the install again")
            require_clean_main(record, head)
        plan = prepare(record, request["actor"], request["scope"], Path(request["note"]), head)
        result = apply(record, plan, coordinator=True)
    except BlockingIOError:
        if live_install:
            consume = False
        raise
    finally:
        if consume:
            (private / REQUEST).unlink(missing_ok=True)
    return {"installed": True, "scope": request["scope"], "source_head": head, "requested_commit": base,
            "runtime": result["runtime"]["entry"], "included_resident_changes": moved}


def status(record: Record) -> dict:
    private = record.common / "house-home"
    found = {"waiting": pending_install(private), "runtime": runtime.selected(record)["source_head"]}
    if found["waiting"] is not None:
        state = record.read()[0]
        if not install_after_review(state):
            from .publication_worker import drained
            found["draining"] = {
                "active_residents": sorted(f"{run['agent']} {key[:8]}" for key, run in
                                           state.get("life", {}).get("runs", {}).items() if run["status"] == "active"),
                "unfinished_jobs": sum(json.loads(job.read_text()).get("status") != "done"
                                       for job in (private / "jobs").glob("*/job.json")),
                "pages_publisher_idle": drained(record)}
    for name in OUTCOMES:
        if (private / name).is_file():
            found[name.removeprefix("owner-install-").removesuffix(".json")] = json.loads((private / name).read_text())
    return found


def release_opencode(record: Record, actor: str, scope: str = maintenance.RETRY_SCOPE) -> dict:
    require(scope in maintenance.RELEASE_SCOPES, "unknown OpenCode release scope")
    authenticate_owner()
    state, _, _ = record.read()
    migration = state.get("maintenance", {}).get("migrations", {}).get(scope)
    require(migration is not None, "owner retry migration not accepted")
    require(runtime.selected(record)["runtime_sha256"] == migration["runtime_sha256"],
            "owner retry runtime is not selected")
    sequence, until = maintenance.approved_hold(scope)
    data = {"scope": scope, "approval_sha256": maintenance.SOURCES[scope],
        "house": state["house_id"], "owner_id": steward.council.OWNER_ID, "agent": "opencode",
        "expected_sequence": sequence, "expected_until": until}
    if scope in maintenance.FAILED_ATTEMPTS:
        proof = maintenance.FAILED_ATTEMPTS[scope]
        directory = record.common / "house-home" / proof.run
        error = directory / proof.output_file
        require(not any(path.is_symlink() for path in (directory, *directory.parents)) and
                error.is_file() and not error.is_symlink() and sha(error.read_bytes()) == proof.output_sha256,
                "preserved pre-provider CLI failure evidence changed")
        if scope == maintenance.LAUNCHER_SCOPE:
            output = directory / "stdout.jsonl"
            require(output.is_file() and not output.is_symlink() and output.stat().st_size == 0,
                    "bootstrap failure stdout must remain empty")
            require(all(not path.exists() and not path.is_symlink() for path in
                        (directory / ("opencode.db" + suffix) for suffix in ("", "-wal", "-shm", "-journal"))),
                    "bootstrap destination evidence changed")
        data.update(expected_observation=proof.observation,
                    failed_run=proof.run, failed_output_sha256=proof.output_sha256)
    return record.append("owner-provider-release", actor, data, "owner-release-" + scope)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--as", dest="actor")
    sub = parser.add_subparsers(dest="command", required=True)
    stage = sub.add_parser("prepare")
    stage.add_argument("--scope", required=True,
                       help="upgrade-YYYYMMDD-name for a general upgrade, or a historical fixed scope")
    stage.add_argument("--approval-file", type=Path, required=True)
    stage.add_argument("--source-commit", required=True)
    activate = sub.add_parser("apply"); activate.add_argument("plan", type=Path)
    queue = sub.add_parser("install", help="queue a general owner upgrade for the coordinator")
    queue.add_argument("--scope", required=True, help="upgrade-YYYYMMDD-short-name")
    queue.add_argument("--note", required=True, help="what the upgrade does and why")
    sub.add_parser("status")
    release = sub.add_parser("release-opencode")
    release.add_argument("--scope", choices=maintenance.RELEASE_SCOPES, default=maintenance.RETRY_SCOPE)
    args = parser.parse_args()
    try:
        record = Record(args.repo)
        actor = args.actor
        if actor is None and args.command in {"prepare", "install", "release-opencode"}:
            actor = (daughter_policy.OPERATOR if daughter_policy.profile(record.read_state()) is not None
                     else "keeper-01")
        if args.command == "prepare":
            result = {"plan": str(prepare(record, actor, args.scope, args.approval_file, args.source_commit))}
        elif args.command == "apply":
            result = apply(record, args.plan)
        elif args.command == "install":
            result = request_install(record, actor, args.scope, args.note)
        elif args.command == "status":
            result = status(record)
        else:
            result = release_opencode(record, actor, args.scope)
        print(json.dumps(result, indent=2)); return 0
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(f"owner upgrade: {error}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
