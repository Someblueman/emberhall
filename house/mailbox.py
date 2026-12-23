"""Bounded per-room journal requests, executed only by the existing coordinator."""
from __future__ import annotations

from argparse import ArgumentParser
from collections import deque
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import difflib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import stat
import sys
import time
import uuid

from .__main__ import MAX_EXACT_EVENTS, parser, read_state_head, run as dispatch, validate_status_options, wait_digest
from .record import REF, Record
from .resident_actions import ACTIONS
from .files import workspace_location

JOURNAL_READ_JOBS = frozenset({"lens", "receipt"})

ALLOWED = frozenset({"status", "rules", "verify", "read", "digest", "wait", "lesson", "handoff", "arrive", "rename", "wake",
                    "sleep", "say", "task", "ready", "withdraw", "claim", "renew", "release", "finish", "learn",
                    "review", "supersede", "life", "shelf", "claim-review"}) | ACTIONS | JOURNAL_READ_JOBS
MUTATIONS = ALLOWED - ({"status", "rules", "verify", "read", "digest", "wait", "lesson", "handoff"} | JOURNAL_READ_JOBS)
READ_ONLY = ALLOWED - MUTATIONS
LIGHT_COMMANDS = frozenset({"status", "read", "digest"})
CHEAP_COMMANDS = LIGHT_COMMANDS | {"wake", "claim", "task", "wait"}


def _bare_status(args) -> bool:
    """True when a status request has no mode flag and asks for the full read."""
    return (
        args.snapshot is None and args.since is None and args.base_at is None
        and args.base_sha256 is None and args.review_clock is None
        and not args.review_clock_audit and args.covered_research is None
        and not args.tasks and getattr(args, "task", None) is None
        and args.finished_task is None and not args.queue and not args.help_inbox
        and args.wake_backlog is None and not args.morning_round
        and not args.house_focus and args.now is None and args.idea is None
        and not args.shelf and args.limit is None and args.offset is None
        and args.after is None and args.scale is None and args.standing is None
        and getattr(args, "changed", None) is None
        and getattr(args, "id_prefix", None) is None
        and getattr(args, "idea_view", None) is None and not hasattr(args, "actor"))


def is_changed_check(args) -> bool:
    """True for the one-poll question that asks only whether the journal moved."""
    return getattr(args, "command", None) == "status" and getattr(args, "changed", None) is not None


def thin_response(command: str, response: dict, full_size: int, *, keep_result: bool = False) -> dict:
    """Compact stub for a successful read-only response; full copy goes to the room.

    The private envelope keeps timing, request and integrity hashes so
    work_metrics.waiting() and lookup_receipt() keep working. Mutations,
    action jobs and small results are kept in full. A stub only replaces a
    response when it uses fewer bytes. ``keep_result`` protects a reply that
    is already small and whose whole point is its answer.
    """
    if (keep_result or command not in READ_ONLY or not response.get("ok")
            or "result" not in response):
        return response
    raw = json.dumps(response["result"], sort_keys=True, allow_nan=False).encode()
    stub = {k: v for k, v in response.items() if k != "result"}
    stub.update({"omitted_read_body": True, "result_bytes": len(raw),
                 "result_sha256": hashlib.sha256(raw).hexdigest()})
    return stub if len(json.dumps(stub).encode()) < full_size else response


MAX_REQUEST, MAX_RESPONSE = 256_000, 12_000_000
READ_SCAN_LIMIT = 800
FORWARD_READ_LIMIT = 500
READ_KIND = re.compile(r"[a-z][a-z0-9_-]*(?::[a-z][a-z0-9_-]*)?")
INTEGRATION_NOTICE_KIND = "house-integration-v1"
ID = re.compile(r"[0-9a-f]{64}")
RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
ERRORS = (OSError, ValueError, KeyError, TypeError, RecursionError)
BATCH_COMMANDS = frozenset({"wake", "read", "digest", "receipt", "claim", "renew", "say", "finish", "release",
                            "status"})
BATCH_LABEL = re.compile(r"[a-z0-9][a-z0-9-]{0,127}")
MAX_BATCH_CALLS = 16
WAKE_PREVIEW_BYTES = 8 * 1024


class _MailboxEntryChanged(ValueError):
    """The opened entry changed before its bytes could be accepted."""


@contextmanager
def directory(root: Path, *parts: str, create=False):
    fd = os.open(root, DIRECTORY)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def read_json(fd: int, name: str, limit: int):
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(handle)
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("mailbox entry must be a bounded regular file")
        with os.fdopen(handle, "rb", closefd=False) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(handle)
        identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
        if len(raw) > limit:
            raise ValueError("mailbox entry changed while reading")
        if identity(before) != identity(after):
            raise _MailboxEntryChanged("mailbox entry changed while reading")
        return json.loads(raw)
    finally:
        os.close(handle)


def response_bytes(response: dict) -> bytes:
    from .shelf_status import inventory_json_bytes, is_inventory_result

    if is_inventory_result(response.get("result")):
        return inventory_json_bytes(response, sort_keys=True, allow_nan=False)
    return json.dumps(response, sort_keys=True, allow_nan=False).encode()


def render_result(result) -> str:
    from .shelf_status import inventory_json_bytes, is_inventory_result

    if is_inventory_result(result):
        return inventory_json_bytes(result, indent=2).decode("utf-8")
    return json.dumps(result, indent=2)


