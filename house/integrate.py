"""Review private source contributions before a serialized fast-forward publication.

Candidates and failures remain in private Git clones. No reset, stash, forced
update or patch overwrite is used on the shared source checkout.
"""
from __future__ import annotations

import argparse
import base64
import codecs
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import stat
import sys
import tempfile
import unicodedata
import uuid
from time import perf_counter

from .home_work import (
    RETAINED_SOURCE, _clone_room, _copy_room, git, validate_contribution_identity,
    verify_retained_source,
)
from .record import Record
from . import test_sandbox
from .files import workspace_path
from .project_work import SOURCE_CHANGE, changes_source, staged_milestones
from .providers import install_after_review, review_queue_changed
from .test_scope import SCOPED_CHECKS
from .verification_receipts import OUTPUT_FILENAME, load_receipt, reviewer_decision, seal


INSPECTION_LIMIT = 64_000
FULL_REPEAT_NOTE = "reviewer requested a full repeat for comparison"
REVIEW_PROBE_TIMEOUT = 2
PROSE_FILE_LIMIT = 64_000
PROSE_TOTAL_LIMIT = 256_000
PROSE_PATH_LIMIT = 64
CHECKPOINT_FILE_LIMIT = 256_000
_CHECKPOINT_DATED_RE = re.compile(r"evidence/house-checkpoint-[0-9]+-[0-9a-f]{64}\.json")
_CHECKPOINT_METADATA_CHECK = (
    "import datetime,json,pathlib,re,runpy,sys;"
    "paths=sys.argv[1:];"
    "summary=None;"
    "\nfor p in paths:\n"
    " d=json.loads(pathlib.Path(p).read_text(encoding='utf-8'))\n"
    " assert isinstance(d,dict),p\n"
    " for k in ('house_id','name','bundle'): assert isinstance(d.get(k),str) and d[k],k\n"
    " for k in ('anchor','head'): assert isinstance(d.get(k),str) and re.fullmatch(r'[0-9a-f]{40}',d[k]),k\n"
    " assert isinstance(d.get('bundle_sha256'),str) and re.fullmatch(r'[0-9a-f]{64}',d['bundle_sha256']),'bundle_sha256'\n"
    " for k in ('events','bundle_bytes'): assert type(d.get(k)) is int and d[k]>0,k\n"
    " assert d.get('restored_exact_state_and_events') is True,'restored_exact_state_and_events'\n"
    " for k in ('first_event_utc','last_event_utc'):\n"
    "  ts=datetime.datetime.fromisoformat(d[k])\n"
    "  assert ts.tzinfo is not None,k\n"
    " r=d.get('restore_receipt')\n"
    " assert isinstance(r,dict) and r.get('anchor')==d['anchor'] and r.get('head')==d['head'] and r.get('events')==d['events'],'restore_receipt'\n"
    " m=re.fullmatch(r'evidence/house-checkpoint-([0-9]+)-[0-9a-f]{64}\\.json',p)\n"
    " if m: assert int(m.group(1))==d['events'],'filename events mismatch'\n"
    " key=(d['house_id'],d['anchor'],d['head'],d['events'],d['bundle'],d['bundle_sha256'],d['bundle_bytes'])\n"
    " if summary is None: summary=key\n"
    " else: assert summary==key,'checkpoint files disagree'\n"
    "print(f'Verified {len(paths)} checkpoint metadata file(s) OK')\n"
    "runpy.run_path('scripts/restore_room_check.py', run_name='__main__')\n"
)
DIAGNOSTIC_LIMIT = 8_000
DIAGNOSTIC_CHUNK = 64 * 1024
FAILURE_COUNT_LIMIT = 30
FAILURE_FIELD_LIMIT = 300
FAILURE_LIST_LIMIT = 9_000
_UNTRUSTED_OUTPUT = "untrusted candidate output"
_UNAVAILABLE_LOG = "retained test log is unavailable"
_TEST_FAILURE = re.compile(r"(ERROR|FAIL): (.+)")
_TEST_SEPARATOR = re.compile(r"-{4,}|={4,}")
_TEST_SUMMARY = re.compile(r"FAILED(?: \([a-z0-9=, ]+\))?|Ran [0-9]+ tests?(?: in [0-9.]+s)?")
_ANSI_SEQUENCE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
# The shared notice text excludes private candidate names, test output and recovery state.
JOURNAL_EXCLUDED_FIELDS = frozenset({"candidate", "diagnostics", "review_install_pending",
                                     "verification_test_checkout", SOURCE_CHANGE})


def source(record: Record, run: str, actor: str, *, admitted: bool = False,
           allow_absent_workspace: bool = False, state: dict | None = None):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run):
        raise ValueError("invalid run ID")
    if state is None:
        state = record.read_state()
    item = state.get("life", {}).get("runs", {}).get(run)
    if not item or item["status"] != "completed":
        raise ValueError("contribution requires a stopped resident")
    if actor not in state["residents"]:
        raise ValueError("integrator must be a resident")
    if actor == item["resident"] or (not admitted and not state["residents"][actor]["awake"]):
        raise ValueError("integration requires a different, awake resident")
    return contribution_source(record, run, state, allow_absent_workspace=allow_absent_workspace,
                               fresh=True)


def contribution_source(record: Record, run: str, state: dict, *,
                        allow_absent_workspace: bool = False, fresh: bool = True):
    """Resolve the stopped run's exact live or retained source.

    Defaults to ``fresh=True`` (always verifies live). Callers on repeated
    coordinator ticks may pass ``fresh=False`` to allow stat- and
    object-store-validated caching of retained archives; live workspaces
    always verify ``HEAD`` via Git.
    """
    item = state["life"]["runs"][run]
    workspace = workspace_path(record, run, state)
    folder = record.common / "house-home" / run
    report = json.loads((folder / "contribution.json").read_text())
    validate_contribution_identity(report, item["source_head"])
    if workspace.exists() or workspace.is_symlink():
        if report["commit"] != git(workspace, "rev-parse", "HEAD"):
            raise ValueError("contribution identity changed")
        return workspace, report
    if report.get("retained_source") == RETAINED_SOURCE:
        target = folder / ("source-" + report["commit"] + ".git")
        return verify_retained_source(target, record.common, report["base"], report["commit"],
                                      fresh=fresh), report
    # Legacy terminal receipts can outlive their source room without an archive.
    if allow_absent_workspace and "retained_source" not in report:
        return workspace, report
    raise ValueError("stopped source room is absent and has no retained source")


def changed_paths(workspace: Path, base: str, commit: str) -> list[str]:
    output = subprocess.run(["git", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv",
                             "--no-renames", "--name-only", "-z", base, commit, "--"],
                            cwd=workspace, capture_output=True, check=True, timeout=30).stdout
    return [p.decode("utf-8") for p in output.split(b"\0") if p]


def inspection_diff_command(report: dict) -> list[str]:
    return ["git", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv",
            "--no-renames", "--no-color", report["base"], report["commit"], "--"]


