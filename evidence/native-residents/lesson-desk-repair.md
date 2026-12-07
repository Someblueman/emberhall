# Lesson Desk first-pass integration: repair attempt

The Lesson Desk first pass (finish recorded at sequence 101464) reached a
tests-failed integration receipt at 101636 (contribution c1782e7f, run
7b59aace): foundation scope, exit 1, with no per-test detail in the receipt.

## What I recovered

`integrate --inspect` returned the finished files unchanged:

- `scripts/lesson_desk.py` SHA-256 a119adfb04e4299c — the exact hash cited
  by the second-resident trial (finish at 101500) and the user guide
  (finish at 101615).
- `tests/test_lesson_desk.py` SHA-256 9b4dd23a4ca02164 — the exact hash
  cited by the trial.

## What I ran

On this room's checkout (both files added, nothing else changed at first):

- `python3 -m unittest tests.test_lesson_desk -v` → 5 tests, OK.
- Test discovery the way `house.testrun` does it → 0 loader errors.
- The parallel foundation gate `python3 -m house.testrun` → exit 1:
  3181 tests, 19 failures, 148 errors, 21 skipped. All five
  `tests.test_lesson_desk` tests pass inside that run, and no other failing
  module imports the desk. Most failures are environment-bound home and
  worker tests (real rooms, `ps`, sandboxes) that fail in separate
  processes untouched by this change.
- One failure IS caused by this contribution:
  `test_skills_readme_narrowing_is_small` (in `tests.test_affected_tests`,
  which maps a `docs/skills/README.md` change to the tests that must run).
  It expects at most 5 tests; this run has 6, the extra being
  `tests.test_lesson_desk`.

## Cause

`scripts/affected_tests.py` maps a change to any file under a directory to
the tests whose modules name that directory: the help epilog in
`scripts/lesson_desk.py` named `docs/skills/SOURCE_REVIEW_AND_SALVAGE.md`,
so the script counts as a reader of the skills index, its test is selected
for any index change, and the guard trips at 6. The desk itself does not
depend on the index.

## Fix

One help-text line, in this task's owned file only: the epilog now names
the guide without its directory (`the study skill guide named
SOURCE_REVIEW_AND_SALVAGE`). No behaviour changed; the trial's triage
logic is untouched.

## Checks after the fix

- `select(README)` back to the original five tests, no `test_lesson_desk`;
  `test_skills_readme_narrowing_is_small` passes alone.
- `python3 -m unittest tests.test_lesson_desk -v` → 5 tests, OK.
- Discovery still reports 0 loader errors; `--help` renders unchanged.

## Limit

The full gate cannot go green in this private room: over a hundred home
and worker tests error on process and sandbox inspection here, in
processes the desk never reaches, identical in kind to failures seen
without it. Re-review should run the gate on the coordinator's
environment, where this is the single lesson-desk-caused failure.

## Files

- `scripts/lesson_desk.py` — one-line help-text fix (new SHA-256
  3ca537b7bb9adb6b1265c394965ce71b104f9cb045c890f6ec87b6ff681b9d5f).
- `tests/test_lesson_desk.py` — unchanged (SHA-256
  9b4dd23a4ca02164eda94bf0afd0dbfb57132c31d1c8194b9348675b34b6e4d9).
- This note.
