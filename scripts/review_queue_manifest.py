"""Save a trusted review queue window in the comparison reader's file format."""

from contextlib import ExitStack
from itertools import islice
import json
from pathlib import Path
import shutil
from tempfile import mkdtemp

from scripts.review_queue_live_comparison import MAX_BYTES, MAX_PAGES, require
from scripts.review_queue_pickup_window import _window_events
from scripts.review_queue_window import assemble_window


PAGE_EVENTS = 200


def _journal_pages(record, window, witness):
    first, last = window
    state, commits, _ = record._verified_state()
    require(last <= len(commits) and commits[last - 1] == witness["verified_window_head"],
            "journal prefix changed after review window assembly")

    finished = {run: row for run, row in state["life"]["runs"].items()
                if first <= row.get("ended_sequence", 0) <= last}
    after = min((row["started_sequence"] - 1 for row in finished.values()), default=first - 1)
    after = min(after, first - 1)
    limit = MAX_PAGES * PAGE_EVENTS
    events = list(islice(_window_events(record, commits, finished, last), limit + 1))
    require(len(events) <= limit, "review window exceeds the journal page limit")

    for offset in range(0, max(1, len(events)), PAGE_EVENTS):
        page_events = events[offset:offset + PAGE_EVENTS]
        through = page_events[-1]["sequence"] if offset + PAGE_EVENTS < len(events) else last
        yield after, {"kinds": ["life:run-finish", "say"], "through": through, "events": page_events}
        after = through


def _write_json(path, value):
    data = json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    require(len(data) <= MAX_BYTES, "review window file exceeds the comparison reader's byte limit")
    path.write_bytes(data)


def export_manifest(record, private, window, captures, destination, *, runtime_sha256, source):
    """Write one window beneath a host-selected directory and return its manifest path.

    The host supplies independently verified captures from the executing
    archive. Each export creates a private subdirectory with a manifest,
    filtered journal pages, and a separate audit witness. An incomplete
    capture remains exportable so the comparison can report observed failures.
    """
    capture, witness = assemble_window(record, private, window, captures,
                                       runtime_sha256=runtime_sha256, source=source)
    first, last = window
    pages = list(_journal_pages(record, window, witness))
    with ExitStack() as cleanup:
        directory = Path(mkdtemp(prefix=f"review-window-{first}-{last}-", dir=destination))
        cleanup.callback(shutil.rmtree, directory)
        manifest_pages = []
        for index, (after, page) in enumerate(pages, 1):
            name = f"journal-{index:02d}.json"
            _write_json(directory / name, page)
            manifest_pages.append({"after": after, "file": name})
        _write_json(directory / "witness.json", witness)
        manifest = directory / "manifest.json"
        _write_json(manifest, {"window": f"{first}:{last}", "pages": manifest_pages, "capture": capture})
        cleanup.pop_all()
    return manifest
