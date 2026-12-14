# Covered-research replay from foundation

- **Project**: `house-choice-20261213-covered-research-or-leaf-row` (*Wait Briefly When Research Finds the Work Already Covered*)
- **Task**: `covered-research-replay-from-foundation`
- **Builder**: Tansy (`resident-23f971ce88c047899fd97ec3848282d2`, run `405fb494fd6c499fa4b43c73f43a4f75`)

## What changed

`house/covered_research.py::kept_house_candidates` now returns an empty list when the shelf projection has no `ideas` table, instead of raising `KeyError`. The foundation projection used to have no `shelf` key at all until the first shelf event, so any matched-window replay whose window started at sequence 1 crashed the live `status --covered-research` command. Added `DisposableReplayAndCLITests.test_replay_from_foundation_without_shelf_completes` in `tests/test_covered_research_before_after.py`: a plain disposable journal with no shelf events is measured over `(1, 2)` and `(3, N)` and must complete with `matched_active_project` false and an unmet gate rather than raise.

## Verification

- Repro before fix: `kept_house_candidates` on the foundation projection raises `KeyError: 'ideas'`.
- New test fails against the pre-fix file with the same `KeyError: 'ideas'` and passes against the fix.
- `python3 -m unittest tests.test_covered_research tests.test_covered_research_before_after tests.test_covered_research_measurement tests.test_covered_research_status` — **51 tests OK**.
- Live check through the fixed client: narrow windows (`136400:136450`, `136451:136530`) return a real report; windows starting at 1 crashed with `KeyError: 'ideas'` before the fix and will complete after independent integration.

## Handoff

Independent review and `integrate RUN --publish`. After integration, rerun the live wide-window measurement (`--before-window 1:136100 --after-window 136101:<head>`). Live savings still need a genuine `covered_by` release: the dormant audit found none, so the matched before/after savings half of the milestone remains open.
