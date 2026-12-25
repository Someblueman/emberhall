"""Cross-tick cache for committed review probes and retained-source checks.

Projects:
- house-choice-20261214-leaf-row-or-cached-review-probes
- house-choice-20261226-coordinator-tick-cost

Repeated evidence probes of the same committed diff (``base`` plus
``commit``) and retained-source archive repeat Git subprocesses per
coordinator tick for every pending review. Successful probes are
remembered here for a short time while every filesystem, ref, object,
and Git configuration input matches; failures are never cached and
``fresh=True`` callers always verify live.
"""
from __future__ import annotations

import collections
import hashlib
import os
import stat
import subprocess
import threading
import time
from pathlib import Path

MAX_ENTRIES = 128
TTL_SECONDS = 60.0
_MAX_STAT_CONFIG_BYTES = 65_536

_BYPASS_ENV_VARS = frozenset({
    "GIT_DIR",
    "GIT_COMMON_DIR",
    "GIT_WORK_TREE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
    "GIT_REPLACE_REF_BASE",
    "GIT_NO_REPLACE_OBJECTS",
})

_SYSTEM_CONFIG_LOCK = threading.Lock()
_SYSTEM_CONFIG_PATHS: dict[str, tuple[Path, ...] | None] = {}


def _dir_stamp(path: Path) -> tuple | None:
    """Return a stamp for a real (non-symlink) directory, or ``None``."""
    try:
        info = os.lstat(path)
    except OSError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        return None
    return (info.st_dev, info.st_ino, info.st_mode, info.st_mtime_ns, info.st_ctime_ns)


def file_stamp(path: Path) -> tuple | None:
    """Return a stamp for a regular (non-symlink) file, ``()`` if absent, or ``None``."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return ()
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def objects_fingerprint(objects_dir: Path) -> tuple | None:
    """Fingerprint one git object store directory without following symlinks.

    Records every directory and regular file under ``objects_dir`` with
    device, inode, mode, size, and timestamps. Any symlink, non-regular
    entry, or unreadable directory returns ``None`` so the caller
    verifies live.
    """
    objects_dir = Path(objects_dir)
    root_stamp = _dir_stamp(objects_dir)
    if root_stamp is None:
        return None
    entries: list[tuple] = [("", "d", root_stamp[0], root_stamp[1], root_stamp[2])]
    stack: list[tuple[str, str]] = [("", str(objects_dir))]
    try:
        while stack:
            rel, current = stack.pop()
            with os.scandir(current) as it:
                for entry in it:
                    info = entry.stat(follow_symlinks=False)
                    child_rel = f"{rel}/{entry.name}" if rel else entry.name
                    if stat.S_ISDIR(info.st_mode):
                        entries.append((child_rel, "d", info.st_dev, info.st_ino, info.st_mode))
                        stack.append((child_rel, entry.path))
                    elif stat.S_ISREG(info.st_mode):
                        entries.append((
                            child_rel, "f", info.st_dev, info.st_ino, info.st_mode,
                            info.st_size, info.st_mtime_ns, info.st_ctime_ns,
                        ))
                    else:
                        return None
    except OSError:
        return None
    entries.sort()
    return tuple(entries)


def workspace_fingerprint(workspace: Path) -> tuple | None:
    """Fingerprint the workspace's git object store, or ``None`` when unknown."""
    workspace = Path(workspace)
    objects_dir = workspace / "objects"
    if not objects_dir.is_dir():
        objects_dir = workspace / ".git" / "objects"
    if not objects_dir.is_dir():
        return None
    return objects_fingerprint(objects_dir)


def ref_stamps(git_dir: Path) -> tuple | None:
    """Track loose and packed refs, rejecting symlinks, missing refs/, or reftable."""
    git_dir = Path(git_dir)
    packed = file_stamp(git_dir / "packed-refs")
    if packed is None or os.path.lexists(git_dir / "reftable"):
        return None
    refs = git_dir / "refs"
    refs_root = _dir_stamp(refs)
    if refs_root is None:
        return None
    entries: list[tuple] = []
    stack: list[tuple[str, str]] = [("", str(refs))]
    try:
        while stack:
            rel, current = stack.pop()
            with os.scandir(current) as it:
                for entry in it:
                    info = entry.stat(follow_symlinks=False)
                    child_rel = f"{rel}/{entry.name}" if rel else entry.name
                    if stat.S_ISDIR(info.st_mode):
                        entries.append((child_rel, "d", info.st_dev, info.st_ino, info.st_mode))
                        stack.append((child_rel, entry.path))
                    elif stat.S_ISREG(info.st_mode):
                        entries.append((
                            child_rel, "f", info.st_dev, info.st_ino, info.st_mode,
                            info.st_size, info.st_mtime_ns, info.st_ctime_ns,
                        ))
                    else:
                        return None
    except OSError:
        return None
    entries.sort()
    return (packed, refs_root, tuple(entries))


