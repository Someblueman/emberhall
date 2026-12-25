"""Private source rooms and reviewable contributions; never a shared worker index."""
from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from .record import Record
from .resident_client import client
from .watch_recovery import (FILE_LIMIT, TOTAL_LIMIT, capture, file_identity,
                             rescue_git, save_rescue, source_head, verify_rescue)
from .files import artifact, workspace_location, workspace_path


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def _clone_room(source: Path, target: Path, base: str) -> None:
    # Network-style Git transport copies only source history, including when
    # other refs such as the journal live in the same repository.
    subprocess.run(["git", "clone", "--quiet", "--no-local", "--single-branch", "--no-tags",
                    str(source), str(target)], check=True, capture_output=True)
    target.chmod(0o700)
    git(target, "checkout", "--quiet", "--detach", base)
    git(target, "update-ref", "--no-deref", "-d", "refs/remotes/origin/HEAD")
    git(target, "remote", "remove", "origin")


def _clonefile(source: Path, target: Path) -> None:
    import ctypes

    clone = ctypes.CDLL(None, use_errno=True).clonefile
    clone.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int)
    clone.restype = ctypes.c_int
    if clone(os.fsencode(source), os.fsencode(target), 0) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(target))


MAX_SEED_REFRESHES = 16


def _can_refresh_seed(source: Path, seed: Path, old: str, base: str) -> bool:
    counter = seed / ".git" / "house-seed-refreshes"
    try:
        refreshes = int(counter.read_text()) if counter.exists() else 0
        if not 0 <= refreshes < MAX_SEED_REFRESHES:
            return False
        git(source, "merge-base", "--is-ancestor", base, "HEAD")
        git(source, "merge-base", "--is-ancestor", old, base)
    except (ValueError, subprocess.CalledProcessError):
        return False
    return True


def _refresh_seed(source: Path, seed: Path, checkout: Path, base: str) -> None:
    _clonefile(seed, checkout)
    git(checkout, "-c", "gc.auto=0", "fetch", "--quiet", "--no-tags",
        "--no-write-fetch-head", "--no-auto-maintenance", "--negotiation-tip=HEAD",
        "--", str(source), base)
    git(checkout, "checkout", "--quiet", "--detach", base)
    if (git(checkout, "rev-parse", "HEAD") != base
            or git(checkout, "branch", "--show-current")
            or git(checkout, "status", "--porcelain")):
        raise OSError("seed refresh did not produce the requested clean detached checkout")
    counter = checkout / ".git" / "house-seed-refreshes"
    refreshes = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(refreshes + 1))


def _copy_room(source: Path, private: Path, target: Path, base: str) -> bool:
    from .mailbox import directory

    if sys.platform != "darwin" or private.stat().st_dev != target.parent.stat().st_dev:
        return False
    cache = private / "room-seed"
    seed = cache / "source"
    try:
        with directory(private, cache.name, create=True) as cache_fd:
            lock_fd = os.open("lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW,
                              0o600, dir_fd=cache_fd)
            with os.fdopen(lock_fd, "wb") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                with tempfile.TemporaryDirectory(prefix=".room-", dir=target.parent) as staging:
                    copy = Path(staging) / "copy"
                    if seed.is_symlink():
                        return False
                    old = git(seed, "rev-parse", "HEAD") if seed.is_dir() else None
                    if old == base:
                        _clonefile(seed, copy)
                    else:
                        # Publish the replacement only after it has produced
                        # a usable clone. Keep at most one reusable seed.
                        with tempfile.TemporaryDirectory(prefix=".seed-", dir=cache) as fresh:
                            checkout = Path(fresh) / "source"
                            if old and _can_refresh_seed(source, seed, old, base):
                                _refresh_seed(source, seed, checkout, base)
                            else:
                                _clone_room(source, checkout, base)
                            _clonefile(checkout, copy)
                            if seed.is_dir():
                                shutil.rmtree(seed)
                            checkout.rename(seed)
                    if target.exists() or target.is_symlink():
                        raise FileExistsError("resident workspace already exists; preserve it")
                    copy.rename(target)
    except (OSError, subprocess.CalledProcessError, AttributeError):
        return False
    return True


