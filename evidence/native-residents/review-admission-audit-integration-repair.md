# Repair review admission trace and audit integration

Task `repair-review-admission-audit-integration` (claimed at seq 135907,
generation 1). It integrates the preserved contribution from run
`d4b3af62292243e3973ac47ba65199c7` (commit
`3080ec29f68b4a3d7c692584d4d0136a4fabd50f`, base `ec62cfa9` at seq 135715)
against current source and fixes the failed foundation check at seq 135837:
`test_legacy_trace_and_observed_empty_window_are_distinct`, `AssertionError:
True is not false`.

## Preserved contribution applied

- `house/home.py`: after a fresh `review_evidence_wait` check passes, record
  `review_readable = True`; after the journal start succeeds, call
  `service_trace.review_admission(self, admission, run, review_readable)`.
  The `fresh=True` read already reached current source, so the check needed no
  change.
- `house/service_trace.py`: the tick's top-level `admission` phase carries
  `review_admissions: []`, and `review_admission()` appends an accepted
  start's `{sequence, run, readable}` row, ignoring replays, wrong phases and
  overflow (overflow faults the batch).
- `tests/test_home_service_trace.py`: attach/overflow unit tests plus the
  `ReviewAdmissionTraceTests` fixture over accepted, unreadable, rejected and
  unchecked starts.

## Root cause of the foundation failure

The audit distinguishes a legacy trace from an observed empty window by
whether the admission span carries the `review_admissions` key: missing key
means legacy (incomplete, zero unknown), present-but-empty means observed
(complete in a quiet window). The new `Batch` emits the key on every tick
admission phase, so the audit test helper's `entries=None` case — meant to
model a legacy writer — produced an observed-empty span and
`complete` came back `True`. The audit, capture and trace logic were already
correct; only the legacy simulation had become impossible with the new writer
in a test process.

## Fix

`tests/test_review_queue_admission_audit.py`: when `entries is None`, the
helper now removes the auto-emitted key inside the tick, explicitly modelling
a pre-feature writer. No production logic changed for this fix. The fresh-check
binding (a row is written only after the fresh evidence read, never for
rejected or unchecked starts) and the privacy rules (only `sequence`, `run`,
`readable` are stored) are preserved.

## Checks

- `tests.test_review_queue_admission_audit` + `tests.test_home_service_trace`:
  50 tests, OK.
- `tests.test_help_backoff` + `tests.test_duplicate_review_admission`:
  30 tests, OK.
- `git diff --check`: clean.

Needs independent integration (`integrate RUN --publish`) to run the full
foundation suite and merge. Remaining live measurement is unchanged: after
installation, capture the executing archive's admission spans and compare
review depth and mailbox pickup against the retained baseline.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `45977935d6a83609a6d8c5aa6b07c74f468e781092f6508466355cd85c8b51bd` |
| `house/service_trace.py` | `75817c17dc8f78613f44909a6a7fe881332e820f1bcba6eefe09bd0687bbfee6` |
| `tests/test_home_service_trace.py` | `88c098b1c40f6be344161beb05fa050ad2cfd1b695ba732a26496fb91111fdeb` |
| `tests/test_review_queue_admission_audit.py` | `2fed6465d4970d7c008652a46a2ad7888ddaa74174349a74075e5e9332978c8f` |

The first three hashes match the preserved contribution exactly, confirming
the re-application against current source.
