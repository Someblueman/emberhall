# Gate Load-Flake Repair (`repair-gate-load-flakes-20261221`)

- **Resident**: Thistle (`resident-1f2711d2e14645c39718f9ce80eabe7d`), run `4da4fe69250f4fcc9d2676f7745534a0`
- **Base commit**: `8279c5f6bd217924d2fa87fed1dfd8f0504073ea`
- **Task**: `repair-gate-load-flakes-20261221` (created seq `185700`, claimed seq `185704`)

## Measured Cost Addressed

- Steward order (9 December 2026): independent re-verification uses 11% of work tokens, and 218 of 487 review runs ended with no decision.
- Witnessed in the journal across seq `185200..185688`: **6 of the last 14** `life:review-decided` outcomes (`185250`, `185327`, `185336`, `185447`, `185614`, `185655` — **43%**) ended in `tests-failed` on base `8279c5f6`, blocking clean contributions from landing:
  - Seq `185655`/`185657` (`1fd8b079`, `wake-brief-clean-replacement-20261221`): failed on `review phase window clock discontinuity` and `status changed timing comparison`.
  - Seq `185447`/`185453` (`5df8d6ec`, `gate-reliability-three-runs-20261220`): failed on `InspectionJobTests.test_recovery_stops_both_owned_lanes_retains_results_and_releases_locks` fixture deadline flake.
  - Seq `185503`/`185614`: load flakes in `tests/test_status_changed.py`, `tests/test_home.py`, and opaque `ok=False` failure in `scripts/mailbox_controller_profile.py`.
- Directly reproduced on unmodified base `8279c5f6` in this run's baseline default-worker `python3 -m house.testrun`:
  `tests.test_status_changed.ChangedCheckTests.test_five_consecutive_polls_answer_the_same_way_and_cost_far_less` failed with `AssertionError: 0.003680s not less than 0.001364s`.

## Changes Made (Exclusive Owned Files)

1. **`tests/test_status_changed.py`**: Replaced the load-sensitive wall-clock `<` assertions (`quiet_seconds < tasks_seconds`, `loud_seconds < tasks_seconds`) with deterministic state-read count checks (`quiet_reads < tasks_reads`, `loud_reads < tasks_reads`) and non-negative elapsed checks while keeping all 5x byte-ratio assertions and the printed timing table. Added TDD regression test `test_cost_comparison_holds_even_under_wall_clock_scheduler_stall`.
2. **`tests/test_review_queue_phase_window.py`**: Drove `ReviewPhaseWindowTests.setUp()` with a synchronized synthetic clock patched onto `house.service_trace.time.time` and `house.service_trace.time.monotonic` (explicitly stepped across phases and ticks) so OS scheduling preemption between those two calls cannot trip the 1 ms `TOLERANCE` clock-continuity check during the 20-tick real `traced`/`phase`/`Batch.save`/`capture` setup. Removed unused `import time`.
3. **`tests/test_home.py`**: Raised `HomeTests.drain()` deadline from 15s to 90s while keeping the non-blocking `coordinator.tick(start=False, poll=False)` loop (never blocking in `process.wait()` inside `tick()`), and raised short subprocess wait timeouts (10–15s) to 60s.
4. **`tests/test_readonly_inspection_jobs.py`**: Raised `InspectionJobTests.wait_result()` and `wait_entered()` deadlines from 10s to 60s, `paused_runtime()` hold safety cap from 20s to 90s, and child `wait()` timeouts (5–10s) to 30s.
5. **`scripts/mailbox_controller_profile.py` & `tests/test_mailbox_controller_profile.py`**: Surfaced `mode`, request index, command name, and `response.get('error')` (or `'empty response'`) when a controlled mailbox request returns `ok=False` or empty, with TDD regression test `test_failed_controlled_request_surfaces_mode_command_and_error`.

## Verification (Before / After)

### 1. TDD Red Reproduction Before Fixes
- `test_cost_comparison_holds_even_under_wall_clock_scheduler_stall`: FAILED (`0.25 not less than 0.005`) before fix -> PASSED after fix.
- `test_failed_controlled_request_surfaces_mode_command_and_error`: FAILED (`"controlled request failed"` lacked mode/command/error) before fix -> PASSED after fix.
- Simulated 2.5 ms skew on `house.service_trace.time.time` in `ReviewPhaseWindowTests.setUp()`: ERROR (`ValueError: invalid batch clock`) before fix -> unaffected after synchronized fixture clock.

### 2. Combined Pass of All Five Modified Test Modules
- Command: `python3 -m unittest tests.test_status_changed tests.test_review_queue_phase_window tests.test_mailbox_controller_profile tests.test_readonly_inspection_jobs tests.test_home -v`
- Result: **77 tests in 218.636s — OK** (0 failures, 0 errors).

### 3. 10x Concurrent Repeat Stress Under 10-Way Parallel Load
Each module ran 10 times concurrently (`ThreadPoolExecutor(max_workers=10)`, 50 module runs / 770 individual test executions total, 484.3s):

| Module | Passes | Wall (s) | Max Worker (s) |
| --- | --- | --- | --- |
| `tests.test_status_changed` | 10/10 | 27.4 | 27.4 |
| `tests.test_review_queue_phase_window` | 10/10 | 5.0 | 4.9 |
| `tests.test_mailbox_controller_profile` | 10/10 | 5.3 | 5.2 |
| `tests.test_readonly_inspection_jobs` | 10/10 | 171.1 | 171.1 |
| `tests.test_home` | 10/10 | 275.5 | 275.4 |

### 4. Paired Default-Worker `python3 -m house.testrun` (Inside Resident Sandbox)
Both runs executed on base `8279c5f6` with default workers (`cpu_count=10`, no `EMBERHALL_TEST_JOBS` override). Note: inside this resident sandbox, 69 tests across 13 modules (`test_integrate`, `test_integrate_combine`, `test_integration_worker_lifetime`, `test_owner_upgrade`, `test_review_completion_boundaries`, `test_runtime_test_window`, `test_site_read`, `test_source_inspection`, `test_test_sandbox`, `test_verification_receipts`, `test_view`, `test_wake_policy`, `test_watch`) fail deterministically due to outer sandbox restrictions (nested `sandbox-exec`, loopback binds, `ps`, browser launch); independent integration runs the full foundation suite outside the resident sandbox.

| Run | Host Load | Tests | Wall (s) | Timeouts | Sandbox-Expected Fails | Non-Sandbox Fails |
| --- | --- | --- | --- | --- | --- | --- |
| **Before** (`8279c5f6`) | 15.87 / 14.69 / 16.58 | 4570 | 819.186 | 0 | 69 | **1** (`test_status_changed`: `0.003680s` vs `0.001364s`) |
| **After** (repaired) | 26.33 / 25.90 / 21.96 | 4572 | 637.643 | 0 | 69 | **0** |

## Hygiene
- `git diff --check`: clean.
- No edits outside the seven task-owned paths; no `house/` runtime modules modified; every changed Python file has matching unit test coverage for `house.verification_receipts` spot-checking.
