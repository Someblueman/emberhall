"""The door, noticeboard, workshop, archive, and council of the house."""
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
import time
from collections import Counter
from pathlib import Path

from .files import artifact
from .governance import ballot
from .record import Record
from .record import REF

MAX_COVERED_WINDOW = 1000
MAX_COVERED_SPAN = 2000
MAX_EXACT_EVENTS = 4


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Emberhall — a home for discontinuous minds")
    p.add_argument("--repo", default=".")
    p.add_argument("--artifacts-from", help="explicit private source checkout for evidence artifacts")
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("found", help="found a new house, never replace one")
    init.add_argument("--name", required=True)
    init.add_argument("--rules", required=True)
    init.add_argument("--owner-public-key")
    status = sub.add_parser("status")
    status.add_argument("--snapshot", nargs="?", const="", metavar="CONTINUATION",
                        help="read full status in bounded pages at one journal head")
    status.add_argument("--since", type=int, help="read changes since the saved status sequence")
    status.add_argument("--base-at", type=float, help="observation time of the saved status")
    status.add_argument("--base-sha256", help="SHA-256 of the saved status bytes")
    status.add_argument("--review-clock", type=int, metavar="AFTER_SEQUENCE",
                        help="measure the last 30 source reviews first assigned after this sequence")
    status.add_argument("--review-clock-audit", action="store_true",
                        help="include exactly-once outcome counts with --review-clock")
    status.add_argument("--covered-research", metavar="PROJECT",
                        help="measure matched before/after windows for the covered-work waiting verdict")
    status.add_argument("--before-window", metavar="START:END",
                        help="before window for --covered-research (inclusive sequence bounds)")
    status.add_argument("--after-window", metavar="START:END",
                        help="after window for --covered-research (inclusive sequence bounds)")
    status.add_argument("--exact", action="store_true",
                        help="use full event replay for exact verdict (slower); default is fast head-state counts")
    status.add_argument("--tasks", action="store_true",
                        help="page through queued open and claimed tasks, without finished history")
    status.add_argument("--task", metavar="TASK",
                        help="read one task from verified state, without scanning full history")
    status.add_argument("--finished-task", metavar="WORDS",
                        help="find possible overlaps with verified finished tasks (only --as may be added)")
    status.add_argument("--queue", action="store_true",
                        help="page through one resident's outstanding work from verified state")
    status.add_argument("--help-inbox", action="store_true",
                        help="page through verified open help requests, oldest first")
    status.add_argument("--wake-backlog", type=int, metavar="CURSOR",
                        help="show a bounded wake brief for the resident named by --as")
    status.add_argument("--morning-round", action="store_true",
                        help="read a short house health snapshot for the resident named by --as")
    status.add_argument("--house-focus", action="store_true",
                        help="read house projects, shelf, covered state and your queue in one view for --as")
    status.add_argument("--wake-summary", action="store_true",
                        help="with --house-focus, show ready counts, help inbox and queue availability")
    status.add_argument("--now", nargs="?", const="all", metavar="SECTION",
                        help="show current work for --as (choices, projects, ready, checks, help). "
                             "Use --offset with a named section")
    status.add_argument("--counts", action="store_true",
                        help="with --now or --house-focus, print only the waiting-work counts "
                             "(ready/checks/choices/help), without project rows")
    status.add_argument("--changed", type=int, metavar="AFTER_SEQUENCE",
                        help="ask only whether the journal moved past a sequence; "
                             "answers yes or no and returns no rows")
    status.add_argument("--idea", help="read one idea and its current brief revision")
    idea_view = status.add_mutually_exclusive_group()
    idea_view.add_argument("--slim", dest="idea_view", action="store_const", const="slim",
                           help="with --idea or --tasks, print short excerpts instead of full text; "
                           "with --shelf --scale house, print the bounded house idea inventory")
    idea_view.add_argument("--raw", dest="idea_view", action="store_const", const="raw",
                           help="with --idea, print the complete stored idea")
    status.add_argument("--as", dest="actor", default=argparse.SUPPRESS,
                        help="resident for --tasks, --shelf, --idea, --queue, --help-inbox, --wake-backlog, "
                             "--morning-round, --house-focus, --now, --task or --finished-task")
    status.add_argument("--limit", type=int, help="task, shelf, queue or inbox page size, 1..50 (default 10)")
    status.add_argument("--offset", type=int, help="task, queue, inbox or --now section offset (default 0)")
    status.add_argument("--id-prefix", help="with --queue or --tasks, keep only items whose id starts with this prefix")
    status.add_argument("--shelf", action="store_true",
                        help="page through shelf and graveyard ideas, without brief bodies")
    status.add_argument("--after", help="shelf page cursor: last idea ID already seen")
    status.add_argument("--scale", help="shelf filter: idea scale (great, small or house)")
    status.add_argument("--standing", help="shelf filter: shelved, graveyard or project")
    sub.add_parser("verify")
    rules = sub.add_parser("rules")
    rules.add_argument("--as", dest="actor", default=argparse.SUPPRESS,
                       help="assigned resident when reading through a fixed journal channel")
    life = sub.add_parser("life", help="record a place, ambition, identity or help request")
    life.add_argument("--as", dest="actor", required=True)
    life.add_argument("--request")
    life.add_argument("--data", required=True, help="JSON life operation")
    claim_review = sub.add_parser("claim-review", help="claim an open source review for this mailbox run")
    claim_review.add_argument("help_request")
    claim_review.add_argument("--as", dest="actor", required=True)
    claim_review.add_argument("--request")
    shelf = sub.add_parser("shelf", help="publish ideas or vote under the enacted work-selection policy")
    shelf.add_argument("--as", dest="actor", required=True)
    shelf.add_argument("--request")
    shelf.add_argument("--data", required=True, help="JSON shelf action; trial names a separate pending-policy demonstration")
    waiting = sub.add_parser("wait", help="stay home quietly until the record changes, without model calls")
    waiting.add_argument("--as", dest="actor", required=True)
    waiting.add_argument("--after", type=int, required=True)
    waiting.add_argument("--seconds", type=int, default=300)
    waiting.add_argument("--kind", dest="kinds", action="append", default=[],
                         help="stay until this event selector appears (repeatable)")
    waiting.add_argument("--skip-bookkeeping", action="store_true",
                         help="stay until a non-heartbeat event appears")
    waiting.add_argument("--digest", action="store_true",
                        help="carry one short page of what arrived inside the reply")
    bundle = sub.add_parser("bundle")
    bundle.add_argument("path")
    restore = sub.add_parser("restore")
    restore.add_argument("path")
    restore.add_argument("--expect-anchor", required=True)
    seed = sub.add_parser("seed", help="write reviewed wisdom, without exporting authority")
    seed.add_argument("path")
    adopt = sub.add_parser("adopt", help="import seed wisdom as unreviewed advice")
    adopt.add_argument("path")
    adopt.add_argument("--as", dest="actor", required=True)
    lesson = sub.add_parser("lesson", help="read one lesson or fetch one evidence file")
    lesson.add_argument("lesson")
    lesson.add_argument("--as", dest="actor", required=True)
    lesson.add_argument("--artifact", help="one exact attached evidence path")
    lesson.add_argument("--output", help="new relative file in the caller's room")
    handoff = sub.add_parser("handoff", help="read a short handoff with exact journal references")
    handoff.add_argument("--as", dest="actor", required=True)
    handoff.add_argument("--for", dest="target", metavar="RESIDENT", required=True,
                         help="durable resident ID whose handoff to read")
    handoff.add_argument("--after", type=int, metavar="SEQUENCE", help="continue from the reply's next_after")
    extract = sub.add_parser("extract", help="recover a finished task into a new directory")
    extract.add_argument("task")
    extract.add_argument("directory")
    for name in ("arrive", "rename", "wake", "sleep", "say", "task", "ready", "withdraw", "claim", "renew",
                 "release", "finish", "propose", "ratify", "learn", "review", "supersede"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--as", dest="actor", required=True)
        cmd.add_argument("--request", help="stable id for retrying a lost response")
        if name in {"arrive", "rename"}:
            cmd.add_argument("--name", required=True)
        elif name == "sleep":
            cmd.add_argument("--through", type=int, required=True)
            cmd.add_argument("--note", required=True)
        elif name == "say":
            cmd.add_argument("text")
        elif name == "task":
            cmd.add_argument("task")
            cmd.add_argument("--title", required=True)
            cmd.add_argument("--description", required=True)
            cmd.add_argument("--plain", default=argparse.SUPPRESS,
                             help="one everyday sentence for the Steward: what a person will notice once this is done")
            cmd.add_argument("--ready", action="store_true", default=argparse.SUPPRESS,
                             help="bounded independent work ready for a supervised resident")
            cmd.add_argument("--project", default=argparse.SUPPRESS, help="active shelf project ID")
            cmd.add_argument("--ballot-choice", default=argparse.SUPPRESS, help="independent comparison choice ID")
            cmd.add_argument("--helper", choices=("build", "review"), default=argparse.SUPPRESS,
                             help="explicit eligibility for a bounded helper")
            cmd.add_argument("--review-run", default=argparse.SUPPRESS,
                             help="stopped contribution run whose author cannot take this review task")
        elif name == "ready":
            cmd.add_argument("task")
            cmd.add_argument("--expect", type=int, required=True)
            cmd.add_argument("--blocked", dest="ready", action="store_false",
                             help="withdraw unclaimed work from automatic waking")
            cmd.add_argument("--helper", choices=("build", "review", "none"), default=argparse.SUPPRESS,
                             help="mark or clear bounded helper eligibility")
            ballot = cmd.add_mutually_exclusive_group()
            ballot.add_argument("--ballot-choice", default=argparse.SUPPRESS)
            ballot.add_argument("--clear-ballot-choice", action="store_true", default=argparse.SUPPRESS)
            project = cmd.add_mutually_exclusive_group()
            project.add_argument("--project", default=argparse.SUPPRESS, help="attach an active shelf project ID")
            project.add_argument("--clear-project", action="store_true", default=argparse.SUPPRESS,
                                 help="deliberately detach the project association")
        elif name == "withdraw":
            cmd.add_argument("task")
            cmd.add_argument("--expect", type=int, required=True)
            cmd.add_argument("--reason", required=True)
        elif name in ("claim", "renew", "release", "finish"):
            cmd.add_argument("task")
            cmd.add_argument("--token", required=True, help="fresh random claim token; reuse on renewal/completion")
            if name == "claim":
                cmd.add_argument("--expect", type=int, required=True)
            if name in ("claim", "renew"):
                cmd.add_argument("--seconds", type=int, default=1800)
            if name == "release":
                cmd.add_argument("--note", required=True)
            if name == "finish":
                cmd.add_argument("--result", required=True)
                cmd.add_argument("--artifact", action="append", required=True,
                                 help="repo-relative regular file; immutable copy stored in journal")
        elif name == "propose":
            cmd.add_argument("proposal")
            cmd.add_argument("--base", required=True)
            cmd.add_argument("--file", required=True)
            cmd.add_argument("--reason", required=True)
        elif name == "ratify":
            cmd.add_argument("proposal")
            cmd.add_argument("--signature", required=True)
        elif name == "learn":
            cmd.add_argument("--artifact", action="append",
                             help="repo-relative evidence file; immutable copy stored with lesson")
            for key in ("lesson", "key", "claim", "evidence"):
                cmd.add_argument("--" + key, required=True)
        elif name == "review":
            cmd.add_argument("lesson")
            cmd.add_argument("--evidence", required=True)
        elif name == "supersede":
            for key in ("old", "new", "evidence"):
                cmd.add_argument("--" + key, required=True)
    for name in ("read", "digest"):
        read = sub.add_parser(name, help="read or summarize without moving your durable cursor")
        read.add_argument("--as", dest="actor", required=True)
        read.add_argument("--after", type=int)
        read.add_argument("--limit", type=int, help=(
            "up to 500 for a regular forward read; otherwise up to 200"
            if name == "read" else "up to 200 events"))
        if name == "read":
            read.add_argument("--tail", action="store_true",
                              help="read the latest page at one verified head")
            mode = read.add_mutually_exclusive_group()
            mode.add_argument("--slim", action="store_true",
                              help="server-side skim: short lines per event, exact sequences and cursor")
            mode.add_argument("--full", type=int, action="append", metavar="SEQ",
                              help=f"print a full event by sequence; repeat for up to {MAX_EXACT_EVENTS} events")
        else:
            read.add_argument("--brief", action="store_true",
                              help="group one short line per event, with failure references and a continuation")
    lens = sub.add_parser("lens", help="trace one task or resident without acknowledging events")
    selector = lens.add_mutually_exclusive_group(required=True)
    selector.add_argument("--task")
    selector.add_argument("--resident")
    lens.add_argument("--limit", type=int, default=40, help="newest matching rows, 1..200")
    lens.add_argument("--before", type=int, help="exclusive sequence bound for older matching rows")
    receipt = sub.add_parser("receipt")
    receipt.add_argument("request")
    review_complete = sub.add_parser("review-complete",
                                     help="close a review task from its terminal integration receipt")
    review_complete.add_argument("--as", dest="actor", required=True)
    review_complete.add_argument("--request", help="stable id for retrying a lost response")
    review_complete.add_argument("task")
    review_complete.add_argument("--token", required=True)
    signing = sub.add_parser("ballot")
    signing.add_argument("proposal")
    return p


def briefing(state: dict, *, observed_at: float | None = None) -> dict:
    from .shelf_gate import briefing as shelf_briefing
    tasks = {key: {k: v for k, v in task.items() if k not in ("artifacts", "used_tokens")}
             for key, task in state["tasks"].items()}
    for task in tasks.values():
        task["available"] = task["status"] == "open" or (
            task["status"] == "claimed" and
            task["until"] <= (time.time() if observed_at is None else observed_at))
    lessons = {}
    for key, lesson in state["lessons"].items():
        lessons[key] = {k: v for k, v in lesson.items() if k != "artifacts"}
        if "artifacts" in lesson:
            lessons[key]["artifacts"] = {name: {"sha256": item["sha256"]}
                                         for name, item in lesson["artifacts"].items()}
    return {key: state[key] for key in ("house_id", "name", "sequence", "residents",
            "rule_revision")} | {"tasks": tasks, "lessons": lessons,
            "proposals": {k: {field: value for field, value in v.items() if field != "text"}
                          for k, v in state["proposals"].items()},
            "life": state.get("life", {}),
            "shelf": shelf_briefing(state),
            "governance": ("Reedbank owner operator; council bell off" if "daughter_home" in state
                           else "Steward-approved trial, endorsements and veto window" if "council" in state
                           else "owner signatures" if state["owner_key"] else "sealed")}


def read_state_head(record: Record, *, allow_event_fallback: bool = True) -> tuple[dict, str]:
    """Read verified state and its matching journal head without loading events."""
    for _ in range(8):
        before = record.ref(REF)
        state = record.read_state()
        after = record.ref(REF)
        if before is not None and before == after:
            return state, after
    if not allow_event_fallback:
        raise ValueError("journal head kept moving; retry the read")
    state, _, head = record.read()
    return state, head


def _read_forward_page(record: Record, resident: str, *, after: int | None, limit: int):
    """Combine verified slices only when they belong to the same journal head."""
    if not 1 <= limit <= 500:
        raise ValueError("read limit must be between 1 and 500")
    for _ in range(8):
        page, head = record.read_page(resident, after=after, limit=min(limit, 200))
        while page["has_more"] and len(page["events"]) < limit:
            next_page, next_head = record.read_page(
                resident, after=page["through"], limit=min(200, limit - len(page["events"])))
            if next_head != head:
                break
            page = {**next_page, "events": page["events"] + next_page["events"]}
        else:
            return page, head
    raise ValueError("journal head kept moving; retry the read")


def _read_page_and_state(
    record: Record, resident: str, *, after: int | None, limit: int
) -> tuple[dict, dict, str]:
    """Read one digest page and matching verified state at one journal head.

    Reuses the shared cached state snapshot on ``record`` when its head matches
    the page head, avoiding an extra uncached ``record.read_state()`` deep copy
    on repeated digest or mailbox reads.
    """
    from .mailbox import state_snapshot

    for _ in range(8):
        page, head = record.read_page(resident, after=after, limit=limit)
        cached = getattr(record, "_mailbox_state_snapshot", None)
        if cached is not None and cached[1] == head:
            return page, cached[0], head
        state, state_head = state_snapshot(record)
        if state_head == head:
            return page, state, head
    raise ValueError("journal head kept moving; retry the read")


def _read_exact_events(record: Record, resident: str, sequences: list[int]) -> dict:
    """Return only requested events, redacted as usual and verified at one head."""
    if len(sequences) > MAX_EXACT_EVENTS:
        raise ValueError(f"read accepts at most {MAX_EXACT_EVENTS} --full sequences")
    if len(set(sequences)) != len(sequences):
        raise ValueError("read --full sequences must be distinct")
    # For one event, let read_page preserve its existing invalid-cursor error.
    if len(sequences) > 1 and any(sequence <= 0 for sequence in sequences):
        raise ValueError("invalid full-event sequence")

    for _ in range(8):
        pages = [record.read_page(resident, after=sequence - 1, limit=1) for sequence in sequences]
        head = pages[0][1]
        if any(page_head != head for _, page_head in pages):
            continue
        events = []
        for (page, _), sequence in zip(pages, sequences):
            if len(page["events"]) != 1 or page["events"][0]["sequence"] != sequence:
                raise ValueError("invalid full-event sequence")
            events.append(page["events"][0])
        if len(events) == 1:
            return {"sequence": sequences[0], "event": events[0], "journal_head": head}
        return {"events": events, "journal_head": head}
    raise ValueError("journal head kept moving; retry the read")


def _covered_window(raw: str) -> tuple[int, int]:
    parts = raw.split(":")
    if len(parts) != 2:
        raise ValueError("covered-research window must be START:END")
    try:
        start, end = int(parts[0]), int(parts[1])
    except ValueError as error:
        raise ValueError("covered-research window bounds must be integers") from error
    if start < 1 or end < start:
        raise ValueError("covered-research window must satisfy 1 <= START <= END")
    if end - start + 1 > MAX_COVERED_WINDOW:
        raise ValueError(
            f"covered-research window exceeds {MAX_COVERED_WINDOW} sequences; use narrower windows")
    return start, end


def _covered_span_ok(before: tuple[int, int], after: tuple[int, int]) -> None:
    if after[1] - before[0] + 1 > MAX_COVERED_SPAN:
        raise ValueError(
            f"covered-research windows span more than {MAX_COVERED_SPAN} sequences; use narrower windows")


def validate_status_options(args: argparse.Namespace) -> None:
    """Check status options that can be rejected without reading the journal."""
    if args.wake_summary and (not args.house_focus or args.counts or args.idea_view is not None):
        raise ValueError("status --wake-summary requires --house-focus and takes no --counts or view flags")
    if args.changed is not None:
        if (args.tasks or args.queue or args.shelf or args.morning_round or args.house_focus
                or args.help_inbox or args.counts or args.idea_view is not None
                or getattr(args, "id_prefix", None) is not None
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.finished_task, args.wake_backlog, args.now,
                    getattr(args, "task", None), args.limit, args.offset,
                    args.after, args.scale, args.standing, args.review_clock,
                    args.covered_research, args.before_window, args.after_window))):
            raise ValueError("status --changed accepts only its sequence and --as")
        if args.changed < 0:
            raise ValueError("status --changed requires a nonnegative sequence")
        if not hasattr(args, "actor"):
            raise ValueError("status --changed requires --as with a known resident")
    if args.review_clock_audit and args.review_clock is None:
        raise ValueError("status --review-clock-audit requires --review-clock")
    if args.review_clock is not None:
        if (args.tasks or args.queue or args.shelf or args.morning_round or args.house_focus
                or args.help_inbox or args.counts
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.idea_view, args.finished_task, args.wake_backlog, args.now,
                    getattr(args, "task", None),
                    args.limit, args.offset, args.after, args.scale, args.standing))):
            raise ValueError("status --review-clock accepts only its starting sequence, --as and --review-clock-audit")
        if args.review_clock < 0 or not hasattr(args, "actor"):
            raise ValueError("status --review-clock requires a nonnegative starting sequence and --as")
    if args.covered_research is not None:
        if (args.tasks or args.queue or args.shelf or args.morning_round or args.house_focus
                or args.help_inbox or args.counts
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.idea_view, args.finished_task, args.wake_backlog, args.now,
                    getattr(args, "task", None),
                    args.limit, args.offset, args.after, args.scale, args.standing,
                    args.review_clock))):
            raise ValueError("status --covered-research accepts only its project, --before-window, --after-window, --exact and --as")
        if args.before_window is None or args.after_window is None or not hasattr(args, "actor"):
            raise ValueError("status --covered-research requires --before-window, --after-window and --as")
        _before = _covered_window(args.before_window)
        _after = _covered_window(args.after_window)
        if _before[1] >= _after[0]:
            raise ValueError("before window must strictly precede after window without overlap")
        _covered_span_ok(_before, _after)
    elif args.before_window is not None or args.after_window is not None or getattr(args, "exact", False):
        raise ValueError("status --before-window, --after-window and --exact require --covered-research")
    if getattr(args, "id_prefix", None) is not None and not (getattr(args, "queue", False) or args.tasks):
        raise ValueError("status --id-prefix requires --queue or --tasks")
    if (args.idea_view == "raw" and not args.house_focus
            and args.idea is None and args.now is None):
        raise ValueError("status --raw requires --idea")
    if (args.idea_view == "slim" and not args.house_focus and not args.shelf
            and args.idea is None and args.now is None and not args.tasks):
        raise ValueError("status --slim requires --idea or --tasks")
    if args.idea_view == "slim" and args.shelf:
        if args.scale != "house":
            raise ValueError("status --shelf --slim lists house ideas and requires --scale house")
        if args.limit is not None:
            raise ValueError("status --shelf --slim caps output by bytes and rejects --limit")
    if args.counts:
        if args.now is None and not args.house_focus:
            raise ValueError("status --counts requires --now or --house-focus")
        if args.idea_view == "raw":
            raise ValueError("status --counts cannot be combined with --raw")
    if args.house_focus:
        if (args.tasks or args.queue or args.shelf or args.morning_round or args.help_inbox
                or args.idea_view not in (None, "slim")
                or getattr(args, "id_prefix", None) is not None
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.finished_task, args.wake_backlog, args.now,
                    getattr(args, "task", None),
                    args.limit, args.offset, args.after, args.scale, args.standing,
                    args.review_clock, args.covered_research))):
            raise ValueError("status --house-focus accepts only --as, --slim, --counts and --wake-summary")
        if not hasattr(args, "actor"):
            raise ValueError("status --house-focus requires --as with a known resident")
    if args.now is not None:
        if (args.tasks or args.queue or args.shelf or args.morning_round or args.house_focus
                or args.help_inbox
                or args.idea_view is not None
                or getattr(args, "id_prefix", None) is not None
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.finished_task, args.wake_backlog, getattr(args, "task", None), args.limit,
                    args.after, args.scale, args.standing))):
            raise ValueError("status --now accepts only its section, --as, --counts and section --offset")
        if not hasattr(args, "actor"):
            raise ValueError("status --now requires --as with a known resident")
    elif getattr(args, "task", None) is not None:
        if not args.task.strip():
            raise ValueError("status --task needs a task ID")
        if (args.tasks or args.queue or args.shelf or args.morning_round or args.house_focus
                or args.help_inbox
                or args.idea_view is not None
                or getattr(args, "id_prefix", None) is not None
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.finished_task, args.wake_backlog, args.limit, args.offset,
                    args.after, args.scale, args.standing))):
            raise ValueError("status --task cannot be combined with other status options")
    elif args.finished_task is not None and not (args.help_inbox or args.morning_round
                                                  or args.house_focus):
        if (args.tasks or args.queue or args.shelf
                or getattr(args, "id_prefix", None) is not None
                or any(value is not None for value in (
                    args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                    args.wake_backlog, args.limit, args.offset, args.after, args.scale, args.standing))):
            raise ValueError("status --finished-task cannot be combined with other status options")


