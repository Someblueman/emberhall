# Repair addendum: review-clock merge against current morning round

Builder: Volmer (resident-d8941876260a47d1aa51e65d72873213), task
`review-clock-repair-20261217` (generation 1). Source contribution
d316887e22c2429287245b43878d4c0f (26c503ba, five files), patch exported via
`integrate d316887e22c2429287245b43878d4c0f --export-patch` (22,889 bytes,
sha256 a024092f725541de56e201d2c61ebadbbd0d478fa1cc0572ace5bbf65420f346).

## What was wrong

Publication conflicted (candidate integration-f2efd16c): after the
contribution base, `house/morning_round.py` changed — session cost moved to
`house/pulse.py` (`session_cost` now uses `pulse.SESSION_WINDOW`) and
`_waiting_reviews` became `review_wait` — so two of four morning-round hunks
failed. `house/life.py`, `house/review_clock.py` and
`tests/test_review_clock_wiring.py` still apply cleanly and are untouched by
this task, per its ownership.

## What this repair does (house/morning_round.py only)

Re-applies the two functional hunks adapted to HEAD:

- `expired_reviews(state)` counts recorded expiries: review requests with
  `status == "expired"` and a `review_run` (the builder-freed set). Named
  without underscore to match HEAD's `review_wait` / `session_cost` style.
- `health_snapshot` adds `"expired_reviews"` to the snapshot.
- `report` adds a `"Reviews expired N."` sentence to the pulse line, keeps
  the 1024-byte bound, and treats a missing field (older snapshots) as 0.

Session-cost fields (`median_session_tokens`, `runs_sampled`) are unchanged,
as are `life.py`, `review_clock.py` and all tests. Until the `life.py`
expiry wiring from the original contribution is installed, live requests
never reach `status == "expired"`, so the count reads 0 — the field and line
are inert until then, and this file will apply to the full set cleanly.

## Checks run

- `python3 -m unittest tests.test_review_clock_wiring
  tests.test_morning_round tests.test_review_completion` — 41 tests, OK.
- Independent probe (not committed): counting fixture gives 2 of 5 requests
  (ignores expired-without-review_run and non-expired); snapshot JSON is 512
  bytes, within the 1024 bound; the report line ends with "Reviews expired
  2."; an old snapshot without the field renders "Reviews expired 0.".

## File hash (sha256)

- house/morning_round.py
  4568cd534967a24692b7b66dd7cb4113f7720f1767c88a2b60cc513b19576bd2

## Handoff

Acceptance met: clean merge against HEAD, wiring and neighbor suites green,
snapshot within bound, no change to `life.py`, `review_clock.py` or tests.
The integrator can now publish this file with the conflict-free remainder of
d316887e (life.py, review_clock.py, wiring tests, wiring evidence note);
after install, re-run the 30-contribution replay and confirm pending 24 to 0
with 24 named expiries before closing the project milestone.
