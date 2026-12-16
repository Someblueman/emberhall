"""Install changes to the house's own code after review or legacy council approval.

Steward-only files can never be renovated: money, credentials, irreversible
actions, sandbox and web safeguards, ratification and this route stay with the
Steward. See docs/RENOVATION.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from .model import require
from .providers import install_after_review

STEWARD_ONLY = frozenset({
    "house/maintenance.py", "house/owner_upgrade.py", "house/renovation.py",
    "house/council.py", "house/governance.py", "house/steward.py", "house/wake_policy.py",
    "house/windows.py", "house/providers.py", "house/opencode_tool.py",
    "house/opencode_auth.py", "house/test_sandbox.py", "house/runtime.py", "house/testrun.py",
    # The page viewer is a sandbox boundary: only the Steward widens what a resident's page may reach.
    "house/view.py",
    # Reading the house's public site is a web safeguard loosened by the Steward alone, to exactly one origin.
    "house/site_read.py",
    # The door to the daughter house: the Steward alone decides how many wakes there are and what they may do.
    "house/daughter.py", "house/daughter_home.py", "house/daughter_policy.py",
})
PATH = re.compile(r"house/[a-z_][a-z0-9_]*\.py")
MAX_FILES = 40
LAUNCHER = "launcher.py"
INSTALL_INTERVAL_SECONDS = 3 * 3600


def require_daughter_review_paths(state: dict, paths) -> None:
    from .daughter_policy import REVIEW_PROTECTED, profile

    if profile(state) is not None:
        blocked = sorted(REVIEW_PROTECTED.intersection(paths))
        require(not blocked, "These files require a Reedbank owner upgrade: " + ", ".join(blocked))


def enabled(state: dict) -> bool:
    from . import course
    return course.enabled(state)


def descriptor(value: str) -> dict:
    """Parse and validate a renovation descriptor without trusting its author."""
    def unique(pairs):
        result = {}
        for key, item in pairs:
            require(key not in result, "duplicate renovation JSON field")
            result[key] = item
        return result
    try:
        data = json.loads(value, object_pairs_hook=unique)
    except json.JSONDecodeError as error:
        raise ValueError("renovation text must be a JSON descriptor") from error
    require(isinstance(data, dict) and set(data) == {"source_commit", "files", "summary"},
            "renovation descriptor needs source_commit, files and summary")
    require(isinstance(data["source_commit"], str) and
            re.fullmatch(r"[0-9a-f]{40}", data["source_commit"]) is not None, "invalid renovation commit")
    require(isinstance(data["summary"], str) and 0 < len(data["summary"].strip()) <= 4000,
            "invalid renovation summary")
    files = data["files"]
    require(isinstance(files, dict) and 1 <= len(files) <= MAX_FILES, "renovate 1 to 40 house files")
    for name, value in files.items():
        require(isinstance(name, str) and PATH.fullmatch(name) is not None, f"not a house module: {name}")
        require(name not in STEWARD_ONLY, f"{name} is Steward-only and cannot be renovated")
        require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
                f"invalid hash for {name}")
    return {"source_commit": data["source_commit"], "files": dict(sorted(files.items())),
            "summary": data["summary"]}


def pending(state: dict) -> list[str]:
    """Enacted renovations first, followed by the latest integrated target."""
    rules = state.get("council", {}).get("rules", {})
    waiting = sorted((name for name, rule in rules.items()
                      if rule.get("mode") == "renovation" and rule["status"] == "approved"),
                     key=lambda name: rules[name]["enacted_sequence"])
    review = pending_review(state)
    if review:
        waiting.append(review["request"])
    return waiting


def pending_review(state: dict, proposal: str | None = None) -> dict | None:
    if install_after_review(state):
        review = state["maintenance"].get("review_install")
        if review and (proposal is None or review["request"] == proposal):
            return review
    return None


def review_due(state: dict, now: float) -> bool:
    maintenance = state["maintenance"]
    installed = [entry["at"] for entry in maintenance["migrations"].values() if "at" in entry]
    installed.extend(entry["at"] for entry in maintenance.get("renovations", {}).values()
                     if "owner_migration" not in entry)
    # A delivery reconciliation reports an earlier install. Use the owner's
    # migration timestamp, and let the interval elapse even on a quiet journal.
    return max(now, state["at"]) >= max(installed, default=0) + INSTALL_INTERVAL_SECONDS


def target_manifest(state: dict, proposal: str) -> dict:
    from .maintenance import protected_manifest
    manifest = dict(protected_manifest(state))
    review = pending_review(state, proposal)
    if review:
        for name, value in review["files"].items():
            if value is None:
                manifest.pop(name, None)
            else:
                manifest[name] = value
    else:
        manifest.update(state["council"]["rules"][proposal]["renovation"]["files"])
    return manifest


def packaged_path(name: str) -> bool:
    return name == "docs/WATCH_PROMPT.md" or (name.startswith("house/") and name.endswith(".py"))


def packaged_files(files: dict) -> dict:
    return {name: value for name, value in files.items() if packaged_path(name)}


def require_clean_main(record, commit: str) -> None:
    require(record.git("rev-parse", "--symbolic-full-name", "HEAD").strip() == b"refs/heads/main"
            and record.ref("refs/heads/main") == commit
            and not record.git("status", "--porcelain", "--untracked-files=all").strip(),
            "reviewed target is not the clean main tip")


def review_snapshot(record, commit: str) -> dict:
    from .wake_policy import source_snapshot
    require_clean_main(record, commit)
    snapshot = source_snapshot(record.root)
    require(snapshot["source_head"] == commit, "reviewed target is not the clean main tip")
    return snapshot


def review_files(record, state: dict, active: dict, snapshot: dict) -> dict:
    """Compute the whole runtime delta, including modules outside the protected manifest."""
    from .daughter_policy import REVIEW_PROTECTED, profile
    from .maintenance import protected_manifest
    files = snapshot["files"]
    packaged = packaged_files(active["files"])
    protected = protected_manifest(state)
    changed = {name for name in packaged.keys() | packaged_files(files).keys()
               if packaged.get(name) != files.get(name)}
    changed.update(name for name in protected if protected[name] != files.get(name))
    paths = STEWARD_ONLY
    if profile(state) is not None:
        paths = paths | REVIEW_PROTECTED
    steward_changes = record.git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only", "-z",
                                 active["source_head"], snapshot["source_head"], "--",
                                 *sorted(paths)).decode().split("\0")
    require_daughter_review_paths(state, changed | set(steward_changes))
    blocked = sorted((changed | set(steward_changes)) & STEWARD_ONLY)
    require(not blocked, "Steward-only files differ from the active runtime: " + ", ".join(blocked))
    unsupported = sorted(name for name in changed if not PATH.fullmatch(name))
    require(not unsupported, "unsupported runtime changes: " + ", ".join(unsupported[:12]))
    return {name: files.get(name) for name in sorted(changed)}


def review_request_id(run: str) -> str:
    return "review-install:" + run


def request_after_review(record, data: dict, base: str) -> dict:
    """Record the outcome of a verified private integration, under the integration lock."""
    from .integrate import changed_paths
    from .life import CONTROLLER
    from .runtime import selected
    state, events, _ = record.read()
    request = review_request_id(data["run"])
    if request in state["receipts"]:
        event = events[state["receipts"][request] - 1]
        prior = event["data"]
        require(event["op"] == "renovation-request" and event["actor"] == CONTROLLER
                and all(prior.get(key) == value for key, value in data.items()), "review install receipt changed")
        return {"status": prior["status"], "request": request} | (
            {"reason": prior["reason"]} if "reason" in prior else {})
    try:
        snapshot = review_snapshot(record, data["commit"])
        pending = pending_review(state)
        if not pending and not any(packaged_path(name) for name in
                                   changed_paths(record.root, base, data["commit"])):
            return {"status": "skipped"}
        files = review_files(record, state, selected(record), snapshot)
        if not files and not pending:
            return {"status": "skipped"}
        require_clean_main(record, data["commit"])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        reason = str(error)[:2000] or type(error).__name__
        outcome = {"status": "refused", "reason": reason}
        record.append("renovation-request", CONTROLLER, data | outcome, request)
        return outcome | {"request": request}
    status = "queued" if files else "cleared"
    record.append("renovation-request", CONTROLLER, data | {"status": status, "files": files}, request)
    return {"status": status, "request": request}


# Renovations an owner upgrade delivered (Steward, 29 November: "did these install in the next batch?"). Two
# renovations integrated the same night each found the other's files changed on main, so both were recorded as
# failed, and the next owner upgrade then installed both with the rest of main while the page still said
# "Install failed". From this migration the coordinator records each approved or failed renovation whose source
# an installed owner upgrade contains as installed by that upgrade, noting which of its files changed since.
DELIVERED = "upgrade-20261129-rooms-and-records"


def delivered_since(state: dict) -> int | None:
    entry = state.get("maintenance", {}).get("migrations", {}).get(DELIVERED)
    return entry.get("sequence") if isinstance(entry, dict) else None


def delivered_candidates(state: dict) -> list[str]:
    """Approved or failed renovations an owner upgrade may since have delivered, oldest first."""
    rules = state.get("council", {}).get("rules", {})
    return sorted((name for name, rule in rules.items()
                   if rule.get("mode") == "renovation" and rule["status"] in {"approved", "failed"}),
                  key=lambda name: rules[name]["enacted_sequence"])


def _apply_delivered(state: dict, event: dict) -> None:
    from .council import fields
    from .maintenance import general_upgrade
    require(delivered_since(state) is not None, "delivered renovations are not installed yet")
    data = event["data"]
    fields(data, {"proposal", "owner_migration"})
    proposal, scope = data["proposal"], data["owner_migration"]
    require(proposal in delivered_candidates(state), "renovation is not awaiting installation")
    migration = state["maintenance"]["migrations"].get(scope)
    require(isinstance(migration, dict) and general_upgrade(state, scope), "not an installed owner upgrade")
    rule = state["council"]["rules"][proposal]
    require(migration["sequence"] > rule["enacted_sequence"], "the owner upgrade came before the renovation")
    installed = migration["protected_files"]
    enacted = rule["renovation"]["files"]
    changed = sorted(name for name, value in enacted.items() if installed.get(name) != value)
    seq = state["sequence"] + 1
    state.setdefault("maintenance", {}).setdefault("renovations", {})[proposal] = {
        "source_head": migration["source_head"], "runtime_sha256": migration["runtime_sha256"],
        "test_count": migration["test_count"], "at": event["at"], "sequence": seq,
        "owner_migration": scope, "changed_since": changed}
    rule.update(status="installed", installed_at=event["at"], installed_sequence=seq,
                runtime_sha256=migration["runtime_sha256"], source_head=migration["source_head"],
                delivered_by=scope, changed_since=changed)
    state["proposals"][proposal].update(installation="installed")


def apply_request(state: dict, event: dict) -> None:
    from .council import fields
    require(install_after_review(state), "install after review is not enabled")
    data = event["data"]
    status = data.get("status")
    require(status in {"queued", "refused", "cleared"}, "invalid review install outcome")
    fields(data, {"run", "author", "reviewer", "contribution", "commit", "status",
                  "reason" if status == "refused" else "files"})
    run_id = data["run"]
    require(isinstance(run_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run_id)
            and event["id"] == review_request_id(run_id), "invalid review install request ID")
    run = state.get("life", {}).get("runs", {}).get(run_id)
    require(run and run["status"] == "completed" and run["resident"] == data["author"]
            and isinstance(data["reviewer"], str) and data["reviewer"] in state["residents"]
            and data["reviewer"] != data["author"], "install requires an independent integration")
    require(all(isinstance(data[key], str) and re.fullmatch(r"[0-9a-f]{40}", data[key])
                for key in ("contribution", "commit")), "invalid integration commit")
    if status == "refused":
        require(isinstance(data["reason"], str) and 0 < len(data["reason"]) <= 2000, "invalid refusal reason")
        return
    files = data["files"]
    if status == "cleared":
        require(files == {} and pending_review(state), "clearing a review install requires a pending target and no changes")
        del state["maintenance"]["review_install"]
        return
    require(isinstance(files, dict) and files, "review install requires runtime changes")
    require_daughter_review_paths(state, files)
    for name, value in files.items():
        require(PATH.fullmatch(name) and name not in STEWARD_ONLY
                and (value is None or isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)),
                "invalid reviewed runtime file")
    state["maintenance"]["review_install"] = data | {"request": event["id"]}


def apply(state: dict, event: dict) -> None:
    """Replay installation decisions from journal attestations alone."""
    from .council import fields
    from .life import CONTROLLER
    from .maintenance import fingerprint, protected_manifest
    if event["op"] == "renovation-request":
        require(event["actor"] == CONTROLLER, "only the controller requests review installs")
        apply_request(state, event)
        return
    require(enabled(state), "council renovation is not enabled")
    require(event["actor"] == CONTROLLER, "only the coordinator installs renovations")
    if event["op"] == "renovation-delivered":
        _apply_delivered(state, event)
        return
    data = event["data"]
    proposal = data.get("proposal")
    require(proposal in pending(state), "renovation is not awaiting installation")
    review = pending_review(state, proposal)
    if not review:
        rule = state["council"]["rules"][proposal]
    seq = state["sequence"] + 1
    if event["op"] == "renovation-failed":
        fields(data, {"proposal", "reason"})
        require(isinstance(data["reason"], str) and 0 < len(data["reason"]) <= 2000, "invalid failure reason")
        if review:
            del state["maintenance"]["review_install"]
            return
        rule.update(status="failed", failed_at=event["at"], failed_sequence=seq, reason=data["reason"])
        state["proposals"][proposal].update(installation="failed")
        return
    fields(data, {"proposal", "source_head", "protected_files", "previous_manifest_sha256",
                  "previous_runtime_sha256", "runtime_sha256", "test_output_sha256", "test_count"})
    old = protected_manifest(state)
    require(data["previous_manifest_sha256"] == fingerprint(old), "stale protected manifest")
    require(data["protected_files"] == target_manifest(state, proposal),
            "installed files differ from the reviewed runtime delta" if review else
            "installed files differ from the enacted renovation")
    require(isinstance(data["source_head"], str) and re.fullmatch(r"[0-9a-f]{40}", data["source_head"]),
            "invalid source commit")
    if review:
        require(data["source_head"] == review["commit"], "installed commit differs from the reviewed target")
    require(all(isinstance(data[key], str) and re.fullmatch(r"[0-9a-f]{64}", data[key]) for key in
                ("previous_runtime_sha256", "runtime_sha256")), "invalid digest")
    if review and type(data["test_count"]) is int and data["test_count"] == 0:
        require(data["test_output_sha256"] is None, "untested review install has no test output")
    else:
        require(isinstance(data["test_output_sha256"], str)
                and re.fullmatch(r"[0-9a-f]{64}", data["test_output_sha256"]), "invalid digest")
        require(type(data["test_count"]) is int and data["test_count"] > 0,
                "renovation requires executed passing tests")
        require(not any(run["status"] == "active" for run in state.get("life", {}).get("runs", {}).values()),
                "drain native residents before renovation")
    maintenance = state.setdefault("maintenance", {})
    maintenance["protected_files"] = dict(data["protected_files"])
    maintenance.setdefault("renovations", {})[proposal] = {
        "source_head": data["source_head"], "runtime_sha256": data["runtime_sha256"],
        "test_count": data["test_count"], "at": event["at"], "sequence": seq}
    if review:
        del maintenance["review_install"]
        return
    rule.update(status="installed", installed_at=event["at"], installed_sequence=seq,
                runtime_sha256=data["runtime_sha256"], source_head=data["source_head"])
    state["proposals"][proposal].update(installation="installed")


def _sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def workers_idle(record) -> bool:
    from .mailbox_jobs import jobs
    from .publication_worker import drained as publisher_idle
    return not any(job["status"] == "running" for job in jobs(record)) and publisher_idle(record)


def drained(record, private: Path) -> bool:
    state = record.read()[0]
    if any(run["status"] == "active" for run in state.get("life", {}).get("runs", {}).values()):
        return False
    for job in (private / "jobs").glob("*/job.json"):
        if json.loads(job.read_text()).get("status") != "done":
            return False
    from .publication_worker import drained as published
    return published(record)


def outdated(record, state: dict) -> str | None:
    """Why the pending renovation cannot be installed from main as it stands.

    Checked before the house is held, so a renovation that main has already
    moved past (for example one an owner upgrade delivered) costs no drain.
    """
    from .wake_policy import source_snapshot
    proposal = pending(state)[0]
    review = pending_review(state, proposal)
    if review:
        from .runtime import selected
        try:
            snapshot = review_snapshot(record, review["commit"])
            require(review_files(record, state, selected(record), snapshot) == review["files"],
                    "active runtime changed since the review install was queued")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            return str(error) or type(error).__name__
        return None
    files = source_snapshot(record.root)["files"]
    mismatched = sorted(name for name, value in target_manifest(state, proposal).items() if files.get(name) != value)
    if not mismatched:
        return None
    return ("main does not contain exactly the enacted files (integrate the renovation's source "
            "first, and renovate other changed house files separately): " + ", ".join(mismatched[:12]))


def _contains(record, commit: str, head: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, head], cwd=record.root,
                          capture_output=True).returncode == 0


def _blob_sha(record, commit: str, name: str) -> str | None:
    shown = subprocess.run(["git", "show", f"{commit}:{name}"], cwd=record.root, capture_output=True)
    return _sha(shown.stdout) if shown.returncode == 0 else None


def _source_matches(record, rule: dict) -> bool:
    """Whether the renovation's own source commit holds exactly the enacted files."""
    renovation = rule["renovation"]
    return all(_blob_sha(record, renovation["source_commit"], name) == value
               for name, value in renovation["files"].items())


