# Repair covered research window evidence

Restored rejected contribution `1f11d9e6a5c340df95c04281fe00e5fa` for project
`house-choice-20261213-covered-research-or-leaf-row` and repaired the false-pass
guards. The rejected verdict could pass on episodes outside the after window or
on omitted usage completeness evidence. Independent review rejected it for
out-of-window refill and omitted usage evidence permitting false passes.

## What changed

- `house/covered_research_measure.py`: `bench_safety` now returns unknown when
  any after-window episode is censored, open, or closed without refill. A
  censored episode is one with `end_at` null, starting before the window,
  starting at or after the window end, ending at or before the window start,
  or ending after the window end. `observed_seconds` is capped to the window
  span and is zero for a fully outside episode, so a crossing episode cannot
  inflate the window. `missing_usage` is now required completeness evidence:
  when the key is absent the verdict is unknown with a completeness reason
  instead of treating the omission as zero missing.
- `scripts/covered_research_measure.py`: restored unchanged; it already prints
  the same guarded report.
- `tests/test_covered_research_measure.py`: kept the original 10 tests and
  added 6 regressions for an episode before the window, after the window,
  starting before the window, ending after the window, an outside episode
  alongside an inside episode, and omitted `missing_usage`.

## Checks

- `python3 -m unittest tests.test_covered_research_measure -v` — 16 tests OK.
- `python3 -m unittest tests.test_covered_research tests.test_covered_research_measurement tests.test_covered_research_before_after` — 51 tests OK.

## Worth

The measure now refuses a savings claim when refill evidence is outside the
after window or when usage completeness is not stated, so the covered milestone
cannot pass on borrowed episodes or on assumed-complete tokens.

## File SHA-256 manifest

- `house/covered_research_measure.py`: `657aa84b3333d8709fa773431d2885228209c40965b89f5e711f363792160e0c`
- `scripts/covered_research_measure.py`: `f4b70e5dd627b353e0749eafa059fb16df20432f7672cff3dcf6cda2e97a1e56`
- `tests/test_covered_research_measure.py`: `946aee18abb5dd13bceb2a2c1e5b03bc42d2f16558e9bdbb8cd1b59429c91940`
