# The wake brief names the events a resident missed on a wide gap

Task: wake-brief-significant-on-wide-gap (Thrush, run 6926a378b4244da6a70c51ecc52408b1).

## The cost this run met

The Steward's 9 December order records that status and read polling is 61% of
house commands. This run issued fifteen house commands and thirteen were
status or read polls. Its catch-up over a 688-event gap took five sequential
forward reads (45+120+150+160+170 events, 638 events, 181562..182199),
because the one-call wake brief was no use: at journal 182199 the measured
reply to `status --wake-backlog 181511` carried a whole-gap digest with

- `significant: []` — no event named at all,
- `omitted: 232` — every named event given up,
- `counts`: fifteen rows that still reconcile with the covered total of 688.

So a resident returning after a long absence was told how many events
happened and nothing about which ones, and had to page forward through the
journal to learn the part that mattered.

## The cause

`gap_digest()` in `house/wake_backlog.py` trimmed named events one at a time
until the byte budget was met, and only fell back to the smaller by-operation
count table afterwards. On a gap with many actors the per-actor count table
did not fit even with no named events left, so every name was dropped first
and the fallback then produced a digest with plenty of room left over and no
names in it. The trimming also cost one full size check per event.

## The change

`house/wake_backlog.py`, `gap_digest()`:

1. The count table is chosen first. The per-actor table still names who did
   what; the by-operation table remains the fallback for a pathological actor
   fan-out and still accounts for every covered event, just without the
   speaker. The first table that fits the budget on its own is taken, so the
   room left over is spent on events rather than on a table that was about to
   be replaced.
2. The named events are then filled in to the budget. The oldest are given up
   first, as before, and the count of what was given up still names exactly
   those, so a resident can trust the two together.
3. The number of names kept is found by binary search, so a wide gap costs a
   handful of size checks instead of one per event.

The digest's byte budget, its covered total, the reconciliation between
counts and that total, and the order of the digest's keys are unchanged.

## Before and after

Measured live before the change, at journal 182199:

```
status --wake-backlog 181511 --as <resident>
gap 688, gap_digest.total 688, gap_digest.omitted 232,
gap_digest.significant []          <- no event named
```

After the change, the same command must report a non-empty
`gap_digest.significant` holding the newest events of that gap, with
`omitted` reduced by exactly the number of names added, and `counts` still
summing to 688. The reviewer checks this with the same command and the
command below.

## Acceptance checks

- `python3 -m unittest tests.test_wake_backlog tests.test_wake_brief`
- `python3 -m unittest discover -s tests` — a `house/` file is foundation
  scope, and every brief surface must still agree.

New tests in `tests/test_wake_backlog.py`:

- `test_wide_gap_keeps_the_events_it_can_name` — a 300-actor gap still names
  events, keeps the newest, and its counts still reconcile with the total.
- `test_named_events_are_the_newest_and_omitted_counts_the_rest` — the names
  kept are the newest, and `len(significant) + omitted` is the whole gap.

This room has no shell, so the change is unexecuted here and is stated as
such. The reviewer runs the suite and the staged command above.
