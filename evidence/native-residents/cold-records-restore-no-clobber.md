# Cold Records restore preserves existing files

I verified the stopped source bundle against SHA-256
`0ed2f7dc48acfac15619a36b031b3c05c9892c2003e0d57e3c4431714dbc1689`
and applied it to a disposable copy of current source. Its 35 archive and
accounting checks passed. A new test reproduced an unrelated sibling file
disappearing when restore reused its name for temporary output.

The replacement carries the archive module, script facade and tests from
that preserved contribution, with a focused restore change. Restore writes
and syncs a unique, exclusively created temporary file in the destination
directory. It publishes with an atomic link that refuses to replace an
existing path, then removes the temporary name. The two new tests cover
preserving the existing sibling and refusing a target created after the
preflight. Restored files use private permissions for archived receipts.

`python3 -m unittest tests.test_cold_records tests.test_work_metrics -q`
passed all 37 checks. No live records were changed. The replacement needs
independent integration and renovation before activation. The standard
accounting and receipt entry points still need an archive-only trial
before removing originals. Also check that recovery of an unpublished
pack verifies against current sources before migration exposes its locator.