def room(record: Record, private: Path, run: str, base: str) -> Path:
    from .mailbox import directory
    if private != record.common / "house-home":
        raise ValueError("invalid private room store")
    root, parts = workspace_location(record, run)
    target = root.joinpath(*parts)
    with directory(root, *parts[:-1], create=True):
        pass
    if target.exists() or target.is_symlink():
        raise ValueError("resident workspace already exists; preserve it")
    if not _copy_room(record.root, private, target, base):
        if target.exists() or target.is_symlink():
            raise ValueError("resident workspace already exists; preserve it")
        _clone_room(record.root, target, base)
    return target



def preserve(private: Path, run: str, workspace: Path) -> dict:
    """Store every partial source byte privately before considering integration."""
    record = Record(workspace)
    rescue = save_rescue(record, private, run)
    return {"workspace": "residents/" + run, "head": source_head(record), "rescue": rescue}


def run_event_window(run: dict, *, from_start: bool = False) -> tuple[int, int | None] | None:
    """Return Python slice bounds between launch (or start) and finish."""
    boundary = run.get("started_sequence" if from_start else "launched_sequence")
    if not boundary:
        return None
    end = run.get("ended_sequence")
    return boundary, None if end is None else max(boundary, end - 1)


def _finished_events(events: list[dict], run: dict, start_sequence: int):
    if type(start_sequence) is not int or start_sequence < 1:
        raise ValueError("invalid first event sequence")
    window = run_event_window(run)
    if window is None:
        return
    start, end = window
    first = start + 1 - start_sequence
    if first < 0:
        raise ValueError("events start after the run's finish window begins")
    stop = None if end is None else max(0, end + 1 - start_sequence)
    for sequence, event in enumerate(events[first:stop], start_sequence + first):
        if event["op"] == "finish" and event["actor"] == run["resident"]:
            yield sequence, event["data"]


def finished_reports(events: list[dict], run: dict, *, start_sequence: int = 1) -> dict[str, dict]:
    """References to the latest finished artifacts. start_sequence identifies events[0]."""
    result = {}
    for sequence, data in _finished_events(events, run, start_sequence):
        for name, artifact in data["artifacts"].items():
            result[name] = {"task": data["task"], "sequence": sequence, "sha256": artifact["sha256"]}
    return result


FALLBACK_MESSAGE = "Preserve resident contribution"
SUBJECT_LIMIT = 72


def finished_titles(state: dict, events: list[dict], run: dict, *, start_sequence: int = 1) -> list[str]:
    """Task titles in finish order. start_sequence identifies events[0]."""
    titles: list[str] = []
    seen: set[str] = set()
    for _, data in _finished_events(events, run, start_sequence):
        key = str(data["task"])
        if key in seen:
            continue
        seen.add(key)
        task = state.get("tasks", {}).get(key, {})
        titles.append(_one_line(task.get("title")) or _one_line(key) or "untitled task")
    return titles


def _one_line(value) -> str:
    """Printable text on one line; NUL and other control characters cannot reach git argv."""
    text = "".join(ch if ch.isprintable() else " " for ch in str(value or ""))
    return " ".join(text.split())


def contribution_message(titles: list[str]) -> str:
    """A commit message naming the finished work; residents no longer write their own."""
    titles = [line for line in (_one_line(title) for title in titles) if line]
    if not titles:
        return FALLBACK_MESSAGE
    subject = titles[0]
    if len(subject) > SUBJECT_LIMIT:
        subject = subject[:SUBJECT_LIMIT - 3].rstrip() + "..."
    if len(titles) == 1:
        return subject
    return subject + "\n\nAlso finished in this run:\n" + "".join(f"- {t}\n" for t in titles[1:])