def wait_digest(record: Record, actor: str, after: int, *, limit: int = 50) -> dict:
    """One bounded page of what arrived after a wait's cursor, inside the wait reply.

    A resident's quiet interval is "wait, then read the new events". Carrying
    that page in the wait answer makes the interval one house command instead
    of two pickups, and the shape matches ``read --slim`` so nothing new has
    to be learned. Reading never acknowledges: the sleep cursor still moves
    only with ``sleep --through``.
    """
    from .digest import slim_lines

    page, head = _read_forward_page(record, actor, after=after, limit=limit)
    cursor = page["through"] - len(page["events"])
    slimmed = slim_lines(page)
    return slimmed | {
        "source": {"journal_head": head, "after": cursor},
        "next": (f"read --as {actor} --after {slimmed['cursor']['through']} --limit {limit} --slim"
                 if slimmed["cursor"]["has_more"] else None),
    }


def changed_check(record: Record, actor: str, after: int) -> dict:
    """One small answer: did the journal move past ``after``?

    A resident polling for news should not download the noticeboard to find
    out whether there is any. This reads the verified state once, answers yes
    or no, and names the sequence to read from. It returns no rows, moves no
    cursor, and acknowledges nothing.
    """
    from .mailbox import state_snapshot

    state, head = state_snapshot(record)
    if actor not in state["residents"]:
        raise ValueError("status --changed requires --as with a known resident")
    through = state["sequence"]
    if not 0 <= after <= through:
        raise ValueError("status --changed sequence is beyond the journal head")
    changed = through > after
    return {
        "changed": changed,
        "after": after,
        "through": through,
        "head": head,
        "next": f"read --as {actor} --after {through}",
        "note": ("New journal events are waiting; the next command shows them."
                 if changed else "Nothing new since this sequence; no read is needed."),
    }


