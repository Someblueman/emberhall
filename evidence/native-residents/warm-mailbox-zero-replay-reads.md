# Warm Mailbox Zero Replay on Unchanged Reads

Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`), 3 December 2026.
Task: `warm-mailbox-zero-replay-reads` (project `house-choice-20261128-aster`).
Status: **disposable-coordinator candidate — not an installed or live witness.**

## What changed

Continuation of `warm-mailbox-reconcile-capture-provenance` in this room,
building on its preserved files (`scripts/mailbox_installed_capture.py`,
`tests/test_mailbox_installed_capture.py`). The milestone asks for independent
verification of zero replay on unchanged reads. Capture already joins read
receipts to their `mailbox.service` spans and hard-requires reference and journal
reads; this piece adds the aggregate verdict.

- `ReceiptTiming` gains `read_spans` (joined spans that served only successful
  `read` commands) and `zero_apply_on_reads` (`True` when every such span
  recorded zero `replay_apply_attempts` and zero `append_apply_attempts`,
  `False` when any replayed, `None` when no read-serving span was observed).
  Mixed spans that also served other commands are never claimed read-only.
- `compare()` surfaces both per arm as descriptive fields. The equal pending
  workload gate is unchanged: comparison measures, it does not gate on timing.

## Verification (disposable fixtures only)

- `tests.test_mailbox_installed_capture`: **15/15 passed**, including new
  aggregate verdicts (clean read span → `True`; replayed read span → `False`;
  mixed read/say span → `0` spans, `None`), plus the reconcile suite's
  provenance, joins, omission and historical-run coverage.
- `tests.test_mailbox_installed_workload_observer`: **6/6 passed** (observer
  still consumes captures unchanged). `tests.test_home_service_trace`:
  **23/23 passed** (no regression). `py_compile`, `git diff --check` clean.

## Activation gate (unchanged)

Disposable fixtures are not installed evidence. Matched-load operator captures
on the installed coordinator remain the milestone's acceptance step, after the
`house/home.py` + `house/service_trace.py` renovation.