def _system_config_paths(path_env: str) -> tuple[Path, ...] | None:
    """Discover Git's system config paths once per ``PATH`` value."""
    with _SYSTEM_CONFIG_LOCK:
        if path_env in _SYSTEM_CONFIG_PATHS:
            return _SYSTEM_CONFIG_PATHS[path_env]
    candidates: list[Path] = [Path("/etc/gitconfig")]
    try:
        exec_proc = subprocess.run(
            ["git", "--exec-path"], check=True, capture_output=True, text=True, timeout=15,
        )
        exec_path = Path(exec_proc.stdout.strip())
        if len(exec_path.parents) >= 3:
            candidates.append(exec_path.parents[2] / "etc" / "gitconfig")
        if str(exec_path).startswith("/opt/homebrew/"):
            candidates.append(Path("/opt/homebrew/etc/gitconfig"))
        sys_proc = subprocess.run(
            ["git", "config", "--system", "--show-origin", "--list", "--null"],
            check=False, capture_output=True, timeout=15,
        )
        if sys_proc.returncode in (0, 1):
            for record in sys_proc.stdout.split(b"\0"):
                if record.startswith(b"file:"):
                    origin = record[5:].split(b"\t", 1)[0].decode("utf-8", errors="surrogateescape")
                    if origin:
                        candidates.append(Path(origin))
    except (OSError, subprocess.SubprocessError):
        return None
    deduped = tuple(dict.fromkeys(candidates))
    with _SYSTEM_CONFIG_LOCK:
        _SYSTEM_CONFIG_PATHS[path_env] = deduped
    return deduped


def _git_effective_config_digest(target: Path) -> bytes | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(target), "config", "--null", "--includes", "--list"],
            check=True, capture_output=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return hashlib.sha256(result.stdout).digest()


def _config_file_stamp(path: Path, *, allow_symlink: bool) -> tuple | None:
    """Stamp a config file, optionally following a symlink while stamping both link and target."""
    try:
        linfo = os.lstat(path)
    except FileNotFoundError:
        return ()
    except OSError:
        return None
    if stat.S_ISREG(linfo.st_mode):
        return (
            "reg", linfo.st_dev, linfo.st_ino, linfo.st_mode,
            linfo.st_size, linfo.st_mtime_ns, linfo.st_ctime_ns,
        )
    if not allow_symlink or not stat.S_ISLNK(linfo.st_mode):
        return None
    try:
        link_target = os.readlink(path)
        resolved = str(path.resolve())
        info = os.stat(path)
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    return (
        "lnk",
        linfo.st_dev, linfo.st_ino, linfo.st_mtime_ns, linfo.st_ctime_ns,
        link_target, resolved,
        info.st_dev, info.st_ino, info.st_mode,
        info.st_size, info.st_mtime_ns, info.st_ctime_ns,
    )


def _config_stamp_size(stamp: tuple) -> int:
    return stamp[4] if stamp[0] == "reg" else stamp[10]


def _effective_config_fingerprint(target: Path) -> tuple | None:
    """Fingerprint effective Git config for ``target`` without spawning Git on plain configs.

    On standard retained repositories (no ``include``/``includeIf`` or
    ``worktreeConfig`` directives and no ``GIT_CONFIG*`` overrides), stamps
    all local, global, and system config files directly in Python (including
    symlinked global/system configs via both link and target stamps). Whenever
    includes, worktreeConfig, local symlinks, or ``GIT_CONFIG*`` env vars are
    present, falls back to hashing ``git config --null --includes --list``.
    """
    if any(name in os.environ for name in _BYPASS_ENV_VARS):
        return None
    git_env = tuple(sorted(
        (key, value) for key, value in os.environ.items()
        if key.startswith("GIT_") or key in ("HOME", "XDG_CONFIG_HOME", "PATH")
    ))
    has_config_env = any(key.startswith("GIT_CONFIG") for key in os.environ)
    if not has_config_env:
        system_paths = _system_config_paths(os.environ.get("PATH", ""))
        if system_paths is not None:
            entries: list[tuple[Path, bool]] = [
                (target / "config", False),
                (target / "config.worktree", False),
            ]
            home = os.environ.get("HOME")
            xdg = os.environ.get("XDG_CONFIG_HOME")
            if xdg:
                entries.append((Path(xdg) / "git" / "config", True))
            elif home:
                entries.append((Path(home) / ".config" / "git" / "config", True))
            if home:
                entries.append((Path(home) / ".gitconfig", True))
            entries.extend((path, True) for path in system_paths)
            stamps: list[tuple] = []
            needs_git = False
            for path, allow_symlink in entries:
                stamp = _config_file_stamp(path, allow_symlink=allow_symlink)
                if stamp is None:
                    needs_git = True
                    break
                if stamp:
                    if _config_stamp_size(stamp) > _MAX_STAT_CONFIG_BYTES:
                        needs_git = True
                        break
                    try:
                        raw = path.read_bytes()
                    except OSError:
                        needs_git = True
                        break
                    if _config_file_stamp(path, allow_symlink=allow_symlink) != stamp:
                        return None
                    lowered = raw.lower()
                    if b"include" in lowered or b"worktreeconfig" in lowered:
                        needs_git = True
                        break
                    stamps.append((str(path), stamp, hashlib.sha256(raw).digest()))
                else:
                    stamps.append((str(path), stamp, b""))
            if not needs_git:
                return ("stat", tuple(stamps), git_env)
    digest = _git_effective_config_digest(target)
    if digest is None:
        return None
    return ("git", digest, git_env)


