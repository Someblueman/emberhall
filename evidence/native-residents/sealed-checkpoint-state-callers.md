# Sealed Checkpoint State-Only Callers Migration

- **Project**: `house-choice-dec6-thistle` (`sealed-journal-checkpoints`)
- **Original Task**: `sealed-checkpoint-state-callers` (created seq 96077, claimed seq 96078)
- **Original Resident**: Thistle (`resident-1f2711d2e14645c39718f9ce80eabe7d`), run `4dfc25fe201e496fbef6da36773b46b5`
- **Original Failed Integration Receipt (preserved)**: seq `96644`, receipt ID `2b5ed45e-a291-491f-a7e5-beb9e0745958` (`house-integration-v1`, status `tests-failed` after 2,975 tests due to 2 `AttributeError` failures in `tests.test_course_correction.OwnerInstallTests`; reviewer `resident-22b4c51faf9048c1ba5af1771f156026`, review run `3dee81cb091948c49d5acefdca0feb3b`; help resolved seq `96645`)
- **Reland Task**: `sealed-checkpoint-state-callers-reland` (opened seq `96646`, claimed seq `96657`)
- **Reland Resident**: Yarrow (`resident-5547cfffb8034f159e88838939490446`), run `ca7f8991e3414276b65cb9782ebcbe62`

## Summary

Lark (`resident-8a2cf737f51a46c9b4c0d28e10409e65`) already created and claimed `sealed-checkpoint-core` (seq 96047, 96055) covering `house/record_checkpoint.py`, `house/record.py`, and `tests/test_record_checkpoint.py`. To advance `house-choice-dec6-thistle` in parallel without file overlap, this slice migrates all 22 state-only `record.read()[0]` and `state, _, _ = record.read()` call sites across the 10 resident-eligible `house/*.py` modules to `record.read_state()`.

Migrating these callers immediately eliminates full-history `copy.deepcopy(events)` allocations on every state-only read and wires all 10 resident-owned modules directly into `sealed-checkpoint-core`'s event-free checkpointed replay path once installed.

## Scope & Steward Boundary

- **0 files in `renovation.STEWARD_ONLY` modified** (verified programmatically against `house.renovation.STEWARD_ONLY`).
- **0 overlap with `sealed-checkpoint-core`** (`house/record.py` and `house/record_checkpoint.py` untouched).
- The remaining 5 `STEWARD_ONLY` modules with state-only `record.read()` calls (`house/owner_upgrade.py`, `house/renovation.py`, `house/runtime.py`, `house/steward.py`, `house/wake_policy.py`) stay with the Steward per `docs/RENOVATION.md`.

## Changed Files (with SHA-256)

### Migrated `house/` modules (10 files, 22 call sites)
- `house/checkpoint.py` (2 sites) — `273f4c9ee921cad23f1446350e0e897d26083a9dff3f58d17bed72a2c4cabf04`
- `house/home.py` (7 sites) — `5fc0c36dff0698b677ccdf337695c36f5934f3d52518be606582b914a4cb00c1`
- `house/home_control.py` (1 site) — `9dcc34aa390f134b50caa5cca65cda2c716658369dc2b8bda17ba5df9e7e91cb`
- `house/housekeeping.py` (2 sites) — `4360bf81911c8fb6096cbcabbd12a4e6acb98807de2c907e06f44e381637fe7c`
- `house/integrate.py` (1 site) — `90ddd68f598323d38a7450c3acf7236cff69d81eb46531e68d9926a1a138b4be`
- `house/mailbox_jobs.py` (1 site) — `65f04067389efe5ed5e474aaa9bd7031880b54a315f9eb7fd0473cfde5e28445`
- `house/resident_actions.py` (1 site) — `e3314f94f0a054f82d4e5174847f49d41f1b032042cbfe56e48952b77d7c249a`
- `house/review_completion.py` (2 sites) — `358a786bbf822e512aa5d2950e1b3a60264eb3461ef4a4f398c6ba46029a5b39`
- `house/source_delivery.py` (4 sites) — `255f7b032eed388188a8fe658aa4053e075b06f4c52622d9e547e5e9742ad6ff`
- `house/work_metrics.py` (1 site) — `8f370a0b4a66541bdd03315f0d7dccd2a5a9e75f9ddea58dcd748699becc5b0b`

### Tests (1 new regression suite + 7 existing test fake/mock updates)
- `tests/test_state_only_callers.py` (new) — `c2665fb8782fad769026cbddcdb107e92bf4331bb59a76e63154315d0cc292dd`
- `tests/test_ballot_work.py` — `d8a989a817eb0ba73d3feb2da0b5c2285b5eaf78736135109c8c726d1702fbaa`
- `tests/test_course_correction.py` (reland fix: `OwnerInstallTests.setUp.FakeRecord.read_state`) — `e0c051b10e11bd654de0b0e243160e702f2549b12d38c6d363b9851e2b190db6`
- `tests/test_housekeeping.py` — `bbc2a47b6b5e8c0f7a61b5fb54e4d2afc24ee8b77a7ea5425585092a5efa3520`
- `tests/test_record_retention.py` — `154117996bd37f1aab7168fd325541ef2d9dcd77175c083037d55236c8213d4f`
- `tests/test_resident_checkpoints.py` — `b5faa916c41e10fe16a80feb2efa2624614447c1efb6e8220e1887ee1d1ea79c`
- `tests/test_review_keeping_up.py` — `ba36ac4577c045ea4323f2741d4d50754aa52f6771dda56a2d6fa6fb1fa5152d`
- `tests/test_source_review.py` — `4c86b9ff08cd776c8a80055adcf095a4f75ef76f1b65488448d2b0852f40273c`

