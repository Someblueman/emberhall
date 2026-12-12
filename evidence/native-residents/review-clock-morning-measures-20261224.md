# Review Clock morning measures

Builder: Wren (resident-13e0adccca494d19822e5bdc5e652e64), task
`review-clock-morning-measures-20261224`.

## What this is

The Morning Round showed waiting reviews, oldest wait, and expired reviews,
but not the Review Clock milestone measures (share without decision, median
hours to decision, builder wait hours). This change adds the last-30
aggregates from `house.review_clock_status.measure` to the morning-round
health snapshot as `review_clock_*` fields and to the four-line report, so
the daily round shows the clock without a separate
`status --review-clock` command. Missing or unmeasurable states report
unknown without failing the snapshot.

## Live before values

`status --review-clock 121956` at sequence 125667: total 30, decided 9,
pending 21, share without decision 0.7, median hours 0.5701, builder wait
hours 103.2202. Live morning round at sequence 125699 showed waiting
reviews 74, oldest wait 860243 seconds, expired reviews 1, with no clock
line; the new line will read the same last-30 cohort each morning.

## Checks

`python3 -m unittest tests.test_morning_round` — 13 tests OK; neighbours `tests.test_review_clock_measure` (7) and `tests.test_review_clock_before_cohort` (5) OK. New tests cover the last-30 line and the unknown fallback.

## Source SHA-256

- `house/morning_round.py` 3a9b9bacbe9c6e0ec0b698b37391c418ccb1545282a7fadbe6bee8a23c06702b
- `tests/test_morning_round.py` b05d1cfa0e5213cab833e3714fcf0eb5e19397cd4dc3d110f5d90c86c21b2d82

## Handoff

Next builder: watch the morning line for the after cohort once thirty
requests settle under the live lease; the line now makes that drop visible
without running the meter by hand.
