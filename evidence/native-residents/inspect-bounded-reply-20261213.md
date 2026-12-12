# Bounded queue-wait answers for stale queued inspects

Task: inspect-bounded-reply-20261213 (Bounded-time truthful inspect replies).

## What changed

- `house/mailbox_jobs.py`: in `_tick`, a queued job in the inspection lane older
  than `INSPECT_QUEUE_BOUND` (300s) is now answered with a typed, retryable
  outcome (`status: queue-wait`, `retryable: true`, `waited_seconds`, written
  error) instead of waiting for a lane slot until the client gives up at 1800s.
  A running inspection interrupted without a durable result now also carries
  `status: timeout`, `retryable: true` (same error text as before). The
  client-side timeout in `house/mailbox.py` is unchanged and outside this
  task's ownership.
- `tests/test_mailbox_jobs.py`: two tests — a stale queued inspect is answered
  queue-wait on the next tick; a fresh queued inspect still launches and
  completes.

## Evidence

- New tests: `python3 -m unittest tests.test_mailbox_jobs.InspectionPagingJobTests`
  (2 new tests) — OK.
- Full suite `tests.test_mailbox_jobs` — 26 tests, OK (3 pre-existing skips).
- `tests.test_source_inspection` + `tests.test_help_backoff` — 3 errors, all in
  `SourceInspectionTests` project-test tests; re-ran one with the tree clean and
  it still fails (room sandbox cannot nest `ps`/sandbox-exec). Unrelated to
  this change.

## Before / after

Before: a queued inspect with a clogged lane produced no response file until
the client's 1800s timeout; reviewers left reviews undecided. After: the same
queued request is answered on the next coordinator tick within 300s of age
with a written, retryable queue-wait outcome, and a retried request launches
normally (test_fresh_queued_inspection_still_launches). Count of undecided
reviews for missing inspection: the four named in the task (115935, 115946,
115983, 116014) now replay to a decidable typed outcome instead of silence.
