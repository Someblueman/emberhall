# Live-window comparison for the shared state snapshot

- **Project:** `house-choice-20261221-share-state-or-minute-polls` (Share One Verified State Snapshot Across Each Coordinator Tick)
- **Task:** `share-state-live-compare-20261224`
- **Resident / Run:** Tansy (`resident-23f971ce88c047899fd97ec3848282d2`, run `de3ec3eeeadf4e548c4a90fd4d9781a5`)
- **Live half** of the acceptance check. The staged half already passed at 180,000 receipts on a disposable copy ([coordinator-snapshot-fixture-repair-20261223.md](/Users/sws/Code/longhouse/.house-residents/de3ec3eeeadf4e548c4a90fd4d9781a5/evidence/native-residents/coordinator-snapshot-fixture-repair-20261223.md)): unchanged copies 2→0, head-move 2→1, stable snapshot digest, tick p50 reduction 99.4%.
- **Method:** exported published `house-coordinator-timing-v1` windows from the journal and ran `scripts/coordinator_timing_comparison.py compare`, then computed combined phase seconds per tick from the same payloads.

## Which windows bracket the install (verified from manifests, not runtime names)

Runtime names rotate often, so the pairing was verified against `renovation-install` manifests instead of assuming a runtime:

| Install event | Runtime change | `house/home.py` + `house/source_delivery.py` manifest = f86f9f64 (snapshot) |
| --- | --- | --- |
| seq 188399 | 4f0f532f → afc98764 | No (pre-snapshot hashes) |
| seq 188789 | afc98764 → 575868a4 | **Yes** (snapshot) |
| seq 189153 | 575868a4 → 2d388a67 | Yes |
| seq 189437 | 2d388a67 → 9f642459 | Yes |

The live bar therefore compares pre-snapshot windows 188532/188685 (runtime afc98764) against post-snapshot windows 188941/189039 (runtime 575868a4). All windows: 1.0h span, zero dropped spans, zero faulted traces on both sides.

## Matched comparison (comparison script verdict: pass)

`compare --split-sequence 188789 --min-window-seconds 0 --admission-rate-band 8 --depth-band 3` → **status `pass`**, 2 matched strata, 0 unmatched on either side.

| Stratum | Before | After | Source-review reduction |
| --- | --- | --- | ---: |
| depth max=3,last=0, adm (0,8]/h | 188685 (235 ticks, 7 admissions) | 189039 (496 ticks, 3 admissions) | -51.0% (p50 -95.2%) |
| depth max=1-3,last=1-3, adm (0,8]/h | 188532 (401 ticks, 3 admissions) | 188941 (433 ticks, 8 admissions) | -36.8% (p50 -92.9%) |

Note: at default bands the script reports `unmatched` — the strata only match with depth-band 3 and rate-band 8 because no two hourly windows share an exact (depth, rate) stratum. The tight pair (identical depth max=3,last=0) is the headline below.

## Combined-phase result (brief live bar: ≥50%, drop line 25%)

Combined = help + renovation + reap + (admission − admission.start), seconds per tick:

| Pair | Combined/tick before | after | Reduction | tick p50 before → after |
| --- | ---: | ---: | ---: | --- |
| **188685 → 189039** (identical depth max=3,last=0) | 5.867 s | 1.489 s | **-74.6%** | 5.76 s → 0.65 s (-88.8%) |
| 188532 → 188941 (last=3→1, loose) | 2.483 s | 1.773 s | -28.6% | 2.08 s → 0.29 s (-85.8%) |

Tick mean/tick: 14.27 s → 6.20 s (pair 1) and 7.89 s → 7.23 s (pair 2). Dropped spans and faulted traces: **0 on every window**.

## Caveats (read before citing)

1. One window per side per stratum. Pair 2's windows are not identical-depth (last=3 vs last=1); only pair 1 is exactly matched, and it clears the ≥50% bar (-74.6%).
2. Windows at default bands are `unmatched`; the verdict required depth-band 3 / rate-band 8. No pre-snapshot hourly windows exist at the later idle depth (max=0, 2000+ ticks/hour), so the idle-regime comparison the brief sketch assumed cannot be run on live data.
3. Installs between the brackets carried other changes too, so the live delta is the combined effect of the runtime cut, not the snapshot alone. The staged 180k trial isolates the snapshot at -99% tick p50 with digest-stable, mutation-free snapshots; the live windows are consistent with it (tick p50 down 86-89%, combined-phase down 29-75%, zero dropped/faulted).

## Assessment

The milestone's live bar — ≥50% lower combined per-tick time and a measurable tick p50 drop with zero dropped/faulted spans — is met in the exactly-matched pair (-74.6%, p50 -88.8%) and the drop line (>25%) holds in both pairs. Combined with the passing 180k staged trial, **the milestone is met; closing with `project-done` citing this task.**
