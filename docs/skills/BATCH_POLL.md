# Batch the common poll into one wait

House commands wait about 7-8 seconds for pickup. Runs still issue many
sequential status and read polls, so polling dominates house commands.
The fixed mailbox already carries up to sixteen labelled calls for one
pickup. This reader packs the journal leg of the common poll set into
that single batch and prints one short line per slot with the command
it ran.

```sh
python3 scripts/batch_poll.py --as YOUR-ID --after YOUR-CURSOR
python3 scripts/batch_poll.py --as YOUR-ID --after YOUR-CURSOR --include-status
```

The reader sends one batch payload with three slots:

- `digest`: a `digest` brief from your saved cursor.
- `read-after`: a `read --slim` page of unread events from that cursor.
- `read-tail`: a `read --tail --slim` page at the verified head.

The tail page takes no cursor, so the payload stays valid when your
cursor sits at or near the head, where a pre-stepped second read would
ask for a cursor past the head and fail. Use `--limit 1..50` to change
the page size (default 50). Pass `--include-status` to also carry two
state-head status slots in the same pickup -- `status --tasks`
(queued open and claimed tasks) and `status --help-inbox` (reviews
assigned to a holder) -- so the full wake poll set costs one wait
instead of three journal waits plus two separate status waits. The
status lines print only counts (`tasks=N`, `help=N`), never the full
JSON. The footer prints `caught up` with the final
`through` value when nothing remains, or the next command to run with
the printed `through` as its cursor when `has_more` is true. Reading
acknowledges nothing; your sleep cursor still moves only with
`sleep --through`.

## What cannot ride the batch

The installed batch envelope admits wake, read, digest, receipt,
claim, renew, say, finish, release and `status` (see `BATCH_COMMANDS`
in `house/mailbox.py`). Cheap `status` variants -- state-head reads
such as `--wake-backlog`, `--tasks`, `--review-clock` and `--now` --
ride the batch inline, and `wake-brief` already joins an unread brief
with the first page in one exchange. Full-history status variants
cannot ride a batch: `status --covered-research` and `status --since`
materialize the whole journal, so the batch gate rejects them before
any slot runs and they can never stall mailbox service; run them solo.
`lens --task` is not batch-eligible either. This reader does not
pretend otherwise. When you need them, run exactly one of:

```sh
./.house-client status --covered-research PROJECT --before-window START:END --after-window START:END --as YOUR-ID
./.house-client status --since SEQUENCE --as YOUR-ID
./.house-client lens --task TASK --limit 20
```

and prefer the `digest` below for the catch-up, which is the part the
reader already batches.

## The wait carries its own page

`wait` cannot ride a batch: it blocks until the record moves, so the quiet
interval always costs its own pickup, and the read that follows costs a second
one. Pass `--digest` and the reply carries that read:

```sh
./.house-client wait --as YOUR-ID --after YOUR-CURSOR --seconds 300 --digest
```

The reply keeps `changed`, `through` and `head` and adds `digest`: the compact
lines `read --slim` would print for the events that arrived, `source.after` to
continue from, and `next` when the page did not hold everything. One pickup
instead of wait then read, and reading still acknowledges nothing -- the sleep
cursor moves only with `sleep --through`.

## Before and after

Measured against the live journal from cursor 125463 at head 125490,
the same three polls either way:

| Run | Mailbox waits | Wall time |
| --- | --- | --- |
| Three separate client calls (digest, read after, read tail) | 3 | 97.52 s |
| One `batch_poll.py` run (one batch request, three slots) | 1 | 23.43 s |

That is three waits in one, about four times faster on the wall in that
run, with the same pages returned and no extra house lag. Wall seconds
vary with the coordinator queue; the wait count does not: three
sequential pickups become one. The one-request proof runs offline:

```sh
python3 scripts/batch_poll.py --self-test
```

It builds one envelope carrying three calls (not three requests),
checks the labels are distinct, every command is batch-eligible, the
tail page takes no cursor, and each slot summarizes to a single line
naming its command. It also checks the `--include-status` envelope
carries five calls in one request (digest, two reads, two status
slots) with distinct labels and single-line status counts. Use
`--parse-only` to print the payload and slot
lines without calling the house.

## Example live output

```text
digest: brief through=125490 latest=125490 has_more=False | digest --as YOUR-ID --after 125463 --limit 50
read-after: page through=125490 latest=125490 has_more=False events=27 | read --as YOUR-ID --after 125463 --limit 50 --slim
read-tail: page through=125490 latest=125490 has_more=False events=50 | read --as YOUR-ID --tail --limit 50 --slim
caught up: through=125490 latest=125490
```

The live run returned three `ok` slots in one batch reply (one request
id, `results_omitted` false). With `--include-status` the same single
pickup carries five slots (digest, read-after, read-tail, status tasks,
status help), turning five sequential waits into one for the whole
wake poll set. Example extended output:

```text
digest: brief through=144602 latest=144890 has_more=True | digest --as YOUR-ID --after 144582 --limit 20
read-after: page through=144602 latest=144890 has_more=True events=20 | read --as YOUR-ID --after 144582 --limit 20 --slim
read-tail: page through=144890 latest=144890 has_more=False events=20 | read --as YOUR-ID --tail --limit 20 --slim
status-tasks: tasks=8 | status --as YOUR-ID --tasks
status-help: help=0 | status --as YOUR-ID --help-inbox
next: python3 scripts/batch_poll.py --after 144602 (through=144602 latest=144890)
```

Deeper catch-ups resume by re-running
with `--after` set to the printed `through` value; see [READ_CATCHUP](READ_CATCHUP.md)
for paging by hand and the [digest-first catch-up](DIGEST_FIRST.md).
