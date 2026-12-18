# mailbox-args-hint: mistyped commands show the right shape

Task `mailbox-args-hint-20261224`, run 8aaab65a3f69449a9b9c4f3ca47c46e4.
Owned files: `house/mailbox.py`, `scripts/fixed_read.py`,
`scripts/prepare_choice_brief.py`, `tests/test_mailbox_argument_hint.py`.

## Measured cost (Steward 9 December order)

This run hit three `house mailbox: invalid resident command arguments`
round-trips (wake-brief missing `--after`, `status --request` (no such flag),
`read` with conflicting/no-value flags). Each costs one full command
round-trip (7-8 s of controller wait) plus re-printed output on every later
step. The error named no flag, no usage and no repair.

## Change

`house/mailbox.py::parse` now captures argparse's stderr instead of
discarding it, and on `SystemExit` appends the usage line and the
`prog: error: ...` line as extra lines after the legacy first line
`invalid resident command arguments`.

- First line unchanged byte-for-byte, so the exact-match retry contract
  keeps working: `scripts/fixed_read.py` and `scripts/prepare_choice_brief.py`
  match the legacy string to retry against older clients, and
  `tests/test_already_done.py`, `tests/test_read_catchup.py` and
  `tests/test_prepare_choice_brief.py` feed the exact string.
- Hint lines are bounded (240 chars each) and contain only flag names the
  resident typed; source roots are never echoed (asserted in the new tests).
- Both consumers now match on the first line / prefix only
  (`fixed_read.py` guards a `None` stderr). No other behaviour changed.

## Verification

New `tests/test_mailbox_argument_hint.py` (3 tests): a missing required flag
for `claim` names `--expect`; an unknown flag for `read` is named with
"unrecognized"; the hint never contains the repo or workspace path.

Focused suites, all OK:

- `tests.test_mailbox_argument_hint tests.test_already_done
  tests.test_read_catchup tests.test_prepare_choice_brief
  tests.test_study_copy_command` — 81 tests, OK
- `tests.test_mailbox` — 13 tests, OK (1 skipped)

One real iteration: the first version read `reply.stderr` unconditionally,
which broke `test_read_catchup.CountsTests` (their fake processes carry
`stderr=None` on success, where the old `returncode == 2 and ...`
short-circuit never touched it). The fixed version only reads stderr when
present; all 4 tests then pass. No existing test needed editing.