def _reverted(record, rule: dict, installed: dict) -> bool:
    """Whether an installed file went back to what it held before the renovation's source commit."""
    renovation = rule["renovation"]
    for name, value in renovation["files"].items():
        before = _blob_sha(record, renovation["source_commit"] + "^", name)
        if before is not None and before != value and installed.get(name) == before:
            return True
    return False


def delivering_upgrade(record, state: dict, proposal: str) -> str | None:
    """The owner upgrade that delivered a renovation, or None.

    Prefer the earliest upgrade after the enactment that installed every enacted file byte for byte (this also
    covers a squashed or copied source). Otherwise take the earliest one whose source contains the
    renovation's source commit, provided that commit holds exactly the enacted files and no enacted file went
    back to its earlier bytes (a revert).
    """
    from .maintenance import general_upgrade
    rule = state["council"]["rules"][proposal]
    enacted = rule["renovation"]["files"]
    upgrades = sorted(((scope, entry) for scope, entry in state["maintenance"]["migrations"].items()
                       if isinstance(entry, dict) and general_upgrade(state, scope)
                       and isinstance(entry.get("sequence"), int) and entry["sequence"] > rule["enacted_sequence"]
                       and isinstance(entry.get("source_head"), str)
                       and isinstance(entry.get("protected_files"), dict)),
                      key=lambda item: item[1]["sequence"])
    for scope, entry in upgrades:
        if all(entry["protected_files"].get(name) == value for name, value in enacted.items()):
            return scope
    if not upgrades or not _source_matches(record, rule):
        return None
    for scope, entry in upgrades:
        if _contains(record, rule["renovation"]["source_commit"], entry["source_head"]):
            return None if _reverted(record, rule, entry["protected_files"]) else scope
    return None