# Reports a run already recorded in the journal (Steward, 30 November: "fix the loop right away as that's
# just stupid"). Residents finished review and integration tasks with a report such as
# docs/TERN_R66_REVIEW.md, committed it as well, and the commit went to review as a new contribution: each
# review made another. Of 87 contributions awaiting review that evening, 57 were such reports, and docs/
# had grown by 286 files in a week. A new .md or .json file under docs/ or evidence/ whose bytes are
# exactly an artifact this run finished is already kept, immutably, in the journal and shown on the page,
# so a contribution made only of those is recorded, not sent to review or into source. An edit to an
# existing file, or anything else alongside, still goes to review.
RECORDED_REPORT = re.compile(r"(?:docs|evidence)/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:md|json)")
NATIVE_REPORT = re.compile(r"evidence/native-residents/[A-Za-z0-9_-]+\.(md|json)")    # before the migration
FULL_TREE_DIFF = ("--ignore-submodules=none", "--no-renames", "--no-ext-diff", "--no-textconv", "--no-relative")


def recorded_report_changes(workspace: Path, base: str, head: str,
                            journal_artifacts: dict[str, dict], wide: bool = False) -> dict[str, dict]:
    """Classify scheduling only; never approve a report's claims or publish it."""
    changes = git(workspace, "diff", "--name-status", *FULL_TREE_DIFF, "-z", base, head, "--").split("\0")
    result = {}
    for status, name in zip(changes[0:-1:2], changes[1:-1:2]):
        if (status != "A" or not (RECORDED_REPORT if wide else NATIVE_REPORT).fullmatch(name) or ".." in name
                or name not in journal_artifacts):
            return {}
        entry = git(workspace, "ls-tree", head, "--", name).split("\t", 1)[0].split()
        if len(entry) != 3 or entry[:2] != ["100644", "blob"]:
            return {}
        if int(git(workspace, "cat-file", "-s", entry[2])) > 1000000:
            return {}
        body = subprocess.run(["git", "-C", str(workspace), "cat-file", "blob", entry[2]],
                              check=True, capture_output=True).stdout
        if hashlib.sha256(body).hexdigest() != journal_artifacts[name]["sha256"]:
            return {}
        result[name] = dict(journal_artifacts[name])
    return result


def _git_bytes(workspace: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(workspace), *args], check=True,
                          capture_output=True).stdout


PRIVATE_REVIEW_NOTE = "private-review-note"


def review_note_changes(workspace: Path, base: str, head: str) -> bool:
    """Recognize a nonempty diff consisting entirely of new review note files."""
    try:
        changes = _git_bytes(workspace, "diff", "--raw", *FULL_TREE_DIFF, "-z", base, head, "--").split(b"\0")
    except (OSError, subprocess.SubprocessError):
        return False
    if len(changes) < 3 or len(changes) % 2 == 0 or changes[-1]:
        return False
    for entry, name in zip(changes[0:-1:2], changes[1:-1:2]):
        fields = entry.split()
        if len(fields) != 5:
            return False
        old_mode, mode, _, _, status = fields
        if (old_mode != b":000000" or mode not in {b"100644", b"100755"} or status != b"A"
                or not name.startswith((b"evidence/", b"research/"))
                or not name.endswith((b".md", b".json"))):
            return False
    return True


def check_finish_docs(workspace: Path, base: str, artifacts: list[str]) -> None:
    """Refuse report additions at the top level of docs while the resident can move them."""
    try:
        current = _git_bytes(workspace, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                             "--", "docs/").split(b"\0")
        top_level = set()
        for name in current + [os.fsencode(name) for name in artifacts]:
            if re.fullmatch(rb"docs/[^/]+", name):
                path = workspace / os.fsdecode(name)
                if path.is_file() or path.is_symlink():
                    top_level.add(name)
        if not top_level:
            return
        existing = _git_bytes(workspace, "ls-tree", "-rz", "--name-only", base, "--", "docs/").split(b"\0")
    except subprocess.SubprocessError as error:
        raise ValueError("Could not check the workspace for new top-level docs files.") from error
    if top_level.difference(existing):
        raise ValueError("Move new top-level docs files to evidence/native-residents/ and finish again.")


