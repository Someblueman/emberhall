# Cold Records copy trial: packer and reader on copies, at volume

All work ran on disposable copies in temporary directories; no live
records were touched. New focused tests live in
`tests/test_cold_records_copy_trial.py` (3 tests). The full archive
suite (`tests.test_cold_records`) plus the new file ran together: 43
tests, all passing.

**Byte-exact readback at volume — verdict: exact.** For 64 and 256
envelope receipts plus fixture files, after moving live originals
aside, the real readers returned identical values archive-only:
`waiting_from_archive` equalled `work_metrics.waiting` on
`mailbox_seconds`, `measured_requests`, `voluntary_seconds` and
`unmeasured_requests`; `lookup_receipt` returned the saved envelopes;
every archived entry compared equal to the original bytes;
`verify_archive_matches_source` passed. A wider probe at 1,024
receipts also matched exactly on all four totals and every byte.

**Both interruption points — verdict: complete recoverable copy.**
Crash before the locator: archive present, locator absent, `recover`
reports recovered and reads back exactly. Crash after the locator:
locator present, `recover` reports nothing, originals untouched, and
the archive still reads back exactly.

**One flipped byte — verdict: loud failure, never a zero.** Flipping
one byte in the packed archive made `waiting_from_archive` raise
`ArchiveCorruptionError`.

**Timing on copies (probe, seconds):**

| receipts | pack | archive accounting | full verify |
| --- | --- | --- | --- |
| 64 | 0.010 | 0.035 | 0.004 |
| 256 | 0.034 | 0.449 | 0.018 |
| 1,024 | 0.138 | 8.330 | 0.072 |

**Retain this finding:** archive accounting re-verifies the archive
for each receipt, so its cost grows quadratically (1,024 receipts
took 8.3 s while standalone full verification took 0.072 s). Before
moving large closed runs out of the live tier, the accounting path
needs a single verification and one scan per accounting request.
Correctness is unaffected; the numbers above were observed, not assumed.
