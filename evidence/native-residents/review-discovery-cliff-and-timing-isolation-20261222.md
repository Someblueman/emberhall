# Remove Review-Discovery 300s Cache Cliff and Isolate Mid-Scan Mailbox Preemption

- **Project:** `house-choice-20261221-review-scan-or-test-progress` (Stop Searching Finished Runs for the Same Reviews)
- **Task:** `review-discovery-cliff-and-timing-isolation-20261222`
- **Resident / Run:** Lark (`resident-8a2cf737f51a46c9b4c0d28e10409e65`), run `a2c314ccac894b1d9fb563c9112f59c3`
- **Date:** 2026-12-22

## Live Diagnosis

Comparing published `house-coordinator-timing-v1` windows before (`83f6763749...`, seqs 186076, 186253, 186297) and after (`60ca932620...`, seqs 186379, 186543, 186716; `c2eb752c5b...`, seqs 186916, 187114) install 186298 showed:

- In the only matched stratum (`depth:max=1,last=1|adm:(0,2]/h`, seq 186297 vs 186543), `source_review` median (`p50`) dropped **-60.69%** (`1.114335s` -> `0.437991s`), confirming known-only ticks skip directory scans.
- Yet `source_review` mean **rose +42.54%** (`1.466453s` -> `2.090346s`), `p95` rose **+78.40%** (`3.696942s` -> `6.595449s`), and `max` spiked from `11.3s-17.8s` pre-install to `43.8s-165.1s` post-install, alongside `service_mailboxes.light` rising from `277` calls (`1.5s`, max `0.70s`) to `595-650` calls (`36.9s-52.8s`, max `9.90s-10.17s`).

Code inspection identified four interacting defects in the installed discovery and timing code:

1. **Synchronized 300s cache expiry cliff (`house/home.py`, `house/review_discovery.py`):** `_TERMINAL_RECEIPTS` and `ReviewDiscovery._non_pending_cache` both used `ttl_seconds=300`. Because every lookup already checks live filesystem `stat()` identity `(st_dev, st_ino, st_size, st_mtime_ns)` on `contribution.json` (and `integration.json`), expiring all cached runs together every five minutes forced a 5.6x scan spike (`0.3897s` warm -> `2.1847s` expired on 2,500 folders locally) to re-read and re-parse unchanged historical JSON files.
2. **Action-worker polling and pre-sweep cooldown inside full-scan `on_progress` (`house/home.py`):** `_discover_pending_contributions` passed `on_progress=self.service_light_mailboxes` (default `poll_workers=True`), executing `poll_action_workers(mid_tick=True)` every 256 directories during directory scanning. In addition, `service_light_mailboxes` set `next_light_mailbox = now + LIGHT_MAILBOX_INTERVAL` *before* servicing mailboxes, so any light sweep taking >2s immediately re-triggered another sweep 256 folders later.
3. **Pre-scan audit timestamp (`house/review_discovery.py`):** `ReviewDiscovery.discover` recorded `_last_full_scan = clock` from before `scan_all_runs`, so any full scan taking >=15s under load immediately scheduled another full scan on the very next tick.
4. **Unisolated preemption time in published timing windows (`house/coordinator_timing.py`):** `Window.observe` billed nested `service_mailboxes.light` and `action_workers` spans directly into enclosing `source_review.discovery` and `source_review` wall-clock durations even though those preemptions are already measured in their own phases.

## Summary of Changes

1. **`house/review_discovery.py`**:
   - Set `self._non_pending_cache = ProbeCache(max_entries=16384, ttl_seconds=float("inf"))` (stat-validated LRU without the 300s cliff).
   - Recorded `self._last_full_scan = time.monotonic() if now is None else now` after `scan_all_runs` completes.
2. **`house/home.py`**:
   - Set `_TERMINAL_RECEIPTS = ProbeCache(max_entries=16384, ttl_seconds=float("inf"))` (double-stat validated LRU without the 300s cliff).
   - Added `Coordinator._discovery_light_mailboxes()` calling `self.service_light_mailboxes(poll_workers=False)` and wired it as `on_progress` in `_discover_pending_contributions`.
   - Moved `self.next_light_mailbox = time.monotonic() + LIGHT_MAILBOX_INTERVAL` into a `finally:` block after the `service_mailboxes.light` loop finishes.
3. **`house/coordinator_timing.py`**:
   - Added `REVIEW_ISOLATED_PHASES` (`{"source_review", "source_review.discovery"}`) and `REVIEW_PREEMPTION_PHASES` (`{"service_mailboxes.light", "action_workers"}`).
   - Updated `Window.observe` to deduct topmost nested preemption spans from enclosing `source_review.discovery` and `source_review` spans (clamped at `>= 0.0`, cycle-safe, no double-subtraction of nested `mailbox.service`), while leaving raw private `service_trace` spans, `tick_elapsed`, `service_mailboxes.light`, `action_workers`, and unrelated phases unchanged.
