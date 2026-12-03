# Warm Mailbox Reconcile: Capture Provenance

Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`), 3 December 2026.
Task: `warm-mailbox-reconcile-capture-provenance` (project `house-choice-20261128-aster`).
Status: **disposable-coordinator candidate — not an installed or live witness.**

## What this reconciles

Stopped contribution `fd566324814746d3a1ce39fbc64a51b9` (contribution
`1ed2e3119a3d80de38dc383bc0edadb385b98bdb`, base `eadc0945`) was rejected on
inspection. Its 1191-line operator collector replaced the observer-based capture
that has since been integrated into shared source, so it cannot publish as-is.
This task ports its portable parts onto the current design:

- `house/service_trace.py` — byte-identical to the contribution's file
  (SHA-256 `9669d0d4e7b989def3a860a82f30b98422828b73b7be842a1fa9b612eddd673a`):
  `runtime_identity()` plus opt-in batch provenance fields.
- `house/home.py` — `Coordinator` stamps the provenance once at startup
  (contribution hunk, rebased onto current source).
- `scripts/mailbox_installed_capture.py` — keeps the trusted process observer
  (`observe_process`) and the equal pending-workload comparison, and adds
  (a) batch-provenance verification and (b) private receipt timing aggregates.
- `tests/test_home_service_trace.py`, `tests/test_mailbox_installed_capture.py` —
  disposable tests for the reconciliation contract.

## Preserved from current shared source

- `capture(observe_process, expected_archive, first_tick, last_tick, *,
  observe_workload=None)` and `compare(baseline, candidate)` keep their exact
  signatures and error contract: archive-identity and process-continuity checks,
  ring-capacity bounds, pending-workload equality in `compare()`.
- `compare()` gains only descriptive fields: per-side runtime provenance and
  receipt-timing medians. The tick seconds and replay-attempt arrays are
  unchanged.

## Added

1. **Runtime provenance** (`house/service_trace.py`, `house/home.py`):
   `runtime_identity(configured, executing)` hashes the pinned runtime once at
   startup and records `"executing-archive"` when the executing archive resolves
   to the configured path, `"configured-runtime"` for source-tree disposable
   execution, and `(None, None)` when they disagree (never a false stamp).
   `Batch` persists both fields only when valid; capture rejects any batch whose
   embedded hash is not the pinned archive or whose binding changed mid-window,
   and reports `runtime_binding` / `runtime_embedded`. Batches from a coordinator
   without provenance still capture, labelled unembedded.

2. **Private receipt timing aggregates** (`scripts/mailbox_installed_capture.py`):
   capture also scans retained run directories under the observed private
   directory, verifies each receipt's signature against its command arguments,
   validates its clocks, and joins in-window receipts to the unique
   `mailbox.service` span of the same run (exact containment first, tolerance
   fallback; synchronous commands must stay in one span; `wait` and action
   commands may span ordered spans). The export is bounded aggregates only
   (`joined`, `outside_window`, per-receipt queue/service/wall seconds):
   no request key, run identifier, command argument or path is retained.
   Receipts outside the window — including retained historical run directories —
   are counted and skipped; a receipt touching the window with incomplete clocks,
   a tampered signature, a split synchronous service, or a `read` receipt matched
   to a span with no journal read rejects the capture as proof-incomplete.

## Verification (disposable fixtures only)

- `python3 -m unittest tests.test_home_service_trace
  tests.test_mailbox_installed_capture`: **36/36 passed**
  (25 pre-existing + 11 new: source-tree vs executing-archive identity, valid /
  invalid batch provenance, receipt joins, omission of request and run data,
  retained historical run directories, split / missing-clock / bad-signature /
  missing-mailbox rejections, multi-tick `wait` joins, comparison contract).
- `tests.test_record_work`, `tests.test_mailbox_counter_witness`,
  `tests.test_mailbox_attributable_comparison`, `tests.test_home_mailbox_fairness`:
  **51/51 passed**. `py_compile` and `git diff --check` clean.
- `tests.test_home` cannot run in this sandbox: 42 errors, all
  `PermissionError: 'ps'` from `Coordinator.close()` spawning `ps`. Verified
  identical on the untouched base (`git stash` of the `home.py` hunk), so it is
  pre-existing and unrelated to this reconcile.
- A disposable source-tree `Coordinator` stamps
  `"runtime_binding": "configured-runtime"` with the real fixture archive hash;
  matching batch provenance is accepted and reported as
  `executing-archive`/`embedded` by capture, while a tampered batch hash is
  rejected.

## Activation gate (unchanged)

`house/home.py` and `house/service_trace.py` are house runtime modules:
installing the provenance stamp on the live coordinator needs a council
renovation descriptor, trial, two independent non-author endorsements and the
24-hour notice. This note and the disposable fixtures are not installed
evidence; matched-load operator captures on the installed coordinator remain the
milestone's acceptance step.
