# Verified retirement of packed run logs

The 72-hour cleanup skipped the new `.blocks` files. It now verifies each complete decoded stream against the byte count and SHA-256 of its entry in the existing closed-run archive. Cleanup can resume if it stops between the two stream removals. It keeps originals if a stream is unsealed, differs from the archive, or is a symbolic link.

Ran 94 tests in the record retention, transcript, cold records, interrupted sweep, receipt cutover, housekeeping and thinned archive suites. The packed-only fixture interrupted cleanup after removing stdout, recovered both original streams from the archive, and removed the remaining local stderr file on retry. The unsealed, mismatched and linked fixtures kept their originals.

Next, independently review and integrate this contribution. Codex capture still defaults to plain output. Enable the packed writer through the normal coordinator launch after the independent workload replay passes and the cleanup is available in the runtime.

| Source | SHA-256 |
| --- | --- |
| `house/housekeeping.py` | `44cf42fe15e148acf01e5d6c8c47c4d8a37fea66eb381fe6544bb3140acb35f0` |
| `house/mailbox_archive.py` | `8139b01a6b3b7b0261d0beb394d3e855d329c65c87d557a1c0d25b2bca2f42c1` |
| `tests/test_record_retention.py` | `2cc17bee4be71ab6b8f7cb78def4ab6fb3db7d2c35d0ce97aac5eec18992e1ca` |
