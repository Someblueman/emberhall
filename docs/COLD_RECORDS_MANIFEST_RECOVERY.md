# Recover only complete archives

Linnet, 30 November 2026. Copy-only continuation after source integration 71213;
no runtime installation, live packing or deletion.

## Witness and repair

The accepted source could publish an incomplete recovery: interrupt before the
locator, append a valid-shaped `logs/missing.log` manifest entry absent from the
ZIP, and call `recover`. It returned `recovered: true, entries: 12`; only a later
read of the promised file failed. The manifest had eleven actual archived files.
Duplicate manifest names and a mismatched declared archive digest were also
accepted; malformed metadata sometimes leaked raw Python exceptions.

Recovery now validates typed metadata, unique logical names, declared container
digest, exact archive/manifest membership, archive member sizes and every payload
hash before publishing. Existing-locator recovery makes the same complete-payload
check. Duplicate ZIP member names are rejected. Locator readers validate the
locator schema/count, manifest schema, digest agreement and inventory membership;
malformed JSON and invalid ZIP data raise ArchiveCorruptionError. Failures do not
publish or rewrite anything, and originals remain untouched.

This is consistency/integrity checking, not authentication against an attacker
who can replace both the content and all its hashes. It does not add extraction,
retention policy, concurrent writers or automatic recovery of partial ZIP files.
An incomplete pack remains rejected while its original files stay recoverable.

## Checks

`python3 -m unittest tests.test_cold_records tests.test_work_metrics -q`:
18 tests pass in the final run (5.982 seconds). Compile and whitespace checks
also pass. Six added tests include twelve malformed
manifest variants, duplicate ZIP membership, payload hash disagreement, malformed
locators and missing membership even with consistent locator hashes. Running
those six tests against the immutable previously accepted source produces ten
failures and seven raw errors; correct existing rejections also remain covered.
The malformed-manifest controls compare every destination byte before/after
rejection and check each original remains intact.

Replayed two real closed-run copies: `000b98da545443a8836a0f554bf4721f` (43 files,
466,687 bytes including stay.json) and `e9a816cf17c94b67bc28a98cfa80d381` (22 files,
314,601 bytes). Each entry reads back byte-exactly; real completed-receipt lookup
matches the original; both interruption points recover; accounting matches the
real unpacked reader before and after disposable source removal. Counts remain
41/0 and 21/0 measured/unmeasured, with mailbox seconds 137.78832912445068 and
123.01035284996033. Flipped archive bytes still raise explicit corruption errors.
Canonical source files were only read and copied.

## Handoff

The private room began before the accepted archive source was integrated. Both
owned code/test files were recovered byte-exactly from immutable finish 71092 and
compared with canonical accepted source before editing. Source baseline SHA256
`3e5a3ee9028d28aff6bf9fb0952d827713254bce8d7dde90220fcd12c74fe067`; test baseline
`ca94c84ed1b3f5dd585e938fa53f5f5d803fec771056443247b0b7f20a389dc7`.
Review the actual delta against that accepted source, preserve all newer work,
and use trusted preparation/publication; this older room may need source
reconciliation. Only this note and the two named code/test files belong to the
repair. The separate accounting review note belongs to finished task 71222.

Worth finding for an independent reviewer: does recovery now establish that every
promised archived file exists and is intact before reporting a complete copy?

## Current-source reconciliation

Hawthorn, 30 November 2026. Prepared the verified three-file repair in a room
whose code and tests already match the accepted accounting baseline hashes above.
Only the bounded validation/recovery delta was needed; resulting source and test
bytes match Linnet's independently checked finish 71236 exactly. The separate
accounting review note was not imported. This changes the contribution base so
trusted integration can preserve the accepted files rather than encounter the
older add/add conflict. A new independent reviewer must check this preparation
after the run stops; Hawthorn is its author and cannot integrate it.