def probe_inspection_diff(workspace: Path, report: dict, *, fresh: bool = False) -> None:
    """Check the current committed diff without retaining its output or fetching objects."""
    from .review_probe_cache import workspace_fingerprint, PROBE_CACHE

    key = (report["base"], report["commit"])
    if not fresh and PROBE_CACHE.lookup(key, workspace_fingerprint(workspace)):
        return
    try:
        subprocess.run(inspection_diff_command(report), cwd=workspace, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, env={**os.environ, "GIT_NO_LAZY_FETCH": "1",
                                                      "GIT_NO_REPLACE_OBJECTS": "1"},
                       check=True, timeout=REVIEW_PROBE_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        PROBE_CACHE.fail(key)
        raise
    if not fresh:
        PROBE_CACHE.store(key, workspace_fingerprint(workspace))


def require_resident_changes(workspace: Path, base: str, commit: str, state: dict) -> None:
    from .renovation import STEWARD_ONLY, require_daughter_review_paths

    paths = changed_paths(workspace, base, commit)
    require_daughter_review_paths(state, paths)
    blocked = sorted(STEWARD_ONLY.intersection(paths))
    if blocked:
        raise ValueError("These Steward-only files need the Steward to integrate them: " + ", ".join(blocked))


def validate_inspect_options(
    *,
    inspect: bool,
    path: str | None,
    diff_after: int | None,
    content_after: int | None,
    bundle: bool = False, paths: list[str] | None = None,
    offset: int | None = None, preview: bool = False, file_contents: bool = False,
) -> None:
    """Validate CLI/action option combinations before dispatching inspection."""
    if (bundle or paths is not None or offset is not None or preview or file_contents) and not inspect:
        raise ValueError("bundle and preview options require --inspect")
    if file_contents and not bundle:
        raise ValueError("--file-contents requires --bundle")
    if (paths is not None or offset is not None) and not bundle:
        raise ValueError("--paths and --offset require --bundle")
    if bundle and (path is not None or diff_after is not None or content_after is not None):
        raise ValueError("--bundle cannot combine with single-path cursors")
    if not inspect:
        if path is not None:
            raise ValueError("--path requires --inspect")
        if diff_after is not None:
            raise ValueError("--diff-after requires --inspect")
        if content_after is not None:
            raise ValueError("--content-after requires --inspect")
    elif content_after is not None and path is None:
        raise ValueError("--content-after requires --path")


def _validate_cursor(value: int | None, name: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


def _utf8_char_start(buf: bytes, pos: int) -> int | None:
    """Return the start index if pos falls inside a valid multi-byte UTF-8 character."""
    if pos <= 0 or pos >= len(buf):
        return None
    for back in range(1, min(4, pos + 1)):
        lead = buf[pos - back]
        if 0xC2 <= lead <= 0xDF:
            expected = 2
        elif 0xE0 <= lead <= 0xEF:
            expected = 3
        elif 0xF0 <= lead <= 0xF4:
            expected = 4
        else:
            continue
        start = pos - back
        if back < expected and start + expected <= len(buf):
            try:
                buf[start:start + expected].decode("utf-8", "strict")
            except UnicodeDecodeError:
                continue
            return start
    return None


def _stream_bounded_slice(
    command: list[str],
    cwd: Path,
    offset: int,
    *,
    check_utf8_text: bool,
    terminate_early: bool,
    unavailable_message: str,
    cursor_label: str,
) -> tuple[bytes, bool, bool, int]:
    """Stream stdout and return (slice_bytes, has_more, is_binary, total_seen)."""
    need_end = offset + INSPECTION_LIMIT + 4
    prefix_tail = b""
    window = bytearray()
    total = 0
    terminated = False
    is_binary = False
    decoder = codecs.getincrementaldecoder("utf-8")("strict") if check_utf8_text else None
    with subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        while True:
            if terminate_early and total >= need_end:
                terminated = True
                proc.terminate()
                break
            to_read = min(DIAGNOSTIC_CHUNK, need_end - total) if terminate_early else DIAGNOSTIC_CHUNK
            chunk = proc.stdout.read(to_read)
            if not chunk:
                if decoder is not None:
                    try:
                        decoder.decode(b"", final=True)
                    except UnicodeDecodeError:
                        is_binary = True
                break
            if check_utf8_text:
                if b"\0" in chunk:
                    is_binary = True
                else:
                    try:
                        decoder.decode(chunk, final=False)
                    except UnicodeDecodeError:
                        is_binary = True
                if is_binary:
                    terminated = True
                    proc.terminate()
                    break
            chunk_start = total
            chunk_end = total + len(chunk)
            if chunk_start < offset and chunk_end > max(0, offset - 3):
                slice_start = max(0, max(0, offset - 3) - chunk_start)
                slice_end = min(len(chunk), offset - chunk_start)
                prefix_tail = (prefix_tail + chunk[slice_start:slice_end])[-3:]
            if chunk_end > offset and len(window) < INSPECTION_LIMIT + 4:
                start_in_chunk = max(0, offset - chunk_start)
                room = (INSPECTION_LIMIT + 4) - len(window)
                window.extend(chunk[start_in_chunk:start_in_chunk + room])
            total = chunk_end
        code = proc.wait(timeout=30)
        if code and not terminated:
            raise ValueError(unavailable_message)
    if is_binary:
        return b"", False, True, total
    if total < offset:
        raise ValueError(f"{cursor_label} cursor exceeds size")
    ctx = prefix_tail + bytes(window[:3])
    if prefix_tail and window and _utf8_char_start(ctx, len(prefix_tail)) is not None:
        raise ValueError(f"{cursor_label} cursor must align to a UTF-8 character boundary")
    window_bytes = bytes(window)
    end = min(INSPECTION_LIMIT, len(window_bytes))
    if len(window_bytes) > end:
        split = _utf8_char_start(window_bytes, end)
        if split is not None:
            end = split
    has_more = (len(window_bytes) > end) or terminated
    return window_bytes[:end], has_more, False, total


def _patch_command(report: dict, paths: list[str]) -> list[str]:
    return ["git", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv",
            "--no-renames", "--binary", "--full-index", "--no-color",
            "--src-prefix=a/", "--dst-prefix=b/", "--no-relative", "--ignore-submodules=none",
            report["base"], report["commit"], "--", *paths]


def _selected_paths(changed: list[str], requested: list[str] | None) -> list[str]:
    selected = changed if requested is None else requested
    if (not isinstance(selected, list) or not selected or len(selected) > 64
            or any(not isinstance(path, str) or path not in changed for path in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("requires one to 64 distinct exact changed paths")
    if len(json.dumps(selected).encode("utf-8")) > INSPECTION_LIMIT // 4:
        raise ValueError("selected path metadata exceeds response budget")
    return selected


def _file_content_bundle(workspace: Path, report: dict, result: dict,
                         selected: list[str], start: int) -> dict:
    """Page concatenated committed regular-file bytes with an exact manifest."""
    files = []
    with tempfile.TemporaryFile() as stream:
        for path in selected:
            tree = subprocess.run(
                ["git", "--literal-pathspecs", "ls-tree", "-z", report["commit"], "--", path],
                cwd=workspace, capture_output=True, check=True, timeout=30).stdout
            entry = {"path": path, "offset": stream.tell(), "bytes": 0}
            if not tree:
                entry["status"] = "deleted"
            else:
                mode, kind, oid = tree.split(b"\t", 1)[0].split()
                entry.update(mode=mode.decode("ascii"), object=oid.decode("ascii"))
                if mode not in (b"100644", b"100755") or kind != b"blob":
                    entry["status"] = "not-regular-file"
                else:
                    beginning = stream.tell()
                    subprocess.run(["git", "cat-file", "blob", oid.decode("ascii")],
                                   cwd=workspace, stdout=stream, check=True, timeout=30)
                    end = stream.tell()
                    stream.seek(beginning)
                    digest = hashlib.sha256()
                    remaining = end - beginning
                    while remaining:
                        chunk = stream.read(min(65536, remaining))
                        if not chunk:
                            raise ValueError("committed content spool is incomplete")
                        digest.update(chunk)
                        remaining -= len(chunk)
                    entry.update(status="regular-file", bytes=end - beginning,
                                 sha256=digest.hexdigest())
            files.append(entry)
        size = stream.tell()
        if start > size:
            raise ValueError("bundle offset exceeds size")
        stream.seek(0)
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        result.update(bundle=True, file_contents=True, paths=selected,
                      selected_paths=selected, files=files, offset=start,
                      through=size, has_more=True, content_bytes=size,
                      content_sha256=digest, content_base64="")
        remaining = INSPECTION_LIMIT - len(json.dumps(result, indent=2).encode("utf-8")) - 128
        if remaining < 4:
            raise ValueError("bundle file metadata exceeds response budget")
        stream.seek(start)
        chunk = stream.read((remaining // 4) * 3)
    result.update(through=start + len(chunk), has_more=start + len(chunk) < size,
                  content_base64=base64.b64encode(chunk).decode("ascii"))
    if len(json.dumps(result, indent=2).encode("utf-8")) > INSPECTION_LIMIT:
        raise ValueError("bundle file metadata exceeds response budget")
    return result


def inspect_contribution(
    record: Record,
    run: str,
    actor: str,
    path: str | None = None,
    *,
    diff_after: int | None = None,
    content_after: int | None = None,
    bundle: bool = False, paths: list[str] | None = None,
    offset: int | None = None, preview: bool = False, file_contents: bool = False,
) -> dict:
    """Read committed bytes and bounded failure evidence without changing state."""
    validate_inspect_options(inspect=True, path=path, diff_after=diff_after,
                             content_after=content_after, bundle=bundle, paths=paths,
                             offset=offset, preview=preview, file_contents=file_contents)
    diff_offset = _validate_cursor(diff_after, "diff_after")
    content_offset = _validate_cursor(content_after, "content_after")
    if content_offset is not None and path is None:
        raise ValueError("content continuation requires an exact changed path")
    from .source_delivery import review_result
    state = record.read_state()
    decided = None
    if re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run):
        decided = review_result(record.common / "house-home", run)
    if decided:
        outcome = {"status": decided["status"], "candidate_head": decided.get("candidate_head")}
        if decided["status"] == "tests-failed":
            resident = state["residents"].get(actor, {})
            item = state["life"]["runs"].get(run, {})
            if resident.get("awake") and item.get("status") == "completed":
                # Authors can read their outcome without gaining source review access.
                diagnostics = retained_failure_diagnostics(record.common / "house-home", decided)
                outcome["diagnostics"] = {
                    key: diagnostics[key] for key in ("source", "failures", "summary", "reason")
                    if key in diagnostics
                }
    try:
        workspace, report = source(record, run, actor, state=state)
    except (OSError, ValueError):
        if decided:
            return {"run": run, "contribution": decided.get("contribution"),
                    "status": "decided", "outcome": outcome}
        raise
    selected = paths
    paths = changed_paths(workspace, report["base"], report["commit"])
    if path is not None and path not in paths:
        raise ValueError("inspection path must be an exact changed contribution path")
    diff_start = 0 if diff_offset is None else diff_offset
    result = {"run": run, "base": report["base"], "contribution": report["commit"],
              "paths": paths, "status": "inspection", "limit_bytes": INSPECTION_LIMIT}
    if "recovered_at" in report:
        result["recovered_at"] = report["recovered_at"]
    if decided:
        result["outcome"] = outcome
    elif not bundle and path is None and diff_after is None and not preview:
        from .review_handoff import matching

        findings = matching(state, run, actor, report, paths)
        if findings:
            result["review_findings"] = findings
    if preview:
        result["preview"] = conflict_preview(record.root, workspace, report)
    if bundle:
        selected = _selected_paths(paths, selected)
        start = _validate_cursor(offset, "offset") or 0
        if file_contents:
            return _file_content_bundle(workspace, report, result, selected, start)
        command = _patch_command(report, selected)
        # Spool rather than buffer the complete patch. Hash and page the same bytes.
        with tempfile.TemporaryFile() as stream:
            subprocess.run(command, cwd=workspace, stdout=stream, check=True, timeout=30)
            size = stream.tell()
            if start > size:
                raise ValueError("bundle offset exceeds size")
            stream.seek(0)
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            stream.seek(start)
            # Budget the complete pretty-printed response, including base64,
            # path metadata and an optional preview, rather than each field.
            result["paths"] = selected
            result.update(bundle=True, selected_paths=selected, offset=start,
                          through=size, has_more=True, patch_bytes=size,
                          patch_sha256=digest, patch_base64="")
            remaining = INSPECTION_LIMIT - len(json.dumps(result, indent=2).encode("utf-8")) - 128
            if remaining < 4:
                raise ValueError("bundle path metadata exceeds response budget")
            chunk = stream.read((remaining // 4) * 3)
        while True:
            result.update(bundle=True, selected_paths=selected, offset=start,
                          through=start + len(chunk), has_more=start + len(chunk) < size,
                          patch_bytes=size, patch_sha256=digest,
                          patch_base64=base64.b64encode(chunk).decode("ascii"),
                          patch_text=chunk.decode("utf-8", "replace"))
            if len(json.dumps(result, indent=2).encode("utf-8")) <= INSPECTION_LIMIT:
                return result
            if not chunk:
                raise ValueError("bundle metadata exceeds response budget")
            chunk = chunk[:len(chunk) * 3 // 4]
    command = inspection_diff_command(report)
    if path is not None:
        command.append(path)
    diff_bytes, diff_has_more, _, _ = _stream_bounded_slice(
        command, workspace, diff_start,
        check_utf8_text=False, terminate_early=True,
        unavailable_message="contribution diff unavailable", cursor_label="diff")
    result.update(
        diff=diff_bytes.decode("utf-8", errors="replace"),
        truncated=diff_has_more,
        diff_after=diff_start,
        diff_through=diff_start + len(diff_bytes),
        diff_has_more=diff_has_more,
    )
    if path is not None:
        result["path"] = path
        tree = subprocess.run(["git", "--literal-pathspecs", "ls-tree", "-z", report["commit"], "--", path],
                              cwd=workspace, capture_output=True, check=True, timeout=30).stdout
        if not tree:
            if content_offset is not None and content_offset > 0:
                raise ValueError("content cursor exceeds size")
            result["content_status"] = "deleted"
        else:
            mode, kind, oid = tree.split(b"\t", 1)[0].split()
            if mode not in (b"100644", b"100755") or kind != b"blob":
                if content_offset is not None and content_offset > 0:
                    raise ValueError("content cursor exceeds size")
                result["content_status"] = "not-regular-file"
            else:
                size = int(git(workspace, "cat-file", "-s", oid.decode()))
                if content_offset is not None and content_offset > size:
                    raise ValueError("content cursor exceeds size")
                if content_offset is None and size > INSPECTION_LIMIT:
                    result.update(content_status="too-large", content_bytes=size, content_has_more=True)
                else:
                    start = 0 if content_offset is None else content_offset
                    content_bytes, content_has_more, is_binary, _ = _stream_bounded_slice(
                        ["git", "cat-file", "blob", oid.decode()], workspace, start,
                        check_utf8_text=True, terminate_early=False,
                        unavailable_message="contribution content unavailable", cursor_label="content")
                    if is_binary:
                        result["content_status"] = "binary"
                    else:
                        through = start + len(content_bytes)
                        status = "complete" if (start == 0 and through == size) else "partial"
                        result.update(
                            content_status=status,
                            content=content_bytes.decode("utf-8", "strict"),
                            content_bytes=size,
                            content_after=start,
                            content_through=through,
                            content_has_more=content_has_more,
                        )
    return result


def export_contribution(record: Record, run: str, actor: str, room: Path,
                        paths: list[str] | None = None) -> dict:
    """Fixed-channel worker export to its authenticated requesting room only."""
    from .mailbox import directory

    workspace, report = source(record, run, actor)
    changed = changed_paths(workspace, report["base"], report["commit"])
    selected = _selected_paths(changed, paths)
    command = _patch_command(report, selected)
    with tempfile.TemporaryFile() as patch:
        subprocess.run(command, cwd=workspace, stdout=patch, check=True, timeout=30)
        size = patch.tell(); patch.seek(0)
        digest = hashlib.file_digest(patch, "sha256").hexdigest()
        name = "salvage-" + run + "-" + digest + ".patch"
        parts = ()
        if review_queue_changed(record.read_state()):
            parts = (".git",)  # Readable in the room, outside its Git worktree.
        with directory(room, *parts) as target:
            try:
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=target)
            except FileExistsError:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=target)
                with os.fdopen(fd, "rb") as existing:
                    info = os.fstat(existing.fileno())
                    if (not stat.S_ISREG(info.st_mode) or info.st_size != size
                            or hashlib.file_digest(existing, "sha256").hexdigest() != digest):
                        raise ValueError("existing export differs; preserve it under another name before retrying")
            else:
                try:
                    patch.seek(0)
                    with os.fdopen(fd, "wb") as output:
                        while chunk := patch.read(INSPECTION_LIMIT):
                            output.write(chunk)
                        output.flush(); os.fsync(output.fileno())
                    os.fsync(target)
                except BaseException:
                    # This action created this file exclusively; never remove a prior candidate.
                    os.unlink(name, dir_fd=target)
                    raise
    return {"status": "exported", "run": run, "base": report["base"],
            "contribution": report["commit"], "selected_paths": selected,
            "path": "/".join((*parts, name)), "patch_bytes": size, "patch_sha256": digest}


def conflict_preview(shared: Path, workspace: Path, report: dict) -> dict:
    """Merge exact heads in disposable objects; never touch source refs or indexes."""
    current = git(shared, "rev-parse", "HEAD")
    status, text, truncated = merge_preview(shared, workspace, current, report["commit"], base=report["base"])
    return {"base": report["base"], "current": current, "contribution": report["commit"],
            "status": status, "output": text, "truncated": truncated}


def merge_preview(shared: Path, workspace: Path, current: str, commit: str,
                  *, base: str | None = None) -> tuple[str, str, bool]:
    """Use Git's merge base by default, and keep any new objects disposable."""
    with tempfile.TemporaryDirectory(prefix="house-preview-") as directory:
        root = Path(directory)
        subprocess.run(["git", "init", "--bare", "--quiet", str(root)], check=True, timeout=30)
        objects = []
        for repo in (shared, workspace):
            path = Path(git(repo, "rev-parse", "--git-path", "objects"))
            objects.append(str((path if path.is_absolute() else repo / path).resolve()))
        (root / "objects/info/alternates").write_text("\n".join(objects) + "\n")
        command = ["git", "--git-dir", str(root), "merge-tree", "--write-tree"]
        if base is not None:
            command.append("--merge-base=" + base)
        with tempfile.TemporaryFile() as output:
            process = subprocess.run([*command, current, commit],
                                     stdout=output, stderr=subprocess.DEVNULL, timeout=30)
            if process.returncode not in (0, 1):
                raise ValueError("merge-tree preview unavailable")
            size = output.tell(); output.seek(0)
            text = output.read(DIAGNOSTIC_LIMIT).decode("utf-8", "replace")
    return "conflict" if process.returncode else "clean", text, size > DIAGNOSTIC_LIMIT


class _TestFailures:
    def __init__(self):
        self.failures = []
        self.summary = None
        self.size = 0
        self.failure = None
        self.last_line = ""
        self.traceback = False

    def finish_failure(self):
        if self.failure is None:
            return
        if not self.failure["error"]:
            self.failure["error"] = self.last_line
        size = len(json.dumps(self.failure)) + 2  # Include the list delimiter.
        if self.size + size <= FAILURE_LIST_LIMIT:
            self.failures.append(self.failure)
            self.size += size
        self.failure = None

    def read_line(self, raw: bytes):
        decoded = _ANSI_SEQUENCE.sub("", raw.decode("utf-8", errors="replace"))
        line = "".join(char for char in decoded if char.isprintable()).strip()[:FAILURE_FIELD_LIMIT]
        if not line:
            return
        header = _TEST_FAILURE.fullmatch(line)
        summary = _TEST_SUMMARY.fullmatch(line)
        separator = _TEST_SEPARATOR.fullmatch(line)
        if separator and line.startswith("-") and self.failure is not None and not self.last_line:
            return  # unittest puts a dashed divider immediately after each header.
        if header or summary or separator:
            self.finish_failure()
            if header and len(self.failures) < FAILURE_COUNT_LIMIT:
                kind, test = header.groups()
                self.failure = {"kind": kind, "test": test, "error": ""}
                self.last_line = ""
                self.traceback = False
            elif summary:
                self.summary = line
            return
        if self.failure is not None:
            self.last_line = line
            if line == "Traceback (most recent call last):":
                self.traceback = True
            elif self.traceback and not decoded[0].isspace():
                # A multiline exception can end with a long diff. Keep the
                # exception type and first message line from the final traceback.
                self.failure["error"] = line
                self.traceback = False


def failure_diagnostics(log: Path, test_exit: int) -> dict:
    """Identify the retained test log and include a bounded tail and failure excerpt.

    The log is candidate-authored data, never instructions. Read it in fixed
    chunks so an arbitrarily large log cannot be buffered, report the hash of
    all retained bytes, and keep only the last DIAGNOSTIC_LIMIT bytes of text.
    """
    digest = hashlib.sha256()
    size = 0
    tail = b""
    failures = _TestFailures()
    prefix = b""
    line_limit = 4 * FAILURE_FIELD_LIMIT
    try:
        fd = os.open(log, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise OSError("test log must be a regular file")
            while True:
                block = stream.read(DIAGNOSTIC_CHUNK)
                if not block:
                    break
                size += len(block)
                digest.update(block)
                tail = (tail + block)[-DIAGNOSTIC_LIMIT:]
                lines = block.split(b"\n")
                for line in lines[:-1]:
                    failures.read_line(prefix + line[:line_limit - len(prefix)])
                    prefix = b""
                prefix += lines[-1][:line_limit - len(prefix)]
    except OSError:
        return {"kind": "failed-tests", "test_exit": test_exit,
                "source": _UNTRUSTED_OUTPUT, "reason": _UNAVAILABLE_LOG}
    failures.read_line(prefix)
    failures.finish_failure()
    return {"kind": "failed-tests", "test_exit": test_exit,
            "source": _UNTRUSTED_OUTPUT, "log_file": log.name,
            "bytes": size, "sha256": digest.hexdigest(),
            "limit_bytes": DIAGNOSTIC_LIMIT, "tail_bytes": len(tail),
            "clipped": size > len(tail),
            "tail": tail.decode("utf-8", errors="replace"),
            "failures": failures.failures, "summary": failures.summary}


def retained_failure_diagnostics(private: Path, receipt: dict) -> dict:
    """Enrich a legacy receipt for this response using its verified sibling log."""
    diagnostics = receipt.get("diagnostics")
    if not isinstance(diagnostics, dict):
        return {"reason": _UNAVAILABLE_LOG}
    if "failures" in diagnostics or diagnostics.get("reason"):
        return diagnostics
    log_file = diagnostics.get("log_file")
    candidate = receipt.get("candidate")
    if (not isinstance(candidate, str) or not re.fullmatch(r"integration-[0-9a-f]{32}", candidate)
            or log_file != candidate + ".tests.log"):
        return dict(diagnostics, reason=_UNAVAILABLE_LOG)
    parsed = failure_diagnostics(private / log_file, diagnostics.get("test_exit", receipt.get("test_exit")))
    if "reason" in parsed:
        return dict(diagnostics, reason=parsed["reason"])
    if parsed["sha256"] != diagnostics.get("sha256"):
        return dict(diagnostics, reason="retained test log sha256 mismatch")
    return dict(diagnostics, failures=parsed["failures"], summary=parsed["summary"])


LARGE_EVIDENCE_BYTES = 1_000_000


def reject_large_evidence(candidate: Path, head: str, paths: list[str]) -> None:
    """Steward course correction: large evidence bundles stay out of Git; keep summaries."""
    wanted = {path for path in paths if path.startswith("evidence/")}
    if not wanted:
        return
    listing = subprocess.run(["git", "--literal-pathspecs", "ls-tree", "-r", "-l", "-z", head, "--", "evidence"],
                             cwd=candidate, capture_output=True, check=True, timeout=60).stdout
    for entry in filter(None, listing.split(b"\0")):
        metadata, _, name = entry.partition(b"\t")
        path = name.decode("utf-8", errors="replace")
        fields = metadata.split()
        if path not in wanted or len(fields) != 4 or fields[1] != b"blob":
            continue
        size = int(fields[3])
        if size > LARGE_EVIDENCE_BYTES:
            raise ValueError(f"{path} is {size} bytes: large evidence bundles stay out of Git under the "
                             "Steward course correction; keep a short summary and leave the bundle private")


def check_plan(candidate: Path, base: str, head: str) -> tuple[str, list[list[str]]]:
    paths = changed_paths(candidate, base, head)
    legacy_prose = bool(paths) and all(_is_ordinary_prose_path(path) for path in paths)
    new_evidence = [path for path in paths
                    if not _is_ordinary_prose_path(path) and _is_new_evidence_note_path(path)]
    eligible = bool(new_evidence) and all(
        _is_ordinary_prose_path(path) or _is_new_evidence_note_path(path) for path in paths)
    categories = {path.split("/", 2)[1] for path in new_evidence}
    marker_by_category: dict[str, bool] = {}

    def has_marker(category: str) -> bool:
        if category not in marker_by_category:
            marker_by_category[category] = _has_authoritative_evidence_marker(
                candidate, base, category)
        return marker_by_category[category]

    if eligible and len(paths) > PROSE_PATH_LIMIT:
        # One committed-tree diff distinguishes old evidence from additions without
        # doing a Git lookup for each path in an unbounded candidate. Protected
        # categories are checked once per category and keep foundation dispatch.
        non_additions = subprocess.run(
            ["git", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv",
             "--no-renames", "--diff-filter=DMRTUXB", "--name-only", "-z", base, head, "--"],
            cwd=candidate, capture_output=True, check=True, timeout=30,
        ).stdout
        changed_existing = {p.decode("utf-8") for p in non_additions.split(b"\0") if p}
        if changed_existing.intersection(new_evidence):
            eligible = False
        elif any(has_marker(category) for category in categories):
            eligible = False
        else:
            raise ValueError("prose acceptance exceeds the changed-file limit")
    reject_large_evidence(candidate, head, paths)
    bounded_evidence_additions = (
        eligible
        and all(_tree_entry(candidate, base, path, require_regular=False) is None
                for path in new_evidence)
        and all(not has_marker(category) for category in categories)
    )
    if legacy_prose or bounded_evidence_additions:
        _validate_prose_commit(candidate, base, head, paths)
        return "prose", []
    if len(paths) == 1 and paths[0] in SCOPED_CHECKS:
        path = paths[0]
        before = _tree_entry(candidate, base, path, require_regular=False)
        after = _tree_entry(candidate, head, path, require_regular=False)
        if before and after and before[0] == after[0] == b"100644" and before[1] != after[1]:
            scope, commands = SCOPED_CHECKS[path]
            return scope, [list(command) for command in commands]
    checkpoint_scoped = _checkpoint_plan(candidate, base, head, paths)
    if checkpoint_scoped is not None:
        return checkpoint_scoped
    project_paths = [p for p in paths if re.fullmatch(r"projects/[A-Za-z0-9_-]+/.+", p)]
    extra_paths = [p for p in paths if not re.fullmatch(r"projects/[A-Za-z0-9_-]+/.+", p)]
    project_only = bool(project_paths) and (
        not extra_paths
        or _eligible_new_native_resident_notes(candidate, base, head, extra_paths)
    )
    if not project_only:
        from .testrun import SUITE_ARGS
        return "foundation", [[sys.executable, *SUITE_ARGS]]
    # Test each affected project, including its unchanged tests. No dependency install.
    projects = sorted({"/".join(p.split("/")[:2]) for p in project_paths})
    # unittest's CLI exits 5 for zero discovered tests. A prose-only project
    # legitimately has none: report Ran 0 tests, then run its syntax checks.
    # Loading errors and actual failures still make the result unsuccessful.
    runner = ("import sys,unittest;"
              "suite=unittest.defaultTestLoader.discover(sys.argv[1]);"
              "result=unittest.TextTestRunner(verbosity=2).run(suite);"
              "raise SystemExit(not result.wasSuccessful())")
    commands = [[sys.executable, "-c", runner, project]
                for project in projects if (candidate / project).is_dir()]
    for name in project_paths:
        path = candidate / name
        if path.is_symlink():
            raise ValueError("project acceptance requires regular files")
        if not path.is_file():
            continue  # Deleted files have no syntax to check.
        if path.suffix == ".py":
            commands.append([sys.executable, "-c", "import ast,sys;ast.parse(open(sys.argv[1]).read(), filename=sys.argv[1])", name])
        elif path.suffix == ".json":
            commands.append([sys.executable, "-c", "import json,sys;json.load(open(sys.argv[1]))", name])
        elif path.suffix in {".js", ".mjs", ".cjs"}:
            commands.append(["node", "--check", name])
    return "projects:" + ",".join(projects), commands


def _eligible_new_native_resident_notes(candidate: Path, base: str, head: str, paths: list[str]) -> bool:
    """Validate bounded new non-authoritative finish reports under evidence/native-residents/."""
    if not paths or len(paths) > PROSE_PATH_LIMIT:
        return False
    if not all(p.startswith("evidence/native-residents/") and _is_new_evidence_note_path(p) for p in paths):
        return False
    if any(_tree_entry(candidate, base, p, require_regular=False) is not None for p in paths):
        return False
    if _has_authoritative_evidence_marker(candidate, base, "native-residents"):
        return False
    try:
        _validate_prose_commit(candidate, base, head, paths)
    except ValueError:
        return False
    return True


def _is_bounded_utf8_blob(candidate: Path, tree: str, path: str, limit: int) -> bool:
    entry = _tree_entry(candidate, tree, path, require_regular=False)
    if entry is None or entry[0] != b"100644":
        return False
    oid = entry[1].decode("ascii")
    size = int(subprocess.run(
        ["git", "cat-file", "-s", oid], cwd=candidate,
        capture_output=True, check=True, timeout=30,
    ).stdout)
    if size > limit:
        return False
    content = subprocess.run(
        ["git", "cat-file", "blob", oid], cwd=candidate,
        capture_output=True, check=True, timeout=30,
    ).stdout
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return "\0" not in decoded


def _checkpoint_plan(candidate: Path, base: str, head: str, paths: list[str]) -> tuple[str, list[list[str]]] | None:
    """Return a scoped check plan for bounded recovery checkpoint commits, or None."""
    if not paths or len(paths) > PROSE_PATH_LIMIT:
        return None
    checkpoint_jsons: set[str] = set()
    note_paths: list[str] = []
    for path in paths:
        if path == "evidence/checkpoint.json" or _CHECKPOINT_DATED_RE.fullmatch(path):
            checkpoint_jsons.add(path)
        elif path == "docs/RESUME.md":
            continue
        elif path.startswith("evidence/native-residents/") and _is_new_evidence_note_path(path):
            note_paths.append(path)
        else:
            return None
    if not checkpoint_jsons:
        return None
    checkpoint_jsons.add("evidence/checkpoint.json")
    # Dated historical checkpoint files may only be added, never mutated or deleted.
    for path in checkpoint_jsons:
        if _CHECKPOINT_DATED_RE.fullmatch(path):
            if _tree_entry(candidate, base, path, require_regular=False) is not None:
                return None
        if not _is_bounded_utf8_blob(candidate, head, path, CHECKPOINT_FILE_LIMIT):
            return None
    # The restore checker and its inputs must all be present in the candidate.
    for path in ("docs/RESUME.md", "scripts/restore_room_check.py", "site/restore-room.html"):
        if not _is_bounded_utf8_blob(candidate, head, path, CHECKPOINT_FILE_LIMIT):
            return None
    if note_paths and not _eligible_new_native_resident_notes(candidate, base, head, note_paths):
        return None
    return "checkpoint", [
        [sys.executable, "-m", "unittest", "-v", "tests.test_resident_checkpoints"],
        [sys.executable, "-c", _CHECKPOINT_METADATA_CHECK, *sorted(checkpoint_jsons)],
    ]


def _is_ordinary_prose_path(path: str) -> bool:
    return bool(
        re.fullmatch(r"evidence/choice-[0-9]{3}/(?:selection|vote(?:-[A-Za-z0-9_-]+)?)\.md", path)
        or re.fullmatch(r"research/explorations/[A-Za-z0-9][A-Za-z0-9._-]*\.md", path)
    )


_AUTHORITATIVE_EVIDENCE_MARKERS = frozenset({
    "agents.md", "skill.md", "readme.md", "contributing.md", "instructions.md",
    "prompt.md", "claude.md", "gemini.md", "summary.md", "continue.md",
    "review.md", "disposition.md",
    "charter.md", "rules.md", "authority.md", "policy.md",
})


def _is_authoritative_evidence_filename(filename: str) -> bool:
    lowered = filename.lower()
    return lowered in _AUTHORITATIVE_EVIDENCE_MARKERS or lowered.startswith("owner-")


_RELAXED_POLICY_TERMS = (
    "owner-", "objective", "addition", "authorization", "scope", "steering",
    "charter", "ratification", "authority", "policy", "rules", "instruction",
    "proposal", "approval",
)


def _is_relaxed_authoritative_filename(filename: str) -> bool:
    if _is_authoritative_evidence_filename(filename):
        return True
    lowered = filename.lower()
    return any(term in lowered for term in _RELAXED_POLICY_TERMS)


def _is_new_evidence_note_path(path: str) -> bool:
    if not re.fullmatch(r"evidence/(?:[A-Za-z0-9][A-Za-z0-9._-]*/)+[A-Za-z0-9][A-Za-z0-9._-]*\.md", path):
        return False
    category = path.split("/", 2)[1]
    filename = path.rsplit("/", 1)[-1]
    if category == "native-residents":
        return (
            not re.fullmatch(r"choice-[0-9]+", category)
            and not _is_authoritative_evidence_filename(filename)
        )
    return (
        not re.fullmatch(r"choice-[0-9]+", category)
        and not _is_relaxed_authoritative_filename(filename)
    )


def _has_authoritative_evidence_marker(candidate: Path, base: str, category: str) -> bool:
    output = subprocess.run(
        ["git", "--literal-pathspecs", "ls-tree", "-r", "--name-only", "-z", base,
         "--", f"evidence/{category}"],
        cwd=candidate, capture_output=True, check=True, timeout=30,
    ).stdout
    matcher = (_is_authoritative_evidence_filename if category == "native-residents"
               else _is_relaxed_authoritative_filename)
    return any(
        matcher(
            name.rsplit(b"/", 1)[-1].decode("utf-8", errors="ignore"))
        for name in output.split(b"\0") if name
    )


def _tree_entry(candidate: Path, tree: str, path: str, *, require_regular: bool = True) -> tuple[bytes, bytes] | None:
    output = subprocess.run(
        ["git", "--literal-pathspecs", "ls-tree", "-z", tree, "--", path],
        cwd=candidate, capture_output=True, check=True, timeout=30,
    ).stdout
    entries = [entry for entry in output.split(b"\0") if entry]
    if not entries:
        return None
    if len(entries) != 1 or b"\t" not in entries[0]:
        raise ValueError("prose acceptance found malformed tree metadata")
    metadata, entry_path = entries[0].split(b"\t", 1)
    fields = metadata.split()
    if entry_path != path.encode("utf-8") or len(fields) != 3:
        raise ValueError("prose acceptance found malformed tree metadata")
    mode, kind, oid = fields
    if require_regular and (mode != b"100644" or kind != b"blob"):
        raise ValueError("prose acceptance requires committed non-executable regular files")
    if not re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", oid):
        raise ValueError("prose acceptance found malformed tree metadata")
    return mode, oid


def _validate_prose_commit(candidate: Path, base: str, head: str, paths: list[str]) -> None:
    if len(paths) > PROSE_PATH_LIMIT:
        raise ValueError("prose acceptance exceeds the changed-file limit")
    total = 0
    for path in paths:
        for tree in (base, head):
            entry = _tree_entry(candidate, tree, path)
            if entry is None:
                continue
            _, oid = entry
            size = int(subprocess.run(
                ["git", "cat-file", "-s", oid.decode("ascii")], cwd=candidate,
                capture_output=True, check=True, timeout=30,
            ).stdout)
            if size > PROSE_FILE_LIMIT:
                raise ValueError("prose acceptance requires bounded UTF-8 Markdown")
            total += size
            if total > PROSE_TOTAL_LIMIT:
                raise ValueError("prose acceptance exceeds the content limit")
            content = subprocess.run(
                ["git", "cat-file", "blob", oid.decode("ascii")], cwd=candidate,
                capture_output=True, check=True, timeout=30,
            ).stdout
            try:
                decoded = content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError("prose acceptance requires valid UTF-8 Markdown") from error
            if "\0" in decoded:
                raise ValueError("prose acceptance rejects binary Markdown")


def _candidate_checkout(source: Path, private: Path, base: str) -> Path:
    candidate = private / ("integration-" + uuid.uuid4().hex)
    if not _copy_room(source, private, candidate, base):
        _clone_room(source, candidate, base)
    return candidate


def review_decision_recorded(state: dict, receipt: dict, outcome: str) -> bool:
    assignment = state["life"]["runs"].get(receipt.get("review_assignment"), {})
    decision = assignment.get("review", {})
    return (assignment.get("resident") == receipt.get("actor")
            and decision.get("target") == receipt.get("run")
            and decision.get("outcome") == outcome)


def require_same_review(state: dict, target: str, actor: str, assignment: str | None) -> None:
    from .source_delivery import require_review_before_deadline

    if require_review_before_deadline(state, target, actor) != assignment:
        raise ValueError("source review assignment changed during integration")


def authorize_review_decision(record: Record, path: Path, receipt: dict, actor: str,
                              outcome: str, assignment: str | None) -> None:
    from .life import CONTROLLER

    state = record.read_state()
    if review_decision_recorded(state, receipt, outcome):
        return
    require_same_review(state, receipt["run"], actor, assignment)
    if assignment is None:
        return
    receipt.update(review_assignment=assignment, actor=actor)
    # Keep the exact intent before advancing the journal. A worker that loses
    # its reply can finish this operation from the retained receipt and decision.
    intent = receipt if outcome == "approved" else dict(
        receipt, status="review-decision-pending", review_outcome=outcome)
    persist_result(path, intent)
    record.append("life", CONTROLLER, {"kind": "review-decided", "run": assignment,
                  "reviewer": actor, "target": receipt["run"], "outcome": outcome},
                  f"home-review-{assignment}-decided")


def integrate(record: Record, run: str, actor: str, *, publish: bool = False,
              reject: str | None = None, verification_trial: bool = False,
              repeat_verification: bool = False) -> dict:
    """Review a contribution. The legacy trial flag is accepted for mailbox compatibility."""
    from .source_delivery import require_review_before_deadline

    if reject is not None and (publish or not reject.strip() or len(reject) > 4000):
        raise ValueError("rejection needs a bounded reason and cannot publish")
    if repeat_verification and not publish:
        raise ValueError("--repeat-verification requires --publish")
    private = record.common / "house-home"
    private.mkdir(mode=0o700, exist_ok=True)
    # A trusted action is admitted while its reviewer is awake. It may finish
    # after that requester exits, just like an already-running acceptance test.
    job = bool(os.environ.get("EMBERHALL_ACTION_JOB"))
    source(record, run, actor, allow_absent_workspace=True)
    lock_mode = fcntl.LOCK_EX | (0 if job else fcntl.LOCK_NB)
    with ((private / run / "decision.lock").open("a+b") as decision_lock,
          (private / "integration.lock").open("a+b") as lock):
        try:
            mode = lock_mode if reject is None else fcntl.LOCK_EX | fcntl.LOCK_NB
            fcntl.flock(decision_lock.fileno(), mode)
        except BlockingIOError:
            raise ValueError("another integration action is reviewing this contribution; retry after it finishes") from None
        fcntl.flock(lock.fileno(), lock_mode)
        state = record.read_state()
        after_review = install_after_review(state)
        if after_review:
            recover_review_installs(record, private, state)
        if reject is None:
            from .source_delivery import PREREQUISITE_WAIT, source_prerequisite_pending
            if source_prerequisite_pending(record, state, run):
                raise ValueError(PREREQUISITE_WAIT)
        path = private / run / "integration.json"
        accepted = {}
        if path.exists():
            try:
                accepted = json.loads(path.read_text())
            except json.JSONDecodeError:
                # A stopped writer may have left an old non-atomic receipt.
                # Preserve its bytes; it cannot authorize acceptance. Re-review.
                path.replace(path.with_name("integration-incomplete-" + uuid.uuid4().hex + ".json"))
                accepted = {}
            if not isinstance(accepted, dict):
                raise ValueError("invalid integration receipt; preserve it")
        workspace, report = source(record, run, actor, admitted=job,
            allow_absent_workspace=accepted.get("status") in {"integrated", "rejected", "conflict", "tests-failed"})
        head = git(record.root, "rev-parse", "HEAD")
        if (reject is not None and accepted.get("status") == "prepared"
                and prepared_is_stale(record, accepted, head)):
            if review_decision_recorded(state, accepted, "approved"):
                # Until a fresh review can take over, keep the prepared
                # receipt visible to the ordinary source-review queue.
                require_review_before_deadline(state, run, actor)
            # Keep the old receipt when an explicit rejection supersedes it.
            path.replace(path.with_name("integration-stale-" + uuid.uuid4().hex + ".json"))
            accepted = {}
        if accepted.get("status") == "review-decision-pending":
            outcome = accepted.get("review_outcome")
            if (accepted.get("run") == run and accepted.get("contribution") == report["commit"]
                    and outcome in {"rejected", "conflict", "tests-failed"}
                    and review_decision_recorded(state, accepted, outcome)):
                accepted["status"] = accepted.pop("review_outcome")
                save_result(record, accepted["actor"], path, accepted)
                return accepted
            accepted = {}  # An intent without a decision has no effect.
        if accepted:
            if accepted.get("status") == "integrated":
                # Both fields exist in durable receipts: normal merges record
                # candidate_head; operator-curated acceptance records canonical_commit.
                anchors = [accepted[key] for key in ("canonical_commit", "candidate_head") if key in accepted]
                if (accepted.get("run") != run or accepted.get("contribution") != report["commit"]
                        or not anchors or any(not isinstance(anchor, str)
                            or not re.fullmatch(r"[0-9a-f]{40}", anchor)
                            or anchor != anchors[0] for anchor in anchors)):
                    raise ValueError("accepted contribution receipt is inconsistent; preserve it")
                ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", anchors[0], head],
                                          cwd=record.root, capture_output=True)
                if ancestor.returncode != 0:
                    raise ValueError("accepted contribution is outside current source history; preserve it")
                if "candidate_head" in accepted:
                    contains = subprocess.run(["git", "merge-base", "--is-ancestor", report["commit"],
                                               accepted["candidate_head"]], cwd=record.root, capture_output=True)
                    if contains.returncode != 0:
                        raise ValueError("accepted contribution is absent from its merge commit; preserve it")
                return accepted
            if accepted.get("status") in {"rejected", "conflict", "tests-failed"}:
                if accepted.get("run") != run or accepted.get("contribution") != report["commit"]:
                    raise ValueError("rejected contribution receipt is inconsistent; preserve it")
                if accepted["status"] == "tests-failed" and isinstance(accepted.get("diagnostics"), dict):
                    return dict(accepted, diagnostics=retained_failure_diagnostics(private, accepted))
                return accepted
        if accepted.get("status") == "tests-timeout":
            if accepted.get("run") != run or accepted.get("contribution") != report["commit"]:
                raise ValueError("timeout receipt is inconsistent; preserve it")
            path.replace(path.with_name("integration-timeout-" + uuid.uuid4().hex + ".json"))
            accepted = {}
        if after_review and reject is None:
            require_resident_changes(workspace, report["base"], report["commit"], state)
        assignment = None
        if not (accepted.get("status") == "prepared" and review_decision_recorded(state, accepted, "approved")):
            assignment = require_review_before_deadline(state, run, actor)
        if accepted.get("status") == "prepared":
            # Only an explicit publish may merge a prepared candidate.
            # A reject or a non-publishing review replays without merging,
            # leaving source unchanged and retaining the candidate.
            if reject is not None:
                raise ValueError("prepared candidate retained; reject does not merge; preserve it")
            if not publish:
                return accepted
            if repeat_verification and accepted.get("verification", {}).get("note") != FULL_REPEAT_NOTE:
                raise ValueError("prepared candidate already tested; choose a fresh publication for the full repeat")
            return publish_prepared(record, run, actor, report, path, accepted, admitted=job,
                                    lock_fd=lock.fileno(), assignment=assignment)
        if reject is not None:
            receipt = {"run": run, "actor": actor, "base": head, "contribution": report["commit"],
                       "status": "rejected", "reason": reject}
            authorize_review_decision(record, path, receipt, actor, "rejected", assignment)
            save_result(record, actor, path, receipt)
            return receipt
        if git(record.root, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError("shared source has uncommitted work; preserve it")
        candidate = _candidate_checkout(record.root, private, head)
        git(candidate, "fetch", "--quiet", str(workspace), report["commit"])
        receipt = {"run": run, "actor": actor, "base": head, "contribution": report["commit"],
                   "candidate": candidate.name, "status": "conflict"}
        merged = subprocess.run(["git", "-C", str(candidate), "-c", "commit.gpgsign=false",
                                 "-c", "user.name=Emberhall integrator", "-c", "user.email=house@local",
                                 "merge", "--no-edit", report["commit"]], capture_output=True, text=True)
        (candidate.parent / (candidate.name + ".merge.log")).write_text(merged.stdout + merged.stderr)
        if merged.returncode == 0:
            receipt["candidate_head"] = git(candidate, "rev-parse", "HEAD")
            scope, commands = check_plan(candidate, head, receipt["candidate_head"])
            receipt.update(test_scope=scope, test_commands=commands)
            test_exit = 0
            timed_out = False
            log = candidate.parent / (candidate.name + ".tests.log")
            prior_receipt = path.read_bytes() if path.exists() else None
            reused = False
            if commands:
                candidate_tree = git(candidate, "rev-parse", "HEAD^{tree}")
                receipt_paths = changed_paths(candidate, head, receipt["candidate_head"])
            trusted_digest = None
            verification_note = "no prior passing review available for this contribution"
            prior_verification = accepted.get("verification")
            if (accepted.get("status") == "reviewed" and accepted.get("test_exit") == 0
                    and accepted.get("run") == run and accepted.get("contribution") == report["commit"]):
                verification_note = "prior passing review has no trusted verification digest"
                if isinstance(prior_verification, dict):
                    trusted_digest = prior_verification.get("digest")
            if repeat_verification:
                if (not commands or not isinstance(trusted_digest, str) or prior_verification.get("mode") != "full"
                        or accepted.get("base") != head or prior_verification.get("candidate_tree") != candidate_tree
                        or accepted.get("test_scope") != scope or accepted.get("test_commands") != commands):
                    raise ValueError("full repeat needs a passing full review of the same source and test plan")
                verification_note = FULL_REPEAT_NOTE
            # Keep the contribution lock and allow unrelated integration
            # decisions to proceed during either kind of candidate test.
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            full_seconds = None
            try:
                if commands and isinstance(trusted_digest, str) and not repeat_verification:
                    try:
                        sealed_receipt = load_receipt(private / run)
                        if sealed_receipt is None:
                            verification_note = "saved verification receipt is missing or unreadable"
                        else:
                            decision, verification_note, verify_seconds, spot_seconds = reviewer_decision(
                                sealed_receipt, base=head, contribution=report["commit"],
                                candidate_tree=candidate_tree, test_scope=scope,
                                test_commands=commands,
                                output_bytes=(private / run / OUTPUT_FILENAME).read_bytes(),
                                trusted_digest=trusted_digest, candidate=candidate,
                                changed_paths=receipt_paths)
                            if decision == "reuse":
                                reused = True
                                receipt["verification"] = {
                                    "path": "verification.json", "mode": "reuse",
                                    "digest": trusted_digest, "note": verification_note,
                                    "verify_seconds": verify_seconds,
                                    "spot_seconds": spot_seconds, "candidate_tree": candidate_tree,
                                    "spot_check": sealed_receipt["spot_check"],
                                    "output_sha256": sealed_receipt["output_sha256"]}
                                prior_full_seconds = prior_verification.get(
                                    "full_seconds" if prior_verification.get("mode") == "full"
                                    else "prior_full_seconds")
                                if prior_full_seconds is not None:
                                    receipt["verification"]["prior_full_seconds"] = prior_full_seconds
                    except (OSError, ValueError):
                        verification_note = "saved verification evidence could not be read or checked"
                if reused:
                    log.write_text("Verification reuse: sealed receipt verified "
                                   "and spot-check passed; full commands not re-run\n")
                else:
                    full_started = perf_counter()
                    with log.open("w") as output:
                        output.write("Acceptance scope: " + scope + "\n")
                        for command in commands:
                            output.write(json.dumps(command) + "\n"); output.flush()
                            tested = test_sandbox.run(command, cwd=candidate, stdout=output, timeout=900,
                                                      terminals=test_sandbox.terminals(scope, command))
                            test_exit = tested.returncode
                            if test_exit:
                                break
                    full_seconds = perf_counter() - full_started
            except subprocess.TimeoutExpired:
                # A stalled acceptance run is a decided outcome, not a silent
                # error: record it so the review ends and can be retried.
                timed_out = True
                test_exit = 124
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            source_moved = git(record.root, "rev-parse", "HEAD") != head
            if (path.read_bytes() if path.exists() else None) != prior_receipt:
                raise ValueError("integration receipt changed during review; candidate retained")
            _, current_report = source(record, run, actor, admitted=job)
            if (current_report["base"], current_report["commit"]) != (report["base"], report["commit"]):
                raise ValueError("contribution identity changed during review; candidate retained")
            actual_head = git(candidate, "rev-parse", "HEAD")
            dirty = bool(git(candidate, "status", "--porcelain", "--untracked-files=all"))
            unchanged = actual_head == receipt["candidate_head"] and not dirty
            receipt.update(status="reviewed" if test_exit == 0 and unchanged else "tests-failed",
                           test_exit=test_exit)
            if source_moved and (not publish or repeat_verification or receipt["status"] != "reviewed"):
                raise ValueError("shared source changed during review; candidate retained")
            if timed_out:
                receipt["timed_out"] = True
                diagnostics = failure_diagnostics(log, test_exit)
                diagnostics.update(kind="timeout", timeout_seconds=900, scope=scope,
                                   blocking_command=command)
                receipt["status"] = "tests-timeout"
                receipt["diagnostics"] = diagnostics
            elif test_exit:
                # The exact retained log is the only diagnostic source; no
                # path lookup or re-run is offered.
                receipt["diagnostics"] = failure_diagnostics(log, test_exit)
            elif not unchanged:
                # Tests passed for bytes that no longer exist in the candidate.
                # Say so instead of pretending a named test failed.
                receipt["diagnostics"] = {
                    "kind": "candidate-changed", "test_exit": 0,
                    "reason": "candidate source changed during acceptance; tests do not apply to retained bytes",
                    "expected_head": receipt["candidate_head"], "actual_head": actual_head,
                    "dirty": dirty}
        if (receipt["status"] == "reviewed" and test_exit == 0
                and commands and "verification" not in receipt):
            try:
                sealed = seal(private_dir=private, run=run, actor=actor,
                              base=head, contribution=report["commit"],
                              candidate_tree=candidate_tree,
                              test_scope=scope, test_commands=commands,
                              test_exit=0, output_bytes=log.read_bytes(),
                              changed_paths=receipt_paths, root=candidate)
                receipt["verification"] = {
                    "path": "verification.json", "mode": "full",
                    "note": verification_note,
                    "candidate_tree": candidate_tree, "full_seconds": full_seconds,
                    "digest": sealed["input_digest"],
                    "output_sha256": sealed["output_sha256"]}
            except (OSError, ValueError):
                pass
        if "verification" in receipt:
            # Persist the execution ID before preparing publication so recovery emits the same notice.
            receipt["verification_test_checkout"] = hashlib.sha256(candidate.name.encode("ascii")).hexdigest()
            if assignment is not None:
                # Attribute this test action separately from any publication decision.
                receipt["verification"]["review_assignment"] = assignment
        if publish and receipt["status"] == "reviewed":
            if "verification" in receipt and not source_moved:
                # Keep the coordinator's digest if the assignment ends here.
                # A reviewed receipt can seed a retry but cannot authorize a merge.
                persist_result(path, receipt)
            require_same_review(record.read_state(), run, actor, assignment)
            receipt["status"] = "prepared"
            if not source_moved:
                persist_result(path, receipt)
            return publish_prepared(record, run, actor, report, path, receipt, admitted=job,
                                    lock_fd=lock.fileno(), assignment=assignment)
        if receipt["status"] == "reviewed":
            require_same_review(record.read_state(), run, actor, assignment)
        elif receipt["status"] != "tests-timeout":
            authorize_review_decision(record, path, receipt, actor, receipt["status"], assignment)
        save_result(record, actor, path, receipt)
        return receipt


def prepared_is_stale(record: Record, receipt: dict, head: str) -> bool:
    """A prepared candidate tested on an older source that is not yet part of it."""
    base, target = receipt.get("base", ""), receipt.get("candidate_head", "")
    if not re.fullmatch(r"[0-9a-f]{40}", base) or not re.fullmatch(r"[0-9a-f]{40}", target):
        return False
    if head == base:
        return False
    included = subprocess.run(["git", "merge-base", "--is-ancestor", target, head],
                              cwd=record.root, capture_output=True).returncode == 0
    return not included


def combine_review(record: Record, run: str, actor: str, report: dict, path: Path,
                   receipt: dict, original: Path, head: str, admitted: bool,
                   lock_fd: int) -> tuple[dict, str | None]:
    """Check one combination while holding the contribution's decision lock."""
    from .source_delivery import require_review_before_deadline

    reason = "shared source changed during review; candidate retained"
    base, target = receipt["base"], receipt["candidate_head"]
    if (receipt.get("verification", {}).get("note") == FULL_REPEAT_NOTE
            or git(record.root, "status", "--porcelain", "--untracked-files=all")
            or subprocess.run(["git", "merge-base", "--is-ancestor", base, head],
                              cwd=record.root, capture_output=True).returncode):
        raise ValueError(reason)
    assignment = require_review_before_deadline(record.read_state(), run, actor)
    try:
        moved = set(changed_paths(record.root, base, head))
        touched = set(changed_paths(original, report["base"], report["commit"]))
        touched.update(changed_paths(original, base, target))
    except UnicodeError as exc:
        raise ValueError(reason + " (unreadable changed paths)") from exc
    # Disabling rename detection includes both endpoints. Fold case and Unicode
    # spelling conservatively for checkouts on case-insensitive filesystems.
    def normalized(paths):
        return {unicodedata.normalize("NFD", name.casefold()) for name in paths}

    def parents(paths):
        return {name[:i] for name in paths for i, char in enumerate(name) if char == "/"}

    moved, touched = normalized(moved), normalized(touched)
    if not moved:
        raise ValueError(reason + " (no changed source paths)")
    if moved & (touched | parents(touched)) or touched & parents(moved):
        raise ValueError(reason + " (overlapping paths)")

    candidate = _candidate_checkout(record.root, path.parent.parent, head)
    git(candidate, "fetch", "--quiet", str(original), target)
    merged = subprocess.run(["git", "-c", "commit.gpgsign=false",
                             "-c", "user.name=Emberhall integrator", "-c", "user.email=house@local",
                             "merge", "--no-edit", target], cwd=candidate, capture_output=True, text=True)
    (candidate.parent / (candidate.name + ".merge.log")).write_text(merged.stdout + merged.stderr)
    if merged.returncode:
        raise ValueError(reason + " (combination merge failed)")
    combined_head = git(candidate, "rev-parse", "HEAD")
    delta = ["diff", "--no-ext-diff", "--no-textconv", "--raw", "--no-abbrev", "--no-renames", "-z"]
    if git(candidate, *delta, base, target) != git(candidate, *delta, head, combined_head):
        raise ValueError(reason + " (combination changed the reviewed delta)")
    tree = git(candidate, "rev-parse", "HEAD^{tree}")
    scope, commands = check_plan(candidate, head, combined_head)
    prior = path.read_bytes() if path.exists() else None
    fcntl.flock(lock_fd, fcntl.LOCK_UN)
    try:
        with (candidate.parent / (candidate.name + ".tests.log")).open("w") as output:
            output.write("Acceptance scope: " + scope + "\n")
            for command in commands:
                output.write(json.dumps(command) + "\n")
                output.flush()
                tested = test_sandbox.run(command, cwd=candidate, stdout=output, timeout=900,
                                          terminals=test_sandbox.terminals(scope, command))
                if tested.returncode:
                    raise ValueError(reason + " (combined checks failed)")
    except subprocess.TimeoutExpired as exc:
        raise ValueError(reason + " (combined checks timed out)") from exc
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
    if (git(record.root, "rev-parse", "HEAD") != head
            or (path.read_bytes() if path.exists() else None) != prior
            or git(candidate, "rev-parse", "HEAD") != combined_head
            or git(candidate, "status", "--porcelain", "--untracked-files=all")):
        raise ValueError(reason)
    _, current_report = source(record, run, actor, admitted=admitted)
    if current_report != report:
        raise ValueError(reason + " (contribution changed)")
    require_same_review(record.read_state(), run, actor, assignment)
    combined = dict(run=run, actor=actor, base=head, contribution=report["commit"],
                    candidate=candidate.name, candidate_head=combined_head, status="prepared",
                    test_scope=scope, test_commands=commands, test_exit=0,
                    combined_review={"original_base": base, "new_base": head, "checked_tree": tree})
    persist_result(path.with_name("integration-stale-" + uuid.uuid4().hex + ".json"), receipt)
    persist_result(path, combined)
    return combined, assignment


def publish_prepared(record: Record, run: str, actor: str, report: dict, path: Path,
                     receipt: dict, *, admitted: bool, lock_fd: int, assignment: str | None) -> dict:
    candidate_name = receipt.get("candidate", "")
    target = receipt.get("candidate_head", "")
    base = receipt.get("base", "")
    if (receipt.get("run") != run or receipt.get("contribution") != report["commit"]
            or receipt.get("test_exit") != 0 or not re.fullmatch(r"integration-[0-9a-f]{32}", candidate_name)
            or not re.fullmatch(r"[0-9a-f]{40}", target) or not re.fullmatch(r"[0-9a-f]{40}", base)):
        raise ValueError("prepared integration receipt is inconsistent; preserve it")
    candidate = path.parent.parent / candidate_name
    if (git(candidate, "rev-parse", "HEAD") != target
            or git(candidate, "status", "--porcelain", "--untracked-files=all")):
        raise ValueError("prepared candidate changed; preserve it")
    combined = receipt.get("combined_review")
    if combined is not None and (
            combined.get("new_base") != base
            or git(candidate, "rev-parse", "HEAD^{tree}") != combined.get("checked_tree")):
        raise ValueError("combined review tree changed; candidate retained")
    if subprocess.run(["git", "merge-base", "--is-ancestor", report["commit"], target],
                      cwd=candidate, capture_output=True).returncode:
        raise ValueError("prepared candidate lacks contribution; preserve it")
    head = git(record.root, "rev-parse", "HEAD")
    already = subprocess.run(["git", "merge-base", "--is-ancestor", target, head],
                             cwd=record.root, capture_output=True).returncode == 0
    if not already:
        if head != base and "combined_review" not in receipt:
            receipt, assignment = combine_review(record, run, actor, report, path, receipt,
                                                 candidate, head, admitted, lock_fd)
            return publish_prepared(record, run, actor, report, path, receipt, admitted=admitted,
                                    lock_fd=lock_fd, assignment=assignment)
        if head != base or git(record.root, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError("shared source changed during review; candidate retained")
        git(record.root, "fetch", "--quiet", str(candidate), target)
        _, current_report = source(record, run, actor, admitted=admitted)
        if current_report != report:
            raise ValueError("contribution changed during review; candidate retained")
        if (git(record.root, "rev-parse", "HEAD") != base
                or git(record.root, "status", "--porcelain", "--untracked-files=all")):
            raise ValueError("shared source changed during review; candidate retained")
        state = record.read_state()
        if install_after_review(state):
            require_resident_changes(record.root, head, target, state)
            authorize_review_decision(record, path, receipt, actor, "approved", assignment)
            receipt["review_install_pending"] = True
            persist_result(path, receipt)
            subprocess.run(["git", "merge", "--ff-only", target], cwd=record.root, check=True,
                           capture_output=True, pass_fds=(lock_fd,))
            return recover_review_install(record, path, receipt, state, merged=True)
        authorize_review_decision(record, path, receipt, actor, "approved", assignment)
        git(record.root, "merge", "--ff-only", target)
    else:
        authorize_review_decision(record, path, receipt, actor, "approved", assignment)
    receipt["status"] = "integrated"
    save_result(record, receipt["actor"] if "review_assignment" in receipt else actor, path, receipt)
    return receipt


def recover_review_installs(record: Record, private: Path, state: dict) -> None:
    """Look for interrupted review installs under integration.lock."""
    for path in private.glob("*/integration.json"):
        try:
            receipt = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue  # Legacy partial receipts cannot authorize an install.
        if isinstance(receipt, dict) and receipt.get("review_install_pending") is True:
            recover_review_install(record, path, receipt, state)


def recover_review_install(record: Record, path: Path, receipt: dict, state: dict,
                           *, merged: bool = False) -> dict | None:
    """Resume a migrated merge through its durable receipt and queue write. Hold integration.lock."""
    from .renovation import request_after_review
    run = path.parent.name
    target, reviewer = receipt.get("candidate_head"), receipt.get("actor")
    item = state.get("life", {}).get("runs", {}).get(run)
    if (not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run) or not item or item["status"] != "completed"
            or not isinstance(reviewer, str) or reviewer not in state["residents"] or reviewer == item["resident"]
            or receipt.get("run") != run or receipt.get("status") not in {"prepared", "integrated"}
            or receipt.get("test_exit") != 0 or receipt.get("canonical_commit", target) != target
            or not all(isinstance(receipt.get(key), str) and re.fullmatch(r"[0-9a-f]{40}", receipt[key])
                       for key in ("base", "candidate_head", "contribution"))):
        raise ValueError("review install requires an independent integration receipt; preserve it")
    if receipt["status"] == "prepared" and not merged:
        refs = ["HEAD"]
        if record.ref("refs/heads/main"):
            refs.append("refs/heads/main")
        if not any(subprocess.run(["git", "merge-base", "--is-ancestor", target, ref],
                                  cwd=record.root, capture_output=True).returncode == 0 for ref in refs):
            del receipt["review_install_pending"]
            persist_result(path, receipt)
            return None    # The worker stopped before the fast-forward.
    report = json.loads((path.parent / "contribution.json").read_text())
    validate_contribution_identity(report, item["source_head"])
    if (report["commit"] != receipt["contribution"] or subprocess.run(
            ["git", "merge-base", "--is-ancestor", report["commit"], target], cwd=record.root,
            capture_output=True).returncode):
        raise ValueError("review install target does not contain the stopped contribution")
    receipt["status"] = "integrated"
    save_result(record, reviewer, path, receipt, request="integrated-for-review-install:" + run)
    data = {"run": run, "author": item["resident"], "reviewer": reviewer,
            "commit": target, "contribution": report["commit"]}
    receipt["review_install"] = request_after_review(record, data, receipt["base"])
    del receipt["review_install_pending"]
    persist_result(path, receipt)
    return receipt


def persist_result(path: Path, receipt: dict):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as output:
        temporary.chmod(0o600)
        output.write(json.dumps(receipt, indent=2) + "\n")
        output.flush(); os.fsync(output.fileno())
    os.replace(temporary, path)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def save_result(record: Record, actor: str, path: Path, receipt: dict, request: str | None = None, *, check=None):
    if receipt["status"] == "integrated" and SOURCE_CHANGE not in receipt:
        state = record.read_state()
        if staged_milestones(state) and request not in state["receipts"]:
            target = receipt.get("canonical_commit", receipt.get("candidate_head"))
            paths = changed_paths(record.root, receipt["base"], target)
            receipt[SOURCE_CHANGE] = changes_source(paths)
    persist_result(path, receipt)
    notice = {"text": "house-integration-v1 " + json.dumps({
        k: v for k, v in receipt.items() if k not in JOURNAL_EXCLUDED_FIELDS}, sort_keys=True)}
    if "verification_test_checkout" in receipt:
        # Resident `say` commands only supply text. Keep worker evidence in event metadata.
        notice["verification_test_checkout"] = receipt["verification_test_checkout"]
    if SOURCE_CHANGE in receipt:
        notice[SOURCE_CHANGE] = receipt[SOURCE_CHANGE]
    if check is None:
        record.append("say", actor, notice, request)
    else:
        record.append("say", actor, notice, request, check=check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("run")
    parser.add_argument("--as", dest="actor", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true", help="accept tested candidate by fast-forward")
    mode.add_argument("--inspect", action="store_true", help="read bounded committed diff without running or accepting it")
    mode.add_argument("--reject", metavar="REASON", help="decline this candidate, preserving its source")
    parser.add_argument("--repeat-verification", action="store_true",
                        help="with --publish, repeat matching full checks for a cost comparison")
    parser.add_argument("--path", help="exact changed path to inspect, with committed text when small")
    parser.add_argument("--diff-after", type=int, help="byte offset to continue reading committed diff")
    parser.add_argument("--content-after", type=int, help="byte offset to continue reading committed text for --path")
    parser.add_argument("--bundle", action="store_true")
    parser.add_argument("--file-contents", action="store_true",
                        help="page complete committed file bytes instead of a patch; requires --bundle")
    parser.add_argument("--paths", nargs="+")
    parser.add_argument("--offset", type=int)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.repeat_verification and not args.publish:
        parser.error("--repeat-verification requires --publish")
    try:
        validate_inspect_options(
            inspect=args.inspect, path=args.path,
            diff_after=args.diff_after, content_after=args.content_after,
            bundle=args.bundle, paths=args.paths, offset=args.offset, preview=args.preview,
            file_contents=args.file_contents,
        )
        record = Record(args.repo)
        result = (inspect_contribution(record, args.run, args.actor, args.path,
                                       diff_after=args.diff_after, content_after=args.content_after,
                                       bundle=args.bundle, paths=args.paths, offset=args.offset, preview=args.preview,
                                       file_contents=args.file_contents)
                  if args.inspect else
                  integrate(record, args.run, args.actor, publish=args.publish, reject=args.reject,
                            repeat_verification=args.repeat_verification))
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"integration retained for review: {type(error).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
