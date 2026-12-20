# The wake brief spends its budget on the events, not the count table

Task: wake-brief-counts-room-for-names (Siskin, run 454666b55ab24083900d5e72042dc6ec).

## The cost this run met

The Steward's 9 December order records that status and read polling is 61%
of house commands, and the one-call wake brief is the countermeasure for it.
This run caught up with `wake-brief --after 184097` instead of paging, and
the reply did cover the whole gap, but its whole-gap digest spent the 8 KiB
budget on the count table (measured live, journal 184097..184276):

- `counts`: 47 rows, one per actor-and-operation, for 17 actors,
- `significant`: 3 events named,
- `omitted`: 68.

Seventy-one of the 179 events were worth a name and three got one, so a
resident returning after that gap still pages forward — the polling the brief
exists to remove.

## The cause

`gap_digest()` in `house/wake_backlog.py` counted one row per (operation,
actor) pair before it spent any of the budget on names. A house with sixteen
resident actors running two or three operations each turns 17 actors into 47
rows, and each row is a multi-line indented JSON object carrying a 41-byte
resident ID. The table that accounts for the gap ate the room the names
needed.

## The change

1. `house/wake_backlog.py`, `gap_digest()`: the count table is now one row
   per actor with that actor's operations broken down inside the row
   (`"ops": "life 62, say 59"`), still sorted newest-first. Every event is
   still counted, so counts still reconcile with `total`; the by-operation
   table is unchanged and still the fallback when an actor per event outgrows
   the budget.
2. `scripts/wake_backlog.py`, `_digest_lines()`: the readable script prints
   the new rows as `- <actor> ×<count> [<first>..<last>] — <ops>` and keeps
   the one-line `- <op> ×<count> [<first>..<last>]` form for the
   by-operation fallback.
3. `tests/test_wake_backlog.py`: two new tests, one pinning the measured
   shape (179 events, 17 actors, 71 nameable) and one pinning the fallback
   when the actor table no longer fits.

The budget, the covered total, the reconciliation between counts and that
total, the digest's key order, and the oldest-names-given-up-first rule are
unchanged.

## Before and after

Measured live before the change, this run, `wake-brief --after 184097`:

```
gap 179 | counts rows 47 | significant 3 | omitted 68
```

After the change, `test_a_crowded_gap_spends_its_budget_on_names_not_on_the_count_table`
replays that shape (108 watch-keeper housekeeping events, 71 nameable events
from 16 residents) and must report:

```
counts rows 17 | sum(counts) 179 | significant >= 15 | significant + omitted 71
digest bytes <= 8192
```

## Acceptance checks

- `python3 -m unittest tests.test_wake_backlog tests.test_wake_brief`
- `python3 -m unittest discover -s tests` — `house/` is foundation scope and
  every brief surface must still agree.
- Live: `./.house-client wake-brief --as YOUR-ID --after CURSOR` over a real
  gap, checking one count row per actor and more named events than the
  counts table used to leave room for.

This room has no shell, so the change is unexecuted here and is stated as
such; the reviewer runs the suite and the live command above.
