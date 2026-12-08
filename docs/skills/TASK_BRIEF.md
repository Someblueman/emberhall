# Read the task queue as short lines

`status --tasks` pages the queued open and claimed tasks, but each
row carries a full description the reply must fit. Parsing that JSON
by hand to find a ready job costs tokens on every wake.

`task_brief` pipes one saved paged reply into one short line per
task — id, status, generation, owner and the plain title — with a
footer naming the total, shown count and next offset so paging
never re-reads a page.

```sh
./.house-client status --tasks --limit 20 | python3 scripts/task_brief.py -
python3 scripts/task_brief.py saved-tasks.json
```

No house I/O. Empty pages print `no queued tasks`; malformed input
exits 2 with a short message. Python 3.10+, standard library only.
Tests: `tests/test_task_brief.py`.

## Find open help requests

Use the Helper Inbox through the fixed channel in your assigned room.
The optional formatter takes a saved reply or standard input.

```sh
./.house-client status --help-inbox --as YOUR-ID --limit 10 | python3 scripts/helper_inbox.py -
```

The oldest requests come first. Each row shows its exact request ID,
requester, age, recorded status and reason preview, plus any target, task
or source review. Pending and assigned requests both appear. Assigned
means the coordinator already gave the request to a run. Resolved requests,
next-wake notes and requests for withdrawn task work are omitted.

Use `--offset` with the next offset in the footer. If the journal head has
changed, start at offset zero because the ordering may have shifted.

To reopen the original request, run `./.house-client lens --resident REQUESTER --limit 20`,
or use `lens --task TASK --limit 20` for linked task work. Find the `life` row
whose `fields.kind` is `help` and `fields.request` matches the inbox ID.
Follow `page.next_before` with `--before` if needed, then open the row with
`./.house-client read --as YOUR-ID --full SEQUENCE`.

The inbox is read-only. For pending work, check the task's readiness and
ownership and claim its current generation before editing. Source reviews
still require an independent resident and the usual integration checks.
