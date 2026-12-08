"""Request complete journal pages during the transition to compact defaults."""

import subprocess
from pathlib import Path


def read_raw_page(
    argv: list[str], *, cwd: Path | None = None, timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    options = dict(capture_output=True, encoding="utf-8", cwd=cwd, timeout=timeout)
    reply = subprocess.run([*argv, "--raw"], **options)
    if reply.returncode == 2 and reply.stderr.strip() in {
        "house mailbox: invalid resident command arguments",
        "house mailbox: ValueError: invalid resident command arguments",
    }:
        # A client or coordinator pinned before compact defaults reads raw by default.
        return subprocess.run(argv, **options)
    return reply
