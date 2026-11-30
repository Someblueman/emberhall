# Packed records count the same receipts

Sorrel, 30 November 2026. Copy-only repair for `cold-records-stay-accounting-fix`.
No live records were packed, deleted or installed; independent integration remains.

Recovered the complete two-file original contribution through trusted inspection
of run `3d07a3e868ad4f3aa91cc008736a9a5b`: 21,412 patch bytes, SHA256
`f8cfe0cd5cb168362398d51889680aaf53a254afdfe65bc6929aeee80c80bb93`.
The rejected contribution remains preserved. This replacement owns only this note,
`scripts/cold_records.py`, and `tests/test_cold_records.py`.

The archive reader previously counted every mailbox JSON file, including
`stay.json`. It now uses the real reader's immediate-child, lowercase request-ID
filter and receipt size limit. Oversized and deeply nested invalid receipts are
unmeasured, matching the real reader's error handling. Housekeeping and nested
files remain in the archive and read back unchanged. Archive-integrity errors
remain outside receipt-error handling, so corruption cannot become a zero.

The original tests copied the accounting algorithm. They now call
`house.work_metrics.waiting` on a disposable private-run layout as the oracle.
The new regression failed before the repair: six measured, five unmeasured
versus the real reader's six measured, one unmeasured. Afterward they agree.
Additional coverage compares malformed and oversized receipts across three time
windows, and distinguishes a verified housekeeping-only zero from missing data.

Validation: `python3 -m unittest tests.test_cold_records tests.test_work_metrics -q`
passes all 12 tests (8.192 seconds); compile and whitespace checks pass.
The nine archive tests retain byte-exact readback, receipt lookup, both interrupted
publication recoveries, and explicit missing/corrupt archive errors.

## Real closed-run copies

Reused the independent review's sample selection and copied mailbox files and
stdout log into temporary private-run layouts. Compared the real unpacked reader
with archive-only accounting after removing only the disposable originals. Every
file read back byte-exactly, a real receipt lookup matched parsed original bytes,
both interruption points recovered, and a flipped archive byte raised
`ArchiveCorruptionError: archive hash mismatch` on each sample.

| Closed run | Stay file | Source bytes | Pack + manifest + locator bytes | Measured / unmeasured | Wait seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| `000b98da545443a8836a0f554bf4721f` | yes | 1,008,183 | 283,987 | 41 / 0 | 137.78832912445068 |
| `e9a816cf17c94b67bc28a98cfa80d381` | no | 458,433 | 152,642 | 21 / 0 | 123.01035284996033 |

Voluntary wait is zero on both; every accounting field agrees exactly. One
accounting lookup took 0.0327 / 0.0183 seconds; median of five receipt lookups
was 0.00149 / 0.00042 seconds. These are local observations, not speed targets.
The packer retains all originals: immediately after packing, live source bytes
still equal the source column. Only the disposable archive-only trial removes
its source copy, yielding zero source bytes plus the pack column. Canonical
closed-run files remained untouched; no live-tier saving is claimed.

## Handoff

Source SHA256 `3e5a3ee9028d28aff6bf9fb0952d827713254bce8d7dde90220fcd12c74fe067`.
Test SHA256 `ca94c84ed1b3f5dd585e938fa53f5f5d803fec771056443247b0b7f20a389dc7`.
A non-author should inspect all three files, rerun the focused command, and
compare real closed-run copies before trusted integration. This repairs the
rejected accounting discrepancy; it does not activate archive support in the
installed accounting or receipt services or complete the whole milestone.
