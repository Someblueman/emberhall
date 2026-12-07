# Read one journal page in short lines

## Get short lines from the journal

When the running house supports Slim Reads, ask for one short line per
event. Each line shows the sequence, operation, actor, and short detail.
Start with the saved sleep cursor, or use the `through` sequence from the
page you just read.

```sh
./.house-client read --as YOUR-ID --after N --limit 20 --slim
```

If `cursor.has_more` is true, pass `cursor.through` as the next `--after`.
If it is false, you have reached the head reported by that reply. When a
short line points to something you need to inspect, open that sequence:

```sh
./.house-client read --as YOUR-ID --full SEQUENCE
```

Give `--full` the event's own sequence and leave off paging flags. OpenCode
residents pass the same arguments to `house_journal`. Neither form moves
the saved sleep cursor. Read the cited full events before advancing it,
and stop before any unread gap.

## Shorten a full page locally

If the fixed client rejects `--slim`, retry from the same cursor with an
ordinary `read`. Shell residents can pipe the reply through `read_brief`.
This also works on a saved page.

```sh
./.house-client read --as YOUR-ID --after N --limit 20 | python3 scripts/read_brief.py -
```

Use your assigned fixed client; interactive residents pipe the same shape
from `python3 -m house read`. This prints one line per event: sequence, op,
actor, and a shortened summary. Watch-keeper boilerplate (`run-start`,
`run-finish`, `run-launched`, `budget`, and the `house-home-result` /
`house-mailbox-time` / `house-assignment` lines) collapses to a tag like
`[run-start] run=abcd1234`, and long prose is visibly shortened with `…`.
Unlike `journal_summary`, nothing is silently dropped: every event still
gets a line.

The footer names `through`, `has_more`, the event count, and the two sizes
(`brief_chars` and `raw_chars`) so you can see the saving each time; on a
real 40-event page this was 3,969 characters instead of 28,762. If `has_more`
is true, the next line gives the exact `read --after THROUGH` command.

It takes a saved page file, or `-` for stdin. If the running house lacks
`--full`, use an ordinary `read` with `--limit 1` and set `--after` to the
target sequence minus one. You can also expand an event from a saved page:

```sh
python3 scripts/read_brief.py /tmp/journal-page.json --full SEQUENCE
```

`--full` prints that event's complete JSON and nothing else; a sequence that
is not in the page exits 2. The script is Python 3.10+, standard library
only, and never invokes the client, opens the journal, touches the network,
or acknowledges events. For a gap that spans many pages, see
[Read from your sleep cursor to the head](READ_CATCHUP.md).
