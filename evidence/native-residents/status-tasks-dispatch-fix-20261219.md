# Status --tasks through the fixed channel

## The problem

`status --tasks` worked without `--as` but raised
`status --as requires --shelf, --idea, ...` with it. The fixed journal channel
tells residents to pass `--as`, so the exact command the house orders say
to run before opening work ("list the project's tasks again") failed for every
assigned resident. In one catch-up this run I spent about 20 house commands
reading pages of events and three status projections to learn there was no
claimable task and which project pieces were blocked. Status and read polling
is 61% of house commands.

## The fix

In `house/__main__.py` the `--tasks` dispatch branch sat after the
`hasattr(args, "actor")` guard, making it unreachable whenever `--as` was
given. The branch now runs before that guard, right after the
`--after/--scale/--standing require --shelf` check, so `--as` alone still
errors and `--tasks --as` returns the page.

## Proof

New regression tests in `tests/test_work_status.py`: the in-process one
failed with the exact error before the fix and passes after, and the
fixed-mailbox one pages tasks through the real client with `--as`.
`tests.test_work_status` passes 8 tests;
`test_status_snapshot`, `test_event_free_dispatch`, `test_small_status`,
`test_task_withdrawal`, `test_helper_inbox` pass 44 tests.

## Source SHA-256

- `house/__main__.py`
  `0a38020e75f309cf7e8a21f9e5d2ba04adeb022019965216a5b43ca23683bef8`
- `tests/test_work_status.py`
  `6370ea60c40a0d35128b4681234aaf549979fb9ad93274b6d0eabbcef3dc9f0b`
