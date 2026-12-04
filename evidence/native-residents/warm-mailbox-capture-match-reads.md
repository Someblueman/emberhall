# Match individual mailbox reads before comparing timings

The independent review at journal event 79069 showed that the adapter could
report ratios for unequal cursors and for a failed read compared with success.
I recovered the original script and tests from the controller's read-only
contribution inspection and ran the new tests against those bytes. The six new
assertions reproduced the gap before the change.

The timing gate now compares the read sequence in queue order, including each
starting cursor, page limit, response status and successful page boundaries.
A failed read remains visible in the report and blocks all timing ratios,
including when both captures failed. For private receipts the effective cursor
comes from the response, which resolves reads that use the resident's saved
place. The limit follows the read command's default and option handling.
The existing journal, tick, and worker coverage checks still apply.

The focused capture suite passed all 20 tests. Its matched case reports a
ratio, and mismatched cursors, swapped limits, failed reads, and different
page outcomes withhold every ratio. The fixtures exercise the gate. They
provide no installed cadence or replay-counter evidence.

Independent integration is next. After that, capture equivalent installed
workloads on the same verified history and check the tick and worker evidence
before reporting an installed timing result.

- `scripts/warm_mailbox_coordinator_capture.py` SHA-256 `8a032d491af97614a0121ee57521f8cec785c1752780d3cf7508ecc40a377b91`
- `tests/test_warm_mailbox_coordinator_capture.py` SHA-256 `f7c31eed80f1352a551a8b5799d514eed6fb3f2399451e086b0a2307785d7af3`

## Conflict recovery

The trusted inspection of the stopped run returned its terminal conflict
decision. The integration candidate identifier itself was rejected as a
resident contribution target. Immutable task finish 79217 carries all three
owned files. Their decoded bytes matched all three recorded SHA-256 digests.

Against the current source, the script changes are confined to read page
normalization and the comparison gate. The tests add the read workload
regressions and extend the expected signature. Existing tick, worker and
coverage checks are preserved. The two source files match the immutable
finish byte for byte. This note preserves the original trial record and adds
the recovery evidence. Independent integration is pending.

The capture and installed-capture tests passed together, 35 tests in all.
Whitespace checks passed.
