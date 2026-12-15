"""Publish one verified held study copy to the approved recipient scratch."""
from __future__ import annotations

import os
from os.path import lexists
from pathlib import Path
import shutil
import stat
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Callable

from .governance import canonical
from .record import Record
from .study_copy_access import StudyCopyApproval, require_access


class DeliveryRefused(Exception):
    """A delivery was not performed. ``reason`` names the failed guard."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _read_receipt(receipt_of: Callable[[Path], dict], path: Path, label: str) -> dict:
    try:
        return receipt_of(path)
    except (OSError, ValueError, CalledProcessError) as error:
        raise DeliveryRefused(f"{label} copy cannot be read: {error}") from error


def deliver(record: Record, approval: StudyCopyApproval | None, *, resident: str, run: str,
            hold_dir: Path, expected_receipt: dict, recipient_scratch: Path,
            receipt_of: Callable[[Path], dict], read_only: bool = False) -> dict:
    """Publish ``recipient_scratch/study-copy`` and return provisioning measurements.

    The controller supplies the held copy, receipt, and pre-created private scratch
    assigned to the authenticated run. Keep the scratch under controller control
    until publication. The receipt callback is the standalone study input checker.
    """
    started = perf_counter()
    try:
        require_access(record, approval, resident=resident, run=run, held_receipt=expected_receipt)
    except ValueError as error:
        raise DeliveryRefused(str(error)) from error

    try:
        mode = recipient_scratch.lstat().st_mode
        scratch = recipient_scratch.resolve(strict=True)
        source = record.root.resolve()
        held_path = hold_dir.resolve(strict=True)
    except OSError as error:
        raise DeliveryRefused(f"recipient scratch or held copy is unavailable: {error}") from error
    if (not stat.S_ISDIR(mode) or mode & 0o077 or scratch.is_relative_to(source)
            or {".git", ".house-mailbox", ".house-residents", "house-home"}.intersection(scratch.parts)
            or scratch.is_relative_to(held_path)):
        raise DeliveryRefused("recipient scratch must be a private directory outside source and live stores")

    dest = scratch / "study-copy"
    if lexists(dest):
        raise DeliveryRefused("study copy destination already exists")
    expected = canonical(expected_receipt)
    held = _read_receipt(receipt_of, hold_dir, "held")
    if canonical(held) != expected:
        raise DeliveryRefused("held copy receipt differs from the approved receipt")

    try:
        with TemporaryDirectory(prefix=".study-copy-", dir=scratch) as temporary:
            staged = Path(temporary) / "study-copy"
            shutil.copytree(hold_dir, staged, symlinks=True)
            verified = _read_receipt(receipt_of, staged, "staged")
            if canonical(verified) != expected:
                raise DeliveryRefused("staged copy receipt differs from the approved receipt")

            if read_only:
                for root, _dirs, files in os.walk(staged, topdown=False):
                    folder = Path(root)
                    for name in files:
                        path = folder / name
                        mode = path.lstat().st_mode
                        # Never follow a link swapped in after verification.
                        if stat.S_ISREG(mode):
                            path.chmod(mode & ~0o222, follow_symlinks=False)
                    if folder != staged:
                        mode = folder.lstat().st_mode
                        if stat.S_ISDIR(mode):
                            folder.chmod(mode & ~0o222, follow_symlinks=False)

            with record.locked():
                require_access(record, approval, resident=resident, run=run, held_receipt=verified)
                if lexists(dest):
                    raise DeliveryRefused("study copy destination already exists")

                # copytree preserves the held root's mode, and macOS requires
                # owner write access to move a directory between parents.
                held_mode = stat.S_IMODE(staged.stat().st_mode)
                move_mode = held_mode | stat.S_IWUSR
                published_mode = held_mode & ~0o222 if read_only else held_mode
                if move_mode != held_mode:
                    staged.chmod(move_mode)
                staged.rename(dest)
                if published_mode != move_mode:
                    try:
                        dest.chmod(published_mode)
                    except OSError:
                        dest.rename(staged)
                        raise
    except (OSError, ValueError) as error:
        raise DeliveryRefused(f"delivery failed: {error}") from error

    return {
        "provisioning_seconds": perf_counter() - started,
        "retained_bytes": verified["logical_bytes"],
        "journal_head": verified["journal_head"],
    }
