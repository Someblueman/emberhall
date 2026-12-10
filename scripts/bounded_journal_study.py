#!/usr/bin/env python3
"""Compare stock and bounded storage using only disposable journal and run copies."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple
from unittest.mock import patch
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house import mailbox, mailbox_archive as archive, run_transcripts, work_metrics
from house.governance import canonical
from house.housekeeping import OPENCODE_FILES
from house.life import CONTROLLER
from house.record import ANCHOR, REF, Record
from scripts import narrow_ledger_trial as narrow

DAY = 86400
TAIL = 256
DIAGNOSTIC_DAYS = 3
HOT_CAP = 1024 ** 3
TOTAL_BUDGET = 32 * 1024 ** 3
HORIZON = 30
DIAGNOSTICS = ("stdout.jsonl", *OPENCODE_FILES)
ARCHIVE_FILES = (archive.ARCHIVE_NAME, archive.MANIFEST_NAME, archive.LOCATOR_NAME)
HOT_RUN_KINDS = {"mailbox": "mailbox", "logs": "logs", "jobs": "jobs",
                 "stdout.jsonl": "stdout", "stderr.log": "stderr"}
HOT_RUN_KINDS.update({name + run_transcripts.SUFFIX: HOT_RUN_KINDS[name]
                      for name in run_transcripts.NAMES})
LIMITS = {"hot_bytes": HOT_CAP, "projected_total_bytes": TOTAL_BUDGET,
          "horizon_days": HORIZON, "diagnostic_days": DIAGNOSTIC_DAYS, "tail_events": TAIL}
FREE_RESERVE = 512 * 1024 ** 2


class ReplayFailure(ValueError):
    """A matched layout could not replay or differed at the same cut."""


def utc(value: str) -> float:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("sample dates require an explicit time zone")
    return stamp.timestamp()


def date(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def files(root: Path):
    """Enumerate regular files without following links or opening special files."""
    for path in sorted(root.rglob("*")):
        mode = path.lstat().st_mode
        if stat.S_ISREG(mode):
            yield path
        elif not stat.S_ISDIR(mode):
            raise ValueError("run copies must contain only regular files and directories")


class RunTreeFingerprint(NamedTuple):
    total_bytes: int
    file_sha256: str
    tree_sha256: str


def fingerprint_run_tree(root: Path) -> RunTreeFingerprint:
    tree_digest = sha256()
    file_rows: list[tuple[Path, int, str]] = []
    total = 0
    pending = [root]
    while pending:
        for path in sorted(pending.pop().iterdir()):
            relative = path.relative_to(root)
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                row = [relative.as_posix(), "directory"]
                pending.append(path)
            elif stat.S_ISREG(mode):
                size, checksum = archive.file_fingerprint(path)
                row = [relative.as_posix(), "file", size, checksum]
                file_rows.append((relative, size, checksum))
                total += size
            else:
                raise ValueError("run copies must contain only regular files and directories")
            tree_digest.update(canonical(row) + b"\n")

    # The existing study and receipt digests use different row orders.
    file_digest = sha256()
    for relative, size, checksum in sorted(file_rows):
        file_digest.update(canonical([relative.as_posix(), size, checksum]) + b"\n")
    return RunTreeFingerprint(total, file_digest.hexdigest(), tree_digest.hexdigest())


def fingerprint(root: Path) -> tuple[int, str]:
    result = fingerprint_run_tree(root)
    return result.total_bytes, result.file_sha256


def copy_tree(source: Path, dest: Path):
    # Disposable copies are writable even when the export is read-only.
    dest.mkdir()
    for folder, dirs, entries in os.walk(source):
        target = dest / Path(folder).relative_to(source)
        for name in dirs:
            (target / name).mkdir()
        for name in entries:
            shutil.copyfile(Path(folder) / name, target / name)


def external(path: Path) -> Path:
    resolved = path.resolve(strict=True)
    private_names = {".git", ".house-mailbox", ".house-residents", "house-home"}
    if (path.is_symlink() or resolved == ROOT or ROOT in resolved.parents
            or private_names.intersection(resolved.parts)):
        raise ValueError("use approved standalone copies outside source and live-store directories")
    return resolved


class Scratch:
    def __init__(self, root: Path):
        self.root = root
        self.peak = 0

    def observe(self):
        # Called before retiring any staged data. In each build phase the
        # packers stream new files into scratch and rename them in place.
        self.record(narrow.store_bytes(self.root))

    def record(self, size: int):
        self.peak = max(self.peak, size)

    def reserve(self, incoming: int):
        if shutil.disk_usage(self.root).free < FREE_RESERVE + incoming:
            raise ValueError("insufficient scratch space while preserving a 512 MiB free margin")


def pack(source: Record, head: str, target: Path, exclude: str | None = None):
    refs = f"{head}\n"
    if exclude:
        refs += f"^{exclude}\n"
    target.mkdir(parents=True, exist_ok=True)
    source.git("-c", "pack.writeReverseIndex=false", "pack-objects", "--revs",
               "--no-reuse-delta", str(target / "pack"), data=refs.encode())


def layout(source: Record, path: Path, commits: list[str], anchor: str,
           candidate: bool) -> tuple[Path, Path | None, int]:
    path.mkdir(exist_ok=True)
    record = narrow.new_record(path / "journal.git")
    objects = record.gitdir / "objects"
    # Keep a real tail even on short fixtures. The foundation is always sealed.
    sealed = max(1, len(commits) - TAIL) if candidate else 0
    cold = None
    if sealed:
        cold = path / "sealed"
        split = commits[sealed - 1]
        pack(source, split, cold / "pack")
        (objects / "info" / "alternates").write_text(
            os.path.relpath(cold, objects) + "\n", encoding="utf-8")
        if split != commits[-1]:
            pack(source, commits[-1], objects / "pack", split)
    else:
        pack(source, commits[-1], objects / "pack")
    record._publish_restored_refs(anchor, commits[-1])
    return record.root, cold, sealed


def verify_packs(root: Path):
    for index in sorted(root.glob("pack/*.idx")):
        subprocess.run(["git", "verify-pack", str(index)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def measure_replay(repo: Path, cold: Path | None):
    start = time.perf_counter()
    reader = Record(repo, checkpoint_dir=None)
    startup = reader.read_state()
    startup_seconds = time.perf_counter() - start
    start = time.perf_counter()
    warm = reader.read_state()
    warm_seconds = time.perf_counter() - start
    if warm != startup:
        raise ValueError("fresh and warm state reads disagree")
    del reader, warm

    start = time.perf_counter()
    verify_packs(repo / "objects")
    if cold is not None:
        verify_packs(cold)
    recovery_reader = Record(repo, checkpoint_dir=None)
    state, events, head = recovery_reader._verified_read()
    recovery_seconds = time.perf_counter() - start
    if startup != state:
        raise ValueError("state-only startup and full recovery disagree")
    return recovery_reader, state, events, head, {
        "startup_s": round(startup_seconds, 6), "warm_state_s": round(warm_seconds, 6),
        "verified_recovery_s": round(recovery_seconds, 6)}


def event_parity(stock, candidate) -> str:
    _, stock_state, stock_events, stock_head, _ = stock
    _, candidate_state, candidate_events, candidate_head, _ = candidate
    if stock_head != candidate_head or len(stock_events) != len(candidate_events):
        raise ReplayFailure("verified heads or event counts differ")
    digest = sha256()
    for sequence, (before, after) in enumerate(zip(stock_events, candidate_events), 1):
        raw = canonical(before)
        if raw != canonical(after):
            raise ReplayFailure(f"canonical event {sequence} differs")
        digest.update(raw + b"\n")
    if stock_state != candidate_state:
        raise ReplayFailure("reduced states differ")
    return digest.hexdigest()


def study_journal(scratch: Scratch, bundle: Path, anchor: str, head: str,
                  observed_at: float, since: float | None, *,
                  expected_bundle_sha256: str | None = None) -> tuple[dict, dict]:
    stock_path = scratch.root / "stock"
    candidate_path = scratch.root / "candidate"
    bundled = scratch.root / "input.bundle"
    if not bundle.is_file():
        raise ValueError("journal bundle must be a regular file")
    scratch.reserve(6 * bundle.stat().st_size)
    shutil.copyfile(bundle, bundled)
    bundle_bytes, bundle_sha256 = archive.file_fingerprint(bundled)
    if expected_bundle_sha256 is not None and bundle_sha256 != expected_bundle_sha256:
        raise ValueError("copied journal bundle differs from the expected receipt")
    source = narrow.new_record(scratch.root / "import.git")
    result = source.restore(str(bundled), anchor)
    if result["head"] != head:
        raise ValueError("bundle does not advertise the independently supplied head")
    _, _, commits = source._load_chain()
    stock_repo, _, _ = layout(source, stock_path, commits, anchor, False)
    candidate_repo, cold, sealed = layout(source, candidate_path, commits, anchor, True)
    scratch.observe()

    try:
        stock = measure_replay(stock_repo, None)
        candidate = measure_replay(candidate_repo, cold)
    except (ValueError, subprocess.CalledProcessError) as error:
        raise ReplayFailure(f"full verified replay failed: {error}") from error
    if stock[3] != head or candidate[3] != head:
        raise ReplayFailure("full recovery differs from the independently supplied head")
    digest = event_parity(stock, candidate)
    events = stock[2]
    if events[-1]["at"] > observed_at:
        raise ValueError("journal cut is later than the sample date")
    missing = "study-absent-receipt"
    while missing in stock[1]["receipts"]:
        missing += "-"
    requests = dict.fromkeys((events[sealed - 1]["id"], events[-1]["id"], missing))
    for request in requests:
        left = stock[0].read_receipt(request)[1:]
        right = candidate[0].read_receipt(request)[1:]
        expected = stock[1]["receipts"].get(request)
        if left != right or left != (expected, events[expected - 1] if expected else None):
            raise ReplayFailure("journal receipt lookup differs")

    sizes = {
        "stock": {"hot": narrow.store_bytes(stock_repo), "cold": 0},
        "candidate": {"hot": narrow.store_bytes(candidate_repo), "cold": narrow.store_bytes(cold)},
    }
    prior = None
    prior_count = bisect_right(events, since, key=lambda event: event["at"]) if since is not None else 0
    if 0 < prior_count < len(events):
        prior = {}
        for label in sizes:
            with tempfile.TemporaryDirectory(dir=scratch.root) as older:
                repo, old_cold, _ = layout(source, Path(older), commits[:prior_count], anchor,
                                           label == "candidate")
                prior[label] = {"hot": narrow.store_bytes(repo),
                                "cold": narrow.store_bytes(old_cold) if old_cold else 0}
                scratch.observe()
        prior.update({"head": commits[prior_count - 1], "events": prior_count,
                      "cut_at": date(events[prior_count - 1]["at"])})
    elif prior_count == len(events):
        prior = sizes | {"head": head, "events": prior_count, "cut_at": date(events[-1]["at"])}
    provenance = {
        "foundation": anchor, "head": head, "bundle_sha256": bundle_sha256, "bundle_bytes": bundle_bytes,
        "sampled_at": date(observed_at), "cut_at": date(events[-1]["at"]), "events": len(events),
        "ordered_events_sha256": digest, "sealed_events": sealed,
        "tail_events": len(events) - sealed, "receipt_checks": len(requests),
    }
    return {"source": provenance, "earlier_cut": prior, "bytes": sizes,
            "timings": {"stock": stock[4], "candidate": candidate[4]}}, stock[1]


def unpack_for_repack(old: Path, stage: Path, entries: list[dict]):
    """Stream an already verified archive into a new staging directory."""
    with zipfile.ZipFile(old / archive.ARCHIVE_NAME) as zipped:
        for entry in entries:
            name = entry["name"]
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipped.open(name) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)


def transcript_copies(run: Path):
    """List each physical copy, including ones the archive's precedence would hide."""
    for name in run_transcripts.NAMES:
        logical = run / name
        archived_name = "logs/" + name
        for path in (logical, run / archived_name):
            if path.is_file():
                yield archived_name, path, path
        packed = run_transcripts.packed_path(logical)
        if packed.is_file():
            yield archived_name, packed, run_transcripts.Transcript(packed, packed=True)


