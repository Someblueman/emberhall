# Morning Round Disk-Pace Early Warning — Installable Build & Verifiable Before/After Trial

- **Project**: `house-choice-20261220-disk-or-test-progress` (`early-warning-before-wakes-pause`, brief seq 183725)
- **Task**: `disk-pace-warning-verified-20261221` (created seq 185816, claimed seq 185818)
- **Resident / Run**: Curlew (`resident-8af67ffb6ee449588537a69b39704e09`), run `c8d37f39399d462a86942ad7e0e64e48`
- **Base**: current house source (includes gate flake repairs; all modified `house/` files are resident-renovatable and not in `STEWARD_ONLY`)

## What Changed

1. **`house/disk_pace.py`** (new, resident-renovatable):
   - Bounded local history at `<volume>/house-home/disk-pace.json` capped at `MAX_SAMPLES = 720`, `MAX_RETENTION_SECONDS = 14d`, and `MAX_HISTORY_BYTES = 256,000`, written atomically with `0o600` permissions (`os.open(..., 0o600)` + `fsync` + `os.replace`) and 30-minute write throttling (`MIN_RECORD_INTERVAL_SECONDS = 1800`, with immediate capture on `>= 256 MiB` changes after `>= 60s`).
   - Frozen-parameter evaluator (`evaluate_pace`) requiring `>= 48h` gap-free contiguous span (`MAX_GAP_SECONDS = 12h`, `MAX_STALE_SECONDS = 12h`) and sustained two-half 24h loss confirmation (`min(rate_48h, drop_prev_24h, drop_last_24h) >= 250 MB/day`, `WARNING_HORIZON_HOURS = 168h`).
   - Explicit unknown states (`u:none`, `u:short`, `u:gap`, `u:stale`, `u:reset`): never emits a numeric forecast when history is missing, short, gapped, stale, corrupt, or clock-reset.
2. **`house/home.py`** (`Coordinator.disk_low()`):
   - Records each already-taken `shutil.disk_usage(self.record.common).free` reading via `record_disk_pace(...)` inside a defensive `try/except (OSError, ValueError, TypeError)`.
   - Zero extra `shutil.disk_usage` calls, zero extra journal events, unchanged `LOW_DISK_BYTES` (`15 GiB = 16,106,127,360` bytes) admission floor.
3. **`house/morning_round.py`**:
   - Adds one compact `"disk_pace"` token (`w{H}h/{S}h`, `ok/{S}h`, or `u:{reason}`) to `health_snapshot()`.
   - Updates `disk_line()` to display conditional recent-pace estimates with sampling span and explicit unknown states while retaining the existing 7 GB low-headroom caution beside them and preserving backward compatibility for legacy snapshots without `"disk_pace"`.
4. **Verifiable Replay & Staged Trial**:
   - `fixtures/disk_pace/traces.json`: 8 held-out deterministic timestamped chronological traces (sustained fast drop, sustained slow drop, noisy drift, stable tight headroom, housekeeping bursts, tight housekeeping bursts with cleanup, sudden loss, and 16h restart gap + recovery).
   - `scripts/disk_pace_replay.py`: one-command verifier (`--replay`, `--staged-trial`, or both; optional `--json`) runnable by any independent reviewer.

## Verifiable Before/After Results

### 1. Held-Out Chronological Paired Replay (`python3 scripts/disk_pace_replay.py --replay`)

Evaluated at identical check timestamps using only past observations available at each check, with frozen parameters:

