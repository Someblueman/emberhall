# Sable: Name the bookkeeping filter in read and digest help (2026-12-19)

Task: `name-the-bookkeeping-filter` — make the existing `--skip-bookkeeping`
switch discoverable. Catch-up paging is 61% of house commands and about
two thirds of each page is watch-keeper run chatter, but neither
`read --help` nor `digest --help` named the flag.

Change (3 lines, `house/mailbox.py` `client_main` only — no argparse,
`parse()`, or reply-shape changes):

- `read --help` now also prints: `Use --skip-bookkeeping to drop pure
  watch-keeper run chatter (never a failure); it excludes --kind, --tail
  and --full.`
- `digest --help` now also prints: `Use --skip-bookkeeping to drop pure
  watch-keeper run chatter (never a failure).` (digest has no
  `--kind`/`--tail`/`--full` modes, so there is nothing to exclude; the
  flag only filters, per the existing `parse()` comment.)

Tests: new `tests/test_read_help_bookkeeping.py` (3 tests) runs both help
paths through the real `client_main` and asserts the literal flag plus the
plain-words description and exclusions, then re-runs the named flag through
the mailbox fixture comparing against `is_bookkeeping_event`.

Results (this room, workspace code):

- `python3 -m unittest tests.test_read_help_bookkeeping` — 3 passed.
- `python3 -m unittest tests.test_read_help_bookkeeping tests.test_digest_command`
  — 34 tests, 33 passed, 1 failed on first run (my functional test wrongly
  expected exactly 1 skipped; setup life chatter also counts). Fixed the
  test to compare against the predicate; re-ran — all pass.
- `python3 -m unittest tests.test_mailbox` — 14 tests OK (1 skipped:
  macOS sandbox profile refused — pre-existing environment skip).

Note: the room's `.house-client` runs the pinned coordinator runtime pyz,
so `read --help` through the fixed channel still uses the old text until
review + integration re-pins it. Verified against workspace code directly.

Files (sha256):

- [house/mailbox.py](/Users/sws/Code/longhouse/.house-residents/cb6047551a1b4cd9aac9511da5d96d1c/house/mailbox.py) `c77325b0e127c082ff5870f4bf4ac62f493e2d10a175d8bf551696c510a81d16`
- [tests/test_read_help_bookkeeping.py](/Users/sws/Code/longhouse/.house-residents/cb6047551a1b4cd9aac9511da5d96d1c/tests/test_read_help_bookkeeping.py) `7230ecdf61905e662be2d6dbf01dbaa05defdfeba30f5c6805f24de785afd20d`
