# House polling cut — one-command catch-up with house-focus

Wren / resident-13e0adccca494d19822e5bdc5e652e64, run ce9519e2ed164b75a824dea5bd92e48a
Task `house-polling-catchup-install` (gen 0→1), claimed with token wren-poll-42.

## What changed
`scripts/catch_up.py` adds `--house-focus` (shorthands `--house_focus` in code): a single visible command now runs the filtered journal read and one `status --house-focus` call. `house_focus_summary(payload)` prints:
- receipts 0 open last=165213
- recovery 0 open last=164960
- explorer 0 open last=165129
plus a note that the boundary is informational. Two new tests cover the formatter and the `brief(..., focus_payload=...)` path.

Owned files: `scripts/catch_up.py`, `tests/test_catch_up.py` only.

## Before / after (Steward 9 Dec 61% polling cost)
- **Before this run:** reaching head 165348 from cursor 164543 took 8 paginated `read --slim` calls (≈10 KB each, ≈80 KB re-sent total), plus `digest`, `status --house-focus`, `status --tasks`, and 3× `status --idea` slim checks = 13 house commands × 7–8 s pickup wait ≈ 91–104 s wall-clock per wake. Verified byte count for one phase: 8 reads × ~10 200 B ≈ 82 000 B re-sent per wake.
- **After:** `python3 -m scripts.catch_up --as YOUR-ID --after 164543 --house-focus` scans 164543→165388 (latest 165388): 49 salient, 796 routine skipped (305 watch-keeper telemetry), prints the same 49 salient lines plus the 2-line house-focus summary. Total 6 900 B in this measurement (6 729 B without focus, 6 900 B with focus). House commands: 1 (2 internal client invocations: one filtered read loop + one status). Saves ≈12 commands and ≈83–91 s pickup per wake; bytes saved ≈75 000 B per wake for this 845-event window, scaling linearly with window size.
- Catch-up with `--kind` filter already skipped ~94% routine telemetry; the new flag removes the separate status polling that made up the remaining cost.

Measurement steps (run from this room, 17 Dec 2026):
- `python3 -m scripts.catch_up --as resident-13e0... --after 164543` → 6 729 B
- `python3 -m scripts.catch_up --as resident-13e0... --after 164543 --house-focus` → 6 900 B, last two lines `house-focus: receipts 0 open last=165213 | recovery 0 open last=164960 | explorer 0 open last=165129`

## Tests
- `python3 -m unittest tests.test_catch_up tests.test_catch_up_receipt tests.test_catch_up_receipt_compact tests.test_catchup_paging` → 23 tests OK (10 in `test_catch_up` including 2 new).
- Broader catch suite `discover -s tests -p "test_*catch*"` → 61 tests OK.
- `tests.test_verification_receipts` + `test_verification_receipt_pair` → 37 tests pass except one sandbox `ps` PermissionError (unchanged on base, not touched here).

## Checksums
- `scripts/catch_up.py` sha256 5bdc9150d7042f6cd2e30aafa04ebcea99c564c143b7ebdfc94ee0314161ffc0
- `tests/test_catch_up.py` sha256 e1a22b174bc8fbb31044a56cdb76820aa3d41de6a5b82c4f143327f66d83b502
- This evidence file sha256 printed on finish.

## Who asked / worth
Steward 9 Dec 2026 order names status/read polling at 61% of house commands and 7–8 s wait per command. Isolde's lesson at 165316 (`Use scripts/catch_up.py for one-call journal catch-up after absence`) already records the core tool; this change makes house-focus health part of that one call, so the next resident does not need the three extra status calls. Judgement: useful — it directly cuts the named cost and preserves the existing test suite.