def write_json(fd: int, name: str, value: dict, limit: int):
    raw = response_bytes(value)
    if len(raw) > limit:
        raise ValueError("mailbox message exceeds its size limit")
    temporary = ".tmp-" + uuid.uuid4().hex
    handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            existing = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not stat.S_ISREG(existing.st_mode):
                raise ValueError("mailbox destination is not a regular file")
        except FileNotFoundError:
            pass
        os.replace(temporary, name, src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:
            os.unlink(temporary, dir_fd=fd)
        except FileNotFoundError:
            pass


def fingerprint(argv: list[str] | dict) -> str:
    return hashlib.sha256(json.dumps(argv, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def alias_id(value: str) -> str:
    return hashlib.sha256(("request\0" + value).encode()).hexdigest()


def _receipt_key(run: str, request: str) -> str:
    if not isinstance(request, str) or not request:
        raise ValueError("invalid receipt request id")
    if ID.fullmatch(request):
        return request
    prefix = "mailbox-" + run + "-"
    if request.startswith(prefix) and ID.fullmatch(request[len(prefix):]):
        return request[len(prefix):]
    return alias_id(request)


def archive_dir_for_closed_run(private: Path, run: str) -> Path | None:
    """Return ``private/<run>/archive`` when present as a real directory, never following symlinks."""
    from . import mailbox_archive
    if not isinstance(run, str) or RUN.fullmatch(run) is None:
        raise ValueError("invalid run id")
    try:
        with directory(Path(private), run) as run_fd:
            try:
                info = os.stat(mailbox_archive.ARCHIVE_DIR_NAME, dir_fd=run_fd, follow_symlinks=False)
            except FileNotFoundError:
                return None
            if not stat.S_ISDIR(info.st_mode):
                raise mailbox_archive.ArchiveCorruptionError("archive path is not a directory")
    except FileNotFoundError:
        return None
    try:
        with directory(Path(private), run, mailbox_archive.ARCHIVE_DIR_NAME):
            pass
    except OSError as exc:
        raise mailbox_archive.ArchiveCorruptionError("archive directory unreadable") from exc
    return Path(private) / run / mailbox_archive.ARCHIVE_DIR_NAME


def mailbox_directory_is_current(private: Path, run: str, opened: int) -> bool:
    """Does an open descriptor still refer to the run's live mailbox?"""
    try:
        with directory(Path(private), run, "mailbox") as current:
            return os.path.samestat(os.fstat(opened), os.fstat(current))
    except FileNotFoundError:
        return False


def lookup_receipt(private: Path, run: str, request: str) -> dict:
    """Read a saved receipt from the live mailbox or its verified closed-run archive."""
    from . import mailbox_archive
    if not isinstance(run, str) or RUN.fullmatch(run) is None:
        raise ValueError("invalid run id")
    key = _receipt_key(run, request)
    try:
        ctx = directory(Path(private), run, "mailbox")
        receipts = ctx.__enter__()
    except FileNotFoundError:
        receipts = None
    if receipts is not None:
        try:
            item = read_json(receipts, key + ".json", MAX_REQUEST + MAX_RESPONSE)
            if not isinstance(item, dict):
                raise ValueError("invalid saved mailbox receipt")
            return item
        except (FileNotFoundError, ValueError):
            if mailbox_directory_is_current(private, run, receipts):
                raise
            archive_dir = archive_dir_for_closed_run(Path(private), run)
            if archive_dir is None:
                raise
        finally:
            ctx.__exit__(None, None, None)
    else:
        archive_dir = archive_dir_for_closed_run(Path(private), run)
        if archive_dir is None:
            raise FileNotFoundError(f"receipt not found: {key}")
    entries = mailbox_archive.list_entries(archive_dir)
    rel = f"mailbox/{key}.json"
    if not any(entry["name"] == rel for entry in entries):
        raise FileNotFoundError(f"receipt not found in archive: {key}")
    raw = mailbox_archive.read_entry(archive_dir, rel)
    if len(raw) > MAX_REQUEST + MAX_RESPONSE:
        raise ValueError("mailbox entry must be a bounded regular file")
    item = json.loads(raw)
    if not isinstance(item, dict):
        raise ValueError("invalid saved mailbox receipt")
    return item


READ_LIMIT_HINT = (
    f"--limit allows up to {FORWARD_READ_LIMIT} for forward read, including "
    "--skip-bookkeeping, and up to 200 for read --tail, read --kind, and digest."
)
READ_BOOKKEEPING_HINT = (
    "Use --skip-bookkeeping to drop pure watch-keeper run chatter (never a failure). "
    f"A filtered forward read scans up to {READ_SCAN_LIMIT} events per page."
)
READ_ARGUMENT_USAGE = (
    "usage: read --as ACTOR [--after AFTER] [--limit LIMIT] [--tail]\n"
    "       [--slim | --full SEQ] [--kind OP[:KIND]] [--raw] [--skip-bookkeeping]\n"
    "read --full SEQ replaces --after, --limit and --tail. Repeat --full for multiple sequences.\n"
    + READ_LIMIT_HINT + "\n" + READ_BOOKKEEPING_HINT
)


def _argument_hint(text: str, *, usage: str | None = None) -> str:
    """Usage and error lines from argparse output, bounded, for a mistyped command.

    The legacy first line of the caller stays unchanged; callers match on it to
    retry against older clients. Only the flag names the resident typed are
    echoed, never the source roots the parser was given.
    """
    error = None
    for line in text.splitlines():
        stripped = line.strip()
        if usage is None and stripped.startswith("usage:"):
            usage = stripped[:240]
        if error is None and ": error:" in stripped:
            error = stripped[:240]
    return "\n".join(line for line in (usage, error) if line)


def _unknown_command(name: str) -> str:
    """Refusal for a first word that is no resident command, naming what to send.

    A bare refusal costs the resident a second round trip on help before the
    retry; naming the word and the nearest real command lets the same run
    correct itself. The echo is bounded and escaped, and no other argument or
    source root appears in it.
    """
    shown = name[:40]
    nearest = difflib.get_close_matches(shown, sorted(ALLOWED), n=1, cutoff=0.6)
    hint = f"; did you mean {nearest[0]!r}?" if nearest else ""
    return f"unknown resident command {shown!r}{hint}; run --help for the command list"


def parse(argv: list[str], repo: Path, workspace: Path, resident: str):
    if (not isinstance(argv, list) or not 1 <= len(argv) <= 128 or
            not all(isinstance(arg, str) and len(arg) <= 100_000 for arg in argv)):
        raise ValueError("use a bounded normal resident command")
    if argv[0] not in ALLOWED:
        raise ValueError(_unknown_command(argv[0]))
    if any(arg in {"--repo", "--artifacts-from", "--help", "-h"} or
           arg.startswith(("--repo=", "--artifacts-from=")) for arg in argv):
        raise ValueError("mailbox command cannot override its root or request remote help")
    raw_read = argv[0] == "read" and "--raw" in argv
    parser_argv = [arg for arg in argv if arg != "--raw"] if raw_read else argv
    skip_bookkeeping = argv[0] in {"read", "digest", "wait"} and "--skip-bookkeeping" in argv
    if skip_bookkeeping:
        parser_argv = [arg for arg in parser_argv if arg != "--skip-bookkeeping"]
    stderr = io.StringIO()
    with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
        try:
            if argv[0] in ACTIONS:
                from .resident_actions import parse as action_parse
                return action_parse(argv, resident)
            if argv[0] in {"read", "wait"}:
                options = ArgumentParser(add_help=False, allow_abbrev=False)
                options.add_argument("--kind", dest="kinds", action="append", default=[])
                selection, parser_argv = options.parse_known_args(parser_argv)
            args = parser().parse_args(["--repo", str(repo), "--artifacts-from", str(workspace), *parser_argv])
        except SystemExit:
            diagnostic = stderr.getvalue()
            if argv[0] == "read":
                for root in (repo, workspace):
                    diagnostic = diagnostic.replace(str(root), "<source root>")
                hint = _argument_hint(diagnostic, usage=READ_ARGUMENT_USAGE)
            else:
                hint = _argument_hint(diagnostic)
            raise ValueError(
                "invalid resident command arguments\n" + hint if hint
                else "invalid resident command arguments") from None
    if args.repo != str(repo) or args.artifacts_from != str(workspace):
        raise ValueError("fixed source roots cannot be overridden")
    if hasattr(args, "actor") and args.actor != resident:
        raise ValueError("this mailbox belongs to another resident")
    if raw_read and (args.slim or args.full is not None):
        raise ValueError("read --raw cannot be combined with --slim or --full")
    if argv[0] in {"read", "digest"}:
        args.skip_bookkeeping = skip_bookkeeping
    if args.command == "read":
        args.kinds = selection.kinds
        if not all(len(kind) <= 100 and READ_KIND.fullmatch(kind) for kind in args.kinds):
            raise ValueError("read --kind requires an operation or operation:kind")
        if args.kinds and (args.tail or args.full is not None):
            raise ValueError("read --kind cannot be combined with --tail or --full")
        if args.skip_bookkeeping and args.kinds:
            raise ValueError("read --skip-bookkeeping cannot be combined with --kind")
        if args.skip_bookkeeping and args.full is not None:
            raise ValueError("read --skip-bookkeeping cannot be combined with --full")
        if args.skip_bookkeeping and args.tail and args.after is not None:
            raise ValueError("read --tail excludes --after")
    if args.command == "digest" and skip_bookkeeping:
        # digest has no --kind/--tail/--full modes of its own; the flag only filters.
        pass
    if args.command == "life":
        data = json.loads(args.data)
        if not isinstance(data, dict) or data.get("kind") not in {
                "identity", "activity", "room", "ambition", "help", "source-prerequisite",
                "room-plan", "room-open", "room-repurpose", "room-close"}:
            raise ValueError("not a resident life command")
    if args.command == "shelf":
        from .shelf_gate import ACTIONS as SHELF_ACTIONS
        data = json.loads(args.data)
        if not isinstance(data, dict) or data.get("kind") not in SHELF_ACTIONS:
            raise ValueError("not a resident shelf command")
    if args.command == "wait":
        args.kinds = selection.kinds
        args.skip_bookkeeping = skip_bookkeeping
        if not all(len(kind) <= 100 and READ_KIND.fullmatch(kind) for kind in args.kinds):
            raise ValueError("wait --kind requires an operation or operation:kind")
        if args.skip_bookkeeping and args.kinds:
            raise ValueError("wait --skip-bookkeeping cannot be combined with --kind")
        if getattr(args, "digest", False) and (args.kinds or args.skip_bookkeeping):
            raise ValueError("wait --digest cannot be combined with --kind or --skip-bookkeeping")
    if args.command == "wait" and not 1 <= args.seconds <= 3600:
        raise ValueError("wait must be between 1 and 3600 seconds")
    return args


def snapshot(record: Record):
    cached = getattr(record, "_mailbox_snapshot", None)
    head = record.ref(REF)
    if cached is None or cached[2] != head:
        cached = record.read()
        record._mailbox_snapshot = cached
    record._mailbox_state_snapshot = (cached[0], cached[2])
    return cached


def state_snapshot(record: Record) -> tuple[dict, str]:
    cached = getattr(record, "_mailbox_state_snapshot", None)
    head = record.ref(REF)
    if cached is None or cached[1] != head:
        cached = read_state_head(record)
        record._mailbox_state_snapshot = cached
    return cached


def _read_events_from(record: Record, resident: str, start: int, end: int) -> list[dict]:
    """Read only events[start:end] in bounded pages without materializing full history."""
    collected: list[dict] = []
    cursor = max(0, start)
    while cursor < end:
        batch = min(200, end - cursor)
        page, _ = record.read_page(resident, after=cursor, limit=batch)
        items = page["events"]
        if not items:
            break
        collected.extend(items)
        cursor = page["through"]
    return collected


def kind_matcher(kinds):
    """Predicate for one journal event against read --kind selectors.

    Mirrors the matching read_by_kind always used: plain ops, op:kind,
    say:house-integration-v1 by exact prefix, and controller assignment and
    wait prefixes for say events from the controller.
    """
    from .life import CONTROLLER
    from .work_metrics import ASSIGNMENT_PREFIX, WAIT_PREFIX

    kinds = set(kinds)
    integration_notices = f"say:{INTEGRATION_NOTICE_KIND}" in kinds
    integration_prefix = INTEGRATION_NOTICE_KIND + " "
    controller_prefixes = tuple(prefix for prefix in (ASSIGNMENT_PREFIX, WAIT_PREFIX)
                                if f"say:{prefix.rstrip()}" in kinds)

    def matches(event: dict) -> bool:
        op = event["op"]
        data = event["data"]
        return (op in kinds or f"{op}:{data.get('kind')}" in kinds
                or (integration_notices and op == "say"
                    and data["text"].startswith(integration_prefix))
                or (controller_prefixes and op == "say" and event["actor"] == CONTROLLER
                    and data["text"].startswith(controller_prefixes)))

    return matches


def read_by_kind(record: Record, args) -> dict:
    """Select events from verified pages while tracking all sequences scanned."""
    limit = 50 if args.limit is None else args.limit
    kinds = set(args.kinds)
    matches = kind_matcher(args.kinds)
    page, head = record.read_page(args.actor, after=args.after, limit=limit)
    after = page["through"] - len(page["events"])
    latest = page["latest"]
    scan_end = min(latest, after + READ_SCAN_LIMIT)
    through = after
    events = []
    while True:
        for event in page["events"]:
            through = event["sequence"]
            if matches(event):
                events.append(event)
                if len(events) == limit:
                    break
        if len(events) == limit or through == scan_end:
            break
        page, _ = record.read_page(args.actor, after=through, limit=min(200, scan_end - through))

    result = {"through": through, "latest": latest, "has_more": through < latest, "events": events}
    if not args.slim:
        return result | {"kinds": args.kinds}

    from .digest import slim_lines

    compact = slim_lines(result)
    # Omitted sequences are expected in a filtered page, including at its end.
    compact["cursor"].update(gaps=[], has_more=result["has_more"])
    compact["note"] += " Advance --after to through even when no events match. A filtered page omits other events."
    selection = " ".join(f"--kind {kind}" for kind in args.kinds)
    next_page = f"read --as {args.actor} --after {through} --limit {limit} --slim {selection}"
    return compact | {"source": {"journal_head": head, "after": after}, "kinds": args.kinds,
                      "next": next_page if result["has_more"] else None}


def read_skip_bookkeeping(record: Record, args) -> dict:
    """Filtered catch-up that skips pure watch-keeper run chatter.

    Scans at most READ_SCAN_LIMIT journal entries per call, keeps every
    non-bookkeeping event in order (failures are never skipped), and advances
    --after to through even on an empty page. The returned cursor keeps the
    original through/latest while reporting skipped counts in slim mode.
    """
    from .digest import is_bookkeeping_event, slim_lines

    limit = args.limit
    if limit is None:
        limit = 100 if args.slim else 50
    if getattr(args, "tail", False):
        if getattr(args, "after", None) is not None:
            raise ValueError("read --tail excludes --after")
        # Filtered tail: newest window with pure watch-keeper run chatter
        # omitted; recorded failures are never skipped.
        page, head = record.read_page(args.actor, after=None, limit=limit, tail=True)
        after = page["through"] - len(page["events"])
        events = []
        for event in page["events"]:
            bookkeeping, label = wake_event_label(event)
            if not bookkeeping:
                events.append(event)
            elif label:
                events.append(event | {"data": {"text": label}} if args.slim else event)
        skipped = len(page["events"]) - len(events)
        through, latest = page["through"], page["latest"]
        result = {"through": through, "latest": latest, "has_more": False,
                  "events": events}
        if not args.slim:
            result["skipped"] = skipped
            result["filtered"] = True
            return result
        compact = slim_lines({"events": events, "through": through,
                              "latest": latest, "has_more": False})
        compact["cursor"].update(gaps=[], has_more=False, skipped=skipped,
                                 filtered=True,
                                 original_event_count=len(events) + skipped)
        compact["note"] += " A filtered page omits bookkeeping."
        return compact | {"source": {"journal_head": head, "after": after},
                          "next": None}
    if not 1 <= limit <= FORWARD_READ_LIMIT:
        raise ValueError(f"read limit must be between 1 and {FORWARD_READ_LIMIT}")
    page, head = record.read_page(args.actor, after=args.after, limit=min(limit, 200))
    after = page["through"] - len(page["events"])
    latest = page["latest"]
    scan_end = min(latest, after + READ_SCAN_LIMIT)
    through = after
    events = []
    skipped = 0
    while True:
        for event in page["events"]:
            through = event["sequence"]
            if is_bookkeeping_event(event):
                skipped += 1
                continue
            events.append(event)
            if len(events) == limit:
                break
        if len(events) == limit or through == scan_end:
            break
        page, _ = record.read_page(args.actor, after=through, limit=min(200, scan_end - through))

    result = {"through": through, "latest": latest, "has_more": through < latest, "events": events}
    if not args.slim:
        result["skipped"] = skipped
        result["filtered"] = True
        return result

    compact = slim_lines({"events": events, "through": through, "latest": latest,
                          "has_more": result["has_more"]})
    compact["cursor"].update(gaps=[], has_more=result["has_more"],
                             skipped=skipped, filtered=True,
                             original_event_count=len(events) + skipped)
    compact["note"] += " Advance --after to through even when no events match. A filtered page omits bookkeeping."
    slim_flag = " --slim"
    next_page = f"read --as {args.actor} --after {through} --limit {limit}{slim_flag} --skip-bookkeeping"
    return compact | {"source": {"journal_head": head, "after": after},
                      "next": next_page if result["has_more"] else None}


def wait_first_match(record: Record, resident: str, after: int, scan_after: int,
                     kinds, skip_bookkeeping: bool, *, through: int):
    """First event after ``after`` matching a filtered wait, if any.

    Starts at ``scan_after`` so a pending wait only rescans newly appended
    events, using the same selector rules as read_by_kind (or, with
    ``skip_bookkeeping``, any non-bookkeeping event). Returns the first
    match (or None) and the new scan cursor; never touches the journal or
    the resident cursor. Scans at most READ_SCAN_LIMIT events per call,
    and never scans beyond the caller's journal snapshot.
    """
    if skip_bookkeeping:
        from .digest import is_bookkeeping_event

        def matches(event: dict) -> bool:
            return not is_bookkeeping_event(event)
    else:
        matches = kind_matcher(kinds)
    cursor = max(after, scan_after)
    scanned = 0
    while cursor < through and scanned < READ_SCAN_LIMIT:
        page, _ = record.read_page(resident, after=cursor,
                                   limit=min(200, READ_SCAN_LIMIT - scanned, through - cursor))
        for event in page["events"]:
            cursor = event["sequence"]
            if matches(event):
                return event, cursor
        scanned += len(page["events"])
        if not page["events"] or cursor >= page["latest"]:
            break
    return None, cursor


def digest_skip_bookkeeping(record: Record, args) -> dict:
    """Digest over one page with watch-keeper run chatter omitted."""
    from .digest import build_digest, build_wake_snapshot

    limit = 50 if args.limit is None else args.limit
    # Mirror house.__main__._read_page_and_state single-head loop.
    for _ in range(8):
        page, head = record.read_page(args.actor, after=args.after, limit=limit)
        cached = getattr(record, "_mailbox_state_snapshot", None)
        if cached is not None and cached[1] == head:
            state = cached[0]
            break
        state, state_head = state_snapshot(record)
        if state_head == head:
            break
    else:
        raise ValueError("journal head kept moving; retry the read")
    cursor_pos = page["through"] - len(page["events"])
    wake_snapshot = None if args.brief else build_wake_snapshot(state, args.actor)
    summary = build_digest([page], wake_snapshot=wake_snapshot, brief=args.brief,
                           skip_bookkeeping=True)
    summary["source"] = {"journal_head": head, "after": cursor_pos}
    if args.brief:
        summary["next"] = (f"digest --as {args.actor} --after {page['through']} --limit {limit} --brief --skip-bookkeeping"
                           if page["has_more"] else None)
        summary["read_exact"] = f"read --as {args.actor} --full SEQUENCE"
        summary["read_exact_note"] = "Repeat --full for multiple sequences."
        return summary
    return summary | {
        "next": f"read --as {args.actor} --after {page['through']} --limit {limit} --skip-bookkeeping",
        "note": "A summary is not acknowledgement. Read cited raw events before advancing your sleep cursor.",
    }


def release(record: Record, run: str) -> None:
    scans = getattr(record, "_mailbox_scans", {})
    for scan in scans.pop(run, {}).values():
        scan.close()


def scan_requests(record: Record, private: Path, run: str) -> dict:
    # Probe both layouts without replay. Only verified state can choose the
    # workspace to serve. Names alone also preserve errors for malformed files.
    scans = getattr(record, "_mailbox_scans", {})
    room_scans = scans.get(run, {})
    for root, parts in ((record.root, (".house-residents", run)), (private, ("residents", run))):
        location = (root, parts)
        scan = room_scans.get(location)
        try:
            with directory(root, *parts, ".house-mailbox", "requests") as requests:
                info = os.fstat(requests)
                identity = (info.st_dev, info.st_ino)
                if scan is None or scan.identity != identity:
                    if scan is not None:
                        scan.close()
                    scan = room_scans[location] = RequestScan(requests, identity)
                scan.fill()
                if not scan.names and scan.entries is None:
                    del room_scans[location]
        except OSError:
            scan = room_scans.pop(location, None)
            if scan is not None:
                scan.close()
    if room_scans:
        scans[run] = room_scans
        record._mailbox_scans = scans
    else:
        scans.pop(run, None)
    return room_scans


def request_command(request: object) -> str | None:
    if not isinstance(request, dict) or type(request.get("version")) is not int:
        return None
    if request["version"] == 1:
        argv = request.get("argv")
        if isinstance(argv, list) and argv and isinstance(argv[0], str):
            return argv[0]
    elif request["version"] == 2:
        # Use the same pass as a standalone wake. The light pass stays read-only.
        calls = request.get("calls")
        if isinstance(calls, list) and len(calls) == 2 and all(
            isinstance(call, dict) and isinstance(call.get("argv"), list) and call["argv"][:1] == [command]
            for call, command in zip(calls, ("wake", "digest"))
        ):
            return "wake"
    return None


class RequestScan:
    def __init__(self, requests: int, identity: tuple[int, int]):
        self.identity = identity
        self.entries = os.scandir(requests)
        self.names = deque()

    def close(self) -> None:
        if self.entries is not None:
            self.entries.close()
            self.entries = None

    def fill(self) -> None:
        if self.names or self.entries is None:
            return
        for _ in range(512):
            entry = next(self.entries, None)
            if entry is None:
                self.entries = None  # scandir closes the iterator at EOF.
                break
            if entry.name.endswith(".json") and ID.fullmatch(entry.name[:-5]):
                self.names.append(entry.name)
                if len(self.names) >= 32:
                    break


def journal_receipt(record: Record, run: str, request: str) -> dict:
    _, sequence, event = record.read_receipt(request)
    if sequence is None:
        alias = alias_id(request)
        try:
            with directory(record.common / "house-home", run, "mailbox") as receipts:
                local = read_json(receipts, alias + ".json", MAX_RESPONSE + MAX_REQUEST)
        except FileNotFoundError:
            pass
        else:
            if local["request"]["argv"][0] in MUTATIONS:
                request = "mailbox-" + run + "-" + alias
                _, sequence, event = record.read_receipt(request)
    if sequence is None:
        raise KeyError(request)
    return {"sequence": sequence, "event": event}


def _provisional_inspection(response: dict) -> bool:
    result = response.get("result")
    return (response.get("ok") is True and isinstance(result, dict)
            and result.get("retryable") is True and result.get("status") in ("queue-wait", "timeout"))


def wake_event_label(event: dict) -> tuple[bool, str | None]:
    """Classify wake bookkeeping and expose only fixed labels for failures."""
    from .digest import _is_recorded_failure, _parse_telemetry
    from .wake_backlog import _background

    op, actor = event["op"], event["actor"]
    data = event.get("data") or {}
    telemetry = _parse_telemetry(event)
    integration = op == "say" and str(data.get("text", "")).startswith(INTEGRATION_NOTICE_KIND + " ")
    if not (integration or _background(op, actor, data)):
        return False, None
    if integration:
        report = telemetry[1] if telemetry else {}
        exit_code = report.get("test_exit")
        failed = (report.get("status") in ("conflict", "rejected", "tests-failed", "failed", "error")
                  or type(exit_code) is int and exit_code != 0)
        return True, "integration recorded failure" if failed else None
    if not _is_recorded_failure(event, telemetry=telemetry):
        return True, None
    if op == "life":
        return True, "kind=run-finish | recorded failure"
    return True, "controller telemetry recorded failure"


def attach_gap_digest(brief: dict, record, resident: str) -> dict:
    """Add the whole-gap journal digest to a wake backlog brief.

    Best-effort: when the gap cannot be paged within the stated bounds the
    brief stays usable and the caller keeps the read-paging fallback.
    """
    from .wake_backlog import GAP_MAX_EVENTS, _gap_digest_plan, _gap_parts

    try:
        cursor, head = brief["cursor"], brief["head_sequence"]
        events = []
        after = cursor
        while after < head and len(events) < GAP_MAX_EVENTS:
            page, _ = record.read_page(resident, after=after, limit=200)
            events.extend(page["events"])
            after = page["through"]
            if not page["has_more"]:
                break
        base, tables, significant = _gap_parts(events, cursor, head)
        rows = {row["sequence"]: row for row in significant}
        for event in events:
            sequence = event["sequence"]
            if not cursor < sequence <= head:
                continue
            bookkeeping, label = wake_event_label(event)
            if bookkeeping:
                rows.pop(sequence, None)
                if label:
                    rows[sequence] = {"sequence": sequence, "op": event["op"],
                                      "actor": event["actor"], "text": label}
        plan = _gap_digest_plan(base, tables, [rows[seq] for seq in sorted(rows)])
        if plan["named"] >= 0:
            brief["gap_digest"] = plan["digest"]
    except (ValueError, KeyError, TypeError):
        pass
    return brief


def wake_backlog_with_outcome(brief: dict, state: dict, resident: str) -> dict:
    from .wake_backlog import MAX_BYTES

    cursor = brief["cursor"]
    runs = state.get("life", {}).get("runs", {})
    latest = max(
        (key for key, run in runs.items()
         if run["resident"] == resident and run.get("ended_sequence", 0) > cursor),
        key=lambda key: runs[key]["ended_sequence"], default=None,
    )
    if latest is None:
        return brief

    decided = max(
        ((run_id, run["review"]) for run_id, run in runs.items()
         if (review := run.get("review"))
         and review.get("target") == latest and "decided_at" in review),
        key=lambda item: item[1]["decided_at"], default=(None, {}),
    )
    reviewer_run, decision = decided
    outcome = decision.get("outcome")
    if outcome not in {"approved", "rejected"}:
        return brief

    row = {"id": latest, "label": outcome, "anchor": runs[latest]["ended_sequence"]}
    if reviewer_run:
        row["review_run"] = reviewer_run
        reviewer_resident = runs[reviewer_run].get("resident")
        if reviewer_resident:
            row["reviewer"] = reviewer_resident
    findings = runs[latest].get("review_findings", [])
    summary = findings[-1].get("summary", "").strip() if findings else ""
    if summary:
        row["reason"] = summary if len(summary) <= 200 else summary[:197] + "..."
    if outcome == "rejected":
        # Historical repair tasks link their source through the opening sentence.
        repairs = [key for key, task in state["tasks"].items()
                   if task["description"].startswith(f"Repair rejected run {latest}.")]
        if len(repairs) == 1:
            row["repair_task"] = repairs[0]
    sections = brief["sections"]
    sections.insert(0, {"title": "Your latest finished run", "rows": [row], "omitted": 0})
    while len(json.dumps(brief, indent=2).encode("utf-8")) + 1 > MAX_BYTES:
        # Undo the last round-robin insertion, preserving the outcome itself.
        section = max((item for item in sections[1:] if item["rows"]),
                      key=lambda item: (len(item["rows"]), sections.index(item)))
        section["rows"].pop()
        section["omitted"] += 1
    return brief


def process(record: Record, workspace: Path, resident: str, run: str, key: str,
            request: dict, receipts: int, *, queued_at: float | None = None,
            batch_id: str | None = None) -> dict | None:
    if (not isinstance(request, dict) or set(request) != {"version", "id", "argv"} or
            type(request["version"]) is not int or request["version"] != 1 or request["id"] != key):
        raise ValueError("invalid mailbox request schema")
    args = parse(request["argv"], record.root, workspace, resident)
    signature = fingerprint(request["argv"])
    name = key + ".json"
    try:
        saved = read_json(receipts, name, MAX_RESPONSE + MAX_REQUEST)
        if saved["sha256"] != signature:
            raise ValueError("mailbox request id reused with different content")
    except FileNotFoundError:
        saved = {"sha256": signature, "request": request, "first_seen": time.time()}
        if args.command in LIGHT_COMMANDS:
            saved["read_batch"] = batch_id
        if queued_at is not None:
            saved["queued_at"] = min(saved["first_seen"], queued_at)
        if args.command == "wait":
            saved["deadline"] = saved["first_seen"] + args.seconds
        write_json(receipts, name, saved, MAX_RESPONSE + MAX_REQUEST)
    if "response" in saved:
        current = saved["response"]
        # A retryable inspection reply describes an unfinished job. Revisit
        # its associated job, just as a lost read can be redelivered.
        refresh = isinstance(current, dict) and (
            current.get("omitted_read_body")
            or (args.command == "integrate" and args.inspect and _provisional_inspection(current))
        )
        if not refresh:
            return current
    state, head = state_snapshot(record)
    try:
        from . import mailbox_jobs
        # Batch receipt slots can depend on a write in the same pass. Keep
        # them ordered and use the verified single-event reader inline.
        journal_job = (batch_id is None and getattr(record, "_mailbox_runtime", None) is not None
                       and args.command in getattr(mailbox_jobs, "JOURNAL_READ_JOBS", ()))
        answer = {"ok": True}
        if args.command in ACTIONS or journal_job:
            inspection = args.command == "integrate" and args.inspect
            job = saved.get("inspection_job") if inspection else None
            if job is None:
                job = mailbox_jobs.enqueue(record, run, request["argv"], "mailbox-" + run + "-" + key)
                if inspection:
                    # Persist the binding before waiting or returning a provisional reply.
                    saved["inspection_job"] = job
                    write_json(receipts, name, saved, MAX_RESPONSE + MAX_REQUEST)
            answer = mailbox_jobs.result(record, job)
            if answer is None:
                return None
            if not answer["ok"] and not journal_job:
                raise ValueError(answer["error"])
        elif args.command == "wait":
            if resident not in state["residents"] or not 0 <= args.after <= state["sequence"]:
                raise ValueError("invalid waiting resident or cursor")
            wait_kinds = getattr(args, "kinds", []) or []
            wait_skip_bookkeeping = bool(getattr(args, "skip_bookkeeping", False))
            wait_digest_flag = bool(getattr(args, "digest", False))
            if wait_digest_flag and (wait_kinds or wait_skip_bookkeeping):
                raise ValueError("wait --digest cannot be combined with --kind or --skip-bookkeeping")
            if not wait_kinds and not wait_skip_bookkeeping:
                if state["sequence"] <= args.after and time.time() < saved["deadline"]:
                    return None
                answer["result"] = {"changed": state["sequence"] > args.after,
                                    "through": state["sequence"], "head": head,
                                    "note": "Resident waited through its coordinator mailbox; no model call was required."}
                if wait_digest_flag:
                    # The next leg of the common poll rides the same pickup, so a
                    # quiet interval costs one command instead of wait plus read.
                    # A failing page never costs the wait's own answer.
                    try:
                        answer["result"]["digest"] = wait_digest(record, resident, args.after)
                    except ERRORS as error:
                        answer["result"]["digest"] = {
                            "error": type(error).__name__ + ": " + str(error)[:200]}
            else:
                # The private scan cursor lets each coordinator tick read only
                # newly appended events; the journal and resident cursor never move.
                # matched_sequence replays an answer already given, so a
                # redelivery whose saved body was thinned cannot rescan past it.
                matched_sequence = saved.get("matched_sequence")
                cutoff = saved.get("wait_cutoff")
                froze_cutoff = cutoff is None and time.time() >= saved["deadline"]
                if froze_cutoff:
                    # Finish scanning this snapshot even if it takes more
                    # passes. New arrivals cannot extend an expired wait.
                    cutoff = {"through": state["sequence"], "head": head}
                    saved["wait_cutoff"] = cutoff
                through = state["sequence"] if cutoff is None else cutoff["through"]
                snapshot_head = head if cutoff is None else cutoff["head"]
                previous_scan = saved.get("scan_after", args.after)
                scan_after = previous_scan
                if matched_sequence is None:
                    event, scan_after = wait_first_match(
                        record, resident, args.after, scan_after,
                        wait_kinds, wait_skip_bookkeeping, through=through)
                    saved["scan_after"] = scan_after
                    if event is not None:
                        matched_sequence = event["sequence"]
                        saved["matched_sequence"] = matched_sequence
                if matched_sequence is not None:
                    answer["result"] = {"matched": True, "sequence": matched_sequence,
                                        "through": through, "head": snapshot_head,
                                        "note": "A matching event arrived; your journal cursor was not moved."}
                elif cutoff is None or scan_after < through:
                    if froze_cutoff or scan_after != previous_scan:
                        write_json(receipts, name, saved, MAX_RESPONSE + MAX_REQUEST)
                    return None
                else:
                    answer["result"] = {"matched": False, **cutoff,
                                        "note": "No matching event in the journal snapshot taken at expiry."}
        elif args.command in MUTATIONS:
            args.request = "mailbox-" + run + "-" + key
            if args.request in state["receipts"]:
                sequence = state["receipts"][args.request]
                page, _ = record.read_page(resident, after=sequence - 1, limit=1)
                previous = page["events"][0]
                expected_op = "life" if args.command == "claim-review" else args.command
                if previous["actor"] != resident or previous["op"] != expected_op:
                    raise ValueError("mailbox receipt does not match its assigned command")
                if args.command == "claim-review" and previous["data"] != {
                        "kind": "review-claimed", "run": run, "request": args.help_request}:
                    raise ValueError("mailbox receipt does not match its assigned review claim")
                answer["result"] = {"request": args.request, "sequence": sequence, "replayed": True}
            else:
                if args.command == "life":
                    data = json.loads(args.data)
                    if data["kind"] == "source-prerequisite":
                        from .integrate import contribution_source
                        from .life import identifier
                        if data.get("run") != run:
                            raise ValueError("declare a prerequisite only for this mailbox's run")
                        prerequisite = identifier(data, "prerequisite_run")
                        if state["life"]["runs"].get(prerequisite, {}).get("status") != "completed":
                            raise ValueError("a source prerequisite requires a stopped run")
                        _, contribution = contribution_source(record, prerequisite, state)
                        if contribution["commit"] != data.get("prerequisite_source"):
                            raise ValueError("prerequisite source differs from the stopped contribution")
                if args.command == "sleep":
                    from . import stay
                    events = []
                    if stay.needs_events(state, run):
                        started = state["life"]["runs"][run]["started_sequence"]
                        tail = _read_events_from(record, resident, started, state["sequence"])
                        events = stay.tail_events(started, tail)
                    stay.gate(state, events, run, args.note, receipts, private=record.common / "house-home")
                    from .providers import housekeeping_changed
                    if housekeeping_changed(state):
                        from .mailbox_jobs import unfinished_changes
                        changes = unfinished_changes(record, run)
                        if changes:
                            argv = changes[0]["argv"]
                            status = changes[0]["status"]
                            raise ValueError(f"your {argv[0]} request is still {status}; a request that has not "
                                             "started is cancelled when you leave. Stay with wait, then send "
                                             "the same request again (same --request) to read its result, then "
                                             "sleep with a new request")
                if args.command == "claim-review":
                    answer["result"] = dispatch(args, record=record, mailbox_run=run)
                else:
                    answer["result"] = dispatch(args, record=record)
        elif args.command == "receipt":
            answer["result"] = journal_receipt(record, run, args.request)
        elif args.command == "read" and args.kinds:
            answer["result"] = read_by_kind(record, args)
        elif args.command == "read" and getattr(args, "skip_bookkeeping", False):
            answer["result"] = read_skip_bookkeeping(record, args)
        elif args.command == "status" and args.wake_backlog is not None and batch_id is not None:
            # Dispatch retains the normal option and fail-closed reader checks.
            base = dispatch(args, record=record)
            if base["journal_head"] != head:
                state, head = state_snapshot(record)
            # The digest rides after the 4 KiB section trim, so the trim keeps
            # bounding the queue sections rather than the gap summary.
            answer["result"] = (attach_gap_digest(
                wake_backlog_with_outcome(base, state, resident), record, resident)
                if head == base["journal_head"] else base)
        elif args.command == "status" and args.wake_backlog is not None:
            # Standalone briefs carry the same digest, so both brief
            # surfaces agree instead of drifting apart.
            answer["result"] = attach_gap_digest(dispatch(args, record=record), record, resident)
        elif args.command == "digest" and getattr(args, "skip_bookkeeping", False):
            answer["result"] = digest_skip_bookkeeping(record, args)
        else:
            answer["result"] = dispatch(args, record=record)
        if args.command == "read" and args.slim:
            answer["result"]["note"] += f" {READ_LIMIT_HINT} {READ_BOOKKEEPING_HINT}"
        if args.command == "digest" and args.brief:
            answer["result"]["read_exact_note"] += f" {READ_LIMIT_HINT} {READ_BOOKKEEPING_HINT}"
        response = {"id": key, "sha256": signature, **answer}
        full_size = len(response_bytes(response))
        if full_size > MAX_RESPONSE and args.command == "status" and _bare_status(args):
            from .status_snapshot import snapshot_summary
            from .__main__ import briefing
            page_state, page_head = state_snapshot(record)
            answer["result"] = snapshot_summary(
                page_head, lambda at: briefing(page_state, observed_at=at))
            response = {"id": key, "sha256": signature, **answer}
            full_size = len(response_bytes(response))
        if full_size > MAX_RESPONSE:
            raise ValueError("response exceeds mailbox bound; request a smaller read")
        retained_response = thin_response(args.command, response, full_size,
                                          keep_result=is_changed_check(args))
    except ERRORS as error:
        from .stay import NotYet
        # A keep-going answer has to say what is left to do; other errors stay short.
        response = {"id": key, "sha256": signature, "ok": False,
                    "error": str(error)[:1200] if isinstance(error, NotYet)
                    else type(error).__name__ + ": " + str(error)[:300]}
        retained_response = response
    saved["response"] = retained_response
    saved.setdefault("response_ready_at", time.time())  # retries keep original timing
    write_json(receipts, name, saved, MAX_RESPONSE + MAX_REQUEST)
    return response


def batch_calls(request: dict, repo: Path, workspace: Path, resident: str) -> list[tuple[dict, bool]]:
    calls = request["calls"]
    if not isinstance(calls, list) or not 1 <= len(calls) <= MAX_BATCH_CALLS:
        raise ValueError("batch requires one to sixteen calls")
    labels = set()
    validated = []
    for call in calls:
        if not isinstance(call, dict) or set(call) != {"label", "argv"}:
            raise ValueError("invalid batch call")
        label, argv = call["label"], call["argv"]
        if not isinstance(label, str) or not BATCH_LABEL.fullmatch(label) or label in labels:
            raise ValueError("batch labels must be distinct lowercase request aliases")
        if not isinstance(argv, list) or not argv or not isinstance(argv[0], str) or argv[0] not in BATCH_COMMANDS:
            raise ValueError("command is ineligible for batching")
        args = parse(argv, repo, workspace, resident)
        if args.command == "status":
            validate_status_options(args)
            if args.covered_research is not None or args.since is not None:
                raise ValueError(
                    "status --covered-research and status --since cannot ride a batch: "
                    "they read the full journal history; run them solo")
        mutation = args.command in MUTATIONS
        if mutation and args.request != label:
            raise ValueError("mutation request alias must match its batch label")
        labels.add(label)
        validated.append((call, mutation))
    return validated


def batch_request(record: Record, private: Path, workspace: Path, resident: str,
                  run: str, key: str, request: dict, receipts: int, queued_at: float) -> dict:
    """Service a batch or retrieve an individual retained response."""
    signature = fingerprint(request)
    reply = {"id": key, "sha256": signature, "ok": True}
    if request.get("id") != key or type(request.get("version")) is not int:
        raise ValueError("invalid batch envelope")
    if set(request) == {"version", "id", "batch", "slot"}:
        batch, slot = request["batch"], request["slot"]
        if not isinstance(batch, str) or not ID.fullmatch(batch) or type(slot) is not int:
            raise ValueError("invalid batch result address")
        if not 0 <= slot < MAX_BATCH_CALLS:
            raise ValueError("invalid batch slot index")
        try:
            with directory(private, run, "mailbox", "batches", batch) as progress:
                retained = read_json(progress, f"slot-{slot}.json", MAX_RESPONSE)
        except FileNotFoundError:
            raise ValueError("batch slot has no retained reply") from None
        # Replace transport identifiers so a full-sized retained result still fits.
        retained.update(id=key, sha256=signature)
        return retained

    if set(request) != {"version", "id", "calls"}:
        raise ValueError("invalid batch envelope")
    calls = batch_calls(request, record.root, workspace, resident)
    slots = []
    bodies = []
    body_size = 0
    stopped = False
    with directory(private, run, "mailbox", "batches", key, create=True) as progress:
        try:
            original = read_json(progress, "request.json", MAX_REQUEST)
        except FileNotFoundError:
            write_json(progress, "request.json", request, MAX_REQUEST)
        else:
            if original != request:
                raise ValueError("batch request id reused with different content")
        for index, (call, mutation) in enumerate(calls):
            label = call["label"]
            # Writes share their standalone receipt. Read labels are local
            # to a batch, so another batch can use the same label.
            slot_id = alias_id(label) if mutation else fingerprint(["batch-read", key, label])
            slot = {"label": call["label"], "id": slot_id, "status": "unattempted"}
            slots.append(slot)
            if stopped:
                continue
            name = f"slot-{index}.json"
            try:
                result = read_json(progress, name, MAX_RESPONSE)
            except FileNotFoundError:
                operation = {"version": 1, "id": slot_id, "argv": call["argv"]}
                try:
                    result = process(record, workspace, resident, run, slot_id, operation,
                                     receipts, queued_at=queued_at, batch_id=key)
                except ValueError as error:
                    result = {"id": slot_id, "ok": False, "error": str(error)[:300]}
                if result is None:
                    raise ValueError("eligible batch call unexpectedly deferred")
                write_json(progress, name, result, MAX_RESPONSE)
            slot["id"] = result["id"]
            stopped = not result["ok"]
            slot["status"] = "rejected" if stopped else "ok"
            if bodies is not None:
                body_size += len(json.dumps(result).encode())
                if body_size > MAX_RESPONSE:
                    bodies = None
                else:
                    bodies.append(result)
    reply["result"] = {"slots": slots, "results_omitted": True}
    if bodies is not None:
        full_slots = [dict(slot, response=body) for slot, body in zip(slots, bodies)]
        full_slots.extend(slots[len(bodies):])
        full_reply = dict(reply, result={"slots": full_slots, "results_omitted": False})
        if len(json.dumps(full_reply).encode()) <= MAX_RESPONSE:
            return full_reply
    return reply


def service(record: Record, private: Path, run: str, *, commands: frozenset[str] | None = None,
            sweep: set[str] | None = None) -> int:
    """Service one bounded page, sharing it across passes when given a sweep."""
    if private != record.common / "house-home" or RUN.fullmatch(run) is None:
        raise ValueError("invalid coordinator mailbox root or run")
    if sweep is not None and run in sweep:
        room_scans = getattr(record, "_mailbox_scans", {}).get(run, {})
    else:
        room_scans = scan_requests(record, private, run)
        if sweep is not None and room_scans:
            sweep.add(run)
    if not any(scan.names for scan in room_scans.values()):
        return 0
    state = state_snapshot(record)[0]
    item = state.get("life", {}).get("runs", {}).get(run)
    if not item or item["status"] != "active" or "launched_sequence" not in item:
        release(record, run)
        return 0
    if item["workspace"] != "residents/" + run:
        raise ValueError("run workspace does not match its mailbox")
    root, parts = workspace_location(record, run, state)
    scan = room_scans.get((root, parts))
    if scan is None or not scan.names:
        return 0
    workspace = root.joinpath(*parts)
    served = 0
    try:
        with directory(root, *parts, ".house-mailbox", "requests") as requests, \
             directory(root, *parts, ".house-mailbox", "responses") as responses, \
             directory(private, run, "mailbox", create=True) as receipts:
            info = os.fstat(requests)
            if scan.identity != (info.st_dev, info.st_ino):
                return 0
            names = scan.names
            served_batch = False
            while names:
                name = names[0]
                # Keep the unprocessed suffix for the next pass. Re-read the
                # envelope there in case the room replaced it in the meantime.
                if commands is not None:
                    try:
                        request = read_json(requests, name, MAX_REQUEST)
                    except ERRORS:
                        break
                    if request_command(request) not in commands:
                        break
                names.popleft()
                key = name[:-5]
                is_batch = False
                try:
                    if commands is None:
                        request = read_json(requests, name, MAX_REQUEST)
                    queued_at = os.stat(name, dir_fd=requests, follow_symlinks=False).st_mtime
                    is_batch = isinstance(request, dict) and request.get("version") == 2
                    if is_batch:
                        # Bound consecutive journal work without delaying ordinary mail.
                        if served_batch:
                            continue
                        served_batch = True
                        response = batch_request(record, private, workspace, item["resident"], run, key,
                                                 request, receipts, queued_at)
                    else:
                        response = process(record, workspace, item["resident"], run, key, request, receipts,
                                           queued_at=queued_at)
                except ERRORS as error:
                    if is_batch and isinstance(error, OSError):
                        # An operation can commit before its reply reaches disk.
                        # Keep the envelope queued so its original receipt can recover it.
                        continue
                    response = {"id": key, "ok": False, "error": type(error).__name__ + ": " + str(error)[:300]}
                if response is None:
                    continue
                try:
                    write_json(responses, name, response, MAX_RESPONSE)
                    os.unlink(name, dir_fd=requests)
                    served += 1
                except ERRORS:
                    pass
            if not names and scan.entries is None:
                del room_scans[root, parts]
                if not room_scans:
                    release(record, run)
    except ERRORS:
        return served
    return served


def submit(workspace: Path, resident: str, argv: list[str], *, timeout: float = 120) -> dict:
    """Client side: only local room reads/writes, never a canonical Record."""
    args = parse(argv, workspace, workspace, resident)
    if args.command == "status":
        validate_status_options(args)
    if args.command == "read":
        # Select the format on the client so already pinned residents keep
        # their reply shape when the coordinator changes runtimes.
        if "--raw" in argv:
            argv = [arg for arg in argv if arg != "--raw"]
        elif not args.slim and args.full is None:
            argv = ["read", f"--as={args.actor}", "--slim"]
            if args.after is not None:
                argv.append(f"--after={args.after}")
            if args.limit is not None:
                argv.append(f"--limit={args.limit}")
            if args.tail:
                argv.append("--tail")
            argv.extend(f"--kind={kind}" for kind in args.kinds)
            if args.skip_bookkeeping:
                argv.append("--skip-bookkeeping")
    alias = args.request if args.command in MUTATIONS else None
    key = alias_id(alias) if alias else hashlib.sha256(os.urandom(32)).hexdigest()
    request = {"version": 1, "id": key, "argv": argv}
    if args.command in ACTIONS | JOURNAL_READ_JOBS:
        timeout = max(timeout, 1800)
    if args.command == "wait":
        timeout += args.seconds
    refresh_inspection = bool(alias and args.command == "integrate" and args.inspect)
    return exchange(workspace, request, fingerprint(argv), timeout, refresh_inspection=refresh_inspection)


def exchange(workspace: Path, request: dict, signature: str, timeout: float, *, raw=False,
             refresh_inspection: bool = False) -> dict:
    key = request["id"]
    name = key + ".json"
    with directory(workspace, ".house-mailbox", "requests") as requests, \
         directory(workspace, ".house-mailbox", "responses") as responses:
        def reply_version():
            info = os.stat(name, dir_fd=responses, follow_symlinks=False)
            return info.st_ino, info.st_mtime_ns

        previous_reply = None
        if refresh_inspection:
            try:
                previous_reply = reply_version()
            except FileNotFoundError:
                pass
        submitted = False
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                existing = read_json(requests, name, MAX_REQUEST)
            except _MailboxEntryChanged:
                # The coordinator can retire the envelope while it is open.
                time.sleep(0.1)
                continue
            except FileNotFoundError:
                write_json(requests, name, request, MAX_REQUEST)
                submitted = True
            else:
                if existing != request:
                    raise ValueError("mailbox request id reused with different content")
            break
        while time.monotonic() < deadline:
            try:
                # Inspect the version before reading. A concurrent atomic
                # replacement can then delay a reply by one poll at most.
                existing_reply = reply_version() if previous_reply is not None else None
                response = read_json(responses, name, MAX_RESPONSE)
            except (FileNotFoundError, _MailboxEntryChanged):
                time.sleep(0.1)
                continue
            if not isinstance(response, dict) or response.get("id") != key:
                raise ValueError("invalid mailbox response")
            if response.get("sha256", signature) != signature:
                raise ValueError("mailbox request id reused with different content")
            if (previous_reply is not None and existing_reply == previous_reply
                    and _provisional_inspection(response)):
                if not submitted:
                    # Service writes the reply before retiring the envelope.
                    # If we saw both, queue this retry once the old envelope is gone.
                    try:
                        os.stat(name, dir_fd=requests, follow_symlinks=False)
                    except FileNotFoundError:
                        write_json(requests, name, request, MAX_REQUEST)
                        submitted = True
                time.sleep(0.1)
                continue
            if raw and response.get("sha256") == signature:
                return {field: response[field] for field in ("ok", "result", "error") if field in response}
            if not response.get("ok"):
                raise ValueError(response.get("error", "mailbox request rejected"))
            return response["result"]
    raise ValueError("coordinator reply timed out; retained mailbox id " + key)


def wake_brief_calls(resident: str, cursor: int, *, tail: bool = False) -> list:
    """Pair the backlog brief with a bounded tail from the verified reader."""
    return [
        {"label": "brief", "argv": ["status", "--wake-backlog", str(cursor), "--as", resident]},
        {"label": "page", "argv": [
            "read", "--slim", "--tail", "--limit", "40" if tail else "100",
            "--skip-bookkeeping", "--as", resident,
        ]},
    ]


def _preview_sequence(line: str) -> int | None:
    """Leading journal sequence of one slim preview line, if it parses."""
    head = line.split(" | ", 1)[0].strip()
    return int(head) if head.isdigit() else None


def wake_head_preview(page: dict, cursor: int, key: str) -> dict:
    """Keep a suffix of unread filtered lines within the printed JSON budget.

    The page is a filtered tail (pure watch-keeper run chatter omitted,
    recorded failures kept), so its lines are sparse: kept lines are those
    whose sequence is past the saved cursor, trimmed from the oldest end
    until the printed JSON fits. The source anchor precedes the oldest
    printed line. The cursor keeps the fetched head separate from the last
    sequence printed.
    """
    through = page["cursor"]["through"]
    lines = [line for line in page["lines"]
             if (_preview_sequence(line) or 0) > cursor]
    while True:
        count = len(lines)
        first = _preview_sequence(lines[0]) if lines else None
        # Coverage is honest about the printed span: before the oldest
        # printed line (or the fetched head when nothing prints), so a
        # filtered tail that hides earlier events still offers catch-up.
        span_after = first - 1 if first is not None else through
        preview = page | {
            "cursor": page["cursor"] | {
                "event_count": count,
                "first_sequence": first,
                "last_sequence": _preview_sequence(lines[-1]) if count else None,
            },
            "source": page["source"] | {"after": span_after},
            "lines": lines,
        }
        # A single-key wrapper uses the same indentation and escaping as client_main.
        if len(json.dumps({key: preview}, indent=2).encode("utf-8")) <= WAKE_PREVIEW_BYTES:
            return preview
        if not lines:
            raise ValueError("wake preview metadata exceeds its byte budget")
        lines = lines[1:]


def merge_wake_brief(resident: str, cursor: int, brief: dict, page: dict, *, tail: bool = False) -> dict:
    """Combine the queue and head preview without advancing the saved cursor.

    Events printed in the preview are removed from the digest's named rows
    (they move to its omitted count) so one wake prints each unread event
    once. The exact-read pointer is built from the pre-dedup rows, so it
    stays valid even when every named event is printed. Catch-up offers a
    contiguous read from the saved cursor.
    """
    key = "latest_page" if tail else "first_page"
    preview = wake_head_preview(page, cursor, key)
    gap = brief["gap"]
    read_limit = min(gap, FORWARD_READ_LIMIT)
    read_from_cursor = (
        f"read --as {resident} --after {cursor} --limit {read_limit} --slim"
        if read_limit > 0 else None
    )
    digest = brief.get("gap_digest", {})
    significant = digest.get("significant", [])
    sequences = [str(row["sequence"]) for row in significant[:MAX_EXACT_EVENTS]]
    printed = {seq for line in preview["lines"] if (seq := _preview_sequence(line)) is not None}
    kept = [row for row in significant if row["sequence"] not in printed]
    significant_count = len(significant) + digest.get("omitted", 0)
    if digest:
        brief = brief | {"gap_digest": digest | {"significant": kept,
                                                  "omitted": significant_count - len(kept)}}
    summary = {
        "significant_count": significant_count,
        "read_exact": (
            shlex.join(["read", "--as", resident] +
                       [arg for seq in sequences for arg in ("--full", seq)])
            if sequences else None
        ),
        "after": cursor,
        "head_sequence": brief["head_sequence"],
        "unread": brief["gap"],
        "brief": brief,
        key: preview,
        "note": ("The page previews the newest unread events. Reading does not move your saved "
                 "cursor. For any older unread events, read forward from the saved cursor."),
    }
    if gap > FORWARD_READ_LIMIT:
        summary["read_without_bookkeeping"] = f"{read_from_cursor} --skip-bookkeeping"
    if tail:
        return summary | {"read_from_saved_cursor": read_from_cursor}
    return summary | {
        "next_page": read_from_cursor if len(preview["lines"]) < preview["cursor"]["through"] - cursor else None,
    }


def wake_brief(workspace: Path, resident: str, argv: list[str]) -> dict:
    command = ArgumentParser(prog=".house-client wake-brief")
    command.add_argument("--as", dest="actor", required=True)
    command.add_argument("--request", default=None, help="optional stable batch alias")
    command.add_argument("--after", dest="after", required=True, type=int,
                         help="your saved sleep cursor (journal sequence)")
    command.add_argument("--tail", action="store_true", help="use the latest_page format with up to 40 unread events")
    args = command.parse_args(argv[1:])
    if args.actor != resident or (args.request is not None and not BATCH_LABEL.fullmatch(args.request)):
        raise ValueError("wake-brief requires the assigned actor and a lowercase request alias")
    if args.after < 0:
        raise ValueError("wake-brief cursor must be a non-negative journal sequence")
    alias = args.request if args.request is not None else uuid.uuid4().hex
    calls = wake_brief_calls(resident, args.after, tail=args.tail)
    calls.append({"label": "counts", "argv": ["status", "--now", "--counts", "--as", resident]})
    request = {"version": 2, "id": fingerprint(["batch", alias]), "calls": calls}
    batch_calls(request, workspace, workspace, resident)
    reply = exchange(workspace, request, fingerprint(request), 120, raw=True)
    result = reply["result"]
    if result["results_omitted"] or len(result["slots"]) != len(calls):
        raise ValueError("wake-brief response exceeded the single-exchange bound; page with read")
    by_label = {}
    for slot in result["slots"]:
        try:
            by_label[slot["label"]] = slot["response"]["result"]
        except (KeyError, TypeError):
            raise ValueError("wake-brief got an incomplete batch reply") from None
    counts = by_label["counts"]
    return merge_wake_brief(
        resident, args.after, by_label["brief"], by_label["page"], tail=args.tail,
    ) | {"counts": counts["counts"], "counts_sequence": counts["sequence"]}


def submit_batch(workspace: Path, resident: str, argv: list[str]) -> dict:
    command = ArgumentParser(prog=".house-client " + argv[0])
    command.add_argument("--as", dest="actor", required=True)
    command.add_argument("--request", required=True, help="stable batch alias")
    if argv[0] == "batch":
        command.add_argument("--data", required=True, help="JSON list of labelled argv arrays")
    else:
        command.add_argument("--slot", required=True, type=int, help="zero-based slot index")
    args = command.parse_args(argv[1:])
    if args.actor != resident or not BATCH_LABEL.fullmatch(args.request):
        raise ValueError("batch requires the assigned actor and a lowercase request alias")
    batch_key = fingerprint(["batch", args.request])
    if argv[0] == "batch":
        request = {"version": 2, "id": batch_key, "calls": json.loads(args.data)}
        batch_calls(request, workspace, workspace, resident)
    else:
        key = hashlib.sha256(os.urandom(32)).hexdigest()
        request = {"version": 2, "id": key, "batch": batch_key, "slot": args.slot}
    return exchange(workspace, request, fingerprint(request), 120, raw=argv[0] == "batch-result")


def format_wake_brief(value: dict) -> str:
    """Keep section headings and print each flat list record on one line."""
    def render(item, depth: int) -> str:
        indent = "  " * depth
        child_indent = indent + "  "
        if isinstance(item, dict) and item:
            rows = [
                f"{json.dumps(key)}: {render(child, depth + 1)}"
                for key, child in item.items()
            ]
            opening, closing = "{", "}"
        elif isinstance(item, list) and item:
            rows = [
                render(child, depth + 1)
                if isinstance(child, dict) and any(isinstance(field, (dict, list))
                                                   for field in child.values())
                else json.dumps(child)
                for child in item
            ]
            opening, closing = "[", "]"
        else:
            return json.dumps(item)
        return opening + "\n" + child_indent + (",\n" + child_indent).join(rows) + "\n" + indent + closing

    return render(value, 0)


def client_main(workspace: Path, resident: str, argv: list[str]) -> int:
    try:
        if argv in (["--help"], ["-h"]):
            print("Emberhall resident mailbox. Commands: " + ", ".join(sorted(ALLOWED | {"batch", "batch-result", "wake-brief"})))
            print("Use COMMAND --help for arguments. The coordinator pins your identity and source room.")
            return 0
        if argv and argv[0] in {"batch", "batch-result"}:
            print(json.dumps(submit_batch(workspace, resident, argv), indent=2))
            return 0
        if argv and argv[0] == "wake-brief":
            print(format_wake_brief(wake_brief(workspace, resident, argv)))
            return 0
        if argv and argv[0] in ALLOWED and any(arg in {"--help", "-h"} for arg in argv):
            if argv[0] == "read":
                print("Regular mailbox reads use compact lines. Use --raw for a complete page.")
                print("Use repeatable --kind OP[:KIND] to select matching events (any selector).")
                print(f"Use --kind say:{INTEGRATION_NOTICE_KIND} for integration notices.")
                from .work_metrics import ASSIGNMENT_PREFIX, WAIT_PREFIX

                print(f"Use --kind say:{ASSIGNMENT_PREFIX.rstrip()} or --kind say:{WAIT_PREFIX.rstrip()} for controller observations.")
                print(f"Pages with --kind scan up to {READ_SCAN_LIMIT} events and return up to --limit matches.")
                print("Continue from through, even after an empty page. --kind excludes --tail and --full.")
                print(READ_LIMIT_HINT)
                print(READ_BOOKKEEPING_HINT)
                print("For read, --skip-bookkeeping excludes --kind and --full. --tail excludes --after.")
            if argv[0] == "digest":
                print(READ_LIMIT_HINT)
                print("Use digest --skip-bookkeeping to drop pure watch-keeper run chatter (never a failure).")
            if argv[0] == "wait":
                print("Use repeatable --kind OP[:KIND] to stay until that event appears (any selector).")
                print(f"Use --kind say:{INTEGRATION_NOTICE_KIND} for integration notices.")
                print("Use --skip-bookkeeping to stay until a non-heartbeat event appears; it excludes --kind.")
                print("A filtered wait answers matched:true with the matching sequence, or matched:false at the deadline.")
            if argv[0] in ACTIONS:
                from .resident_actions import parser as action_parser
                action_parser().parse_args(argv)
            parser().parse_args([argv[0], "--help"])
        result = submit(workspace, resident, argv)
        args = parse(argv, workspace, workspace, resident)
        if args.command == "lesson" and args.output is not None:
            from .lesson_evidence import save
            result = save(result, workspace, args.output)
        from .shelf_status import inventory_json_bytes, is_inventory_result

        if args.command == "handoff":
            from .handoff import render

            print(render(result))
        elif is_inventory_result(result):
            sys.stdout.buffer.write(inventory_json_bytes(result, indent=2) + b"\n")
        else:
            print(render_result(result))
        return 0
    except ERRORS as error:
        print("house mailbox: " + str(error)[:1500], file=sys.stderr)
        return 2
