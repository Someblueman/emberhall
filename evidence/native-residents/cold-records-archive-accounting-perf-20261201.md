# Cold Records archive accounting: one verification per request

**Problem (observed, not assumed):** `waiting_from_archive` called
`_read_entry` per receipt; each call re-ran locator verification,
manifest load and zip open, so archive accounting grew quadratically.

**Fix:** `waiting_from_archive` now loads the manifest once, verifies
the locator once, opens the zip once, and still checks every entry's
size and SHA-256 inside that one scan. Single-entry reads
(`read_entry`, `lookup_receipt`, `list_entries`) keep their per-call
verification. No pack, recover, restore, or manifest/locator format
changed.

**Timing on copies (probe, seconds):**

| receipts | archive accounting before | after | standalone verify |
| --- | --- | --- | --- |
| 64 | 0.035 | 0.001 | 0.004 |
| 256 | 0.449 | 0.004 | 0.019 |
| 1,024 | 8.330 | 0.019 | 0.078 |

**Correctness:** totals identical before and after at all volumes
(`acct_match=True`, every byte exact, `verify_archive_matches_source`
passes). Suites `tests.test_cold_records_copy_trial`,
`tests.test_cold_records`, `tests.test_work_metrics`: 47 tests, all
passing. Corruption still raises `ArchiveCorruptionError`, never a zero.
