"""Set up the Steward-authorized Reedbank home without loading a service."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

from . import council, daughter, daughter_policy, maintenance, owner_upgrade, renovation, runtime, steward, wake_policy
from .model import require
from .record import ANCHOR, REF, Record, _MAX_OBJECT_BYTES

CHECKPOINT_HEAD = "0614fe2127acac5078d140f986413adb2e35a05e"
LABEL = "local.reedbank.watch"
QUOTA_TAIL_EVENTS = 100_000
QUOTA_TAIL_SECONDS = 14 * 24 * 3600
QUOTA_CACHE_SECONDS = 60


def parent_record(path: Path) -> Record:
    record = Record(path, checkpoint_dir=None)
    require(record.ref(ANCHOR) == steward.FOUNDATION, "parent must have Emberhall's foundation")
    return record


def parent_quota_tail(parent: Record, head: str, at: float) -> dict:
    """Read only the bounded, newest-first budget history, without replaying Emberhall."""
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
    command = ["git", "-C", str(parent.journal_root)]
    commits = subprocess.check_output([*command, "rev-list", "--first-parent",
                                       f"--max-count={QUOTA_TAIL_EVENTS}", head], env=env).splitlines()
    require(bool(commits), "parent journal has no events")
    rests = {}
    with tempfile.TemporaryFile() as queries:
        queries.write(b"".join(oid + b":event.json\n" for oid in commits))
        queries.seek(0)
        with subprocess.Popen([*command, "cat-file", "--batch"], stdin=queries,
                              stdout=subprocess.PIPE, env=env) as process:
            stream = process.stdout
            try:
                for _ in commits:
                    header = stream.readline(128).split()
                    require(len(header) == 3 and header[1] == b"blob", "missing parent journal event")
                    size = int(header[2])
                    require(0 < size <= _MAX_OBJECT_BYTES, "invalid parent journal event size")
                    body = stream.read(size)
                    require(len(body) == size and stream.read(1) == b"\n", "truncated parent journal event")
                    event = json.loads(body)
                    clock = event["at"]
                    require(type(clock) in (int, float) and math.isfinite(clock), "invalid parent journal clock")
                    if clock < at - QUOTA_TAIL_SECONDS:
                        break
                    if event["op"] == "life" and event["data"]["kind"] == "budget":
                        data = event["data"]
                        until = data["until"]
                        require(type(until) in (int, float) and math.isfinite(until), "invalid parent quota rest")
                        key = (data["agent"], data.get("model"))
                        rests[key] = max(rests.get(key, 0), until)
                else:
                    require(not stream.read(1) and process.wait() == 0, "invalid parent journal object stream")
                    # Reaching the event cap without reaching the time window leaves older rests unread.
                    require(len(commits) < QUOTA_TAIL_EVENTS, "parent quota history exceeds the bounded scan")
            finally:
                if process.poll() is None:
                    process.terminate()
    return rests


def _parent_configuration(parent: Record) -> tuple[dict, str]:
    from .__main__ import read_state_head

    require(parent.ref(ANCHOR) == steward.FOUNDATION, "parent must have Emberhall's foundation")
    state, head = read_state_head(parent)
    require(state["house_id"] == council.APPROVED_HOUSE, "parent must be Emberhall")
    wake_policy.active_policy(state)
    require(state["council"]["owner_id"] == council.OWNER_ID, "parent is missing Steward authority")
    return state["maintenance"], head


def _verify_daughter(record: Record, state: dict) -> None:
    require(daughter_policy.KNOWN_DAUGHTERS.get(state["house_id"]) ==
            (record.ref(ANCHOR), council.APPROVED_HOUSE), "journal is not a listed daughter")
    require(CHECKPOINT_HEAD in record.journal_git("rev-list", "--first-parent", REF).decode().splitlines(),
            "Reedbank's journal must contain its 23-event checkpoint")


def _bootstrap(record: Record, parent: Record) -> dict:
    state = record.read_state()
    _verify_daughter(record, state)
    require("daughter_home" not in state, "daughter is already bootstrapped")
    require(record.root != (daughter.home(parent) / "house").resolve(),
            "set up Reedbank in its own checkout")
    inherited, parent_head = _parent_configuration(parent)
    source = wake_policy.source_snapshot(record.root)
    require(source["source_head"] == parent.git("rev-parse", "HEAD").decode().strip(),
            "initial Reedbank source must be the committed Emberhall HEAD")
    protected = inherited["protected_files"]
    names = protected.keys() | wake_policy.PROTECTED_FILES | daughter_policy.PROTECTED
    require(names <= source["files"].keys(), "Reedbank source is missing protected modules")
    flags = {key: inherited.get(key) is True for key in daughter_policy.FLAGS}
    flags["workspace_layout"] = "workspace_layout_sequence" in inherited
    config = {
        "migrations": sorted(inherited["migrations"]),
        "flags": flags,
        "parent_manifest_sha256": maintenance.fingerprint(protected),
        "source_sha256": source["source_sha256"],
        "protected_files": {name: source["files"][name] for name in sorted(names)},
        "wake": wake_policy.approval("Steward-authorized Reedbank home", source, prompt=daughter_policy.BOOTSTRAP_BRIEF),
    }
    return record.append(daughter_policy.OP, daughter_policy.OPERATOR, {
        "foundation": daughter.FOUNDATION, "parent": council.APPROVED_HOUSE,
        "parent_head": parent_head, "owner_id": council.OWNER_ID,
        "profile": dict(daughter_policy.PROFILE), "configuration": config,
        "configuration_sha256": daughter_policy.fingerprint(config),
    })


def bootstrap(record: Record, parent: Record) -> dict:
    """Owner-only admission, outside the resident mailbox."""
    owner_upgrade.authenticate_owner(check_bell=False)
    return _bootstrap(record, parent)


def _copy_checkout(parent: Record, journal: Path, target: Path, door_head: str | None) -> None:
    require(not target.exists(), "Reedbank home already exists")
    with tempfile.TemporaryDirectory(prefix=".reedbank-", dir=target.parent) as temporary:
        staging = Path(temporary) / "home"
        source_head = parent.git("rev-parse", "HEAD").decode().strip()
        subprocess.run(["git", "clone", "--quiet", "--no-local", "--single-branch", "--no-tags",
                        str(parent.root), str(staging)], check=True, capture_output=True)
        record = Record(staging)
        record.git("checkout", "--quiet", "-B", "main", source_head)
        record.git("remote", "remove", "origin")
        if journal.is_dir():
            bundle = Path(temporary) / "reedbank.bundle"
            Record(journal, checkpoint_dir=None).bundle(str(bundle))
        else:
            bundle = journal
        record.restore(str(bundle), daughter.FOUNDATION)
        state = record.read_state()
        _verify_daughter(record, state)
        require("daughter_home" not in state, "Reedbank is already bootstrapped")
        if door_head is not None:
            lineage = record.journal_git("rev-list", "--first-parent", REF).decode().splitlines()
            require(door_head in lineage, "the supplied journal would discard events from Reedbank's door")
        staging.rename(target)


def setup(parent_path: Path, journal: Path, target: Path) -> dict:
    owner_upgrade.authenticate_owner(check_bell=False)
    parent = parent_record(parent_path)
    _parent_configuration(parent)
    target = target.absolute()
    require(target == target.resolve() and target != parent.root and
            not target.is_relative_to(parent.root) and not target.is_relative_to(parent.common),
            "use a new, separate checkout for Reedbank")
    base = daughter.home(parent)
    with daughter.locked(base):
        moved = daughter.moved_home(base)
        if moved is None:
            door_repo = base / "house"
            door_head = None
            if door_repo.exists():
                _, _, door_head = daughter.opened(daughter.house(parent, base))
            _copy_checkout(parent, journal.resolve(strict=True), target, door_head)
            owner_upgrade.atomic_json(base / daughter.MOVED, {"home": str(target)})
        else:
            require(moved == target, f"Reedbank already lives at {moved}")
        record = Record(target)
        state = record.read_state()
        _verify_daughter(record, state)
        if daughter_policy.profile(state) is None:
            _bootstrap(record, parent)
        private = record.common / "house-home"
        if not (private / "active-runtime.json").exists():
            runtime.activate(record, daughter_policy.OPERATOR)
        selected = runtime.selected(record)
        launcher = renovation.write_launcher(private, parent_journal=parent.root)
        plist = private / f"{LABEL}.plist"
        search_path = os.pathsep.join(path for path in os.get_exec_path() if Path(path).is_absolute())
        plist.write_bytes(plistlib.dumps({
            "Label": LABEL, "ProgramArguments": [sys.executable, "-I", str(launcher)],
            "WorkingDirectory": str(record.root), "RunAtLoad": True, "KeepAlive": True,
            "EnvironmentVariables": {"PATH": search_path},
            "StandardOutPath": str(private / "reedbank.stdout.log"),
            "StandardErrorPath": str(private / "reedbank.stderr.log"),
        }))
        return {"home": str(record.root), "foundation": record.ref(ANCHOR), "head": record.ref(REF),
                "operator": daughter_policy.OPERATOR, "runtime": selected["entry"], "plist": str(plist)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("setup")
    command.add_argument("--parent", type=Path, required=True)
    command.add_argument("--daughter-journal", type=Path, required=True, help="Reedbank checkout or bundle")
    command.add_argument("--home", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(setup(args.parent, args.daughter_journal, args.home), indent=2))
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"daughter home: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
