"""Identify the installed coordinator from its supervisor PID on the trusted Mac."""

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat
import subprocess

from house.service_trace import runtime_identity
from house.watch_recovery import file_identity
from scripts.mailbox_installed_capture import Process


def _process_start(pid, command):
    result = subprocess.run(
        ["/bin/ps", "-ww", "-p", str(pid), "-o", "uid=", "-o", "lstart=", "-o", "command="],
        env={"LC_ALL": "C", "TZ": "UTC"}, capture_output=True, text=True, timeout=5,
    )
    row = re.fullmatch(
        r"\s*(\d+)\s+[A-Z][a-z]{2} ([A-Z][a-z]{2}) +(\d{1,2}) "
        r"(\d{2}:\d{2}:\d{2}) (\d{4}) +([^\r\n]+)\n?",
        result.stdout,
    )
    if result.returncode or row is None:
        raise ValueError("supervised coordinator process is unavailable")
    uid, month, day, clock, year, observed_command = row.groups()
    if int(uid) != os.geteuid() or observed_command != command:
        raise ValueError("supervised process is not the pinned coordinator launch")
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(month) + 1
    started = datetime.fromisoformat(f"{year}-{month:02}-{int(day):02}T{clock}").replace(tzinfo=timezone.utc)
    # ps reports whole seconds. Start conservatively after the reported second.
    return started.timestamp() + 1


def _archive_identity(entry):
    info = entry.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError("expected an owner-controlled regular runtime archive")
    return file_identity(info)


def installed_process_observer(*, pid, python, repo, entry, expected_archive):
    """Build a read-only observer for one already-running, supervisor-selected PID.

    Use the launch spelling of each absolute path and a digest from the
    verified installation, independent of the trace and current selection.
    """
    if type(pid) is not int or pid < 1:
        raise ValueError("expected a positive coordinator PID")
    if not isinstance(expected_archive, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_archive):
        raise ValueError("expected an independently pinned archive digest")
    python, repo, entry = map(Path, (python, repo, entry))
    if not all(path.is_absolute() for path in (python, repo, entry)):
        raise ValueError("expected absolute coordinator launch paths")
    if not entry.name.startswith("runtime-") or entry.suffix != ".pyz":
        raise ValueError("expected a pinned coordinator archive")
    command = f"{python} -I {entry} home --repo {repo} --runtime {entry} --publish serve"
    verified_identity = None
    started_at = None

    def observe():
        nonlocal started_at, verified_identity
        observed_start = _process_start(pid, command)
        identity = _archive_identity(entry)
        if verified_identity is None:
            digest, _ = runtime_identity(entry, entry)
            if digest != expected_archive:
                raise ValueError("executing archive digest differs from the installation")
            if _archive_identity(entry) != identity:
                raise ValueError("executing archive changed while being verified")
            if _process_start(pid, command) != observed_start:
                raise ValueError("supervised coordinator changed while being verified")
            verified_identity, started_at = identity, observed_start
        if identity != verified_identity:
            raise ValueError("executing archive changed after verification")
        if observed_start != started_at:
            raise ValueError("supervised coordinator was replaced")
        return Process(pid, started_at, expected_archive, entry.parent)

    return observe
