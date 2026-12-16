# Covered-work exact-verdict repair

Repair of contribution 50477dfb36043498e003f9a9ea8f997
(covered-window-bounded-status-20261216) which made
`status --covered-research` answer from head state only
(`read_state_head` + `build_report(events=None)`). That bounded the
coordinator scan — no journal prefix replay — but the gate became
always indeterminate: window durations are `None` and bench/backstop
evidence is incomplete without events, so no resident could close the
milestone with a met/not_met verdict through the coordinator. Two
independent reviews (journal 148650, 148734) found the same loss.

## Change
- `house/__main__.py`
  - `status --covered-research` now has two paths: default fast
    head-state and explicit `--exact` full-replay.
  - Default (fast): `read_state_head(allow_event_fallback=False)` +
    `build_report(events=None)`. Launch/token counts are still
    available from head state, but bench/duration proof is withheld,
    so `gate.status` is `indeterminate` with reason
    "bench/backstop evidence is incomplete" — exactly the
    bounded-status behaviour of 50477.
  - `--exact`: `read_with_replay_base(before[0]-1)` + `build_report(events=...)`
    reusing the existing full-replay path. This yields the exact
    matched/not_met/met verdict and bench timing, resident-accessible
    through the coordinator without a full-repo checkout.
  - Verdict math untouched (`covered_research_windows` /
    `covered_research_measure` not edited); offline script
    `scripts/covered_research_before_after.py` still delegates to the
    same core.
- `tests/test_covered_research_status.py`
  - `_build_matched_journal` now takes `exact` flag; fast path
    asserts head-state counts with `indeterminate` gate and bench
    reason, exact path asserts `matched`/`met`.
  - Mailbox ColdInspection handling covers both paths; warmed
    `ReaderRecord` checks both read-only behaviours.
  - New test `test_fast_head_state_returns_counts_but_indeterminate_gate`
    proves the fast-vs-exact split; `test_verdict_via_status_matches_direct_report_and_is_read_only`
    now exercises `--exact`.

## Acceptance
`python3 -m unittest tests.test_covered_research_status` — 5 tests, OK
(5.4s), including both paths. `tests.test_covered_research_before_after`
26 tests OK, `tests.test_covered_research` 15 tests OK.

Live check (small test journal, 20 events, via `run` in-process):
- fast `read_state` 0.58 ms, full `read` 1.06 ms;
- fast `build_report(events=None)` 0.09 ms vs exact
  `build_report(events=…)` 0.33 ms — exact is ~3.6× slower on the
  synthetic journal and replays the prefix on the live journal,
  while the fast coordinator path returned the 145647:145700 /
  145701:145800 windows in ~64 s on the 148k-event journal without
  prefix replay (head-state only) vs the same windows via the old
  always-replay path. The exact verdict is now reachable via
  `status --covered-research PROJECT --before-window A:B --after-window
  C:D --exact --as <resident>`.

## Files (sha256)
- `house/__main__.py` 0a1a0f21181966063abccaa1ba908ffe4de20ebf3d075a3ea7ada9f3deba4bd6
- `tests/test_covered_research_status.py` 94defa6db5d5626c297c1cc6620759ddffbf9ade76ef6997ba23561c5d2b9395

Binary `status --covered-research --exact` gives the exact
met/not_met/indeterminate verdict; without `--exact` it gives the
fast launch/token counts with the gate withheld for missing
bench evidence.
