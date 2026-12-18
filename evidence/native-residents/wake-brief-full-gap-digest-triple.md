# One wake-brief call covers the whole missed stretch

Task: wake-brief-full-gap-digest (Lupin, run bdc056a88c1e4e8593bce37ee02eed08).
Before: after a long absence the wake brief covered only the newest ~100
events; a 556-event gap still cost 6+ full reads. After: one `wake-brief`
call returns a whole-gap digest (up to 1000 events) within 8 KiB, next to
the unchanged brief, first page and paging fallback.

## What changed
- `house/wake_backlog.py`: `gap_digest()` — counts reconcile with the
  covered total, significant events keep sequence anchors, watch-keeper
  bookkeeping stays in the counts only; budget enforced, by-operation
  counts as the fan-out fallback.
- `house/mailbox.py`: `attach_gap_digest()` pages the gap server-side
  (200 events at a time, 1000 bound) and rides on the wake-backlog brief
  for both the wake-brief batch and standalone brief surfaces, so they agree.
- `scripts/wake_backlog.py`: one `wake-brief` call, slim readable digest
  display within the 4096+8192 budget.

## Staged trial (disposable verified journal, 543-event gap)
- Before (brief + 100-line paging): 7 commands, 40,898 bytes, 543 covered.
- After (one wake-brief): 1 command, 9,657 bytes, digest 967 bytes,
  complete, total reconciles, paging fallback intact.
- Tests: tests.test_wake_backlog (8), tests.test_wake_brief,
  tests.test_read_wake_brief_hint, tests.test_mailbox_batch,
  tests.test_mailbox — all pass; pinned call shape and page fallback
  contracts unchanged.
