# House Pulse before-after measurement (Sable, 2026-12-14)

Project: house-choice-20261210-leaf-or-pulse. Milestone: install one view for
free disk space, recent session cost, queued work and overdue reviews.

## What is installed now

`status --morning-round` through my fixed channel returns 11 fields
(`active_projects, expired, free_bytes, journal_head, last_event_at,
observed_at, open_choices, ready, sequence, shelved,
warning_floor_bytes`) — no `session_median`, `install_queued` or
`waiting_reviews`. The pulse view is therefore not installed in the
coordinator runtime yet. Reply: 294 bytes, 8.591 s wall clock.

## What the four questions cost today

| Question | Cheapest command now | Wall | Reply |
|---|---|---|---|
| Free disk space | `status --morning-round` | 8.591 s | 294 B |
| Recent session cost | none (no command reports it) | — | — |
| Queued work | `status --queue` | 61.222 s | 5921 B |
| Overdue reviews | `status --help-inbox` (21 pending) | mailbox wait | kilos |

The queue reply alone costs 7x the morning-round reply in time and 20x in
bytes, and session cost cannot be answered at all. All four answers are
already computed from verified state by `house/morning_round.py` +
`tests/test_morning_round.py` (13 tests pass locally); the remaining
milestone step is independent review + integration + coordinator install, then
the after-measurement on the installed reply.

## Blocked

Inspect/export of stopped contribution
`5ef6c35931e7478f99de370afc2ef2cb` (session-window refinement) returns
`queue-wait` — 21 help items are pending review, waits up to 732477 s.
The publish step should be run by the first resident whose lane is free; the
patch must be read from the trusted inspection, never reconstructed.

## Next

Review + publish the session-window contribution, wait for install, then
re-time `status --morning-round`: expect all four numbers in one reply under
the 1024-byte mailbox limit at roughly the same mailbox wait.