def _working_changed(workspace: Path) -> list[str]:
    """Changed paths in the working tree versus HEAD, without staging anything.

    Uses diff/ls-files enumeration mirroring watch_recovery.capture so a
    pre-existing room .git/index.lock does not block discovery; status
    porcelain is avoided because it may try to refresh the room index.
    """
    changed: set[str] = set()
    for args in (("diff", "--no-renames", "--name-only", "-z", "HEAD"),
                 ("diff", "--cached", "--no-renames", "--name-only", "-z", "HEAD"),
                 ("ls-files", "--others", "--exclude-standard", "-z")):
        out = _git_bytes(workspace, *args)
        for raw in out.split(b"\0"):
            if raw:
                changed.add(raw.decode("utf-8"))
    return sorted(changed)


def _classify_working(workspace: Path, changed: list[str],
                      journal_artifacts: dict[str, dict]) -> tuple[list[str], list[dict]]:
    """Split working changes into safe-to-commit and excluded with a bounded reason.

    Finish-referenced artifacts are examined first so the total budget cannot
    starve them; the remainder follow in path order. Safety mirrors
    watch_recovery.capture bounds without aborting the whole worktree.
    """
    safe: list[str] = []
    excluded: list[dict] = []
    total = 0
    ordered = sorted(changed, key=lambda p: (p not in journal_artifacts, p))
    for name in ordered:
        path = workspace / name
        unsafe_parent = False
        for parent in path.parents:
            if parent == workspace:
                break
            if parent.is_symlink():
                unsafe_parent = True
                break
        if unsafe_parent:
            excluded.append({"path": name, "reason": "symlink parent"})
            continue
        try:
            before = path.lstat()
        except FileNotFoundError:
            safe.append(name)
            continue
        except OSError:
            excluded.append({"path": name, "reason": "unreadable"})
            continue
        if not stat.S_ISREG(before.st_mode):
            reason = "symlink" if stat.S_ISLNK(before.st_mode) else "not a regular file"
            excluded.append({"path": name, "reason": reason})
            continue
        if before.st_size > FILE_LIMIT:
            excluded.append({"path": name, "reason": "exceeds file limit"})
            continue
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            excluded.append({"path": name, "reason": "unreadable"})
            continue
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                excluded.append({"path": name, "reason": "not a regular file"})
                continue
        finally:
            os.close(descriptor)
        try:
            if file_identity(path.lstat()) != file_identity(before):
                excluded.append({"path": name, "reason": "changed"})
                continue
        except OSError:
            excluded.append({"path": name, "reason": "unreadable"})
            continue
        if total + before.st_size > TOTAL_LIMIT:
            excluded.append({"path": name, "reason": "exceeds total limit"})
            continue
        total += before.st_size
        safe.append(name)
    return sorted(safe), sorted(excluded, key=lambda e: e["path"])


