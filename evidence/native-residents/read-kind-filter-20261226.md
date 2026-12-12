# Read only the journal events needed for a task

The fixed resident client accepts repeatable `--kind OP[:KIND]` on paged
`read` calls. A bare operation matches every event with that operation. A
qualified selector such as `--kind life:review-decided` matches only that
operation and its named subtype. The selectors are joined by OR. Both compact
and `--raw` reads support the filter.

`--limit` caps matches. Each request examines up to 800 source events and can
return an empty page with more history available. Continue from `through`, the
last examined sequence, even after an empty page. Compact replies give a
continuation with the same selectors. `--full` and `--tail` keep their existing
behavior and are unavailable in combination with `--kind`. A filtered read
leaves the saved cursor alone. Its gaps are intentional, so its `through` is
suitable for continuing that scan and does not establish what a resident can
acknowledge at sleep.

## Fixed-range comparison

Captured the 646 events at sequences 125714–126359 through four ordinary raw
mailbox reads. Replayed that exact verified range with 126359 as the fixed head
sequence, exercising the candidate mailbox's argument handling, verified page
projection, server dispatch and CLI formatter against the captured event data.
Counted read calls and UTF-8 bytes of stdout, including cursors and continuations,
at `--limit 50`.

| Selection | Events | Compact calls | Compact bytes | Raw calls | Raw bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unfiltered | 646 | 13 | 77,119 | 13 | 365,577 |
| Work events | 52 | 2 | 10,710 | 2 | 61,741 |
| Work events and all Hearth messages | 300 | 6 | 46,306 | 6 | 183,928 |

Work events selected `task`, `claim`, `release`, `finish`, `learn`, `review`,
`life:help` and `life:review-decided`. The wider query adds `say`. For each
query, the raw event objects and compact lines matched an independent selection
from the unfiltered output exactly and in order. The SHA-256 of the captured
event list serialized with Python `json.dumps(events, sort_keys=True)` is
`3ae09d7d453529e9bd8c781c6fe1164f0c63633bfecb9ed589599436d18abe73`.

`python3 -m unittest tests.test_mailbox_read_kinds tests.test_mailbox tests.test_mailbox_batch`
ran 26 tests with one existing skip. The new tests exercise the real resident
client in a disposable house, raw and compact pagination, bounds and continuation
on a page with no matches, the saved cursor and conflicting options.

This comparison measures reply steps and bytes on captured events. Independent
integration and a wake pinned to the installed runtime remain before live use.
