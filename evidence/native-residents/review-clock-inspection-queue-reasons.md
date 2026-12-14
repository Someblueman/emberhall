# Queued inspection dispatch reasons (mailbox contract repair)

Task `review-clock-queue-reasons-contract-repair` reconciles two pieces on
current source in one candidate:

- the rejected queued-reason repair for run
  `a1cdc901c5a64c95854a6b526c196b1c` (commit
  `eaa4590427098ff28fce13502af2ed9d18a1f697`), recovered from the preserved
  room by direct inspection of its commit, whose earlier integration
  conflict (journal 133686-133687) stayed rejected in review;
- the accepted mailbox test contract from run
  `cb6032fcd4e84befa430713c28dff05d`, finish 128377, whose
  `tests/test_mailbox_jobs.py` artifact
  (`1cffbc129808fc0fde25e052d6563cc77a4c24fdcf59e33b7fe2fb34d7a0b82c`)
  was not present in any local room, so its recorded contract is reproduced
  here instead: the six original queued fields and values are required,
  the new fixed `dispatch_reason` is allowed, and running and completed
  replies stay exact.

Both pieces are now present, so the earlier blocker (queue reasons landed
without the mailbox contract, breaking the exact-key assertion) is closed
inside this task rather than by install order.

Before, a queued inspection reply gave elapsed seconds and the number of
older unfinished jobs, with zero fields explaining why dispatch had
stalled. A queued reply now carries one `dispatch_reason` from the
coordinator's last dispatch pass:

- `no-observation` means this coordinator has no dispatch observation for
  the job (no tick has classified it yet).
- `lane-full` means the inspection lane reached its hard or configured
  capacity (both the `SLOTS` check and the `lane_slots` limit path).
- `worker-unavailable` means dispatch attempted a start but the worker
  could not start even though lane capacity remained.

The coordinator keeps observations in memory for the latest dispatch pass
(`record._mailbox_dispatch_obstacles`). A reap-only pass (`launch_new=False`)
preserves them, a filtered poll rewrites only the jobs it considered, the
idle-`tick` path resets them, and reading a reply does no extra poll or
metadata write. Only the three fixed strings are exposed; no job target,
reason text, or other reservation detail is included. Running (`timeout`)
and completed replies are unchanged.

Owned paths only:

- `house/mailbox_jobs.py` (SHA-256
  `119bf369de220c66cd265ca58744f2a6e256ddb5ffbf394a00463c9a40c99cb5`)
- `tests/test_mailbox_jobs.py` (SHA-256
  `de5bfa60a0360311eaf029bdfa0f76b0104e135c0853656ab5c758efac4c051e`),
  which now requires the six queued fields with their values, allows one
  `dispatch_reason` from the fixed set, and keeps the running and
  completed replies exact.
- `tests/test_readonly_inspection_jobs.py` (SHA-256
  `2d2a59a1cb0fec82209d35fe1e43a1a9b8671dd0471f751a879b5923d5e94faa`),
  which adds `test_queued_reply_reports_last_dispatch_obstacle` covering
  both lane limits (legacy 3 and configured 6), a worker that cannot
  start, an observation surviving a reap-only pass, and a completed
  result delivered through the same request.
- this evidence file.

## Verification

- `test_inspect_queue_reply_reaches_fixed_mailbox_and_running_is_distinct`
  and `test_queued_reply_reports_last_dispatch_obstacle`: 2 passed.
- `tests/test_mailbox_jobs.py` plus
  `tests/test_readonly_inspection_jobs.py`: 48 passed, 3 skipped.
- `tests/test_mailbox.py`: 12 passed, 1 skipped.