def stage_archive_file(name: str, source, target: Path):
    """Stage one payload file without ever overwriting different bytes.

    An unpacked archive entry and a new addition can name the same
    archived entry. Identical bytes are kept once; any other staged copy,
    including one with the same length but different content, fails before
    a single byte is written so both versions stay untouched.
    """
    if target.exists():
        if archive.file_fingerprint(target) != archive.file_fingerprint(source):
            raise ValueError(f"staged copy collides for archived entry {name}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(source, Path):
        shutil.copyfile(source, target)
    else:
        with target.open("xb") as output:
            for chunk in source.chunks(require_complete=True):
                output.write(chunk)


def repack_run(old: Path, entries: list[dict], additions: dict, scratch: Scratch, occupied: int):
    # Fingerprints use decoded lengths. Budget the staged payload and the ZIP
    # together, with headroom for stream expansion, file names and metadata.
    names = [(entry["name"], entry["bytes"]) for entry in entries]
    names.extend((name, size) for name, (_, size) in additions.items())
    block = os.statvfs(scratch.root).f_frsize
    payload_bytes = sum(((size + block - 1) // block + 1) * block for _, size in names)
    archive_bytes = sum(2 * size + 256 + 8 * len(name.encode("utf-8")) for name, size in names)
    scratch.reserve(payload_bytes + archive_bytes + 768 * 1024)
    with tempfile.TemporaryDirectory(dir=scratch.root) as staged:
        stage = Path(staged)
        payload = stage / "payload"
        payload.mkdir()
        if entries:
            unpack_for_repack(old, payload, entries)
        for name, (source, _) in additions.items():
            stage_archive_file(name, source, payload / name)
        replacement = stage / "replacement"
        archive.pack_closed_run(payload, replacement)
        archive.verify_archive_matches_source(payload, replacement)
        scratch.record(occupied + narrow.store_bytes(stage))
        if not old.exists():
            replacement.rename(old)
            return
        # Keep any other files in the archive directory. Restore the verified
        # files if publishing their replacements raises an I/O error.
        previous = stage / "previous"
        previous.mkdir()
        for name in ARCHIVE_FILES:
            os.link(old / name, previous / name)
        replaced = []
        try:
            for name in ARCHIVE_FILES:
                (replacement / name).replace(old / name)
                replaced.append(name)
        except OSError:
            for name in replaced:
                (previous / name).replace(old / name)
            raise


def install_archive(run: Path, scratch: Scratch, occupied: int, expired: bool) -> tuple[int, int]:
    """Verify every effective archive name before retiring any copied bytes."""
    old = archive.archive_dir_for(run)
    raw = run / "mailbox"
    entries = []
    if old.exists():
        archive.verify_archive(old)
        entries = archive.list_entries(old)
    if raw.exists() and not raw.is_dir():
        raise ValueError("raw mailbox must be a directory")
    if not raw.is_dir() and not entries:
        # A transcript-only archive must not make a missing mailbox look like
        # an observed one on a later read of these copies.
        return 0, 0
    raw_files = list(files(raw))
    transcripts = list(transcript_copies(run))
    sources = [(path.relative_to(run).as_posix(), path) for path in raw_files]
    sources.extend((name, source) for name, _, source in transcripts)
    expired_name = "logs/stdout.jsonl" if expired else None
    fingerprints = {entry["name"]: (entry["bytes"], entry["sha256"]) for entry in entries}
    additions = {}
    for name, source in sources:
        seen = fingerprints.get(name)
        actual = archive.file_fingerprint(source)
        if seen is not None and seen != actual:
            raise ValueError(f"copies disagree for archived entry {name}")
        if seen is None and name != expired_name:
            additions[name] = (source, actual[0])
        fingerprints[name] = actual

    kept_entries = [entry for entry in entries if entry["name"] != expired_name]
    archived_expiry = len(entries) != len(kept_entries)
    # When expiry would empty an existing archive, keep its witness of a
    # previously observed mailbox. The ordinary packer requires a payload.
    built = bool(additions or (kept_entries and archived_expiry))
    if built:
        repack_run(old, kept_entries, additions, scratch, occupied)
    if raw_files:
        shutil.rmtree(raw)
    removed = 0
    if built and archived_expiry:
        removed = next(entry["bytes"] for entry in entries if entry["name"] == expired_name)
    for name, path, _ in transcripts:
        if name == expired_name:
            removed += path.stat().st_size
        path.unlink()
    return int(built), removed


def receipt_ids(run: Path) -> set[str]:
    raw = run / "mailbox"
    old = archive.archive_dir_for(run)
    if raw.is_dir():
        names = (p.name for p in raw.iterdir() if p.is_file())
    elif old.is_dir():
        names = (name.removeprefix("mailbox/") for entry in archive.list_entries(old)
                 if (name := entry["name"]).startswith("mailbox/"))
    else:
        return set()
    return {name[:-5] for name in names if name.endswith(".json") and mailbox.ID.fullmatch(name[:-5])}


def lookup_witness(stock: Path, candidate: Path, keys: set[str]) -> bool:
    # File hashes cover all entries. Exercise the actual lookup path with one
    # readable receipt per run and match missing lookup on the same identifier.
    checked = False
    for key in sorted(keys):
        try:
            expected = mailbox.lookup_receipt(stock.parent, stock.name, key)
        except (OSError, ValueError):
            continue  # accounting still compares unreadable receipt counts
        if mailbox.lookup_receipt(candidate.parent, candidate.name, key) != expected:
            raise ValueError("closed-run receipt lookup differs")
        checked = True
        break
    missing = "0" * 64
    while missing in keys:
        missing = sha256(missing.encode()).hexdigest()
    for run in (stock, candidate):
        try:
            mailbox.lookup_receipt(run.parent, run.name, missing)
        except FileNotFoundError:
            continue
        raise ValueError("absent closed-run receipt unexpectedly resolved")
    return checked


def run_storage(run: Path) -> tuple[dict[str, int], Counter[str]]:
    """Account for every copied file using fixed categories safe to report."""
    archive_name = archive.archive_dir_for(run).name
    hot: Counter[str] = Counter()
    cold = 0
    for path in files(run):
        size = path.stat().st_size
        top = path.relative_to(run).parts[0]
        if top == archive_name:
            cold += size
        elif path.parent == run and top in OPENCODE_FILES:
            hot["opencode_database"] += size
        else:
            hot[HOT_RUN_KINDS.get(top, "other")] += size
    return {"hot": sum(hot.values()), "cold": cold}, hot


def read_manifest(source: Path) -> dict:
    path = source / "manifest.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("closed-run copies require a regular manifest.json")
    doc = json.loads(path.read_bytes())
    if (not isinstance(doc, dict) or doc.get("scope") not in ("sample", "complete")
            or not isinstance(doc.get("runs"), dict) or not isinstance(doc.get("copies"), dict)
            or not isinstance(doc.get("sampled_at"), str)
            or ("journal_head" in doc and
                (not isinstance(doc["journal_head"], str)
                 or not re.fullmatch(r"[0-9a-f]{40}", doc["journal_head"])))
            or any(not mailbox.RUN.fullmatch(name) or not isinstance(row, dict)
                   for name, row in doc["runs"].items())):
        raise ValueError("invalid closed-run copy manifest")
    allowed = {"manifest.json", "copies", *doc["runs"]}
    if set(source.iterdir()) - {source / name for name in allowed}:
        raise ValueError("closed-run copy contains an undeclared folder or file")
    return doc


def export_mailbox_gaps(source: Path, manifest: dict) -> dict:
    """Snapshot mailbox presence in the export before any trial copies.

    Classifies each manifest run the way scripts/bounded_journal_mailbox_gaps.py
    inventory does, so a rerun can tell whether a missing mailbox was already
    absent at export time instead of lost during the trial.
    """
    missing_directories = missing_mailboxes = copied = 0
    for run in sorted(manifest["runs"]):
        run_source = source / run
        if not run_source.is_dir():
            missing_directories += 1
            continue
        has_raw = (run_source / "mailbox").is_dir()
        has_archive = archive.archive_dir_for(run_source).is_dir()
        if has_raw or has_archive:
            copied += 1
        else:
            missing_mailboxes += 1
    return {"declared_runs": len(manifest["runs"]), "copied_mailbox_paths": copied,
            "missing_run_directories": missing_directories, "missing_mailboxes": missing_mailboxes}


def study_runs(scratch: Scratch, source: Path, manifest: dict, state: dict | None,
               observed_at: float, since: float | None, input_fingerprint: RunTreeFingerprint) -> dict:
    labels = ("stock", "candidate")
    sizes = {label: {"hot": 0, "cold": 0} for label in labels}
    hot_by_kind: dict[str, Counter[str]] = {label: Counter() for label in labels}
    additions = {label: {"hot": 0, "cold": 0} for label in labels}
    scratch.reserve(2 * input_fingerprint.total_bytes)
    export_gaps = export_mailbox_gaps(source, manifest)
    copies = source / "copies"
    if copies.exists() and not copies.is_dir():
        raise ValueError("additional retained copies must be in a directory")
    actual_copies = {path.name: path for path in copies.iterdir()} if copies.is_dir() else {}
    if actual_copies.keys() != manifest["copies"].keys():
        raise ValueError("additional retained copies differ from the manifest inventory")
    copied_sizes = {name: (path.stat().st_size if path.is_file() else narrow.store_bytes(path))
                    for name, path in actual_copies.items()}
    retained_copy_window = 0 if since is not None else None
    for name, when in manifest["copies"].items():
        if when is None:
            retained_copy_window = None
            continue
        if not isinstance(when, str):
            raise ValueError("retained copy has an invalid date")
        added = utc(when)
        if added > observed_at:
            raise ValueError("retained copy has an invalid date")
        if retained_copy_window is not None and added > since:
            retained_copy_window += copied_sizes[name]
    checks = {"runs": 0, "receipts": 0, "archives_built": 0, "missing_mailboxes": 0,
              "removed_diagnostic_bytes": 0, "runs_in_window": 0, "unmeasured_requests": 0,
              "nonempty_unwitnessed_mailboxes": 0, "measured_empty_mailboxes": 0,
              "measured_requests": 0, "mailbox_seconds": 0, "voluntary_seconds": 0}
    times = dict.fromkeys(labels, 0.0)
    for label in labels:
        dest = scratch.root / label / "runs"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / "manifest.json", dest / "manifest.json")
        manifest_bytes = (dest / "manifest.json").stat().st_size
        sizes[label]["hot"] += manifest_bytes
        hot_by_kind[label]["manifest"] = manifest_bytes
        if copies.is_dir():
            copy_tree(copies, dest / "copies")
            sizes[label]["cold"] += sum(copied_sizes.values())
    occupied = narrow.store_bytes(scratch.root)
    scratch.record(occupied)
    for run, row in sorted(manifest["runs"].items()):
        outcome = row.get("outcome")
        start, end, elapsed = (row.get(field) for field in ("started_at", "ended_at", "elapsed_seconds"))
        expire_allowed = row.get("expire_diagnostics")
        if (outcome not in ("success", "quota", "failed", "interrupted")
                or not all(work_metrics.finite(x) for x in (start, end, elapsed))
                or not start <= end <= observed_at or not math.isfinite(start + elapsed)
                or type(expire_allowed) is not bool):
            raise ValueError("invalid closed-run outcome, accounting window or diagnostic disposition")
        if state is not None:
            original = state.get("life", {}).get("runs", {}).get(run, {})
            if (original.get("status") != "completed"
                    or any(original.get(f) != row[f] for f in
                           ("started_at", "ended_at", "elapsed_seconds", "outcome"))):
                raise ValueError("closed-run outcome or dates differ from the verified journal")
        stock, candidate = (scratch.root / label / "runs" / run for label in labels)
        run_source = source / run
        if not run_source.is_dir():
            raise ValueError("manifest names a missing copied run")
        copied_bytes = narrow.store_bytes(run_source)
        scratch.reserve(2 * copied_bytes)
        for dest in (stock, candidate):
            copy_tree(run_source, dest)
        staged_bytes = occupied + 2 * copied_bytes
        scratch.record(staged_bytes)
        old = archive.archive_dir_for(stock)
        if old.exists():
            began = time.perf_counter()
            archive.verify_archive(old)
            times["stock"] += time.perf_counter() - began
        mailbox_present = (stock / "mailbox").is_dir() or old.is_dir()
        if not mailbox_present:
            checks["missing_mailboxes"] += 1
        expired = (state is not None and outcome == "success" and expire_allowed
                   and observed_at - end >= DIAGNOSTIC_DAYS * DAY)
        built, removed = install_archive(candidate, scratch, staged_bytes, expired)
        checks["archives_built"] += built
        checks["removed_diagnostic_bytes"] += removed
        if expired:
            for name in DIAGNOSTICS:
                path = candidate / name
                if path.is_file():
                    checks["removed_diagnostic_bytes"] += path.stat().st_size
                    path.unlink()
        old = archive.archive_dir_for(candidate)
        if old.is_dir():
            began = time.perf_counter()
            archive.verify_archive(old)
            times["candidate"] += time.perf_counter() - began
        keys = receipt_ids(stock)
        if keys != receipt_ids(candidate):
            raise ValueError("closed-run receipt key set differs")
        baseline = work_metrics.waiting(stock.parent, run, start, start + elapsed)
        measured = work_metrics.waiting(candidate.parent, run, start, start + elapsed)
        if baseline != measured or baseline.get("unavailable"):
            raise ValueError("closed-run waiting accounting differs or is unavailable")
        checks["unmeasured_requests"] += baseline["unmeasured_requests"]
        for field in ("measured_requests", "mailbox_seconds", "voluntary_seconds"):
            checks[field] += baseline[field]
        checks["measured_empty_mailboxes"] += mailbox_present and not keys
        witness = lookup_witness(stock, candidate, keys)
        checks["receipts"] += witness
        checks["nonempty_unwitnessed_mailboxes"] += bool(keys) and not witness
        checks["runs"] += 1
        in_window = since is not None and end > since
        checks["runs_in_window"] += in_window
        for label, dest in zip(labels, (stock, candidate)):
            retained, hot = run_storage(dest)
            hot_by_kind[label].update(hot)
            for group, amount in retained.items():
                sizes[label][group] += amount
                occupied += amount
                if in_window:
                    additions[label][group] += amount
    if fingerprint_run_tree(source) != input_fingerprint:
        raise ValueError("closed-run source changed during the trial")
    scratch.observe()
    return {"source": {"sha256": input_fingerprint.file_sha256, "bytes": input_fingerprint.total_bytes,
                       "tree_sha256": input_fingerprint.tree_sha256, "scope": manifest["scope"],
                       "sampled_at": date(observed_at), "declared_journal_head": manifest.get("journal_head")},
            "bytes": sizes,
            "hot_bytes_by_kind": {label: dict(hot_by_kind[label]) for label in labels},
            "closed_in_window_bytes": additions if since is not None else None,
            "additional_retained_copies": {"count": len(copied_sizes), "bytes": sum(copied_sizes.values()),
                                           "added_in_window_bytes": retained_copy_window},
            "archive_verification_s": {label: round(seconds, 6) for label, seconds in times.items()},
            "export_gaps": export_gaps,
            "checks": checks}


def fixture(root: Path) -> tuple[Path, str, str, Path, float, float]:
    """Build a dated full bundle and a mix of raw and prepacked closed runs."""
    root.mkdir()
    runs = root / "closed"
    runs.mkdir()
    writer = narrow.new_record(root / "writer.git")
    observed_at = utc("2026-12-08T12:00:00+00:00")
    since = observed_at - 7 * DAY
    git_date = "2026-12-01T00:00:00+00:00"
    with patch.dict(os.environ, {"GIT_AUTHOR_DATE": git_date, "GIT_COMMITTER_DATE": git_date}):
        foundation_at = since - DAY - 3600
        with patch("house.record.time.time", return_value=foundation_at), patch(
                "house.record.uuid.uuid4", side_effect=[uuid.UUID(int=1), uuid.UUID(int=2)]):
            found = writer.found("Bounded storage fixture", "Only the fixture's journal is written.")
        with patch("house.record.time.time", return_value=foundation_at):
            writer.append("arrive", CONTROLLER, {"name": "Fixture controller"}, "fixture-controller")
        rows = {}
        for number, days_ago in enumerate((8, 5, 1, 0), 1):
            run = format(number, "032x")
            start = observed_at - days_ago * DAY - 120
            end = start + 90
            with patch("house.record.time.time", return_value=start):
                writer.append("life", CONTROLLER, {"kind": "run-start", "run": run,
                              "resident": "resident-" + run, "agent": "codex", "model": "gpt-6.1-sol",
                              "source_head": "a" * 40, "workspace": "residents/" + run,
                              "policy_revision": "baseline", "mode": "work"}, f"start-{number}")
            with patch("house.record.time.time", return_value=end):
                writer.append("life", CONTROLLER, {"kind": "run-finish", "run": run, "outcome": "success",
                              "exit_code": 0, "usage": {"total_tokens": 100},
                              "elapsed_seconds": 90}, f"finish-{number}")
            rows[run] = {"started_at": start, "ended_at": end, "elapsed_seconds": 90,
                         "outcome": "success", "expire_diagnostics": number != 2}
            folder = runs / run
            (folder / "mailbox").mkdir(parents=True)
            (folder / "jobs").mkdir()
            (folder / "jobs" / "result.json").write_bytes(canonical({"result": "retained"}))
            (folder / "stdout.jsonl").write_bytes(b"diagnostic for completed run\n" * 500)
            (folder / "opencode.db").write_bytes(b"synthetic database\n" * 500)
            if number != 4:  # an explicitly empty mailbox is measured zero
                for key, begin, stop, verb in ((1, 1, 20, "read"), (2, 10, 30, "wait")):
                    receipt = {"request": {"argv": [verb]}, "queued_at": start + begin,
                               "response_ready_at": start + stop, "response": {"text": "example " * 100}}
                    (folder / "mailbox" / (format(key, "064x") + ".json")).write_bytes(canonical(receipt))
            if number == 1:
                archive.pack_closed_run(folder, archive.archive_dir_for(folder))
                shutil.rmtree(folder / "mailbox")
                (folder / "stdout.jsonl").unlink()
        with patch("house.record.time.time", return_value=observed_at - 1):
            for number in range(TAIL + 5):
                writer.append("say", CONTROLLER, {"text": f"fixture journal event {number}"},
                              f"fixture-say-{number}")

    bundle = root / "fixture.bundle"
    exported = writer.bundle(str(bundle))
    manifest = {"sampled_at": date(observed_at), "journal_head": exported["head"],
                "scope": "complete", "runs": rows,
                "copies": {"retained-copy": date(observed_at - DAY)}}
    (runs / "manifest.json").write_bytes(canonical(manifest))
    (runs / "copies").mkdir()
    (runs / "copies" / "retained-copy").write_bytes(b"Retained copy counted on both sides.\n")
    return bundle, found["anchor"], exported["head"], runs, observed_at, since


def summarize(journal: dict | None, runs: dict | None, days: float | None,
              fixture_input: bool, peak: int) -> dict:
    stock_and_candidate = {}
    copy_window = runs["additional_retained_copies"]["added_in_window_bytes"] if runs else None
    copy_rate = copy_window / days if copy_window is not None and days else None
    for label in ("stock", "candidate"):
        directions = ("hot", "cold")
        included = {group: sum(side["bytes"][label][group] for side in (journal, runs) if side)
                    for group in directions}
        included["total"] = included["hot"] + included["cold"]
        prior = journal["earlier_cut"] if journal else None
        journal_rate = ({group: (journal["bytes"][label][group] - prior[label][group]) / days
                         for group in directions} if days and prior else None)
        run_rate = ({group: runs["closed_in_window_bytes"][label][group] / days
                     for group in directions} if days and runs else None)
        projected = None
        if journal_rate is not None and run_rate is not None and copy_rate is not None:
            # Charge all new retained run bytes, including young diagnostics.
            # Charge new copies at their observed rate and give no credit for journal shrinkage.
            daily = max(0, sum(journal_rate.values())) + sum(run_rate.values()) + copy_rate
            projected = math.ceil(included["total"] + HORIZON * daily)
        stock_and_candidate[label] = {
            "included_bytes": included,
            "hot_bytes_over_cap": max(0, included["hot"] - HOT_CAP),
            "net_journal_bytes_per_day": {k: round(v, 2) for k, v in journal_rate.items()}
            if journal_rate is not None else None,
            "closed_cohort_bytes_per_day": {k: round(v, 2) for k, v in run_rate.items()}
            if run_rate is not None else None,
            "additional_copy_bytes_per_day": round(copy_rate, 2) if copy_rate is not None else None,
            "projected_total_bytes": projected,
        }

    complete = bool(journal and runs and runs["source"]["scope"] == "complete")
    size_complete = complete and not runs["checks"]["missing_mailboxes"]
    covered = (size_complete and runs["checks"]["receipts"] > 0
               and not runs["checks"]["nonempty_unwitnessed_mailboxes"])
    candidate = stock_and_candidate["candidate"]
    projected = candidate["projected_total_bytes"]
    if (candidate["hot_bytes_over_cap"]
            or candidate["included_bytes"]["total"] > TOTAL_BUDGET
            or (size_complete and projected is not None and projected > TOTAL_BUDGET)):
        size = "fail"
    elif size_complete and projected is not None:
        size = "pass"
    else:
        size = "unverified"
    return {
        "input": "fixture" if fixture_input else "approved-copies",
        "checks": {"coverage": "pass" if covered else "unverified",
                   "replay": "pass" if journal else "unverified", "size": size},
        "limits": LIMITS,
        "scratch_peak_observed_bytes": peak,
        "journal": journal,
        "closed_runs": runs,
        "export_gaps": runs["export_gaps"] if runs else None,
        **stock_and_candidate,
    }


def run_study(root: Path, *, bundle: Path | None, anchor: str | None, head: str | None,
              runs: Path | None, observed_at: float | None, since: float | None,
              fixture_input: bool = False, expected_runs_tree: str | None = None,
              expected_bundle_sha256: str | None = None) -> dict:
    scratch = Scratch(root)
    if fixture_input:
        bundle, anchor, head, runs, observed_at, since = fixture(root / "fixture")
        scratch.observe()
    manifest = read_manifest(runs) if runs else None
    if manifest is not None:
        manifest_at = utc(manifest["sampled_at"])
        if observed_at is not None and observed_at != manifest_at:
            raise ValueError("journal and run copies must have the same sample date")
        if bundle is not None and manifest.get("journal_head", head) != head:
            raise ValueError("closed-run manifest and journal bundle name different heads")
        observed_at = manifest_at
    if observed_at is None or (since is not None and since >= observed_at):
        raise ValueError("provide a sample date later than the start of the measured window")
    scratch.reserve(0)
    run_input = fingerprint_run_tree(runs) if runs is not None else None
    if expected_runs_tree is not None and (run_input is None or run_input.tree_sha256 != expected_runs_tree):
        raise ValueError("closed-run tree differs from the expected receipt")
    journal = state = closed_runs = None
    if bundle is not None:
        journal, state = study_journal(scratch, bundle, anchor, head, observed_at, since,
                                       expected_bundle_sha256=expected_bundle_sha256)
    if runs is not None and run_input is not None:
        closed_runs = study_runs(scratch, runs, manifest, state, observed_at, since, run_input)
    days = (observed_at - since) / DAY if since is not None else None
    report = summarize(journal, closed_runs, days, fixture_input, scratch.peak)
    report["window"] = {"sampled_at": date(observed_at), "since": date(since) if since is not None else None,
                        "days": days}
    return report


def print_report(report: dict) -> None:
    # Compact JSON with one line per section, including raw timings for reruns.
    rows = [f"  {json.dumps(key)}: {json.dumps(value, sort_keys=True)}" for key, value in report.items()]
    print("{\n" + ",\n".join(rows) + "\n}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true", help="use the built-in dated fixture")
    parser.add_argument("--journal", type=Path, help="approved full journal bundle copied outside source")
    parser.add_argument("--anchor", help="independently recorded foundation SHA-1")
    parser.add_argument("--head", help="independently recorded journal head SHA-1")
    parser.add_argument("--runs", type=Path, help="approved standalone closed-run copies with manifest.json")
    parser.add_argument("--expect-runs-tree", help="expected closed-run tree SHA-256 from the approved receipt")
    parser.add_argument("--expect-bundle-sha256", help="expected journal bundle SHA-256 from the approved receipt")
    parser.add_argument("--sampled-at", help="ISO-8601 timestamp with timezone; required for journal-only")
    parser.add_argument("--since", help="earlier ISO-8601 timestamp for the growth observation")
    args = parser.parse_args()
    copied = (args.journal, args.runs, args.anchor, args.head, args.sampled_at, args.since,
              args.expect_runs_tree, args.expect_bundle_sha256)
    if (args.fixture and any(copied)) or (not args.fixture and not (args.journal or args.runs)):
        parser.error("choose --fixture or one or both kinds of approved copies")
    if args.journal is not None:
        if not all(re.fullmatch(r"[0-9a-f]{40}", value or "") for value in (args.anchor, args.head)):
            parser.error("--journal requires independently recorded --anchor and --head")
        if args.runs is None and args.sampled_at is None:
            parser.error("--journal without --runs requires --sampled-at")
    elif args.anchor is not None or args.head is not None:
        parser.error("--anchor and --head require --journal")
    if args.expect_runs_tree is not None and (args.runs is None or not re.fullmatch(r"[0-9a-f]{64}", args.expect_runs_tree)):
        parser.error("--expect-runs-tree requires --runs and a full SHA-256")
    if args.expect_bundle_sha256 is not None and (
            args.journal is None or not re.fullmatch(r"[0-9a-f]{64}", args.expect_bundle_sha256)):
        parser.error("--expect-bundle-sha256 requires --journal and a full SHA-256")
    try:
        scratch_dir = external(Path(tempfile.gettempdir()).resolve())
        bundle = external(args.journal) if args.journal is not None else None
        runs = external(args.runs) if args.runs is not None else None
        with tempfile.TemporaryDirectory(prefix="bounded-journal-", dir=scratch_dir) as directory:
            report = run_study(Path(directory), bundle=bundle, anchor=args.anchor, head=args.head,
                               runs=runs, observed_at=utc(args.sampled_at) if args.sampled_at else None,
                               since=utc(args.since) if args.since else None, fixture_input=args.fixture,
                               expected_runs_tree=args.expect_runs_tree,
                               expected_bundle_sha256=args.expect_bundle_sha256)
    except (OSError, ValueError, OverflowError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        replay = "fail" if isinstance(error, ReplayFailure) else "unverified"
        print_report({"checks": {"coverage": "fail", "replay": replay, "size": "unverified"},
                      "limits": LIMITS, "error": str(error)})
        return 1
    print_report(report)
    return int("fail" in report["checks"].values())


if __name__ == "__main__":
    sys.exit(main())
