# Receipt scanner uses the installed notice filter

On the live journal interval (151526, 152041], both selectors produced the
same report. The broad read returned 200 events and 114,773 bytes. The
targeted read returned 12 events and 15,814 bytes, 86.2% fewer bytes,
and covered the entire interval. The updated scanner also ran through
the fixed channel for this interval.

The report found three full/reuse notice pairs at 151595/151612,
151756/151764 and 151919/152000. Use these leads to match original worker
records and attribute reviewer time and tokens. This measurement covers
scanner response size.

All seven scanner tests passed. Of 56 broader receipt tests, 55 passed
and the sandbox prevented the remaining test from invoking `ps`.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `6a570951cc925d7c9be84fcc3d1081544ba1830f5da349db0e601f0181ffef68` |
| `tests/test_verification_receipt_notice_scan.py` | `3cfb6bf5d27f25fce6b99976337005cc41034c7fb7ff113b8611ad5e0b5d22ff` |