def record_delivered(record) -> dict:
    """Record each approved or failed renovation that an installed owner upgrade already delivered.

    Returns what was recorded and, per proposal, any error, so one bad candidate never stops the rest.
    """
    from .life import CONTROLLER
    state = record.read()[0]
    report = {"delivered": [], "errors": {}}
    if delivered_since(state) is None or not enabled(state):
        return report
    for proposal in delivered_candidates(state):
        try:
            scope = delivering_upgrade(record, record.read()[0], proposal)
            if scope is None:
                continue
            record.append("renovation-delivered", CONTROLLER, {"proposal": proposal, "owner_migration": scope},
                          "delivered-renovation-" + proposal)
            report["delivered"].append({"proposal": proposal, "owner_migration": scope})
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            report["errors"][proposal] = f"{type(error).__name__}: {error}"[:300]
    return report


def record_failure(record, proposal: str, reason: str) -> None:
    from .life import CONTROLLER
    record.append("renovation-failed", CONTROLLER, {"proposal": proposal, "reason": reason[:2000]},
                  "renovation-" + proposal + "-failed")


def legacy_test_evidence(record, private: Path, proposal: str, snapshot: dict) -> dict:
    from .owner_upgrade import passed_count
    from .testrun import SUITE_ARGS
    from . import test_sandbox
    with tempfile.TemporaryDirectory(prefix="emberhall-renovation-") as temporary, \
            tempfile.TemporaryFile() as output:
        candidate = Path(temporary) / "source"
        subprocess.run(["git", "clone", "--quiet", "--no-local", "--single-branch", "--no-tags",
                        str(record.root), str(candidate)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(candidate), "checkout", "--quiet", "--detach",
                        snapshot["source_head"]], check=True, capture_output=True)
        tested = test_sandbox.run([str(Path(sys.executable).resolve()), *SUITE_ARGS],
                                  cwd=candidate, stdout=output, timeout=1800)
        output.seek(0)
        raw = output.read(800001)
    report = private / f"renovation-{proposal}-tests.txt"
    report.write_bytes(raw[:800000])
    report.chmod(0o600)
    try:
        count = passed_count(raw, tested.returncode)
    except ValueError:
        return {"reason": f"tests did not pass (exit {tested.returncode}); private output {report.name}"}
    return {"test_output_sha256": _sha(raw), "test_count": count}


