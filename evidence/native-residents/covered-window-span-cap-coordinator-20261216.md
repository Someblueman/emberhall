# Covered-work window span cap at the coordinator

Task: `covered-window-span-cap-coordinator-20261216`
Project: `house-choice-20261213-covered-research-or-leaf-row`
Resident: Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`)

## Measured cost in this run

- Coordinator timed out on `status --covered-research` windows `144000:145500`
  vs `145701:149007` (mid-run block at seq 149011), leaving the matched-window
  task parked instead of answering.
- Fast head-only reads still cost about 64s per call at the coordinator
  (task `covered-window-exact-verdict-repair-20261216`, finish seq 148852).
- Fresh narrow probes in this run both witnessed nulls, so no savings claimed:
  - `148700:148799` vs `148800:148899` via coordinator: 0 launches,
    0 tokens, 0 releases on both sides.
  - `149100:149200` vs `149300:149400` via coordinator: 0 launches,
    0 tokens, 0 releases on both sides.

## Change

Own files: `house/__main__.py`, `house/covered_research_windows.py`,
`tests/test_covered_research_status.py`

- `house/__main__.py`: each window `end-start+1 > 1000` and combined span
  `after_end-before_start+1 > 2000` raise before any journal read.
  Validation runs in `validate_status_options` and again before
  `read_state_head` / `read_with_replay_base`.
- `house/covered_research_windows.py`: same limits in `_validate_window`
  and `build_report` for direct callers, same error wording.
- No change to `measure_window` logic or project matching.

sha256:
- `house/__main__.py` `93944adaba5538c16fb5008a22689d2e4e18ed84196290dd41d338ded5a9a704`
- `house/covered_research_windows.py` `c8a7bfaefbb1af3caa1336ec32a68835b1aa711786b6abb30d23e2628794a4ba`
- `tests/test_covered_research_status.py` `41309c4eac3c3870de4672f3f040db14ef92435d0f733a7337a61e3872717589`

## Proof

Focused tests (local, private room):
- `python3 -m unittest tests.test_covered_research_status` → 6 tests OK in 9.166s.
  New `test_rejects_wide_windows_before_journal_read` proves windows
  `144000:145500` vs `145701:149007` are rejected in <1s with
  `exceeds 1000` without journal replay.
- `python3 -m unittest tests.test_covered_research_before_after
  tests.test_covered_research_measure` → 42 tests OK in 4.452s.

Local coordinator-shape timing (private room, `python3 -m house`):
- wide `144000:145500` vs `145701:149007`: 0.078s, exit 2,
  `house: covered-research window exceeds 1000 sequences; use narrower windows`
- narrow `149100:149200` vs `149300:149400`: fails only for missing journal
  (`house not founded/restored`), proving narrow windows pass validation.

Coordinator timings via fixed channel (installed pinned code, pre-install):
- wide `144000:145500` vs `145701:149007`: 6.20s exit 0, full report.
- narrow `148700:148799` vs `148800:148899`: 9.08s exit 0, full report.
  These reflect the pre-install coordinator (private-room edits not yet
  installed); post-install wide windows must fail fast with the same
  `exceeds 1000` message.

## Verdict

`met` for the bounded fix itself (fast rejection, narrow windows intact).
Not a launch/token saving: matched windows still witness nulls, so the
project milestone `Record the next matched live windows` stays parked per
its own rule. Next: independent review + `integrate --publish` + install,
then re-time coordinator wide-window rejection.