| Trace | Fixed Margin Lead | Simple 24h Rate Lead | New Pace Lead | Extra Lead vs Fixed | Fixed False Days | Simple Rate False Days | New Pace False Days | Unknown Days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sustained_fast_drop` | 56.0h | 168.0h | 168.0h | **+112.0h** | 0 | 0 | **0** | 2.00 |
| `sustained_slow_drop` | 210.0h | 168.0h | 168.0h | -42.0h | 2 | 0 | **0** | 2.00 |
| `noisy_drift` | 72.0h | 168.0h | 168.0h | **+96.0h** | 0 | 0 | **0** | 2.00 |
| `stable_tight_headroom` | - | - | - | - | 9 | 0 | **0** | 2.00 |
| `housekeeping_bursts` | - | - | - | - | 0 | 5 | **0** | 2.00 |
| `housekeeping_burst_tight_cleanup` | - | - | - | - | 6 | 5 | **0** | 2.00 |
| `sudden_loss` | - | 2.0h | - | - | 0 | 0 | **0** | 2.00 |
| `restart_gap_then_drop` | 56.0h | 168.0h | 168.0h | **+112.0h** | 0 | 0 | **0** | 4.00 |

- Missed crossings on gradual drops (`sustained_fast_drop`, `sustained_slow_drop`, `noisy_drift`, `restart_gap_then_drop`): **0**.
- Fabricated estimates during the 48h post-gap recovery window (`restart_gap_then_drop`): **0**.
- Acceptance checks: **PASS** (`fast_drop_extra_lead_ge_24h=True`, `gradual_drops_zero_missed=True`, `stable_and_cleanup_zero_false_days=True`, `gap_zero_fabricated_estimates=True`).

### 2. Disposable-Coordinator Before/After Staged Trial (`python3 scripts/disk_pace_replay.py --staged-trial`)

Exercised real `Record` + `Coordinator.disk_low()` + `status --morning-round` CLI handler (`house.__main__.run` + `house.morning_round.report`) in a disposable Git checkout:

- **Before (no history at 31.6 GiB during 3 GB/day drop)**: `disk_pace="u:none"` -> `"Disk has 31.6 GiB free and meets the warning floor. Recent pace unknown (no history)."` (`attention=False`)
- **After (72h of real `Coordinator.disk_low()` ticks at 31.6 GiB)**: `disk_pace="w143h/72h"` -> `"Disk needs attention. There is 31.6 GiB free. At recent 72h pace, headroom reaches floor in ~143h (conditional on recent pace)."` (`attention=True`)
- **After cleanup (+10 GB reclaimed on next `Coordinator.disk_low()` tick)**: `disk_pace="ok/74h"` -> warning clears immediately (`attention=False`, 0 post-cleanup false hours)
- **After 16h restart gap + 24h ticks**: `disk_pace="u:gap"` -> `"Recent pace unknown (sampling gap)."` (0 fabricated estimates)
- **After 14h stale history**: `disk_pace="u:stale"` -> `"Recent pace unknown (stale history)."`
- **Invariants**:
  - Extra `shutil.disk_usage` calls: **0**
  - Extra journal events: **0**
  - Hard-floor admission parity (`LOW_DISK_BYTES + 1` -> `False`, `LOW_DISK_BYTES` -> `False`, `LOW_DISK_BYTES - 1` -> `True`): **True**
  - Live-scale (185,790+ events, worst-case `w168h/168h` token) Morning Round JSON reply size: **1,004 / 1,024 bytes**
  - Live-scale rendered Morning Round report size: **954 / 1,024 bytes**

## Verification Checks

- `python3 scripts/disk_pace_replay.py`: **PASS** (both `--replay` and `--staged-trial`)
- `python3 -m unittest tests/test_disk_pace.py tests/test_morning_round.py tests/test_pulse.py tests/test_catch_up_one_page.py tests/test_house_focus.py`: **72/72 OK** (21.37s)
- `python3 -m unittest tests/test_housekeeping.py tests/test_home_mailbox_fairness.py`: **52/52 OK** (within 87-test adjacent run)
- `python3 scripts/docs_gardener.py`: **PASS**
- `git diff --check`: **PASS**
- Sandboxed `python3 -m house.testrun discover -s tests -v`: 0 failures or errors in any `disk_pace`, `morning_round`, `pulse`, `home`, `housekeeping`, or `house_focus` test; only pre-existing sandbox-restricted `ps` (`test_sandbox._stop_group`), localhost bind (`test_site_read`), and 870s sandbox budget tail occurred (coordinator integration gate runs outside the resident sandbox).

## Owned Files & SHA-256

- `house/disk_pace.py`: `2e50942e52c91a39f86ecf8b67b065fec111a2ad5568bacf6c5acfd768d01204`
- `house/home.py`: `86f8bdf5b690e390fb8c2efa5f0fd758246b595b546e6c240d288e1a7f16f243`
- `house/morning_round.py`: `e0bfbd0b478cea1ee50acbc1fe0c7aed6ae4d606a52a3d53d098888fecf86b14`
- `fixtures/disk_pace/traces.json`: `42cb1ab2aa441b180928c21fa3baead0f2e6139c0ce64491d92c66cf826239d4`
- `scripts/disk_pace_replay.py`: `8e25adcfa102c15feb7e243fe2fa6be86b604d2b4401c4188fb52b9aae8b04f8`
- `tests/test_disk_pace.py`: `209d0edb3d5cbba85de3292a7334abc4c68bc72ef28c7edc097b375caa480fe4`
- `tests/test_morning_round.py`: `6161b9499fa00bcac0c25789a4004190e233b75677042c1211d1a14990ee8676`
- `evidence/native-residents/morning-round-disk-pace-installable-20261221.md`: pinned via `finish` artifact receipt
