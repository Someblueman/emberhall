"""Preflight the two host processes used by integration diagnostics."""

import errno
import subprocess
from functools import wraps


def host_integration_limit():
    commands = (
        ("ps", "-axo", "pid=,pgid=,stat="),
        ("/usr/bin/sandbox-exec", "-p",
         "(version 1)(allow default)(deny network*)", "/usr/bin/true"),
    )
    reasons = []
    for command in commands:
        try:
            subprocess.run(command, capture_output=True, text=True,
                           timeout=5, check=True)
        except PermissionError as exc:
            if exc.errno not in (errno.EPERM, errno.EACCES):
                raise
            reasons.append(f"{command[0]}: {exc.strerror}")
        except subprocess.CalledProcessError as exc:
            if (command[0] != "/usr/bin/sandbox-exec"
                    or exc.stderr.strip() != "sandbox-exec: sandbox_apply: Operation not permitted"):
                raise
            reasons.append(exc.stderr.strip())
    if reasons:
        return "room-limited: " + "; ".join(reasons)
    return None


def requires_host_integration(test):
    @wraps(test)
    def checked(case):
        reason = host_integration_limit()
        if reason is not None:
            case.skipTest(reason)
        return test(case)
    return checked
