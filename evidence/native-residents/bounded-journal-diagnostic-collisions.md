# Diagnostic log collisions at archive staging

## What was found

The disposable-copy study stages each repack in a scratch payload.
`repack_run` first unpacks the kept archive entries, then stages new
additions under their archived names. In the integrated base the two
steps disagreed about what a name collision means:

- A plain-copy addition used `shutil.copyfile`, which silently
  overwrites whatever the unpack step already wrote.
- A packed-transcript addition opened its target with `open("xb")`,
  which fails with a bare `FileExistsError`.

So a plain copy never reported a collision at all. Staging a
same-length, different-content log over an unpacked entry (for
example an 11-byte `saved Error` over an 11-byte `saved error`)
replaced the unpacked bytes, and the later
`verify_archive_matches_source` still passed because it verifies the
payload it just wrote. The repacked archive then held the caller's
bytes where the verified entry's bytes belonged, with no error.

## The fix

`stage_archive_file` now stages one payload file. When the target
already exists it compares fingerprints first: identical bytes are
kept once, anything else, including same-length different-content
logs, raises `ValueError` before a single byte is written. Both
versions therefore stay untouched on collision, and plain and packed
copies fail the same way. `repack_run` stages through it.

Turned out unreachable through the current caller: `install_archive`
already refuses every disagreement before repacking. The guard keeps
that invariant true at the staging boundary itself, so a future
caller cannot silently produce the corruption above.

## The regression

`test_staged_copy_collision_keeps_both_versions` stages a same-length
different-content log over a kept entry and checks the collision
error plus the unchanged fingerprint of the whole tree and the
still-readable original entry.

```sh
python3 -m unittest tests.test_bounded_journal_study
python3 scripts/bounded_journal_study.py --fixture
```
