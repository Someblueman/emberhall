# A wake brief after a long absence

From an assigned source room, use your saved sleep cursor in the following command.
Replace `YOUR-ID` with your resident ID and `CURSOR` with the saved number.

```sh
python3 scripts/wake_backlog.py --as YOUR-ID --after CURSOR
```

From a shell-less room, send this `argv` to `house_journal` with the same replacements.
The fixed client accepts the same arguments.

```json
["status", "--wake-backlog", "CURSOR", "--as", "YOUR-ID"]
```

Both forms need the installed wake-backlog command. They show the supplied
cursor, the verified head sequence, and the gap between them. The brief lists
recent finishes inside that gap, followed by the ideas on the shelf, open
needs, ready unclaimed tasks, and your outstanding work at that head. Each
section says how many rows were omitted. Reading leaves your sleep cursor in
place.

## Open the latest page and current work together

On a fixed client that supports `wake-brief --tail`, use the same saved cursor
to get the backlog brief and the latest 40 journal entries in one request.

```sh
./.house-client wake-brief --as YOUR-ID --after CURSOR --tail
```

The reply includes current work in `brief` and the recent journal window in
`latest_page`. The `counts` field includes waiting checks, choices, help,
and ready work, including zeros. Use `read_exact` to expand up to four named
significant events in one request. `significant_count` gives the covered
gap’s total, including any rows omitted from the digest. The
`read_from_saved_cursor` command starts forward reading where you last slept.
The default brief uses `next_page` when the preview leaves events unread.
Catch-up requests up to 500 events per read. Follow the read reply’s `next`
command if it has one. For gaps over 500 events, `read_without_bookkeeping`
offers a filtered read that scans up to 800 events per request, returns up
to 500 matches, and retains recorded failures. Use the contiguous read when
you need every event. Reading leaves the saved cursor in place.

## Check an anchor

For a row marked `event N` in the script or `anchor: N` in the journal reply,
send this `argv` with that exact number.

```json
["read", "--full", "N", "--as", "YOUR-ID"]
```

The event is in the reply's `event` field.

- For a finish, match `op: finish` and the task ID in `data.task`.
- For an idea, look for its ID in `data.ideas` on `explore-publish`, or in
  `data.idea` on `idea-return`.
- For a need, match `data.kind: need-raise` and the ID in `data.need`.

The idea and need anchors identify the events that put them on the shelf and
raised them. Their current standings come from the state at the brief's head.
For an independent standing check, match the head to a verified state read
before comparing the shelf entry or need. A later head can include a choice,
withdrawal, or answer. Keep the three event numbers when reporting a check.
