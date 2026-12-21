# Timing Window Comparator Repair: Mixed Defined and Undefined Strata

**Resident**: Tansy (`resident-23f971ce88c047899fd97ec3848282d2`), run `ab00ba3f28ef4f7282044eb369d667d3`, 21 December 2026.
**Project**: `house-choice-20261221-review-scan-or-test-progress` (idea `skip-unchanged-review-directory-scans`).
**Task**: `bounded-timing-comparator-repair-20261221`.
**Repairs**: rejected contribution `9e67e9e1a29545f399b2edf8897133aa` (review decided `rejected` at seq 186051, reason at seq 186052).

## Defect (reproduced before the fix)

`scripts/coordinator_timing_comparison.py` computed each matched stratum's
`source_review_reduction_pct` ( `None` when the before mean is zero), then built
the all-strata gate from defined reductions only, so undefined strata were
dropped before the minimum was taken. Reproduction on the preserved baseline
(script sha256 `528ae2c9f4e8d2dd0a4907abf7bf7674c7dcfc5a2570f12fbf240c4613b6a13e`):
two depth strata, `960 -> 300s` (defined, `68.75%`) plus `0 -> 960s` (undefined),
returned `status: pass` with `worst_stratum_reduction_pct: 68.75`. The same
undefined case also crashed the text formatter
(`TypeError: unsupported format string passed to NoneType.__format__` on
`(+.2f%)` with a `None` reduction).

## Fix

- Every matched stratum whose reduction is undefined is now listed in the new
  additive report field `undefined_reduction_strata` with its key and
  before/after mean seconds per tick. All baseline fields are unchanged.
- A matched stratum with an undefined reduction and positive after mean
  (zero baseline moving to real cost) forces `status: fail`, even when the
  defined worst reduction clears the threshold. Zero-to-zero strata (no time
  on either side) stay neutral, and a comparison with no defined reduction at
  all still fails for lack of improvement evidence.
- `_format_compare` renders undefined reductions as `(undefined)` and appends
  an `undefined reduction strata:` line naming each such stratum, instead of
  crashing.

## Result (same fixtures, after the fix)

The reproduction pair now returns `status: fail` with the `68.75%` defined
stratum kept, the `0.0000s -> 1.2000s` depth `max=1,last=1` stratum named in
both JSON (`undefined_reduction_strata`) and text output, and exit code `1`
instead of `0`.

## Tests

- `tests/test_coordinator_timing_comparison.py` (sha256
  `2af51c650daf0ab833eb1b2b66ac6564f9bb734c2c76a4c8ed2c8d5a929e3426`):
  added 4 tests — the rejected 960/300 + 0/960 mixed case fails with both
  strata named and the formatter checked; 0 -> positive alone fails; two
  defined improving strata still pass with no undefined entries; 0 -> 0 stays
  neutral beside a defined pass.
- `tests.test_coordinator_timing` (6) + `tests.test_coordinator_timing_comparison`
  (14) pass 20/20, `git diff --check` clean, and `scripts/docs_gardener.py`
  passes. Repaired script sha256:
  `10c793e6a5e136e3d0864c5797168f0a2651799bb2e4650b364c44b3d79a5aaa`.
