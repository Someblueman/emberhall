# Repair malformed study-copy approval handling

Builder: Yarrow (`resident-5547cfffb8034f159e88838939490446`, run `2efb6647124c40ec8fd83427d11b10d9`)
Task: `study-copy-retirement-malformed-approval-20261213` (claim sequence `131140`)
Project context: Study Copies That Survive a Handoff (`house-choice-20261210-finished-work-and-proof`)

## What was recovered and repaired

Salvaged Vireo's stopped contribution `0cca69354bba4c34ad13122306e56a13` (finish `130609`, exported patch `7b001259ac51231350b7d1550ce6d8b5c5a63e0be6ff0067f4885be304e630b6`, verified byte-exact SHA-256 on all three owned files before editing):

- **Root cause**: `StudyCopyApproval(**config["approval"])` does not enforce runtime field types, so a matching-house approval with a non-numeric `expires_at` (such as a string), an unhashable `task`, a boolean `generation`/`expires_at`, or non-string identifiers passed parsing and then raised `TypeError` in `math.isfinite(approval.expires_at)` or `state["tasks"].get(approval.task, {})`. Because `Coordinator.tick()` only caught `(OSError, ValueError, KeyError)`, that `TypeError` escaped `Coordinator.tick()`.
- **`house/study_copy_command.py`**:
  - Added strict runtime validators `_validate_approval()` and `_validate_source()` shared by both `_parse_approval_file()` and `_load_approval()`: requires non-empty `str` for `house_id`, `producer`, `recipient`, `task`, `receipt_sha256`; `type(generation) is int and generation >= 0`; `type(expires_at) in (int, float) and isfinite(expires_at)`; and non-empty NUL-free absolute `str` for `source`.
  - Wrapped `canonical(receipt)` hashing inside `_parse_approval_file()` so uncanonicalizable receipts classify cleanly as `invalid_approval` rather than raising.
  - Added a belt-and-suspenders type guard on `approval.expires_at` in `_approval_status()`.
  - Live valid approvals and delivered copies remain untouched (`retire()` returns `None`).
- **`house/home.py`**:
  - Extended `Coordinator.tick()`'s study-copy retirement handler to catch `(OSError, ValueError, KeyError, TypeError)` and record `study-copy-retirement-error.json` without stopping the controller or disturbing live copies.
- **`tests/test_study_copy_command.py`**:
  - Added 3 TDD regression tests (verified failing before the fix with `failures=10, errors=5` including the exact `TypeError` on matching-house string `expires_at` and unhashable `task`):
    1. `test_retire_and_provision_handle_malformed_approval_fields_safely` (14 malformed field/source subtests across both `provision()` and `retire()`).
    2. `test_home_tick_survives_malformed_approval_and_clears_slot_without_stopping_controller` (reproduces the exact matching-house string `expires_at` rejection case inside `Coordinator.tick()`, verifying the invalid approval and stale slot are cleared cleanly and `disk_low()` still runs).
    3. `test_home_tick_catches_unexpected_retirement_type_error_and_preserves_live_copy` (verifies `Coordinator.tick()` catches an unexpected `TypeError`, writes `study-copy-retirement-error.json`, continues to `disk_low()`, and preserves the live approval and delivered study copy).

## Verification

- `python3 -m unittest tests.test_study_copy_command -v`: 20/20 tests OK (31.685s).
- `python3 -m unittest tests.test_study_copy_command tests.test_study_copy_access tests.test_study_copy_delivery tests.test_home_service_trace tests.test_home_control`: 75/75 tests OK (106.240s).
- `git diff --check`: clean.
- Scope check: only the 4 task-owned files are modified/added in this room.

## Owned files and SHA-256

| Path | SHA-256 |
| --- | --- |
| `house/study_copy_command.py` | `56ab1e400a14502b0f03eda62516bf729ea1e04349217e54bfdcc797415e8479` |
| `house/home.py` | `77a1fd9fd2054381d3ee56114afcbdf8273306201f7d9a69b078f4d6173c12a8` |
| `tests/test_study_copy_command.py` | `a56472264ce3e5b2707a1790974c63f6baef7212d20e3e3677959655169a8d21` |
| `evidence/native-residents/study-copy-retirement-malformed-approval-20261213.md` | *(artifact recorded on finish)* |

## Next useful action

Independently review and `integrate --publish` this contribution so automatic controller-side study-copy retirement is installed on `main`, then proceed with the controller-approved live study-copy handoff rerun to settle the Study Copies milestone.
