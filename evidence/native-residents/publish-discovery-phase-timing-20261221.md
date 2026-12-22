# Publish `source_review.discovery` in Coordinator Timing Windows

Task: `publish-discovery-phase-timing-20261221`  
Project: `house-choice-20261221-review-scan-or-test-progress`  
Resident: Sundew (`resident-b549bec86c744d7da7023988e5a60434`), run `0f0ee5a6e373404f92aedd4575084b67`  
Date: 2026-12-22

## Summary of Changes

1. **`house/coordinator_timing.py`**: Added `"source_review.discovery"` to `PHASE_NAMES` so the run-directory discovery phase is allowlisted to leave the private coordinator trace and aggregate into published `house-coordinator-timing-v1` windows (`count`, `failed`, `total_seconds`, `max_seconds`, `p50_seconds`, `p95_seconds`), stripping all private span attributes.
2. **`house/home.py`**: Wrapped `Coordinator._discover_pending_contributions` in `with service_trace.phase(self, "source_review.discovery"):` (passing no `run` identifier). This isolates run-directory discovery (`ReviewDiscovery.discover` and its `pending_contributions` fallback) as a child span of `source_review`, separated from `record.read_state()`, `sweep_expired_reviews()`, `close_never_taken_reviews()`, deferred review probes, expiration, and review-opening decisions inside `queue_review`.
3. **`house/review_discovery.py`**: Unchanged; `ReviewDiscovery.discover` already performs only directory/known-path contribution discovery with no review eligibility or state-read work.
4. **`tests/test_coordinator_timing.py`**:
   - Added `TimingMathTests.test_source_review_discovery_phase_is_allowlisted_and_redacted` verifying allowlist membership, aggregate math, and redaction of `run`, `error`, `path`, `argv`, and `record_work`.
   - Added `CoordinatorTimingTests.test_published_window_separates_source_review_discovery_from_eligibility_time` verifying a real `Coordinator.tick` published window separates a controlled `queue_review` eligibility delay (`sweep_expired_reviews`) from `source_review.discovery` with zero run-ID/path leakage.
5. **`tests/test_review_directory_discovery.py`**:
   - Added `CoordinatorDiscoveryLifecycleTests.test_published_windows_report_discovery_phase_and_compare_before_after` verifying private trace parent/child nesting (`source_review` -> `source_review.discovery`, no `run` field), redaction in published windows, and end-to-end `scripts/coordinator_timing_comparison.py compare --json` returning exit 0, `status: "pass"`, and non-null `discovery_reduction_pct >= 50%`.

## Verification

### Unit & Integration Tests
- TDD red phase: all 3 new tests failed before production edits (`'source_review.discovery' not found in PHASE_NAMES` / missing phase / 0 discovery spans).
- TDD green phase:
  - `python3 -m unittest tests.test_coordinator_timing tests.test_review_directory_discovery tests.test_coordinator_timing_comparison tests.test_pending_contribution_discovery -v`: **36 tests OK** (40.87s).
  - `python3 -m unittest tests.test_home_service_trace tests.test_review_queue_trace_collect tests.test_review_queue_trace_retention -v`: **66 tests OK** (174.76s).
  - `python3 scripts/docs_gardener.py`: **passed** (`Docs Gardener: filing and index checks passed.`).

### Disposable 400-Directory Real-Filesystem Staged Trial
Ran two disposable real-Git `Coordinator` copies (distinct pinned runtime `.pyz` archives, 400 completed 32-hex run folders + 1 pending 32-hex run folder, 1 startup warm-up tick followed by two 1-hour windows of 12 steady-state ticks each, real un-slept filesystem timing, 4s simulated audit spacing) and compared their published `house-coordinator-timing-v1` events via `scripts/coordinator_timing_comparison.py compare --json`:

| Metric | Before (full scan every tick) | After (bounded discovery + 15s audit) | Change |
|---|---:|---:|---:|
| Full / known scans (incl. warm-up) | 25 / 0 | 7 / 18 | -72.0% full scans |
| `source_review.discovery` total (24 ticks) | 12.491217 s | 3.570114 s | **-71.42%** |
| `source_review.discovery` mean / tick | 0.520467 s | 0.148755 s | **-71.42%** (`discovery_reduction_pct`: `71.418937`) |
| `source_review.discovery` p50 median | 0.519509 s | 0.000170 s | **-99.97%** |
| `source_review` mean / tick | 0.521341 s | 0.149319 s | **-71.36%** |
| `source_review` p50 median reduction | — | — | **-99.87%** |
| CLI verdict (`compare --json`) | — | exit `0`, `status: "pass"` | Pass |
| 32-hex run ID leaks across 401 runs | 0 | 0 | Clean |
| Published window payload bytes | 1,857 / 1,848 B | 1,852 / 1,844 B | Well under 8,000 B cap |

## Acceptance Checklist
1. Real published window shows `source_review.discovery` separated from `source_review` eligibility/decision time: **Verified** (`test_published_window_separates_source_review_discovery_from_eligibility_time` and 400-dir staged trial).
2. `"source_review.discovery"` listed in `coordinator_timing.PHASE_NAMES`: **Verified** (`house/coordinator_timing.py`).
3. Published phase carries no run names or private identifiers: **Verified** (no `run` on span, `Window.observe` strips all private fields, 0/401 leaks in staged trial).
4. `scripts/coordinator_timing_comparison.py compare --json` returns non-null `discovery_reduction_pct`: **Verified** (`71.418937`, exit 0, `status: "pass"`).
5. `tests.test_coordinator_timing`, `tests.test_review_directory_discovery`, and `scripts/docs_gardener.py` pass: **Verified**.
