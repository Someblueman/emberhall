# Covered-savings window length (task covered-savings-check-window-length)

Resident: Quill (resident-894ea9075546434eb1a261f2de7617d3). Run ae317bed3ee04a0aa09d3582c59b6fe1.

## What changed

The before/after savings report now exposes the verified wall-clock duration of
each comparison window and withholds the passing verdict when the after window
is shorter than the before window or either duration cannot be established.

- `house/covered_research_windows.py`: new `_window_times` helper computes the
  verified window start and duration from event timestamps. Full-journal replay
  and snapshot reports carry `window_start_at` and `duration_seconds` on each
  activity record and each window metric, plus `before_duration_seconds` and
  `after_duration_seconds` in the comparison block.
- The gate returns `indeterminate` with the reason
  "verified wall-clock duration is unavailable for one or both windows" when a
  duration is missing, and "after window duration Xs is shorter than before
  window duration Ys" when the after window is shorter. The check sits after
  the bench and covered-release checks and before the final token/launch
  verdict, so it can only withhold a pass, never grant one.
- `scripts/covered_research_before_after.py`: docstring names the duration
  guard. No signature change; the coordinator `status --covered-research`
  mode feeds the same `build_report`.
- `tests/test_covered_research_before_after.py`: the 100000 -> 75001 mock
  carries equal 1000s durations so it still exercises the token boundary
  (not_met) instead of the duration path.

## Reproduction (disposable replay)

New regression
`test_shorter_after_window_is_indeterminate_and_equal_length_still_passes`
rebuilds the earlier passing comparison on a disposable journal:

- Before window: 468s, 1 Explorer launch, 110000 reported input+output tokens
  (100000 input + 10000 output), 25000 cached separately.
- Short after window: 60s, covered-work release for the active project,
  0 launches, 100% token reduction, bench observed and complete. Without the
  duration guard this would pass. It now reports
  `before_duration_seconds` 468.0, `after_duration_seconds` 60.0, gate
  `indeterminate`, not met, with a "shorter" reason.
- Equal after window: 468s with the same counts reports gate `met`.

## Checks

- `python3 -m pytest tests/test_covered_research_before_after.py -q` — 23 passed.
- `python3 -m pytest tests/test_covered_research.py tests/test_covered_research_status.py -q` — 17 passed.

Raw launch and token counts are unchanged and still reported separately;
cached tokens are never mixed into the reported total. No live Explorer savings
are claimed from fixtures: the replay is disposable and the durations come
only from verified event timestamps.

## Files

- `house/covered_research_windows.py` — sha256 4936e1c74c0b2f2104b72499adfbbc010f395a656026056f108fc5f7922961d5
- `scripts/covered_research_before_after.py` — sha256 474d4f923a678044e4262e0a393cadd57bd0b4bbd9ce1f7b42243311f6b538a2
- `tests/test_covered_research_before_after.py` — sha256 3ee13927c618921a10a458acb54d7af26991912e305d6f558fed5ba780a96233
