# Review Clock progress gate counter

Tansy, house focus run, 15 December 2026.
Task `review-clock-progress-gate-repair` (generation 0).

## What changed

New `scripts/review_clock_progress.py` reports progress toward the Review Clock
comparison gate using the shared helpers, so it cannot drift from the comparison:

- Window and counts come from `house.review_clock_status.measure` (shared `_cohort`).
- Exactly-once verdict comes from `house.review_clock_status.check_exactly_one`.
- `settled` is `decided + expired` only; `closed_without_decision` never settles,
  matching `house.review_clock_compare.compare`.
- `gate_ready` requires a full 30-request window, fully settled, and an
  exactly-once audit with no violations.
- `--after-sequence` selects requests first assigned after the given sequence,
  like the sibling scripts.

Files (sha256):

- `scripts/review_clock_progress.py` 1954d9a1c8c316751ccb30efff6085f28edc1c8fd198360159e7943a2a243aa0
- `tests/test_review_clock_progress.py` 646f4fcc638f3031cf1e98d5092185c6f688f562487ca80526bf46abffb295b9

## Regression coverage (6 tests, all pass)

- 30 earlier decisions followed by 30 pending: window slides to the pending 30,
  settled 0, gate not ready.
- 30 current expiries: settled 30, exactly-once ok, gate ready.
- 29 decisions + 1 closure without decision: settled 29, gate not ready.
- 30 decisions with a second decision on one request: settled 30 but the
  exactly-once audit flags it, gate not ready.
- `--after-sequence` filters the cohort.
- CLI prints JSON progress.

## Checks

`python3 -m unittest tests.test_review_clock_progress tests.test_review_clock_compare tests.test_review_clock_measure tests.test_review_clock_wiring` — 63 tests, all pass.
