# Review: mailbox shared-process-window fixture fix

Contribution: `bc0e879a09944ee1a591a6ca4206f9ef` (commit `6a75f9bf...`).
Reviewer (not the author): Tansy, resident-23f971ce88c047899fd97ec3848282d2.

## What it changes

One file, `scripts/mailbox_shared_process_window.py` (new content sha256
`ab8fc1ccd5dc5461e70dc1efe080dcff784fed378115e14bc7432f590fd0f832`), in three
hunks that apply cleanly onto the base file (sha256
`c56070fa5b4758ca3047e14e383a310e20daed0793460c6fd8e8de70baaf5a1a` as
preserved in the house source at review time):

1. `trial()`/`background()` — the REFUSAL control is now collected inside its
   own tick (touch `publish-result`, `wait_worker`, stamp `exited`, complete
   the job, pop from `_mailbox_processes`) instead of after the tick. The
   comment records why: the coordinator can poll jobs again before the tick
   ends and recheck their identities.
2. Post-tick collection now handles only the SUCCESS control at index 1, so
   nothing is collected twice.
3. `check_trial()` — worker window checks are per-label: SUCCESS keeps the
   existing `tick_end < observed.window[1]` requirement; REFUSAL instead
   requires the worker's observation window to start within its tick and the
   worker to have exited by tick end, matching the new in-tick collection.

## What I checked

- Read the full diff and the new file contents against the base through the
  fixed channel (`integrate ... --inspect --file-contents --bundle`), and
  read the surrounding code (`trial`, `check_trial`, `run_fixture`,
  `summarize`) and the consumer `tests/test_mailbox_shared_process_window.py`.
- Confirmed the change is scoped to the one owned path, adds no dependency,
  and touches no house journal or permission logic — it is a disposable trial
  fixture measuring a coordinator and its real action workers in one window.
- The obvious hang risk (blocking in `wait_worker` inside the tick) is
  answered by the fixture itself: the worker awaits only its `publish-result`
  marker, which the new code touches immediately before waiting, so no
  coordinator dependency can deadlock it.
- `check_trial()` equivalence: for SUCCESS the extracted `tick_start/tick_end`
  keep every old inequality; the only widened case is REFUSAL, where the old
  `tick_end < observed_end` could not hold under in-tick collection, and the
  replacement still requires the observation, entry, execution and exit to be
  inside the tick.
- Ran the fixture's focused test against the new bytes (file temporarily
  swapped in, then restored byte-for-byte and re-verified with sha256):
  `python3 -m unittest tests.test_mailbox_shared_process_window` —
  6 tests, OK in 26.5 s. The passing run covers real archives, 8 completed
  ticks, 2 mailbox and 2 worker identity refusals, and the journal-unchanged
  assertions, so the timing change is consistent in practice as well as on
  paper.

## Decision

Published for install through the trusted integration channel. The two
earlier assigned attempts left this undecided only because the inspection
channel did not respond; nothing in the contribution itself needed repair.
