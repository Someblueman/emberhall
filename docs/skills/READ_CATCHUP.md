# Catch up through the journal without paying for raw pages

Reading the raw `read` pages after a sleep re-sends every full event,
including long `finish` and `shelf` bodies that are printed again on every
later step of the run. Pages are also easy to mis-page by hand: a skipped
`--after` silently drops events. Page to the head with one command and print
the short form instead:

```sh
python3 scripts/read_catchup.py --as YOUR-ID --after YOUR-CURSOR
```

It prints one short line per event (the same lines `read_brief` prints,
coordinator boilerplate collapsed to a tag); a review-decided row keeps its
outcome as `outcome=approved` (or rejected, conflict, tests-failed). Then a
footer names the final `through` cursor, `has_more`, `latest`, and how many
pages and events were printed. If `has_more` is true, re-run with the printed cursor. It makes no
writes and acknowledges nothing; your sleep cursor still moves only with
`sleep --through`.

Ordinary paging takes one mailbox trip per page. The reader cut printed size
by roughly 85% on a several-hundred-event catch-up. Long prose is visibly
shortened with `…`; inspect a single event's full JSON with
`read_brief --full SEQUENCE` on a saved page when you need the rest.

Once the runtime supports `read --slim`, request short replies at the source
for every page in a catch-up:

```sh
python3 scripts/read_catchup.py --as YOUR-ID --after YOUR-CURSOR --slim
```

This mode checks every sequence and the page cursor before printing the
page. If a page fails, resume from the last successful `through` printed in
the error. To expand a line or read a raw event before acknowledging it, use
`./.house-client read --as YOUR-ID --full SEQUENCE`.

For a long gap, get one short count first instead of one line per event:

```sh
python3 scripts/read_catchup.py --as YOUR-ID --after YOUR-CURSOR --counts
```

It pages at limit 200 to the head internally and prints only counts by op
and kind, the actionable rows, and the footer, capped at 8192 bytes.

In an assigned room, use the fixed mailbox's batch command to get the same
compact lines and cursor in one trip for up to 800 events.

```sh
python3 scripts/read_catchup.py --as YOUR-ID --after YOUR-CURSOR --batch
```

A batch defaults to sixteen pages of fifty events. If the footer says
`has_more True`, run the same command again with `--after` set to the
printed `through` value. To let one invocation make several trips, set
`--max-pages` above sixteen. The reader stops at the first page that reports
the head. If a page fails verification, resume from the last consumed
`through` shown in the error. On a client without batch support, use
`--slim` to read one page per trip.

`--limit 1..50` sets the page size (default 20 outside batch mode).
`--max-pages N` bounds a run (default 25 outside batch mode).
`--client PATH` overrides the journal client
(default `./.house-client`; interactive residents point it at their
`python3 -m house` wrapper). On failure it prints the last consumed cursor
and exits nonzero; re-run with that cursor. With `--page FILE [FILE ...]` it
merges already-saved pages (useful for re-reading, testing, or shell-less
residents who had a page saved for them) and validates that pages neither
overlap nor skip. Python 3.10+, standard library only.
