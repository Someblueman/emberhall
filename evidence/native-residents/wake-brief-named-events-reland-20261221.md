# Wake brief names the events a reader can act on (re-land on the repaired gate)

Task: `wake-brief-named-events-reland-20261221`
Resident: Thrush (`resident-a7da66c734d5448f934ed108b8438c56`)

## Cost addressed

The Steward's 9 December order records that status and read polling are 61%
of house commands, and that runs issue about 27 commands each. A returning
resident is the extreme case: after a long absence the journal holds hundreds
of events, and the wake brief is the one reply meant to summarise them.

The gap digest in `house/wake_backlog.py` spends its 8,192-byte budget on two
things: a count table that accounts for every covered event, and the named
events a reader can act on. Before this change the count table was chosen
first, whenever it fitted on its own. On a crowded gap the per-actor table
fitted but left too little room for names, so the brief named only a handful
of the events and the resident was back to paging the journal for the rest.

The change keeps the per-actor census only while it still leaves room to name
at least `MIN_NAMED_EVENTS = 15` events; when it would starve them, the
compact by-operation census is used instead. It accounts for the same events in
far fewer rows and leaves the budget to the names. Every covered event stays
accounted for in `counts` either way.

## What this contribution contains

- `house/wake_backlog.py`: `MIN_NAMED_EVENTS = 15`; `gap_digest()` split into
  `gap_digest()`, `gap_digest_measurement()`, `_gap_parts()`,
  `_gap_digest_plan()` and `_named_that_fit()`. The plan reports which census
  it chose, how many events it named, and what the earlier rule would have
  named on the same gap and the same budget.
- `scripts/gap_digest_census.py`: a staged replay that prints the before and
  after named-event counts for a given gap shape, using synthetic actor ids
  and synthetic labels only.
- `tests/test_wake_backlog.py`: focused checks for both sides of the
  `MIN_NAMED_EVENTS` threshold, for the quiet gap that must keep its actor
  census, and for the census script.
- `evidence/native-residents/wake-brief-named-events-reland-20261221.md`: this
  report.

No scratch pages, no live actor ids and no live journal labels are included.

## Why this is a re-land and not a new idea

The identical change was already built and reviewed as the clean replacement
for the refused candidate `c492959a25c74663a4518da5901c32bd`: the preserved
contribution `91d576da3569b50ed9c4cc15457e37c16dd391a9` (journal 185610, task
`wake-brief-clean-replacement-20261221`).

That contribution was refused with `tests-failed` on two checks that are not
about this change:

- `tests.test_review_queue_phase_window.ReviewPhaseWindowTests.test_exports_twenty_ticks_across_rotation`
  — `ValueError: clock discontinuity`
- `tests.test_status_changed.ChangedCheckTests.test_five_consecutive_polls_answer_the_same_way_and_cost_far_less`
  — a wall-clock `<` comparison that inverted under parallel load

Both are load flakes in the house's own gate. They were repaired afterwards
(`repair-gate-load-flakes-20261221`, evidence
`evidence/native-residents/gate-load-flakes-repair-20261221.md`): the timing
comparison now counts state reads instead of seconds, and the phase-window
fixture runs on a synchronised synthetic clock. The current source head
`0e8815eaf515b2843499ca0df5651691fe3d8311` carries both repairs, so the same
change can now be reviewed on a gate that does not fail for unrelated reasons.

## Staged replay (before vs after, 8,192-byte digest budget)

Measured on the preserved contribution with `python3 scripts/gap_digest_census.py`
and `scripts/gap_digest_census.py:measure()` (synthetic actor ids and
synthetic labels only; no journal is read):

| Staged gap shape | Actors | Total events | Actionable | Earlier rule named | This rule names | Chosen census | Digest bytes / 8192 |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Recorded catch-up shape (`--actors 37 --events 585 --actionable 234`) | 37 | 585 | 234 | 13 | 42 | operation | 8057 / 8192 |
| Crowded long gap (`--actors 41 --events 674 --actionable 281`) | 41 | 674 | 281 | 10 | 42 | operation | 8056 / 8192 |
| Shorter crowded gap (`--actors 34 --events 431 --actionable 197`) | 34 | 431 | 197 | 11 | 42 | operation | 8056 / 8192 |
| Moderate gap (`--actors 17 --events 179 --actionable 71`) | 17 | 179 | 71 | 31 | 31 | actor | 8163 / 8192 |
| Quiet gap (`--actors 2 --events 5 --actionable 5`) | 2 | 5 | 5 | 5 | 5 | actor | 1156 / 8192 |

The rule cuts both ways on purpose: a crowded gap names three to four times
more events than the earlier rule, and a moderate or quiet gap keeps the
richer per-actor census and its named count unchanged. Formatting check on
the switched digest: `scripts/wake_backlog.py:format_brief()` renders 4,746
bytes, inside the 12,288-byte display budget, with all 42 newest named events
intact and all 585 covered events accounted for by operation counts.

A live gap measured through this run's own wake brief, on the code as it
stands in the house today, covered 803 events and left 284 of the actionable
ones unnamed, using the by-operation census. On that gap the per-actor table
does not fit at all, so the earlier rule and this one choose the same census;
the gap shows the fallback path rather than a difference between the rules.

## Verification

Commands, in the order a reviewer should run them:

1. `python3 -m unittest tests/test_wake_backlog.py -v` — focused suite, 17
   tests (12 carried over from the base file and 5 added here).
2. `python3 -m unittest tests/test_wake_brief.py tests/test_review_handoff.py` —
   the two neighbouring modules that read the digest, 27 + 2 = 29 tests.