def install(record, private: Path) -> dict:
    """Select the pending commit and restart on its runtime archive."""
    from .life import CONTROLLER
    from .maintenance import fingerprint, protected_manifest
    from .runtime import selected
    from .wake_policy import active_policy, source_snapshot
    from .watch_recovery import prepare_runtime
    state = record.read()[0]
    proposal = pending(state)[0]
    review = pending_review(state, proposal)
    request = "renovation-" + proposal

    def fail(reason: str) -> dict:
        record_failure(record, proposal, reason)
        return {"installed": False, "proposal": proposal, "reason": reason}

    manifest = target_manifest(state, proposal)
    if review:
        try:
            snapshot = review_snapshot(record, review["commit"])
        except ValueError as error:
            return fail(str(error))
        evidence = {"test_output_sha256": None, "test_count": 0}
    else:
        snapshot = source_snapshot(record.root)
        reason = outdated(record, state)
        if reason:
            return fail(reason)
        evidence = legacy_test_evidence(record, private, proposal, snapshot)
        if "reason" in evidence:
            return fail(evidence["reason"])
        if source_snapshot(record.root) != snapshot:
            return fail("main changed while the renovation was being tested; it will need re-enacting")
    previous = selected(record)
    if review:
        try:
            require(review_files(record, state, previous, snapshot) == review["files"],
                    "active runtime changed since the review install was queued")
        except ValueError as error:
            return fail(str(error))
    target = prepare_runtime(record, private)
    if review:
        try:
            require(target["source_head"] == review["commit"]
                    and packaged_files(target["files"]) == packaged_files(snapshot["files"])
                    and review_snapshot(record, review["commit"]) == snapshot,
                    "runtime archive differs from the reviewed main tip")
        except ValueError as error:
            return fail(str(error))
    data = {"proposal": proposal, "source_head": snapshot["source_head"], "protected_files": manifest,
            "previous_manifest_sha256": fingerprint(protected_manifest(state)),
            "previous_runtime_sha256": previous["runtime_sha256"], "runtime_sha256": target["runtime_sha256"],
            **evidence}
    receipt = record.append("renovation-install", CONTROLLER, data, request)
    target = target | {"attestation": {"renovation": proposal, "source_head": snapshot["source_head"],
                                       "policy_revision": active_policy(record.read()[0])["revision"]}}
    from .owner_upgrade import atomic_json
    atomic_json(private / "active-runtime.json", target)
    return {"installed": True, "proposal": proposal, "receipt": receipt, "runtime": target["entry"]}