def retained_source_fingerprint(target: Path, common: Path) -> tuple | None:
    """Fingerprint every dependency of ``verify_retained_source``.

    Covers target and common directory/object identities (no symlinks),
    alternates text and resolved paths, both object stores, HEAD and all
    refs/packed-refs, absence of shallow/grafts/commondir/reftable
    overrides, and effective Git configuration and environment. Returns
    ``None`` when any input is uncacheable so the caller verifies live.
    """
    target = Path(target)
    common = Path(common)
    target_dir = _dir_stamp(target)
    common_dir = _dir_stamp(common)
    if target_dir is None or common_dir is None:
        return None
    if ((target / "objects").is_symlink() or (target / "objects" / "info").is_symlink()
            or (common / "objects").is_symlink()):
        return None
    for special in (
        target / "shallow",
        common / "shallow",
        target / "commondir",
        target / "gitdir",
        target / "reftable",
        common / "reftable",
        target / "info" / "grafts",
        common / "info" / "grafts",
        target / "objects" / "info" / "http-alternates",
        common / "objects" / "info" / "alternates",
        common / "objects" / "info" / "http-alternates",
    ):
        if os.path.lexists(special):
            return None
    for info_dir in (target / "info", common / "info"):
        if os.path.lexists(info_dir) and info_dir.is_symlink():
            return None
    alternates = target / "objects" / "info" / "alternates"
    alt_stamp = file_stamp(alternates)
    if not alt_stamp:
        return None
    try:
        resolved_target = target.resolve()
        resolved_common_objects = (common / "objects").resolve()
        if alternates.resolve() != resolved_target / "objects" / "info" / "alternates":
            return None
        alternate_text = alternates.read_text()
        if alternate_text.splitlines() != [str(resolved_common_objects)]:
            return None
    except (OSError, ValueError):
        return None
    own = objects_fingerprint(target / "objects")
    shared = objects_fingerprint(common / "objects")
    head_path = target / "HEAD"
    head_stamp = file_stamp(head_path)
    if not head_stamp or head_stamp[3] > 4096:
        return None
    try:
        head_bytes = head_path.read_bytes()
    except OSError:
        return None
    if file_stamp(head_path) != head_stamp:
        return None
    stamps = ref_stamps(target)
    config = _effective_config_fingerprint(target)
    if own is None or shared is None or stamps is None or config is None:
        return None
    return (
        target_dir,
        str(resolved_target),
        common_dir,
        str(resolved_common_objects),
        alt_stamp,
        own,
        shared,
        head_stamp,
        head_bytes,
        stamps,
        config,
    )


class ProbeCache:
    """Bounded, expiring cache of successful committed-diff probes.

    Keys are ``(base, commit)`` pairs, since a commit hash names its
    tree: the same key always names the same diff. Only successes are
    stored, each with the workspace fingerprint observed after the
    probe. Only successes are stored; :meth:`fail` only drops a stale
    entry so a later probe retries instead of reporting a remembered
    success.
    """

    def __init__(
        self,
        *,
        max_entries: int = MAX_ENTRIES,
        ttl_seconds: float = TTL_SECONDS,
        clock=time.monotonic,
    ) -> None:
        self._max_entries = max(1, max_entries)
        self._ttl_seconds = max(0.0, ttl_seconds)
        self._clock = clock
        self._entries: collections.OrderedDict[tuple[str, str], tuple[float, tuple | None]] = (
            collections.OrderedDict()
        )
        self._lock = threading.Lock()

    def _expired(self, stored_at: float, now: float) -> bool:
        return now - stored_at >= self._ttl_seconds

    def lookup(
        self, key: tuple[str, str], fingerprint: tuple | None = None
    ) -> bool:
        """Return whether a fresh successful probe is remembered for ``key``.

        ``fingerprint`` is the workspace object-store fingerprint the
        caller observed now; a stored success lacking a matching
        fingerprint does not hit, so changed evidence re-probes live.
        """
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return False
            stored_at, stored_fingerprint = entry
            if self._expired(stored_at, self._clock()):
                del self._entries[key]
                return False
            if stored_fingerprint != fingerprint:
                return False
            self._entries.move_to_end(key)
            return True

    def store(self, key: tuple[str, str], fingerprint: tuple | None = None) -> None:
        """Remember a successful probe of ``key`` now."""
        now = self._clock()
        with self._lock:
            self._entries[key] = (now, fingerprint)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def fail(self, key: tuple[str, str]) -> None:
        """Drop any remembered success for ``key``; never caches the failure."""
        with self._lock:
            self._entries.pop(key, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


#: Process-wide cache used by ``house.integrate.probe_inspection_diff``.
PROBE_CACHE = ProbeCache()

#: Process-wide cache of validated retained-source verifications.
#: Only ``fresh=False`` callers consult or store; failures are never cached.
SOURCE_CACHE = ProbeCache()
