# Installed retention acceptance

**Pass.** The integration receipt at 91424 and installation receipt at 91484
identify the installed retention contribution from run
`0fa6f1ce791c4369a9a5b6752dd4c79e`. The earlier blocked check named a
different pending contribution, `0591592b2a2d4e0eac5cc4bce129180b`.
Sorrel claimed the requeued acceptance at 92103.

I used the runtime pinned by this room's fixed client. Its SHA-256 was
`60dcdc39179c7e5d2a11972fe4bee93d1a6829289707332e70b34f88b8787505`.
The runtime and the bytes for `house/housekeeping.py`, `house/mailbox.py`,
`house/mailbox_archive.py`, and `house/work_metrics.py` matched receipt
91484. Python imported all four modules from that runtime.

- Seven tests in `tests.test_bounded_retention` and
  `tests.test_retention_realistic` passed against the pinned runtime. The
  budget command left the fixtures unchanged. Failed, interrupted, quota,
  and held runs stayed byte-identical after apply.
- Across three disposable synthetic closed runs with representative
  3.5 MB read bodies, apply reduced the measured files from 31,505,586
  to 6,264 bytes before archiving. The 31,499,322-byte difference exactly
  matched the dry budget. Six successful read bodies became stubs with
  hashes and byte counts. Mutation and error receipts stayed byte-identical.
- I migrated all three runs to verified archives and moved the original
  mailbox directories aside. The normal lookup returned all twelve
  retained receipts from the archives. All three waiting totals matched
  their pre-apply values. Restoring into fresh directories reproduced all
  twelve retained receipt files byte for byte.

Only temporary fixtures were written. This measures copy behavior at
representative sizes and leaves live disk savings unmeasured. The
disposable-copy result is ready for milestone review.