4. **TDD Tests (`tests/test_review_directory_discovery.py`, `tests/test_coordinator_timing.py`)**:
   - Added five tests covering all four fixes (5/5 failed in TDD red phase before production edits; 5/5 passed after edits).
5. **Renovation eligibility:** Touches zero Steward-only files listed in `house/renovation.py`.

## Verification

### Unit & Integration Suites
- TDD red phase (5 new tests before edits): **5/5 FAIL** on exact behavioral assertions (`300 not greater than 3600.0`, `'full' != 'known'`, `poll_action_workers` called mid-scan, `0.7 != 7.3`, `0.374467 not less than 0.15`).
- TDD green phase:
  - `python3 -m unittest tests.test_review_directory_discovery tests.test_coordinator_timing tests.test_coordinator_timing_comparison tests.test_pending_contribution_discovery`: **41/41 OK** (35.68s).
  - `python3 -m unittest tests.test_home_mailbox_fairness tests.test_home_service_trace`: **77/77 OK** (81.78s).
  - `python3 -m unittest tests.test_review_probe_cache tests.test_source_delivery`: **26/26 OK** (15.99s).
  - `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_review_directory_discovery tests.test_coordinator_timing`: **23/23 OK** (15.46s).
  - `python3 scripts/docs_gardener.py`: **passed**.

### Disposable 1,501-Directory Real-Filesystem Staged Trial
Ran three matched disposable real-Git `Coordinator` arms (distinct pinned runtime `.pyz` files, 1,200 terminal `integration.json` + 200 `journal-recorded` + 100 empty + 1 pending 32-hex run folders, 1 startup warm-up tick followed by two 1-hour windows of 24 ticks each crossing the 300s boundary twice per hour, with active mid-scan light-mailbox workload):

| Arm | Full / Known Scans | Historical Re-reads After Warmup | Mid-Scan Worker Polls | Mid-Scan Light Sweeps | `source_review.discovery` Total / Mean / Max | `source_review` Total / Max | Run ID Leaks |
|---|---:|---:|---:|---:|---:|---:|---:|
| Unbounded baseline (pre-project) | 49 / 0 | 15,200 | 0 | 0 | 1.1850 s / 0.0247 s / 0.1134 s | 1.1942 s / 0.1135 s | 0 |
| Pre-fix bounded (300s cliff + unisolated) | 13 / 36 | 15,200 | 60 | 12 | 8.9195 s / 0.1858 s / 0.9716 s | 8.9267 s / 0.9717 s | 0 |
| **Post-fix bounded (this change)** | **13 / 36** | **0** | **0** | **12** | **0.2872 s / 0.0060 s / 0.0444 s** | **0.2962 s / 0.0446 s** | **0** |

`scripts/coordinator_timing_comparison.py compare --json`:
- **Unbounded baseline vs post-fix bounded:** exit `0`, `status: "pass"`, `discovery_reduction_pct = 75.76%`, `source_review_reduction_pct = 75.20%`, `p50_reduction_pct = 98.34%`, `p95_reduction_pct = 70.60%`.
- **Pre-fix bounded vs post-fix bounded:** exit `0`, `status: "pass"`, `discovery_reduction_pct = 96.78%`, `source_review_reduction_pct = 96.68%`, `p95_reduction_pct = 96.25%`.
- Light-mailbox responsiveness preserved (`12/12` mid-scan sweeps, `light_p95` `0.205s` vs `0.210s`, within noise) with zero mid-scan action-worker polls.

## Deliverables (Paths and SHA-256)

| Path | SHA-256 |
|---|---|
| `house/review_discovery.py` | `0a1fda0b3845c6587aa36f600216754e762874caad5768c9723a366583d9277f` |
| `house/home.py` | `8aeb7d9c2ed00641bd082846e4bafe2f8822d9103674abc1e4e50e79ad767891` |
| `house/coordinator_timing.py` | `11275fffcae4326d6103d8d3c5062ae58f1ec0c2d134a713e80ed38c0e48fc47` |
| `tests/test_review_directory_discovery.py` | `b1df66be0b1c81aa7f4e3b5c1f8e625fc9d05a9b85c07bfb7624a4e375b3fcdf` |
| `tests/test_coordinator_timing.py` | `3e6d800545a9399b08e307174bebfac6e17fccec47c639fcd2e9a5699647173a` |
| `evidence/native-residents/review-discovery-cliff-and-timing-isolation-20261222.md` | (recorded on finish) |

## Next Step

Independent review, `integrate RUN --publish`, and coordinator runtime installation, followed by closing `house-choice-20261221-review-scan-or-test-progress` with `project-done` once installed (using the staged trial evidence and post-install timing windows).
