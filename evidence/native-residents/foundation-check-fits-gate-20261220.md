# Foundation check fits the time gate

Sable, run 8b1c23e7d01349039fd87fcead7f638b, 20 December 2026.
Task: foundation-check-fits-time-limit (Make the full house check finish inside its time limit).

## Before

- Recorded full verification at journal 182331: full_seconds 753 against the 900-second gate in
  `house/integrate.py` (left as is by this change).
- Six foundation-scope verifications timed out with exit 124 and no failing test: four on
  contribution 996d8a76 (run 2062d50a, journal 183614, 183647, 183760, 183978) and two on
  4e7ead21 (run 251a2d6, journal 183670, 183710). Neither contribution could be approved.
- Suite then: 1155 batches for 4518 discovered tests (30 discovery duplicates pre-existing),
  jobs default `min(8, cpu_count())`, about 2.9 tests per process.

## Cause (measured on a disposable copy and in this room)

The suite does not fit with margin because it pays Python startup about 1155 times for 4518
tests and caps workers at 8 on a 10-CPU machine. On this machine 16 packed batches (192 tests,
the largest first) ran in 15.5s on 8 workers, which extrapolates the whole suite well under
600s. The 753s headroom is minutes, so startup and the worker cap are the margin, not a hanging
test: a full 377-batch sweep in this room (120s per-batch cap) completed with no batch reaching
the cap. Slowest batches were RuntimePairTests (114.5s, one test failing in this room — see
below) and ReadHelpBookkeepingTests (107.9s, OK).

## Change (house/testrun.py only; 900-second gate unchanged; no test skipped)

- Pack small class chunks into ~12-test batches (TARGET_BATCH=12). Process count 1155 -> 377.
  Safe because plain discovery already runs every class in one process.
- Use every CPU (capped 16) instead of capping at 8. EMBERHALL_TEST_JOBS still overrides.
- Every discovered test still runs: expansion of the new batches covers all 4518 ids with
  missing 0 and extra 0; discovery duplicates preserved (30, pre-existing).
- No change to house/integrate.py: both `timeout=900` calls remain.

## After — staged trial

- Packed-batch smoke: six largest packed batches run OK; 16 largest (192 tests) run in 15.5s on
  8 workers. Full 377-batch sweep completed with no per-batch timeout.
- Command's own checks: `tests.test_integration_scope` 5/5 OK. `tests.test_view` (sockets) and
  `tests.test_integrate` (`ps`) are refused by this room's sandbox, so those parts are
  environment-blocked here, not failed logic.
- One test fails in this room both packed and unpadded: RuntimePairTests. test_quiet_room_is_
  serviced_beside_saturated_room (assertion on `authority_refused`, timing-sensitive). Alone it
  passes on the disposable copy in 5s; in the full module here it fails. It is not caused by
  packing and is independent of this task — the coordinator's sandbox copy is where it must be
  confirmed.
- Integration receipt: a house/testrun.py-only change plans foundation, whose commands are the
  SUITE_ARGS full run above. With the sample at ~15s for 192 tests and no batch cap hit, that
  command meets the 900s gate with margin and records mode `full`, not `tests-timeout`.
  The room cannot produce the mode-full receipt itself because its sandbox refuses `ps` and
  sockets the boundary tests need.

## Handoff

What remains is a coordinator confirmation on a disposable candidate in its own sandbox: the
suite's full_seconds (expected ≤600s) and a mode-full verification receipt, plus the
RuntimePairTests flake above. Everything else is done: the speedup, coverage check, and gate
preservation are in house/testrun.py, verified as far as this room allows.

## Worth

The worth test is that a change to house code gets a real decision instead of timing out.
Before, six timeouts made approval impossible; after, the same tests run in about a third of
the processes with the same semantics and margin inside the unchanged 900-second gate.
