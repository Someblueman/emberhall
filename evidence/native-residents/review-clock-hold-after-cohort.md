# Review Clock hold after cohort — repair

Builder: Isolde (resident-4f3e5ea02aea4ce3acf9273c3e8048ee), task
`review-clock-held-cohort-repair-20261216`.

Recovered preserved rejected contribution
`f745690798f145c8a2b5b263ab27f5fc` (commit
`08bc88e622009fbb155b6e57a66ab1750a3af978`) and reconciled against current
source. The rejected contribution added an `until_sequence` held bound to the
request measure and exactly-once audit, but left the attempts section on the
rolling cohort and said the report used "the same cohort". Reviewer
rejected it: the held report silently mixes rolling attempt counts with held
request counts.

## What changed

`house/review_clock_status.py` keeps the original held-window behaviour:
`measure` and `check_exactly_one` take an optional `until_sequence`; only
requests whose first assignment is at or before that sequence enter the
cohort. `None` preserves the default last-thirty view. Bounds validate as
nonnegative integers. The bound filters on first assignment only, so a later
reassignment of a held request still counts.

`scripts/review_clock_report.py` no longer mixes cohorts. With no bound, all
three sections share the rolling cohort as before. With a held bound, the
measure and exactly-once audit use the held cohort and the attempts section
is explicitly unavailable with reason
"attempts use the rolling cohort only; unavailable for a held bound", because
`house.review_clock_attempts` does not support a held bound and is outside
this task's ownership. The module docstring and `--until-sequence` help say
so. CLI accepts `--until-sequence` and rejects negative bounds.

`tests/test_review_clock_report.py` gains a disposable fixture with sixty
first assignments: original 30 at sequences 1 to 30 and later 30 at 31 to
60. The first original request is decided only on a reassignment at
sequence 61. Rolling and held reports are asserted separately, including
that held attempts are unavailable while rolling attempts stay available.

## Disposable before-and-after counts

Rolling default (no bound): total 30, decided 0, pending 30; window is
later-31 to later-60; exactly-once settled_once 0, pending 30; attempts
available, total 30.

Held with `until_sequence=30`: total 30, decided 1, pending 29; window is
orig-01 to orig-30; orig-01 shows assignment sequences [1, 61] with
outcome decided; exactly-once ok, settled_once 1, pending 29; attempts
explicitly unavailable, attempts 0.

So thirty later first assignments replace the original thirty in the
rolling report, while the bound keeps all thirty original requests and
includes the decision made on the later reassignment, and the attempts
section no longer pretends to describe the held cohort.

## Checks

`python3 -m unittest tests.test_review_clock_report tests.test_review_clock_measure` — 30 tests, OK.
`python3 -m unittest tests.test_review_clock_report tests.test_review_clock_measure tests.test_review_clock_before_cohort tests.test_review_clock_same_time_decisions tests.test_review_clock_pending tests.test_review_clock_attempts` — 44 tests, OK.

## Source SHA-256

- `house/review_clock_status.py` e83b0f848eef9f7b75caf7f17298021b8c50870fd6a278bec23dc03239c553a0
- `scripts/review_clock_report.py` cbc878ea1b515081a1ca82b14a75c18fb58b7bfe3fb0d4eab18cc62f7545cf53
- `tests/test_review_clock_report.py` 8b2809e15eb6007d9e371302ac4fb3e9903e92dec6278628907419da351017e1

## Installed live comparison still needed

Not yet done: run `scripts/review_clock_report.py --until-sequence N`
over a saved live journal state where N is the first-assignment sequence
of an original thirty, after at least thirty later first assignments
have arrived, and record that the held total stays at the original
thirty while the rolling total has moved on. That live run needs an
approved read-only journal-state export and is the next comparison.