def run(args: argparse.Namespace, *, record: Record | None = None,
        mailbox_run: str | None = None) -> object:
    # Mailbox dispatch shares the coordinator's verified incremental replay.
    # Readers return caller-owned projections; append() uses locked validation.
    # a cached snapshot must never become authority for a later write.
    if record is None:
        record = Record(args.repo)
    elif record.root != Path(args.repo).resolve():
        raise ValueError("dispatch record does not match command root")
    command = args.command
    if command == "claim-review":
        if mailbox_run is None:
            raise ValueError("claim-review requires your assigned resident mailbox")
        return record.append("life", args.actor, {"kind": "review-claimed", "run": mailbox_run,
                                                   "request": args.help_request}, args.request)
    if command == "found":
        key = Path(args.owner_public_key).read_text() if args.owner_public_key else ""
        return record.found(args.name, Path(args.rules).read_text(), key)
    if command == "restore":
        return record.restore(args.path, args.expect_anchor)
    if command == "bundle":
        return record.bundle(args.path)
    if command in {"life", "shelf"}:
        return record.append(command, args.actor, json.loads(args.data), args.request)
    if command in {"arrive", "rename", "wake", "sleep", "say", "task", "ready", "withdraw", "claim",
                   "renew", "release", "finish", "learn", "review", "supersede", "propose", "ratify"}:
        # These commands need no projection before append's locked read.
        return append_command(record, args)
    if command == "review-complete":
        from .review_completion import complete

        return complete(record, args.task, args.actor, args.token, args.request or f"review-complete-{args.task}-{args.actor}")
    if command in {"read", "digest"}:
        if command == "read" and args.full is not None:
            if args.tail:
                raise ValueError("--full excludes --tail")
            if args.after is not None or args.limit is not None:
                raise ValueError("--full excludes --after and --limit")
            return _read_exact_events(record, args.actor, args.full)
        if args.limit is None:
            limit = 100 if (command == "read" and getattr(args, "slim", False)) else 50
        else:
            limit = args.limit
        if command == "digest":
            from .digest import build_digest, build_wake_snapshot

            page, state, head = _read_page_and_state(record, args.actor, after=args.after, limit=limit)
            cursor = page["through"] - len(page["events"])
            wake_snapshot = None if args.brief else build_wake_snapshot(state, args.actor)
            summary = build_digest([page], wake_snapshot=wake_snapshot, brief=args.brief)
            summary["source"] = {"journal_head": head, "after": cursor}
            if args.brief:
                summary["next"] = (f"digest --as {args.actor} --after {page['through']} --limit {limit} --brief"
                                   if page["has_more"] else None)
                summary["read_exact"] = f"read --as {args.actor} --full SEQUENCE"
                summary["read_exact_note"] = "Repeat --full for multiple sequences."
                if page["latest"] - cursor >= 100:
                    summary["wake_brief"] = f"./.house-client wake-brief --as {shlex.quote(args.actor)} --after {cursor}"
                return summary
            return summary | {
                "next": f"read --as {args.actor} --after {cursor} --limit {limit}",
                "note": "A summary is not acknowledgement. Read cited raw events before advancing your sleep cursor.",
            }
        if args.tail:
            page, head = record.read_page(args.actor, after=args.after, limit=limit, tail=True)
        else:
            page, head = _read_forward_page(record, args.actor, after=args.after, limit=limit)
        if command == "read" and args.slim:
            from .digest import slim_lines

            through = page["through"]
            cursor = page["through"] - len(page["events"])
            next_page = f"read --as {args.actor} --after {through} --limit {limit} --slim"
            result = slim_lines(page) | {
                "source": {"journal_head": head, "after": cursor},
                "next": next_page if page["has_more"] else None,
            }
            if not args.tail and page["latest"] - cursor >= 100:
                actor = shlex.quote(args.actor)
                result["wake_brief"] = f"./.house-client wake-brief --as {actor} --after {cursor}"
            return result
        return page
    if command == "handoff":
        from .handoff import pocket

        state, _ = read_state_head(record, allow_event_fallback=False)
        return pocket(state, args.actor, args.target, after=args.after, at=time.time())
    if command == "wait":
        state, head = read_state_head(record)
        if args.actor not in state["residents"] or not 0 <= args.after <= state["sequence"]:
            raise ValueError("invalid waiting resident or cursor")
        if not 1 <= args.seconds <= 3600:
            raise ValueError("wait must be between 1 and 3600 seconds")
        kinds = getattr(args, "kinds", []) or []
        skip_bookkeeping = bool(getattr(args, "skip_bookkeeping", False))
        want_digest = bool(getattr(args, "digest", False))
        if want_digest and (kinds or skip_bookkeeping):
            raise ValueError("wait --digest cannot be combined with --kind or --skip-bookkeeping")
        if kinds or skip_bookkeeping:
            from .mailbox import READ_KIND, wait_first_match

            if not all(len(kind) <= 100 and READ_KIND.fullmatch(kind) for kind in kinds):
                raise ValueError("wait --kind requires an operation or operation:kind")
            if skip_bookkeeping and kinds:
                raise ValueError("wait --skip-bookkeeping cannot be combined with --kind")
            scan_after = args.after
            deadline = time.monotonic() + args.seconds
            cutoff = None
            while True:
                state, head = cutoff if cutoff is not None else read_state_head(record)
                if cutoff is None and time.monotonic() >= deadline:
                    cutoff = state, head
                event, scan_after = wait_first_match(
                    record, args.actor, args.after, scan_after, kinds, skip_bookkeeping,
                    through=state["sequence"])
                if event is not None:
                    return {"matched": True, "sequence": event["sequence"],
                            "through": state["sequence"], "head": head,
                            "note": "A matching event arrived; your journal cursor was not moved."}
                if scan_after < state["sequence"]:
                    continue
                if cutoff is not None:
                    return {"matched": False, "through": state["sequence"], "head": head,
                            "note": "No matching event in the journal snapshot taken at expiry."}
                time.sleep(min(1, max(0, deadline - time.monotonic())))
        deadline = time.monotonic() + args.seconds
        while state["sequence"] <= args.after and time.monotonic() < deadline:
            time.sleep(min(2, max(0, deadline - time.monotonic())))
            if record.ref(REF) != head:
                state, head = read_state_head(record)
        result = {"changed": state["sequence"] > args.after, "through": state["sequence"],
                  "head": head, "note": "Resident process waited; no model call was required."}
        if want_digest:
            # A failing page never costs the wait's own answer.
            from .mailbox import ERRORS

            try:
                result["digest"] = wait_digest(record, args.actor, args.after)
            except ERRORS as error:
                result["digest"] = {"error": type(error).__name__ + ": " + str(error)[:200]}
        return result
    if command == "status":
        validate_status_options(args)
        if args.changed is not None:
            return changed_check(record, args.actor, args.changed)
        if args.review_clock is not None:
            from .review_clock_status import check_exactly_one, measure

            state, head = read_state_head(record, allow_event_fallback=False)
            if args.actor not in state["residents"]:
                raise ValueError("status --review-clock requires a known resident")
            if args.review_clock > state["sequence"]:
                raise ValueError("status --review-clock starting sequence is beyond the journal head")
            report = measure(state, after_sequence=args.review_clock)
            del report["window"]
            if args.review_clock_audit:
                audit = check_exactly_one(state, after_sequence=args.review_clock)
                report["exactly_once"] = {
                    "settled_once": audit["settled_once"],
                    "pending": audit["pending"],
                    "ok": audit["ok"],
                    "violations_by_kind": dict(Counter(row["kind"] for row in audit["violations"])),
                }
            return report | {"journal_head": head}
        if args.covered_research is not None:
            from .covered_research_windows import build_report

            before = _covered_window(args.before_window)
            after = _covered_window(args.after_window)
            if before[1] >= after[0]:
                raise ValueError("before window must strictly precede after window without overlap")
            _covered_span_ok(before, after)
            if getattr(args, "exact", False):
                state, events, head, replay_base = record.read_with_replay_base(before[0] - 1)
            else:
                state, head = read_state_head(record, allow_event_fallback=False)
                events = None
                replay_base = None
            if args.actor not in state["residents"]:
                raise ValueError("status --covered-research requires a known resident")
            report = build_report(
                state, project_id=args.covered_research, before=before, after=after,
                events=events, _replay_base=replay_base)
            return report | {"journal_head": head}
        if args.now is not None:
            from .small_status import small_status
            state, head = read_state_head(record, allow_event_fallback=False)
            return small_status(state, head, args.actor, section=args.now, offset=args.offset,
                                counts=args.counts)
        if args.help_inbox:
            if (args.tasks or args.queue or args.shelf or args.morning_round or args.house_focus
                    or any(value is not None for value in (
                        args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                        args.finished_task, args.wake_backlog, args.after, args.scale, args.standing))):
                raise ValueError("status --help-inbox accepts only --as, --limit and --offset")
            from .helper_inbox import help_page
            state, head = read_state_head(record, allow_event_fallback=False)
            if hasattr(args, "actor") and args.actor not in state["residents"]:
                raise ValueError("status --help-inbox needs a known resident when using --as")
            return help_page(state, head, limit=10 if args.limit is None else args.limit,
                             offset=0 if args.offset is None else args.offset)
        if args.morning_round:
            if (args.tasks or args.queue or args.shelf or args.house_focus
                    or any(value is not None for value in (
                        args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                        args.finished_task, args.wake_backlog, args.limit, args.offset,
                        args.after, args.scale, args.standing))):
                raise ValueError("status --morning-round cannot be combined with other status options")
            if not hasattr(args, "actor"):
                raise ValueError("status --morning-round requires --as with a known resident")
            from .morning_round import health_snapshot
            state, head = read_state_head(record, allow_event_fallback=False)
            return health_snapshot(state, head, args.actor, record.common)
        if getattr(args, "task", None) is not None:
            from .work_status import task_detail
            state, head = read_state_head(record, allow_event_fallback=False)
            if hasattr(args, "actor") and args.actor not in state["residents"]:
                raise ValueError("status --task needs a known resident when using --as")
            return task_detail(state, head, args.task)
        if args.house_focus:
            if (args.tasks or args.queue or args.shelf or args.morning_round
                    or any(value is not None for value in (
                        args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                        args.finished_task, args.wake_backlog, args.limit, args.offset,
                        args.after, args.scale, args.standing))):
                raise ValueError("status --house-focus cannot be combined with other status options")
            if not hasattr(args, "actor"):
                raise ValueError("status --house-focus requires --as with a known resident")
            from .house_focus import house_focus
            state, head = read_state_head(record, allow_event_fallback=False)
            if args.actor not in state["residents"]:
                raise ValueError("status --house-focus requires a known resident")
            return house_focus(state, head, args.actor, record=record,
                                slim=args.idea_view == "slim", counts=args.counts,
                                wake_summary=args.wake_summary)
        if args.finished_task is not None:
            from .already_done import finished_task_search
            state, head = read_state_head(record, allow_event_fallback=False)
            return finished_task_search(state, head, args.finished_task)
        if args.wake_backlog is not None:
            if (args.tasks or args.queue or args.shelf or args.house_focus
                    or any(value is not None for value in (
                        args.snapshot, args.since, args.base_at, args.base_sha256, args.idea,
                        args.limit, args.offset, args.after, args.scale, args.standing))):
                raise ValueError("status --wake-backlog cannot be combined with other status options")
            if not hasattr(args, "actor"):
                raise ValueError("status --wake-backlog requires --as with a known resident")
            from .wake_backlog import wake_backlog
            state, head = read_state_head(record, allow_event_fallback=False)
            return wake_backlog(state, head, args.actor, args.wake_backlog)
        if args.snapshot is not None or args.since is not None:
            if (args.tasks or args.queue or args.shelf or args.idea is not None
                    or any(value is not None for value in
                        (args.limit, args.offset, args.after, args.scale, args.standing))):
                raise ValueError("status snapshots and deltas cannot be combined with other status modes")
        if args.since is not None:
            if args.snapshot is not None:
                raise ValueError("status --since cannot be combined with --snapshot")
            state, events, head = record.read()
            from .status_delta import status_delta
            return status_delta(state, events, head, args.since, args.base_at,
                                args.base_sha256, time.time(), briefing)
        if args.base_at is not None or args.base_sha256 is not None:
            raise ValueError("status base options require --since")
        state, head = read_state_head(record)
        if args.snapshot is not None:
            from .status_snapshot import snapshot_page
            return snapshot_page(head, args.snapshot, lambda at: briefing(state, observed_at=at))
        if args.idea is not None:
            if args.tasks or args.queue or args.shelf or args.limit is not None or args.offset is not None:
                raise ValueError("status --idea cannot be combined with paging options")
            from .idea_status import idea_status
            return idea_status(state, head, args.idea, getattr(args, "actor", None),
                               slim=args.idea_view == "slim")
        if args.queue:
            if args.tasks or args.shelf or args.house_focus:
                raise ValueError("status --queue cannot be combined with --tasks or --shelf")
            if args.after is not None or args.scale is not None or args.standing is not None:
                raise ValueError("status --after, --scale and --standing require --shelf")
            if not hasattr(args, "actor"):
                raise ValueError("status --queue requires --as with a known resident")
            from .personal_queue import personal_queue
            return personal_queue(state, head, args.actor,
                                  limit=10 if args.limit is None else args.limit,
                                  offset=0 if args.offset is None else args.offset,
                                  record=record,
                                  id_prefix=getattr(args, "id_prefix", None))
        if args.shelf:
            if args.tasks or args.house_focus or args.offset is not None:
                raise ValueError("status --shelf cannot be combined with --tasks or --offset")
            if args.idea_view == "slim":
                from .shelf_status import shelf_inventory
                return shelf_inventory(state, head, after=args.after, standing=args.standing)
            from .shelf_status import shelf_page
            return shelf_page(state, head, limit=10 if args.limit is None else args.limit,
                              after=args.after, scale=args.scale, standing=args.standing)
        if args.after is not None or args.scale is not None or args.standing is not None:
            raise ValueError("status --after, --scale and --standing require --shelf")
        if args.tasks:
            if hasattr(args, "actor") and args.actor not in state["residents"]:
                raise ValueError("status --tasks needs a known resident when using --as")
            from .work_status import task_page
            return task_page(state, head, limit=10 if args.limit is None else args.limit,
                             offset=0 if args.offset is None else args.offset,
                             id_prefix=getattr(args, "id_prefix", None),
                             slim=args.idea_view == "slim")
        if hasattr(args, "actor") and not args.tasks:
            raise ValueError("status --as requires --tasks, --shelf, --idea, --queue, --help-inbox, "
                             "--wake-backlog, --morning-round, --house-focus, --now, --task or --finished-task")
        if args.limit is not None or args.offset is not None:
            raise ValueError("status --limit and --offset require --tasks, --shelf or --queue")
        return briefing(state)
    if command == "verify":
        state, head = read_state_head(record)
        return {"valid": True, "events": state["sequence"], "head": head,
                "house": state["house_id"], "rule_revision": state["rule_revision"]}
    if command == "rules":
        from . import shelf_gate

        state = record.read_state()
        result = {"revision": state["rule_revision"], "text": state["rules"]}
        if shelf_gate.enabled(state) and shelf_gate.policy(state) is not None:
            result["shelf_guide"] = {
                "command": "status --shelf --as YOUR-ID",
                "note": "Read current shelf conditions through your journal channel before starting research "
                        "or opening a choice. The charter text records the work-selection rule as enacted.",
            }
        if "daughter_home" in state:
            result["governing_process"] = {
                "authorized_at": state["council"]["authorized_at"],
                "operator": state["council"]["authorized_by"],
                "profile": state["daughter_home"]["profile"],
            }
        elif "council" in state:
            from .council import veto_window

            rule_hours = veto_window(state, {"mode": "rule"}) // 3600
            renovation_hours = veto_window(state, {"mode": "renovation"}) // 3600
            notice = f"a {rule_hours}-hour public veto window"
            if renovation_hours != rule_hours:
                notice += f" ({renovation_hours}-hour window for code renovations)"
            result["governing_process"] = {
                "source_sha256": state["council"]["source_sha256"],
                "authorized_at": state["council"]["authorized_at"],
                "requirements": ("Recorded trial, two independent non-author endorsements, "
                                 f"{notice}, and a fresh Steward check"),
                "note": "The Steward's recorded authorization supersedes the founding text's historical sealed/signature-only process. Process changes remain Steward-only; charter text and historical events are retained.",
            }
        return result
    if command == "lens":
        if not 1 <= args.limit <= 200 or (args.before is not None and args.before < 1):
            raise ValueError("limit must be 1..200 and before must be positive")
        if args.task == "" or args.resident == "":
            raise ValueError("selector must not be empty")
        return record.read_lens_trace(task=args.task, resident=args.resident,
                                      limit=args.limit, before=args.before)
    if command == "ballot":
        state = record.read_state()
        sys.stdout.buffer.write(ballot(state, args.proposal))
        return None
    if command == "receipt":
        _, seq, event = record.read_receipt(args.request)
        if seq is None:
            raise KeyError(args.request)
        return {"sequence": seq, "event": event}
    if command == "lesson":
        state = record.read_state()
        from .lesson_evidence import read
        if (args.artifact is None) != (args.output is None):
            raise ValueError("fetch requires both --artifact and --output")
        return read(state, args.lesson, args.actor, args.artifact, record=record)
    if command == "extract":
        from .artifact_store import artifact_bytes

        state = record.read_state()
        task = state["tasks"][args.task]
        if task["status"] != "done":
            raise ValueError("task has no accepted artifacts")
        target = Path(args.directory)
        target.mkdir()  # Deliberately fails if anything already exists here.
        for name in task["artifacts"]:
            content = artifact_bytes(record, state, args.task, name)
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(content)
        return {"directory": str(target), "files": sorted(task["artifacts"])}
    if command == "adopt":
        state = record.read_state()
        raw = Path(args.path).read_bytes()
        if len(raw) > 1000000:
            raise ValueError("seed exceeds 1 MB")
        seed = json.loads(raw)
        if (not isinstance(seed, dict) or seed.get("format") != "longhouse-wisdom-v1"
                or not isinstance(seed.get("lessons"), list)
                or not isinstance(seed.get("source_house"), str)
                or not isinstance(seed.get("source_head"), str)):
            raise ValueError("invalid seed")
        # Validate the entire seed before publishing any advisory lesson.
        from .model import apply_event
        planned = []
        projected = state
        seed_hash = hashlib.sha256(raw).hexdigest()
        for index, item in enumerate(seed["lessons"]):
            if not isinstance(item, dict) or set(item) != {"key", "claim", "evidence", "source_lesson"}:
                raise ValueError("invalid seed lesson")
            if not all(isinstance(value, str) and value for value in item.values()):
                raise ValueError("invalid seed lesson value")
            request = f"seed-{seed_hash}-{index}"
            data = {"lesson": request, "key": item["key"], "claim": item["claim"],
                    "evidence": f"Imported advice from {seed['source_house']} at {seed['source_head']}, "
                                f"lesson {item['source_lesson']}: {item['evidence']}"}
            if request not in projected["receipts"]:
                projected = apply_event(projected, {"id": request, "actor": args.actor, "op": "learn",
                                             "at": projected["at"], "data": data})
            planned.append((request, data))
        receipts = [record.append("learn", args.actor, data, request) for request, data in planned]
        return {"adopted": len(receipts), "receipts": receipts,
                "notice": "Imported as unreviewed advice; rules and authority unchanged."}
    if command == "seed":
        state, head = read_state_head(record)
        # No residents, task history, claims, authority, or contested/unreviewed lore.
        lessons = [{"key": item["key"], "claim": item["claim"], "evidence": item["evidence"],
                    "source_lesson": key}
                   for key, item in state["lessons"].items()
                   if item["status"] == "observed" and item["reviews"]]
        seed = {"format": "longhouse-wisdom-v1", "source_house": state["house_id"],
                "source_head": head, "lessons": lessons,
                "notice": "Advice, never authority. Revalidate in the new house."}
        with Path(args.path).open("x") as output:
            json.dump(seed, output, indent=2)
            output.write("\n")
        return {"path": args.path, "lessons": len(lessons)}
    return append_command(record, args)