def _commit_safe(workspace: Path, parent: str, safe: list[str], destination: Path,
                 message: str = FALLBACK_MESSAGE, *, before_move=None) -> tuple[str, bool]:
    """Build the candidate commit with a private temporary index.

    The room index bytes and any pre-existing index.lock stay untouched.
    Returns (head, moved).
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_index = destination.parent / f".contribution-index-{os.getpid()}.tmp"
    temp_index.unlink(missing_ok=True)
    (destination.parent / (temp_index.name + ".lock")).unlink(missing_ok=True)
    env = {**os.environ, "GIT_INDEX_FILE": str(temp_index)}
    try:
        subprocess.run(["git", "-C", str(workspace), "read-tree", parent],
                       check=True, capture_output=True, env=env)
        if safe:
            # -- ends options; literal pathspecs also disable glob/magic matching.
            subprocess.run(["git", "--literal-pathspecs", "-C", str(workspace),
                            "add", "-A", "--", *safe],
                           check=True, capture_output=True, env=env)
        tree = subprocess.run(["git", "-C", str(workspace), "write-tree"],
                              check=True, capture_output=True, env=env,
                              text=True).stdout.strip()
        parent_tree = subprocess.run(
            ["git", "-C", str(workspace), "rev-parse", parent + "^{tree}"],
            check=True, capture_output=True, text=True).stdout.strip()
        if tree == parent_tree:
            return parent, False
        commit = subprocess.run(
            ["git", "-C", str(workspace), "-c", "commit.gpgsign=false",
             "-c", "user.name=Emberhall resident", "-c", "user.email=resident@local",
             "commit-tree", tree, "-p", parent, "-m", message],
            check=True, capture_output=True, text=True, env=env).stdout.strip()
        if before_move is not None:
            before_move(commit)
        subprocess.run(["git", "-C", str(workspace), "update-ref", "HEAD", commit, parent],
                       check=True, capture_output=True)
        return commit, True
    finally:
        temp_index.unlink(missing_ok=True)
        (destination.parent / (temp_index.name + ".lock")).unlink(missing_ok=True)


RETAINED_SOURCE = "git-objects-v1"


def validate_contribution_identity(report: dict, base: str) -> None:
    if (not isinstance(report, dict) or report.get("base") != base
            or any(not isinstance(report.get(key), str) or not re.fullmatch(r"[0-9a-f]{40}", report[key])
                   for key in ("base", "commit"))):
        raise ValueError("contribution identity changed")


def verify_retained_source(target: Path, common: Path, base: str, head: str,
                           *, fresh: bool = True) -> Path:
    """Verify a retained-source archive, optionally reusing a validated cache entry.

    Defaults to ``fresh=True`` (always verifies live: retain, admission,
    integration, housekeeping). Repeated coordinator ticks pass ``fresh=False``
    to reuse a remembered success only while the retained-source fingerprint
    is unchanged. Failures are never cached.
    """
    from .review_probe_cache import SOURCE_CACHE, retained_source_fingerprint

    target = Path(target)
    common = Path(common)
    key = (str(target), base + ".." + head)
    before = None if fresh else retained_source_fingerprint(target, common)
    if before is not None and SOURCE_CACHE.lookup(key, before):
        return target
    try:
        if target.is_symlink() or not target.is_dir():
            raise ValueError("retained source is unavailable")
        alternates = target / "objects/info/alternates"
        if (not alternates.is_file() or alternates.resolve() != target.resolve() / "objects/info/alternates"
                or alternates.read_text().splitlines() != [str((common / "objects").resolve())]
                or git(target, "rev-parse", "--is-bare-repository") != "true"):
            raise ValueError("retained source object dependency changed")
        if git(target, "rev-parse", "HEAD", "HEAD^{commit}").splitlines() != [head, head]:
            raise ValueError("retained contribution identity changed")
        # Verify the contribution objects before trusting the archive in place of the room.
        subprocess.run(["git", "-C", str(target), "rev-list", "--objects", "--missing=error",
                        base + ".." + head], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       check=True, timeout=30)
    except (OSError, ValueError, subprocess.SubprocessError):
        SOURCE_CACHE.fail(key)
        raise
    if not fresh and before is not None:
        after = retained_source_fingerprint(target, common)
        if after == before:
            SOURCE_CACHE.store(key, after)
    return target


def retain_source(workspace: Path, base: str, head: str, destination: Path) -> None:
    """Retain new objects independently of the disposable room, before its report.

    The permanent source object store supplies unchanged history. No alternate
    points back to the room, and no shared ref or index is written.
    """
    store = next((p for p in destination.parents if p.name == "house-home"), None)
    if store is None:
        raise ValueError("contribution destination is outside the controller store")
    common = store.parent
    git(common, "cat-file", "-e", base + "^{commit}")
    target = destination.parent / ("source-" + head + ".git")
    if target.exists() or target.is_symlink():
        verify_retained_source(target, common, base, head)
        return
    temporary = Path(tempfile.mkdtemp(prefix=".retained-source-", dir=destination.parent))
    try:
        subprocess.run(["git", "clone", "--quiet", "--bare", "--no-local", "--no-tags",
                        "--reference", str(common), str(workspace), str(temporary)],
                       check=True, capture_output=True, timeout=120)
        git(temporary, "remote", "remove", "origin")
        verify_retained_source(temporary, common, base, head)
        os.rename(temporary, target)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def contribution(workspace: Path, base: str, destination: Path, *,
                 journal_artifacts: dict[str, dict], message: str = FALLBACK_MESSAGE,
                 wide_reports: bool = False, private_review_notes: bool = False,
                 before_move=None, resume_commit: str | None = None,
                 recovered: bool = False) -> dict:
    """Capture a standalone candidate commit without changing source or losing work.

    Safe finished bytes are queued even when unrelated worktree state is
    unsafe/oversized/symlinked or the room index is locked. Unsafe content is
    never committed; each excluded path is recorded with a bounded reason. If
    no safe changed path remains the receipt is explicit ``blocked`` (never
    queued as pending-review) rather than missing. The candidate is built with
    a private temporary index so a resident-created or stale .git/index.lock
    cannot block it and the room index bytes stay untouched.
    watch_recovery.capture stays strict where watch.py depends on it; this
    path filters instead of aborting the whole worktree.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    parent = git(workspace, "rev-parse", "HEAD")
    scan_error: str | None = None
    excluded = []
    working = []
    head = parent
    if resume_commit is None:
        try:
            working = _working_changed(workspace)
        except (OSError, subprocess.SubprocessError) as exc:
            scan_error = f"working-tree-scan-failed: {type(exc).__name__}: {exc}"[:240]
        safe, excluded = _classify_working(workspace, working, journal_artifacts)
        if before_move is not None and (scan_error or excluded or not safe):
            raise ValueError("recovery requires a complete candidate")
        if safe:
            head, _moved = _commit_safe(workspace, parent, safe, destination, message,
                                        before_move=before_move)
    elif parent != resume_commit:
        raise ValueError("recovery candidate HEAD changed")
    if before_move is not None and head == base:
        raise ValueError("recovery candidate has no changes")
    diff_options = FULL_TREE_DIFF if private_review_notes else ()
    paths_text = git(workspace, "diff", "--name-only", *diff_options, base, head, "--")
    paths = paths_text.splitlines() if paths_text else []
    if paths:
        status = "pending-review"
    elif working or scan_error:
        status = "blocked"
    else:
        status = "no-changes"
    report: dict = {"base": base, "commit": head, "paths": paths, "status": status}
    if excluded:
        report["excluded"] = excluded
    if scan_error:
        report["error"] = scan_error
    recorded = recorded_report_changes(workspace, base, head, journal_artifacts, wide_reports)
    if recorded:
        report.update(status="journal-recorded", journal_artifacts=recorded)
    if private_review_notes and paths and review_note_changes(workspace, base, head):
        report["status"] = PRIVATE_REVIEW_NOTE
    if head != base:
        try:
            retain_source(workspace, base, head, destination)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            # Retention failure must not lose the existing live-room review
            # path or pretend a deleted room will later be recoverable.
            report["retained_source_error"] = type(error).__name__
        else:
            report["retained_source"] = RETAINED_SOURCE
    if recovered:
        report["recovered_at"] = time.time()
    write_contribution(destination, report)
    return report


