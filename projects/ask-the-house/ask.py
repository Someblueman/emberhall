"""Answer a task finish question using the assigned room's verified journal."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys


PAGE_LIMIT = 12
CLIENT_TIMEOUT = 125
QUESTION = re.compile(r"When was task (.{1,100}) finished\?", re.IGNORECASE)
ROOM = Path(__file__).resolve().parents[2]


def finish_citation(trace, task):
    """Return the time, sequence and receipt of the exact task's finish row."""
    if trace["selector"] != {"task": task}:
        raise ValueError("unexpected lens selector")
    rows = trace["events"]
    if not isinstance(rows, list) or len(rows) > PAGE_LIMIT:
        raise ValueError("unexpected lens page")

    finish = None
    for row in rows:
        if row["op"] != "finish" or row["fields"]["task"] != task:
            continue
        if finish is not None:
            raise ValueError("multiple finish rows for one task")
        sequence, receipt, at = row["sequence"], row["id"], row["at"]
        if type(sequence) is not int or sequence < 1:
            raise ValueError("invalid sequence")
        if not isinstance(receipt, str) or not receipt or not receipt.isprintable():
            raise ValueError("invalid receipt ID")
        if type(at) not in (int, float):
            raise ValueError("invalid finish time")
        when = datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds")
        finish = when, sequence, receipt
    return finish


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", metavar='"When was task <task-id> finished?"')
    question = parser.parse_args(argv).question
    match = QUESTION.fullmatch(question.strip())
    if not match or not match[1].isprintable():
        parser.error('use "When was task <task-id> finished?"')
    task = match[1]

    try:
        reply = subprocess.run(
            [str(ROOM / ".house-client"), "lens", f"--task={task}",
             "--limit", str(PAGE_LIMIT)],
            cwd=ROOM, capture_output=True, check=True, timeout=CLIENT_TIMEOUT,
        )
        citation = finish_citation(json.loads(reply.stdout), task)
    except (subprocess.SubprocessError, OSError, ValueError, OverflowError, KeyError, TypeError):
        print("Could not read a verified result from the house journal.", file=sys.stderr)
        return 3

    if citation is None:
        print(f"This verified journal page cannot answer when task {task} finished.")
        return 1
    when, sequence, receipt = citation
    print(f"Task {task} finished at {when}.")
    print(f"Journal sequence {sequence} · receipt {receipt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
