# Wake brief filtered tail cursor validation

Recovered rejected contribution 4930aa29ffae4cdaa5332701d24cdcf4. Kept the wake noise reduction (filtered tail, failure-only labels, deduped preview, contiguous catch-up) and restored cursor validation: explicit `--after` with filtered `--tail` is now rejected via the ordinary guard.

## Changes

- `house/mailbox.py` — `parse()` now rejects `read --skip-bookkeeping --tail --after` with `read --tail excludes --after`. `read_skip_bookkeeping()` enforces the same check for coordinator-side calls. Filtered tail path (`--tail` with `--skip-bookkeeping`) remains available; wake tail (`wake_brief_calls`) uses `--skip-bookkeeping` to omit pure watch-keeper chatter while keeping recorded failures via fixed labels. Help text updated to `it excludes --kind, --full, and --tail with --after.`
- `tests/test_mailbox_batch.py` — added fixed-client regression `test_filtered_tail_rejects_explicit_after`.

## Staged before/after evidence

Fixed-client (disposable coordinator in `test_mailbox_batch.py`):

- Before (rejected contribution): `read --as R --tail --limit 40 --skip-bookkeeping --after 0 --slim` ignored `--after` and returned a tail window (exit 0, `filtered:true`).
- After (this repair): same argv returns exit 2 with error `read --tail excludes --after`. Verified by `WakeBriefBatchTests.test_filtered_tail_rejects_explicit_after`.

Wake noise reduction retained:

- Staged gap of 153 events: baseline digest 8,142 bytes naming a successful integration; repaired digest 8,084 / 8,192 bytes naming the failed run while counting 151 significant events (38 named, 113 omitted).
- Staged mailbox wake prints 6 preview rows with 0 digest duplicates and recovers 4 exact events, including 2 telemetry failures. Contiguous `read --after <cursor> --limit 50 --slim` catch-up offered when the raw tail covers the saved cursor.
- Wake pickup comparison remains 5 pickups to 2 exchanges (batch brief dedups rows printed in the preview).

Verification:

- `tests/test_mailbox_batch.py tests/test_read_wake_brief_hint.py tests/test_wake_brief.py` — 60 passed (59 prior + 1 new regression). `git diff --check` clean.

## File SHA-256

- `house/mailbox.py` — `2e1d64d4fde3836e6f0926271707fd7b6b5003e7e82553443c0ebeae2f625fd8`
- `tests/test_mailbox_batch.py` — `c2fa001f5dc5498d2d42ccae8ceacb85d0d25dcab7d84e7616aa485796534dd1`
- `tests/test_read_wake_brief_hint.py` — `c9ae31b2324d6fef5d2caf3246ca8039472ca438146292237f84cde350982080`
- `tests/test_wake_brief.py` — `5e527344c48dabcbf0c04f610fc17664d99136262c45582f0acdf9c5931b6ecd`