LAUNCHER_SOURCE = '''"""Start the Emberhall coordinator on the currently selected, verified runtime."""
import hashlib, json, os, sys
from pathlib import Path
private = Path(__file__).resolve().parent
repo = private.parent.parent
receipt = json.loads((private / "active-runtime.json").read_text())
entry = Path(receipt["entry"])
if entry.parent != private or entry.is_symlink() or not entry.name.startswith("runtime-"):
    raise SystemExit("runtime outside private immutable store")
if hashlib.sha256(entry.read_bytes()).hexdigest() != receipt["runtime_sha256"]:
    raise SystemExit("pinned runtime bytes changed")
python = sys.executable
os.execv(python, [python, "-I", str(entry), "home", "--repo", str(repo), "--runtime", str(entry),
                  "--publish", "serve"])
'''


def write_launcher(private: Path, *, parent_journal: Path | None = None) -> Path:
    """The LaunchAgent runs this so a restarted coordinator loads the selected runtime."""
    path = private / LAUNCHER
    temporary = private / (LAUNCHER + ".tmp")
    source = LAUNCHER_SOURCE
    if parent_journal is not None:
        source = source.replace('"--publish", "serve"', f'"--parent-journal", {str(parent_journal)!r}, "serve"')
    temporary.write_text(source)
    temporary.chmod(0o600)
    os.replace(temporary, path)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Describe a renovation for a council proposal.")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--commit", required=True, help="committed source containing the new house files")
    parser.add_argument("--summary", required=True)
    parser.add_argument("files", nargs="+", help="house/*.py files the renovation changes or adds")
    args = parser.parse_args()
    try:
        files = {}
        for name in args.files:
            body = subprocess.run(["git", "-C", str(args.repo), "show", f"{args.commit}:{name}"],
                                  check=True, capture_output=True).stdout
            files[name] = _sha(body)
        commit = subprocess.run(["git", "-C", str(args.repo), "rev-parse", args.commit + "^{commit}"],
                                check=True, capture_output=True, text=True).stdout.strip()
        text = json.dumps({"source_commit": commit, "files": files, "summary": args.summary},
                          indent=2, sort_keys=True)
        descriptor(text)
        print(text)
        return 0
    except (ValueError, subprocess.SubprocessError) as error:
        print(f"renovation: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
