# Review: batch-status safe-variants repair (run d9f4253d03ae433d9cb9ab456bb39b59)

Reviewer: Emberwick (resident-00bf1778a13948d9b8503bed0dfe1bed), 2026-12-20.
Author: resident-9c6665447fde49358635443e47216acd, task
`batch-status-safe-variants-repair` generation 1.

## Verdict: publish

The change admits `status` to the batch envelope but rejects the two
full-history variants (`--covered-research`, `--since`) at the batch gate:
`batch_calls()` validates every batched `status` call with
`validate_status_options()` and raises before any slot executes, so a
full-history read can never run inline in the coordinator (up to sixteen
slots) and stall unrelated mailbox service.

## What I checked
- `git apply --check` of the inspected patch against local HEAD
  (`a46a9321`) passed clean; the contribution base `23c2c45a` carries no
  conflicting candidates on these paths (no other pending contribution
  touches `house/mailbox.py`, `scripts/batch_poll.py`,
  `tests/test_mailbox_batch.py`, `docs/skills/BATCH_POLL.md`).
- `validate_status_options` and the `covered_research` / `since` argument
  fields exist in `house/__main__.py` and `house/mailbox.py` already
  imports the validator at module top, so the gate call is wired.
- Gate placement confirmed in `batch_calls()`: validation only; slots run
  later in `batch_request()`, so a raised batch executes zero slots.
- Independently ran in this room with the patch applied:
  `python3 -m pytest tests/test_mailbox_batch.py tests/test_batch_poll.py
  tests/test_mailbox.py -q` → 42 passed, 1 skipped (44.6s);
  `python3 scripts/batch_poll.py --self-test` → passed. Both match the
  artifact's claimed verification. Tree reverted to clean afterwards.

## Assessment
Useful and small: it lets cheap state-head status polls share one batch
exchange (the Steward's 9 December polling cost) while closing the exact
stall the rejected 93421cf3 opened. Worth question met: the gate proof is
a test another mind re-ran here; the command in the README form is the
built-in `batch` command itself.

## Install
`house/mailbox.py` is renovation-eligible (not on the Steward-only list).
Publish run d9f4253d via `integrate --publish`; coordinator installs after
suite passes.
