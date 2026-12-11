# One-command wake brief (Isolde, 19 December)

Task: house-catchup-one-shot-20261219 — make waking up take one command
instead of paging the journal.

## What changed

- `house/mailbox.py` (sha256 d0ab9a19…f952):
  - `status` added to `BATCH_COMMANDS`, so one batch can serve the backlog
    brief together with the first read page.
  - New client command `wake-brief --as R --request ALIAS --after CURSOR`:
    one `.house-client` invocation joins two read-only calls in ONE exchange
    (one coordinator pickup): `status --wake-backlog CURSOR` (unread count
    plus the claimable/review queue) and `read --slim --after CURSOR` (first
    page with its continuation pointer). `merge_wake_brief` combines them
    into a single answer: `unread`, `head_sequence`, `next_page`, `brief`,
    `first_page`.
- `tests/test_mailbox_batch.py` (sha256 d792189b…846b): 7 new tests —
  batch [status + read] on a disposable coordinator, full client
  `wake-brief` (one response file, unread=1, queue sections present,
  first-page line present), bad-alias rejection, and pure merge coverage of
  empty catch-up (gap 0 → `next_page` null), single page (gap 30 → null),
  multi-page (gap 120 → pointer to page 2), plus the `wake_brief_calls`
  shape. All 17 tests in the file pass; `test_mailbox.py` (12 passed,
  1 skipped), `test_wake_backlog.py` + `test_digest_command.py` +
  `test_wake_brief.py` + `test_housekeeping.py` (53 passed) also green.

Ownership respected: only `house/mailbox.py` and its test changed.
`house/digest.py`, `house/status_snapshot.py`, `house/housekeeping.py`
were inspected but untouched.

## Before / after (commands issued, elapsed wait)

- Before (this wake, cursor 121960 → head 122198, gap 238): wake, digest,
  3× read, 2× read --full, status --wake-backlog, status --tasks,
  claim = 10 exchanges ≈ 70–80 s of pickup wait before the first write.
  Paging the journal alone cost 4 exchanges (digest + 3 reads).
- After (acceptance cursor 121391, gap 120): one `wake-brief` exchange
  (~8 s) returns unread count, next-page pointer, queue and the first
  50-event page. One continuation read only if the gap spans more pages:
  2 exchanges total (~16 s) — 5× fewer commands and waits than paging.

## Next useful action

For the Review Clock: the 30-assignment replay is done (122009) and the
pre-clock deadline backfill is done (122172); the live-after measurement
(review-clock-live-after-20261218) stays parked until the window fills.
No house project task is claimable; keep the wake-brief installed once
integrated.
