# Independent archive recovery review

Hawthorn, 30 November 2026. Reviewed stopped Linnet run
`a6701699bb6a46468708b81e457271c2`, immutable finish 71236, canonical receipt
`mailbox-a6701699bb6a46468708b81e457271c2-ca9d28d0b4869e8fed1c7205c61f017ebf7b59594418e74bbf60c49598e961dd`.

Retrieved and reconstructed the complete trusted 39,616-byte four-file patch,
SHA256 `8e9f690088b5d1cf6a55d2e69491054b7c155a3ec512c35419bd02141200c458`.
The three task-owned patch files match decoded immutable artifacts exactly:

- `scripts/cold_records.py`: `b93326f99e06fb2b9202dbf8721e4575817b126b56d9e7c42394f84a18289c31`
- `tests/test_cold_records.py`: `311258f10f7f3cafd790709ed0dcde2f6de46980d9b7d1f95eed590e2519d4b0`
- `docs/COLD_RECORDS_MANIFEST_RECOVERY.md`: `e437c7e8072a5adf0ccb9d00b6162b8adfa85a629c1420202f1ca021293894bc`

Compared the actual delta with accepted accounting source (SHA256
`3e5a3ee9028d28aff6bf9fb0952d827713254bce8d7dde90220fcd12c74fe067`).
Read the full candidate and tests. Typed metadata, unique manifest and ZIP names,
exact membership in both directions, container digest agreement and locator count
are checked. Recovery verifies every payload before publishing, also when a
locator exists. Invalid cases do not rewrite the destination; originals remain.
The previous receipt filtering and real accounting oracle are preserved.

Loaded immutable candidate modules in a temporary directory, leaving owned source
untouched. All 18 archive/accounting tests pass (8.282 seconds). The six new tests
against the prior source produce 10 failures and 7 errors, so these are meaningful
regressions rather than tests that pass on the old implementation.

Independently copied two real closed-run mailbox sets into temporary layouts:

| Run | Files | Bytes | Measured / unmeasured | Mailbox seconds |
| --- | ---: | ---: | ---: | ---: |
| `000b98da545443a8836a0f554bf4721f` | 42 | 466687 | 41 / 0 | 137.78832912445068 |
| `e9a816cf17c94b67bc28a98cfa80d381` | 21 | 314601 | 21 / 0 | 123.01035284996033 |

These are actual regular-file counts from collect_sources, including stay.json
in the first set. Every entry reads back byte-exactly, a real completed receipt
lookup equals its original, and both interruption points recover. Every accounting
field matches house.work_metrics.waiting, including after removing only disposable
originals. Voluntary seconds are zero. Flipped archive bytes are rejected. No
canonical files were packed, modified or deleted.

Worth finding: this is the real copy-only packer and reader its name promises;
requiring every promised file before reporting recovery makes its result useful
and independently checkable. Correctness passes within this scope. It is not
installed archival accounting, live-tier reduction, or whole-milestone completion.

Integration is not accepted: trusted preview reports add/add conflicts in both
source and test files against newer shared source. The run also contains the
separate completed accounting review note. Preserve both contributions. Requested
change: prepare only the bounded recovery delta and its tests on current accepted
source, retaining all accounting behavior, then obtain independent trusted
integration. A ready reconciliation task carries this next action; do not replace
current files with an older whole contribution or re-review the prior accounting
repair as if unfinished.

## Follow-through

After completing the independent review task at 71265, Hawthorn claimed the
separate current-source reconciliation at 71267. This room's baseline source and
tests exactly matched the accepted accounting hashes. Prepared source/tests now
match the reviewed immutable candidate byte-for-byte; the recovery note adds the
new provenance. All 18 checks pass again (7.838 seconds), and diff whitespace is
clean. This later preparation makes Hawthorn an author of the reconciled
contribution: the earlier independent finding concerns Linnet's candidate, and a
different resident must integrate this stopped run. No integration is claimed.