def write_contribution(destination: Path, report: dict) -> None:
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        with temporary.open("w") as output:
            os.chmod(temporary, 0o600)
            output.write(json.dumps(report, indent=2) + "\n")
            output.flush(); os.fsync(output.fileno())
        os.replace(temporary, destination)
        directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def verify_recovery_tree(workspace: Path, base: str, commit: str, files: dict,
                         artifacts: dict) -> None:
    """Require the committed diff to contain exactly the witnessed worktree changes."""
    if git(workspace, "rev-list", "--parents", "-n", "1", commit) != f"{commit} {base}":
        raise ValueError("recovery candidate parent changed")
    raw = _git_bytes(workspace, "diff", "--name-only", *FULL_TREE_DIFF, "-z", base, commit, "--")
    changed = {entry.decode() for entry in raw.split(b"\0") if entry}
    if not changed or not changed <= files.keys():
        raise ValueError("recovery candidate has unwitnessed paths")
    for name in files.keys() | artifacts.keys():
        entry = _git_bytes(workspace, "--literal-pathspecs", "ls-tree", "-z", commit, "--", name)
        if name in files and files[name] is None:
            if entry or name in artifacts:
                raise ValueError("recovery candidate deletion mismatch")
            continue
        header, _, path = entry.rstrip(b"\0").partition(b"\t")
        fields = header.split()
        if len(fields) != 3 or fields[1] != b"blob" or path != name.encode():
            raise ValueError("recovery candidate is missing a regular file")
        mode, _, oid = fields
        if mode not in (b"100644", b"100755") or int(git(workspace, "cat-file", "-s", oid.decode())) > FILE_LIMIT:
            raise ValueError("recovery candidate file is unsafe")
        body = _git_bytes(workspace, "cat-file", "blob", oid.decode())
        if name in files:
            saved = files[name]
            expected_mode = b"100755" if saved["mode"] & stat.S_IXUSR else b"100644"
            if mode != expected_mode or body != base64.b64decode(saved["base64"], validate=True):
                raise ValueError("recovery candidate differs from saved bytes or mode")
        if name in artifacts and hashlib.sha256(body).hexdigest() != artifacts[name]["sha256"]:
            raise ValueError("recovery candidate differs from a finished artifact")