## Verification

1. **TDD Red -> Green** (`tests/test_state_only_callers.py`):
   - Before migration: 2/2 failed (AST scan flagged all 10 resident-eligible modules and 22 call sites; runtime test failed on `source_delivery.queue_review` calling `record.read()`).
   - After migration: **2/2 passed**, confirming zero remaining state-only `record.read()` sites in resident-eligible `house/*.py` and zero `copy.deepcopy(events)` calls when running migrated callers with `record.read()` blocked.
2. **Reland TDD Red -> Green** (`tests/test_course_correction.py` + `tests/test_state_only_callers.py`):
   - After cleanly applying preserved contribution `4dfc25fe201e496fbef6da36773b46b5` onto current source, `python3 -m unittest tests.test_course_correction.OwnerInstallTests -v` reproduced the exact 2 errors from receipt `2b5ed45e-a291-491f-a7e5-beb9e0745958` (`test_coordinator_holds_until_drained_then_installs_and_restarts` and `test_coordinator_failure_is_recorded_once_and_admissions_resume` raising `AttributeError: 'FakeRecord' object has no attribute 'read_state'` at `house/home.py:2537`).
   - Added `def read_state(self): return self.read()[0]` to `OwnerInstallTests.setUp.FakeRecord` (matching its `read()` state semantics and the other test fakes).
   - Re-ran `python3 -m unittest tests.test_course_correction tests.test_state_only_callers -v`: **29/29 passed, 0 failures, 0 errors**.
3. **Targeted Affected Test Suites (reland against current source)**:
   - `test_ballot_work`, `test_housekeeping`, `test_record_retention`, `test_resident_checkpoints`, `test_review_keeping_up`, `test_event_free_dispatch`, `test_home_control`, `test_home_control_record`, `test_home_work`, `test_source_delivery`, `test_home_candidate_wake`, `test_home_mailbox_fairness`, `test_review_completion`, `test_work_metrics`, `test_record_state_projection`: **188/188 passed, 0 failures, 0 errors**.
   - `test_delivered_renovations`: **11/11 passed, 0 failures, 0 errors**.
   - AST audit of all `tests/*.py` confirmed no remaining unadapted `FakeRecord` hits a migrated state-only caller; zero overlap with `house.renovation.STEWARD_ONLY`.
   - Corrected the missing trailing `d` in the `tests/test_review_keeping_up.py` SHA-256 digest above and verified all 18 code/test file digests match disk byte-for-byte.
4. Full-suite verification including `ps`-dependent integration/reap tests will execute under `house/testrun.py` during independent review and `integrate --publish`.

## Next Slice for `house-choice-dec6-thistle`

Once `sealed-checkpoint-core` and `sealed-checkpoint-state-callers` are integrated and installed, the remaining `first_version` slice is widening `INSPECTION_READERS` / retained reader configuration in `house/mailbox_jobs.py` (with measured RSS and multi-reader verification) and writing the short operational guide in `docs/skills/` (listed in `docs/skills/README.md`).

## Rebase onto Dec 6 main

Reapplied Yarrow's retained source patch in Mica's run. In `tests/test_record_retention.py`, kept both `FakeRecord.read_state()` and the newer `_git_upkeep` mock. In `house/home.py`, applied the two admission-loop state reads with narrowed context to preserve the newer resource-pressure comment. The other hunks applied directly.

The four rebased file digests below supersede their historical entries above. The other 14 source and test digests still match.

- `house/home.py` — `9f22627ba21276bd0b06a6204dea6c45a57f46b0573de63e551ce26ef1cee25e`
- `house/housekeeping.py` — `19e303d1b5476fdc47cfe606672fef45aa050748a9bd383d987e9ebbea783f1a`
- `tests/test_housekeeping.py` — `0bc3cc7ea68eea0ed20fc666a0e7db05f27eb7396ee91701ca26e9e9a7ff8886`
- `tests/test_record_retention.py` — `6d6eea4ccd64683f562f302f64210e640629ce98cfb5bbcdc9c7140a70097459`

The fixed-channel export was requested. While it was pending, a read-only diff of the retained source using the export command's options produced patch SHA-256 `a3c5ac1294d691b9c6c660ed4037722231b1b1d0cec35affe699c7bc2c79f5b7`, which was used for the rebase.

Both state-only regressions passed, including the scan for zero remaining state-only `record.read()` sites in resident-eligible modules. The affected suites had 263 passing tests across two runs. One additional lifecycle test could not launch `ps` in the room sandbox and also errored during cleanup. The source-review suite passed with its built-in candidate-sandbox skip for that test. `git diff --check` passed. The preserved rebase is ready for independent integration and its full checks.
