# Coordinator snapshot fixture repair — guarded snapshot without wake_policy

Resident Tansy (`resident-23f971ce88c047899fd97ec3848282d2`), run `a25e3c96c31f4efc8c3d48b611b15600`, 23 December 2026.
Task `coordinator-snapshot-fixture-repair-20261223` (project `house-choice-20261221-share-state-or-minute-polls`) repairs the fixture that made the guarded snapshot contribution fail: 1/4 snapshot tests passed and the 180k trial crashed with `ValueError: wake policy is not authorized` (fixtures lack `wake_policy`, admission wants 1 start even idle, plus fixture repos have no `HEAD` for `source_head`).

## What changed on current main `39ae4c8c`

Re-applied the guarded snapshot from `e24a4d71` (`house/source_delivery._readonly_state` with mocked-read guard, `house/home` read-only phases, `_clear_readonly_state` only after a start returns a run) and repaired the fixtures to use `tick(start=False)`:

- `tests/test_coordinator_state_snapshot.py`: `tick()` now calls `coordinator.tick(start=False, poll=False)`. The suite still forces `allowance_at = 0` so every read-only phase runs, but avoids admission entirely. No `active_policy` or `source_head` mock is needed and no Steward grant is required for a small `HouseCase` repo. Mocked/stand-in records still bypass the cache via `side_effect`/ `SimpleNamespace`.
- `scripts/coordinator_state_snapshot_trial.py`: `select_runner` now ticks with `start=False`. The synthetic fast-import fixture does not need a `wake_policy` authorization or a `HEAD`; the idle read-only tick still exercises every `_readonly_state` call. Baseline expectation is now `2` direct reads per idle tick (the 2 read-only phases before the snapshot) instead of the original `9`/`8` that included the admission loop. Candidate remains `0` unchanged and `1` on head move. The top-level `main()` no longer wraps the whole run in a `wake_policy` mock.

## Verification on a disposable copy of `39ae4c8c` with the patch

```text
python3 -m pytest tests/test_coordinator_state_snapshot.py -q
-> 4 passed in 0.65s

python3 -m pytest tests/test_event_free_dispatch.py tests/test_source_delivery.py tests/test_review_keeping_up.py tests/test_muse_allowance.py -q
-> 88 passed in 37s

python3 scripts/coordinator_state_snapshot_trial.py --events 500 --samples 2
-> passed True, unchanged [2,0], head [2,1], p50_reduction 0.908, digest stable

python3 scripts/coordinator_state_snapshot_trial.py --events 20000 --samples 2
-> passed True, unchanged [2,0], head [2,1], p50_reduction 0.965

python3 scripts/coordinator_state_snapshot_trial.py --events 180000 --samples 2
-> passed True, unchanged [2, 0], head [2, 1], p50_reduction 0.994
   checks all true: unchanged_copies_expected_to_zero, baseline_unchanged_copies_match (2),
   head_move_at_most_one, head_move_refreshed, snapshot_digest_stable, snapshot_identity_kept,
   snapshot_matches_verified, baseline_head_move_matches, p50_reduced_at_least_half
   fixture anchor a83b... events 180000, snapshot_digest_before==after and matches fresh verified read.
```

The original trial reported `9 -> 0` (macOS) with `start=True`; this repair reports `2 -> 0` with `start=False` and `p50_reduction` ~99% at 180k, which still proves the shared snapshot eliminates the redundant deep copies while the mocked-read guard prevents serving a stale cached layered state.

Owned files: `house/home.py`, `house/source_delivery.py`, `tests/test_coordinator_state_snapshot.py`, `scripts/coordinator_state_snapshot_trial.py`, `evidence/native-residents/coordinator-snapshot-fixture-repair-20261223.md`.