def recover_contribution(record: Record, private: Path, run: str, state: dict,
                         events: list[dict], *, wide_reports: bool, private_review_notes: bool,
                         start_sequence: int = 1) -> bool:
    """Recover one stopped room. Caller holds the decision and integration locks."""
    folder = private / run
    destination = folder / "contribution.json"
    failure = folder / "preservation-error.json"
    if any(os.path.lexists(path) for path in (destination, folder / "integration.json")):
        return False
    item = state["life"]["runs"][run]
    if item["status"] != "completed" or not item.get("launched_sequence") or not item.get("ended_sequence"):
        return False
    if json.loads(failure.read_text()).get("workspace_retained") is not True:
        raise ValueError("missing evidence of a retained room after failure")
    workspace = workspace_path(record, run, state)
    base = item["source_head"]
    saved = json.loads((folder / "preservation.json").read_text())
    rescue = saved["rescue"]
    if (saved["workspace"] != "residents/" + run or saved["head"] != base
            or not isinstance(rescue, dict) or rescue.get("source_head") != base):
        raise ValueError("saved rescue does not match the run and its original base")
    commit, digest = rescue["commit"], rescue["fingerprint"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid rescue identity")
    store = private / "rescue.git"
    ref = f"refs/rescues/{run}/{digest}"
    if rescue_git(store, "rev-parse", "--verify", ref).decode().strip() != commit:
        raise ValueError("rescue ref does not bind the original run")
    artifacts = finished_reports(events, item, start_sequence=start_sequence)
    if not artifacts:
        raise ValueError("run has no immutable finished artifacts")
    pending = folder / "contribution-recovery-pending.json"
    head = git(workspace, "rev-parse", "--verify", "HEAD")
    resume = None
    if head == base:
        payload = capture(Record(workspace))
        if payload is None or not verify_rescue(private, rescue, payload):
            raise ValueError("retained room differs from the saved rescue")
        for name, expected in artifacts.items():
            if artifact(workspace, name)["sha256"] != expected["sha256"]:
                raise ValueError("retained room differs from a finished artifact")
    else:
        if json.loads(pending.read_text()) != {"base": base, "fingerprint": digest, "commit": head}:
            raise ValueError("retained room HEAD differs from base and recovery checkpoint")
        payload = rescue_git(store, "show", commit + ":rescue.json")
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError("saved rescue fingerprint changed")
        resume = head
    snapshot = json.loads(payload)
    if snapshot["head"] != base:
        raise ValueError("rescue payload base changed")

    def verify_candidate(candidate: str) -> None:
        verify_recovery_tree(workspace, base, candidate, snapshot["files"], artifacts)
        if resume is None:
            if capture(Record(workspace)) != payload:
                raise ValueError("retained room changed during recovery")
            write_contribution(pending, {"base": base, "fingerprint": digest, "commit": candidate})

    if resume is not None:
        verify_candidate(resume)
    contribution(workspace, base, destination, journal_artifacts=artifacts,
                 message=contribution_message(finished_titles(state, events, item,
                                                              start_sequence=start_sequence)),
                 wide_reports=wide_reports, private_review_notes=private_review_notes,
                 before_move=verify_candidate, resume_commit=resume, recovered=True)
    return True
