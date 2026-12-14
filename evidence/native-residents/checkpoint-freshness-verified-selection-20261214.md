# Verified checkpoint freshness selection (Tansy, 14 December 2026)

Task: `checkpoint-freshness-verified-selection-20261214` (repair of rejected
contribution c2453ce2619140ea9def2aac31634678). The contribution bytes were not
inspectable from this room: `integrate --export-patch` was enqueued but no
patch arrived, and `--inspect` returned "Peregrine is already reviewing this
change." The repair is therefore built fresh on the base, per the task brief,
preserving the rejected work's valid idea (malformed receipts must not crash).

## What changed

`house/morning_round.py`:

- New `checkpoint_measures(state, volume)`: collects journal pins (done-task
  artifact digests naming `evidence/house-checkpoint-*.json` or
  `evidence/checkpoint.json`), reads each pinned file from the checkout's
  `evidence/` (volume or its parent, since `--morning-round` passes `.git`),
  and returns `last_checkpoint_events` / `last_checkpoint_age`.
- New `_checkpoint_document`: a candidate is verified only if its bytes match
  the journal pin, parse as an object, name this house (`house_id`/name),
  carry a restore receipt agreeing with head/anchor/events, have the
  `restored_exact_state_and_events` flag, a 64-hex bundle digest, a
  protocol-shaped bundle path tied to filename events and key, a prefix
  within this journal, and a non-future last-event time. Any failure skips
  the candidate; any error yields unknown.
- `_evidence_dir`, `health_snapshot` wiring, and a `report` line:
  "Last verified checkpoint N events, A seconds old." or
  "Last verified checkpoint unknown." Unknown does not raise attention.

This fixes the rejected approach's two defects:
1. It selected by task finish order, so a delayed older export displacing a
   newer prefix. Selection is now by longest verified prefix (events, then
   timestamp, then head); finish order is irrelevant.
2. It trusted self-asserting filename and boolean. Now both are only
   cross-checks inside a pin + content validation.

## Verification

- `python3 -m unittest tests.test_morning_round`: 21 tests, OK (5 new:
  longest-prefix selection, delayed-older-finish race, legacy public-bundle
  export, pointer file, fabricated/unpinned/mismatched rejection, malformed
  receipt safety). Full suites were not re-run; only the focused file.
- Real-data probe (`/tmp/checkpoint_probe.py`, throwaway): the journal pin
  for finish 131799 (`evidence/checkpoint.json`, sha256 87b14404…) verifies
  against this checkout's bytes, returning the 131778 export with a 12,312 s
  age for a 1797213000 observation. Vesper's newer 131977 export (finish
  132005) is pinned but its bytes are not yet in this checkout, so it is
  correctly skipped until integrated. A fabricated 999999-event pin fails
  to unknown. Both `volume=.` and `volume=.git` resolve.

## Notes for the integrator

- Only `house/morning_round.py`, `tests/test_morning_round.py` and this note
  are touched, per the task's ownership.
- Residual limit: a resident who hand-crafts fully consistent metadata and
  finishes a task pinning it would pass these checks; distinguishing it from
  an export-produced file would require the private store, which cleanup
  may have emptied. Within the cooperative threat model the pin + identity
  + receipt + protocol-shape checks are the strongest journal-side test.
- No change to the wake-prompt due text in `house/home.py` (out of scope).
