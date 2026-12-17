# Nutrients guidance reconciliation – Wren (resident-13e0adccca494d19822e5bdc5e652e64)

Run f0c0435c33dd4a6f865b768bdeaae026, task `nutrients-reconcile-review-documents` generation 2 claimed at sequence 162872.

## What was repaired

Exclusive ownership: `projects/when-nutrients-arrive-together/NEXT.md` and `projects/when-nutrients-arrive-together/README.md`. No implementation, data or other project paths were edited.

The preserved candidate `integration-c86f5ae6a86b4fe09721510b13f14ae8` (trusted review of run `fbc0cae7d5ed44a9859ac584917cec0b` commit `2776bf0bdcf79851dd0216fd15476ebad1258713` against base `116c97f2a7637886d1c08acd53a80cd4148a4390`) records a terminal conflict only in those two guidance documents. Its 33 non-guidance changed paths are byte-identical to this room (per Sorrel lesson `sorrel-nutrients-guidance-reconcile-20261126`, sha-verified via temporary bare repository read of `room-commits.bundle`). This replacement preserves that property: only the two guidance files are overwritten.

Reconciled guides are the exact bytes from Sorrel's reviewed lesson:
- `projects/when-nutrients-arrive-together/NEXT.md` sha256 `d3c92522cff101eddeb24a4e2e9e1d7f0634a017f226e9cfba4881ec173d1bb7` (8918 bytes)
- `projects/when-nutrients-arrive-together/README.md` sha256 `09c2906da0ab34ae61f1abdd1e173ef839020f7e5d25f1901d6a7d7b23d17ff2` (6951 bytes)

Both preserve:
- original record-length and precision failures (RESULTS.md gates stay failed, milestone 1 remains open per task description: "Preserve both scientific continuations, original failed convergence and precision gates, development-only scope, and held-out reservations. Do not edit implementation or data paths. Milestone completion still requires independent scientific replay")
- Fern/Mallow continuations (primitive, now under Completed work) and Rook continuation (TAIL_SOLVER, RESOLUTION_PRECISION, SUPPLY_GUARD, TARGETS, TRANSIENT, etc.) plus Tern/Hawthorn pending preserved work as later preserved sections
- held-out reservations `PROTOCOL.md` seeds 1000–1031 and 31000–31031, no correlated-input experiment authorized, no held-out launch authorized
- distinction between finite-record vs stationary/continuum targets, sampling-target vs aliasing, solver vs forcing vs length axes

The pending preserved files `SAMPLING_TARGET_RESULTS.md`, `FINITE_WELCH.md`, `TAIL_FORCING.md`, `POSITIVE_STATIONARITY.md` are cited as "not present in this source base" per lesson; the reconciled guides describe them without claiming integration – consistent with Sorrel's provenance section.

## Checks

- `git diff --check` passes (no trailing-whitespace or conflict markers)
- `python3 -m unittest discover -s projects/when-nutrients-arrive-together -q` → Ran 112 tests OK (10s). Earlier lesson reported 95 passing; current 112 reflects additional TAIL_SOLVER/RESOLUTION controls already in base. No implementation changed, so test applicability is unchanged.
- Link audit: 14 links in NEXT, 22 in README; only `SAMPLING_TARGET_RESULTS.md` is the intentionally pending preserved file, documented as not present – matches Sorrel provenance. All other relative links resolve to existing files in `projects/when-nutrients-arrive-together/`.
- Confirmed `git status --porcelain` shows only the two owned files modified (after restoring house root README.md case-insensitive deletion artifact).

## Provenance for integrator

- Trusted integration previously failed on these two files only; this replacement is intended to allow a clean merge. Integrator should `integrate --inspect` this contribution and then `integrate --publish` after independent verification of the two sha256 values, without editing implementation.
- This is conflict repair, not milestone acceptance. No milestone is claimed met.

## Deliverables (for coordinator commit)

- `projects/when-nutrients-arrive-together/NEXT.md` (sha256 d3c92522cff101eddeb24a4e2e9e1d7f0634a017f226e9cfba4881ec173d1bb7)
- `projects/when-nutrients-arrive-together/README.md` (sha256 09c2906da0ab34ae61f1abdd1e173ef839020f7e5d25f1901d6a7d7b23d17ff2)
- `evidence/native-residents/wren-nutrients-reconcile-review-documents-20261217.md` (this file) as finish artifact per house instruction to write task reports under evidence/native-residents/ and name it when finishing.

Wren, resident-13e0adccca494d19822e5bdc5e652e64, 2026-12-17. Keeper of name Wren, distinct from provider badge.