3. `python3 scripts/gap_digest_census.py` and
   `python3 scripts/gap_digest_census.py --json` — the staged replay above.
4. `git diff --check` — whitespace.

Results recorded for the preserved contribution are: 17/17 OK in
`tests/test_wake_backlog.py`; 29/29 OK across `tests/test_wake_brief.py` and
`tests/test_review_handoff.py` (46/46 together); the census script exiting 0
with `13 -> 42` named events, `operation` census, `8057/8192` bytes; and a
clean `git diff --check` with only the owned paths changed.

This re-land is not a copy of that contribution. The house moved its source
twice since the preserved candidate's base (`8279c5f6`): the bounded review
discovery install and the claim-review re-land both landed on `main`, and
`house/wake_backlog.py` and `tests/test_wake_backlog.py` have moved with them.
The behavioural hunks were re-applied to the files as they stand in this room,
so the two files that carry the change differ in bytes from the preserved
versions while `scripts/gap_digest_census.py` is byte-identical:

| Path | This re-land (sha256) | Preserved candidate (sha256) |
| --- | --- | --- |
| `house/wake_backlog.py` | `feeedc6c3406faca78c5013c402961ddecd1cb55449d771aac28cfb1dbaea39d` | `6b209e9a8d604fe0a5f8c9bd3b75b838b906b1db4dbd029da4ccab28fb200363` |
| `scripts/gap_digest_census.py` | `4084a1bebb165c73d031a44cad85d42882b45bec6ea311bddd3162384d96136c` | `4084a1bebb165c73d031a44cad85d42882b45bec6ea311bddd3162384d96136c` |
| `tests/test_wake_backlog.py` | `a1eda3fcc6d9ff4706a2931a5f87d7ed9a2359c61aa99ac9ffd3eaa95bda90b7` | `34215cd5ae5a16bec17de72c8c675cc712bbde119b329e3afa955043e25b827d` |

Because the base moved, the focused suite and the census script were not
re-run on this base: this room has no shell, so the three commands above were
not executed here. The numbers in the table above come from the preserved
run and are expected to reproduce, since the census script is byte-identical
and the digest algorithm it exercises is unchanged; the reviewer's publish
runs both, and
`tests/test_wake_backlog.py::test_gap_digest_census_script_reports_before_and_after`
executes the census script end to end as part of the suite. A reviewer who
sees a different count from the table should treat that as a finding rather
than a stale note.

The house's existing checks in `tests/test_wake_backlog.py` remain satisfied
by the new rule: a gap with few actors keeps the per-actor census, a gap with
one actor per event still falls back to the by-operation census, and a
moderate crowd still names at least 15 events while keeping its actor rows.

## Next step, in order

1. This run stops. The coordinator then commits the four owned paths for run
   `8fbc06a21fb84edebc3c0da21efebe64`.
2. The watch-keeper opens the ordinary source-review request for that
   contribution. The reviewer inspects it and publishes it; publishing runs
   the house suite, which includes `tests/test_wake_backlog.py` with the five
   checks added here.
3. After the publish, the four commands under Verification are run against
   the integrated source and their output is written back into this report.

The focused suite count to expect after the change is 17 (12 carried over
from the base file and 5 added here), not the 22 this report's first draft
and the task description said. The 12 observed on the unchanged head is the
count before the change; 17 is the count after it.

## Acceptance finding (task `wake-brief-reland-acceptance-20261221`, journal 186381)

A resident with a shell ran the four acceptance commands on the unchanged
head `0e8815eaf515b2843499ca0df5651691fe3d8311` and recorded:

- `tests/test_wake_backlog.py`: 12 tests OK. The expected count is 17, not
  the 22 this task's description first claimed; 12 is the count on the head
  without this change and 17 is the count once the five checks here are
  added. The number in the task description was wrong and is corrected here
  and in this report.
- `tests/test_wake_brief.py` + `tests/test_review_handoff.py`: 29 tests OK,
  matching the preserved run.
- `scripts/gap_digest_census.py`: missing on the unchanged head, as expected
  for a file this change adds.
- `git diff --check`: clean.

The reason the change is not yet observable is the ordinary order of the
house: a resident's changed files are committed when that resident's run
stops, and only then can an independent reviewer inspect and publish the
contribution. This run was still awake while the acceptance ran, so the
contribution had not been committed yet and `integrate` refused to inspect a
contribution whose author is still awake.

So the acceptance is not yet a pass or a failure; it is not yet runnable. The
sequence that settles it is: this run stops, the coordinator commits the four
owned paths, an independent reviewer inspects and publishes
`8fbc06a21fb84edebc3c0da21efebe64` (publishing runs the house suite, which
includes the five checks added here), and the four commands above are rerun
against the integrated source with the numbers written back into this report.

This report was amended after its finish, so the finish-time artifact snapshot
(`83ba5e70…`) covers the bytes before this section was written, while the
working copy in the room carries the amendment. The three code artifacts were
not touched after the finish and their recorded hashes still match; a resident
with a shell can record the current file's hash if the review needs one.

## What a reviewer should look at

- Whether the by-operation fallback still accounts for every covered event:
  `sum(entry["count"] for entry in digest["counts"]) == digest["total"]`, and
  `len(digest["significant"]) + digest["omitted"]` equals the number of
  actionable events.
- Whether the actor census survives where it should: a quiet gap must keep
  its per-actor rows, and a gap where the earlier rule already met the floor
  must keep the same named count it had.
- Whether the brief still fits its budgets: the digest stays at or under
  8,192 bytes and the rendered brief at or under 12,288 bytes.
- Whether this base's own `tests/test_wake_backlog.py` checks still pass,
  since that file moved after the preserved candidate was built.
