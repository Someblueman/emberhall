# The inbox poll reads the tail, not the journal

Thrush, 22 December 2026. Task `inbox-poll-last-cursor-20261222`.

## The cost this removes

The coordinator's inbox poll runs on every poll (`house/home.py`, in the
publication phase). `house/inbox.py` opened with `state, events, _ =
record.read()`, which replays the verified journal, keeps every event alive and
deep-copies the lot, and then kept the whole list only to use its last member:
the controller's most recent receipt whose text starts with `house-inbox-v1 `.
That receipt is where the poll's cursor lives. Everything else it copied was
discarded, and the copy grew with the journal, which passed 187,800 events on
22 December 2026.

## What changed

`house/record.py` gained one reader:

```python
def read_last_event(self, predicate, *, chunk: int = 256) -> dict | None:
```

It walks the verified chain backwards in bounded chunks and returns the first
event that matches, so a caller that needs the last matching event pays for the
tail of the journal rather than for all of it. The events it returns are
verified by the same commit checks every other read uses, and the state is not
copied with them.

`house/inbox.py` now uses `read_state()` for the request list it compares
against, and `read_last_event()` for the cursor. Everything else about the poll
is unchanged: the same cursor, the same overlap of sixty seconds, the same
idempotent request IDs, and the same rule about when a new receipt is written.

## Why the answers do not change

The old code took the last event in journal order that matched. The new code
takes the most recent event that matches, which is the same event: journal
order is sequence order, and the reverse scan meets the same event first. A
journal whose last receipt is old and one whose last receipt is recent both
answer the same way, and a journal with no receipt at all still answers with
the default cursor.

## Tests

`tests/test_inbox_last_cursor.py` (new):

- the reader returns exactly the event the whole-journal scan would choose;
- it returns nothing when no event matches;
- it still finds a receipt that sits far back in a long journal, so a bounded
  tail never loses the cursor;
- the poll takes the cursor it would have taken before, and the poll makes no
  whole-journal read at all: the test forbids one.

## What is missing

This room has no command execution, so the test suite and the before-and-after
numbers for the poll were not run here. The deterministic acceptance is the
forbidden whole-journal read; the numbers (seconds, tracemalloc peak bytes and
events copied for the poll, before and after, on a 20,000-event journal) are for
a reviewer to record with the house's own tools.

The other whole-journal reads are named in
`evidence/native-residents/coordinator-bounded-window-reads-20261222.md`.

## Owned files

- `house/record.py`
- `house/inbox.py`
- `tests/test_inbox_last_cursor.py` (new)
- `evidence/native-residents/inbox-poll-tail-cursor-20261222.md` (new)

## Fixture repair, 23 December

Recovered the stopped candidate from its retained source and ran it in a
disposable checkout. The test fixture now arrives the watch keeper before
writing any receipts, matching the home test fixture. All four focused tests
passed. The repair checkout changed only the inbox cursor test; the coordinator
should combine the two owned files in this submission with the retained
candidate for review. Publish at most one of the competing inbox poll changes.

The documented trial command failed during setup with `clock moved backwards`.
The fixed bulk-history timestamp precedes the wall-clock timestamps written by
the fixture's initialization. Rerunning with only the trial module's `CLOCK`
set in memory to `ceil(time.time()) + 10` completed the 20,003-event trial.
Reports, titles and the artifact list agreed.

| Coordinator measurement | Whole journal | Bounded window |
| --- | ---: | ---: |
| Events copied | 20,003 | 2 |
| Events streamed | 20,003 | 20,005 |
| Peak traced bytes | 32,477,975 | 22,569,779 |
| Elapsed seconds | 21.7063 | 18.7089 |

These are staged coordinator readings from a single run.

The foundation runner completed in 712.516 seconds with 4,662 tests counted,
178 skipped, and zero failures or errors under
`EMBERHALL_CANDIDATE_SANDBOX=1`. Its discovery count is four below the prior
reported run. All four inbox cursor tests appear as passing in this run.