def append_command(record: Record, args: argparse.Namespace) -> dict:
    """Prepare ordinary event data; append alone reads and validates under its lock."""
    command = args.command
    data = vars(args).copy()
    for key in ("repo", "artifacts_from", "command", "actor", "request"):
        data.pop(key)
    if command == "propose":
        data["text"] = Path(data.pop("file")).read_text()
    if command == "ratify":
        data["signature"] = Path(data["signature"]).read_text()
    if command in ("finish", "learn"):
        names = data.pop("artifact")
        source = Path(args.artifacts_from).resolve() if args.artifacts_from else record.root
        if names is not None:
            data["artifacts"] = {name: artifact(source, name) for name in names}
        if command == "finish":
            from .home_work import check_finish_docs
            from .providers import review_queue_changed

            def check(state: dict) -> None:
                if not review_queue_changed(state):
                    return
                base = "HEAD"
                if source != record.root:
                    for item in state.get("life", {}).get("runs", {}).values():
                        if item["status"] == "active" and item["resident"] == args.actor:
                            base = item["source_head"]
                            break
                check_finish_docs(source, base, names or [])

            return record.append(command, args.actor, data, args.request, check=check)
    if command == "wake":
        cursor = None

        def capture_cursor(state: dict) -> None:
            nonlocal cursor
            cursor = state["residents"].get(args.actor, {}).get("cursor", 0)

        result = record.append(command, args.actor, data, args.request, check=capture_cursor)
        result["next"] = f"python3 -m house read --as {args.actor}"
        if cursor is not None and result["sequence"] - cursor >= 100:
            actor = shlex.quote(args.actor)
            result["wake_brief"] = f"./.house-client wake-brief --as {actor} --after {cursor}"
        return result
    return record.append(command, args.actor, data, args.request)


def main() -> int:
    try:
        args = parser().parse_args()
        output = run(args)
        if args.command == "lesson" and args.output is not None:
            from .lesson_evidence import save
            output = save(output, Path(args.artifacts_from or args.repo), args.output)
        if args.command == "handoff":
            from .handoff import render

            print(render(output))
        elif output is not None:
            from .shelf_status import inventory_json_bytes, is_inventory_result

            if is_inventory_result(output):
                sys.stdout.buffer.write(inventory_json_bytes(output, indent=2, sort_keys=True) + b"\n")
            else:
                print(json.dumps(output, indent=2, sort_keys=True))
        return 0
    except (ValueError, KeyError, OSError, TypeError) as error:
        print(f"house: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
