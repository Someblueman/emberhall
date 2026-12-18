#!/usr/bin/env python3
"""Measure marginal APFS allocation through the actual private room entry point."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from unittest.mock import patch

from house.home_work import _clone_room, _refresh_seed, git, room

MIB = 1024 * 1024
SAMPLES = 3
FSOPT_ATTR_CMN_EXTENDED = 0x20
ATTR_CMNEXT_PRIVATESIZE = 0x08


class AttrList(ctypes.Structure):
    """Darwin sys/attr.h request layout."""

    _fields_ = [
        ("bitmapcount", ctypes.c_uint16),
        ("reserved", ctypes.c_uint16),
        ("commonattr", ctypes.c_uint32),
        ("volattr", ctypes.c_uint32),
        ("dirattr", ctypes.c_uint32),
        ("fileattr", ctypes.c_uint32),
        ("forkattr", ctypes.c_uint32),
    ]


def file_allocations(root):
    """Return private and total allocated file data while all clones still exist."""
    getattrlist = ctypes.CDLL(None, use_errno=True).getattrlist
    getattrlist.argtypes = (
        ctypes.c_char_p, ctypes.POINTER(AttrList), ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_ulong,
    )
    getattrlist.restype = ctypes.c_int
    request = AttrList(bitmapcount=5, forkattr=ATTR_CMNEXT_PRIVATESIZE)
    layout = struct.Struct("=Iq")
    buffer = ctypes.create_string_buffer(layout.size)
    private_bytes = allocated_bytes = 0
    for path in root.rglob("*"):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            continue
        result = getattrlist(os.fsencode(path), ctypes.byref(request), buffer,
                             len(buffer), FSOPT_ATTR_CMN_EXTENDED)
        if result:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error), path)
        length, private = layout.unpack(buffer)
        allocated = info.st_blocks * 512
        if length != layout.size or not 0 <= private <= allocated:
            raise ValueError(f"unexpected APFS private allocation for {path.name}")
        private_bytes += private
        allocated_bytes += allocated
    return private_bytes, allocated_bytes


def setup(root):
    source = root / "source"
    source.mkdir()
    git(source, "init", "--quiet", "-b", "main")
    with (source / "payload").open("wb") as stream:
        for _ in range(48):
            stream.write(os.urandom(MIB))
    git(source, "add", "payload")
    git(source, "-c", "commit.gpgsign=false", "-c", "user.name=Copy trial",
        "-c", "user.email=copy-trial@local", "commit", "--quiet", "-m", "Fixture")
    private = source / ".git" / "house-home"
    private.mkdir()
    record = SimpleNamespace(root=source, common=source / ".git", read_state=dict)
    return record, private, git(source, "rev-parse", "HEAD")


def baseline(source, target, head):
    git(source, "clone", "--quiet", "--no-local", "--single-branch", "--no-tags",
        str(source), str(target))
    target.chmod(0o700)
    git(target, "checkout", "--quiet", "--detach", head)
    git(target, "remote", "remove", "origin")


def trial(root, control):
    record, private, head = setup(root)
    first_room_bytes = None
    if not control:
        first = room(record, private, "warmup", head)
        # Count shared file extents once as the cost to populate a cold seed.
        # Measure immediately, before additional warm rooms can share those extents.
        _, first_room_bytes = file_allocations(first)

    samples = []
    for index in range(SAMPLES):
        standard = root / f"baseline-{index}"
        baseline(record.root, standard, head)
        if control:
            candidate = root / f"control-{index}"
            baseline(record.root, candidate, head)
        else:
            candidate = room(record, private, f"room-{index}", head)
        standard_private, standard_allocated = file_allocations(standard)
        candidate_private, candidate_allocated = file_allocations(candidate)
        if standard_private < 48 * MIB or standard_private != standard_allocated:
            raise ValueError("independent Git clone did not provide an unshared baseline")
        samples.append({
            "baseline_private_bytes": standard_private,
            "room_private_bytes": candidate_private,
            "room_allocated_bytes_including_shared": candidate_allocated,
        })

    ratios = [sample["room_private_bytes"] / sample["baseline_private_bytes"]
              for sample in samples]
    if max(ratios) < 0.15:
        decision = "meets_85_percent_savings_target"
    elif min(ratios) > 0.30:
        decision = "fails_70_percent_minimum"
    else:
        decision = "inconclusive_at_project_thresholds"
    return {
        "control": control,
        "fixture_payload_bytes": 48 * MIB,
        "first_room_allocated_bytes_including_shared": first_room_bytes,
        "samples": samples,
        "room_to_baseline_ratios": ratios,
        "decision": decision,
    }


def changed_source_trial(root):
    record, private, head = setup(root)
    control_common = root / "control"
    control_private = control_common / "house-home"
    control_private.mkdir(parents=True)
    control = SimpleNamespace(root=record.root, common=control_common, read_state=dict)
    older_rooms = [room(record, private, "warmup", head),
                   room(control, control_private, "warmup", head)]
    for older in older_rooms:
        (older / "private-edit").write_text("keep this edit")

    def prepare(owner, store, name):
        start = perf_counter()
        result = room(owner, store, name, head)
        elapsed = perf_counter() - start
        if git(result, "rev-parse", "HEAD") != head or (result / "update").read_bytes() != update:
            raise ValueError("room does not contain requested source")
        room_private, _ = file_allocations(result)
        shutil.rmtree(result)
        return elapsed, room_private

    def measure(owner, store, name):
        elapsed, room_private = prepare(owner, store, name)
        # Once the new room is removed, extents shared only within the new
        # pair appear once in the seed. Old rooms stay open for this reading.
        seed_private, _ = file_allocations(store / "room-seed/source")
        return elapsed, room_private + seed_private

    rows = {name: [] for name in ("rebuild", "refresh", "forced_fallback", "plain_fallback")}
    for index in range(SAMPLES):
        if index:
            older_rooms.extend([room(record, private, f"old-{index}", head),
                                room(control, control_private, f"old-{index}", head)])
        update = bytes([index]) * 4096
        (record.root / "update").write_bytes(update)
        git(record.root, "add", "update")
        git(record.root, "-c", "commit.gpgsign=false", "-c", "user.name=Copy trial",
            "-c", "user.email=copy-trial@local", "commit", "--quiet", "-m", f"Update {index}")
        head = git(record.root, "rev-parse", "HEAD")

        def fail_refresh(*args):
            _refresh_seed(*args)
            raise OSError("injected failure after refresh")

        with patch("house.home_work._refresh_seed", side_effect=fail_refresh) as refresh:
            rows["forced_fallback"].append(prepare(record, private, "forced"))
            refresh.assert_called_once()
        plain = root / "plain"
        start = perf_counter()
        _clone_room(record.root, plain, head)
        elapsed = perf_counter() - start
        rows["plain_fallback"].append((elapsed, file_allocations(plain)[0]))
        shutil.rmtree(plain)

        with patch("house.home_work._refresh_seed", wraps=_refresh_seed) as refresh, patch(
            "house.home_work._clone_room", side_effect=AssertionError("unexpected rebuild")
        ):
            rows["refresh"].append(measure(record, private, "refresh"))
            refresh.assert_called_once()
        with patch("house.home_work._can_refresh_seed", return_value=False), patch(
            "house.home_work._clone_room", wraps=_clone_room
        ) as rebuild:
            rows["rebuild"].append(measure(control, control_private, "rebuild"))
            rebuild.assert_called_once()
    if any((older / "private-edit").read_text() != "keep this edit" for older in older_rooms[:2]):
        raise ValueError("older room lost private edits")

    report = {
        path: {"samples": len(samples), "median_seconds": median(time for time, _ in samples),
               "median_bytes": median(size for _, size in samples)}
        for path, samples in rows.items()
    }
    refresh, rebuild = report["refresh"], report["rebuild"]
    report["savings"] = 1 - refresh["median_bytes"] / rebuild["median_bytes"]
    report["passes"] = (report["savings"] >= 0.70
                        and refresh["median_seconds"] <= rebuild["median_seconds"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=Path(tempfile.gettempdir()),
                        help="existing directory on the APFS volume to sample")
    parser.add_argument("--control", action="store_true",
                        help="compare independent Git clones against themselves")
    parser.add_argument("--changed-source", action="store_true",
                        help="compare refresh and rebuild with older rooms retained")
    args = parser.parse_args()
    parent = args.parent.resolve()
    if (sys.platform != "darwin" or subprocess.run(
            ["df", "-T", "apfs", str(parent)], capture_output=True).returncode):
        parser.error("--parent must be on an APFS volume")
    with tempfile.TemporaryDirectory(prefix="house-cow-trial-", dir=parent) as folder:
        report = (changed_source_trial(Path(folder)) if args.changed_source
                  else trial(Path(folder), args.control))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
