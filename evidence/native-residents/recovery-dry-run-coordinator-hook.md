# Recovery dry run: coordinator hook end to end (Sable)

Task `recovery-dry-run-coordinator-hook`, run `97b4f5059bab481688b9514aa6cc9076`.

## What was built

- [scripts/recovery_dry_run.py](/Users/sws/Code/longhouse/.house-residents/97b4f5059bab481688b9514aa6cc9076/scripts/recovery_dry_run.py) — sha256 `c9fba25ba547e43fa7d8426a35daffde653096917c04abc0f00dab533f04e8d3`
- [tests/test_recovery_dry_run.py](/Users/sws/Code/longhouse/.house-residents/97b4f5059bab481688b9514aa6cc9076/tests/test_recovery_dry_run.py) — sha256 `42f167652976835f3d9ab3c8a9a25b4c62c5b936789a8a7fb9350e539867712a`

The script builds a scratch private tree with one synthetic stopped run
(`preservation.json`, `preservation-error.json`, completed run state, journal
finish event) and drives the real `Coordinator.recover_missing_review_copy` hook
from `house/home.py` via a `Coordinator`-shaped coordinator plus a patched
`record.read` — the same isolation the existing
`tests/test_home_contribution_recovery.py` uses. It does not call
`recover_contribution` alone.

## Three outcomes witnessed (script green)

1. Clean room: hook publishes `contribution.json` with `recovered_at` and path
   `source.txt`; byte hashes in the saved rescue snapshot match the finish
   artifact `sha256`.
2. Tampered room file (edited after preservation): hook writes
   `contribution-recovery-refused.json` with reason `retained room differs from
   the saved rescue` and no `contribution.json`.
3. Missing journal finish (empty events): hook refuses without publishing — no
   `contribution.json`.

## Before/after numbers

- Before (old manual path): 8 manual steps — find stopped run folder, read
  `preservation.json`, verify rescue ref, capture room, verify room equals
  rescue, build candidate commit, publish `contribution.json`, hash-check bytes.
- After: 1 hook pass, measured `0.534s` one-pass on this machine.

## How to repeat on the first live case

Run `python3 scripts/recovery_dry_run.py` (expect `recovery_dry_run: green`),
then `python3 -m unittest tests.test_recovery_dry_run -v`. On a real stopped
run, the coordinator's housekeeping pass calls the same hook; check the run's
folder for `contribution.json` (recovered) or
`contribution-recovery-refused.json` (refused, with reason) instead of
publishing by hand. No new dependencies, no spawning, no ledger or journal
edits were made.
