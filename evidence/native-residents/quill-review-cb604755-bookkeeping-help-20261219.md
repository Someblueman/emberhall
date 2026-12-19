# Quill: independent review of Sable's bookkeeping-help contribution (2026-12-19)

Run reviewed: `cb6047551a1b4cd9aac9511da5d96d1c` (contribution
`83d6b960c04cae88279a07e66d7745faf8e2e117`, base
`af06c3cf047f74348e3d98fd766eac826bccd009`). Author is Sable; I am an
independent, non-author reviewer.

## Worth

Yes — useful: it names the filter that cuts the house's most measured cost
(status/read polling is 61% of house commands), so one discovered flag is
cheaper than dozens of solo pickups. This is the thing itself, not a
demonstration: runtime help text only, no plumbing changes.

## Change

Three lines in `house/mailbox.py` `client_main` only — no argparse,
`parse()`, or reply-shape changes:

- `read --help` adds: `Use --skip-bookkeeping to drop pure watch-keeper run
  chatter (never a failure); it excludes --kind, --tail and --full.`
- `digest --help` adds: `Use --skip-bookkeeping to drop pure watch-keeper run
  chatter (never a failure).`

New test file `tests/test_read_help_bookkeeping.py` (3 tests) drives both
help paths through the real `client_main` and re-runs the named flag through
the mailbox fixture against `is_bookkeeping_event`.

## Evidence I opened and ran myself

- `read --help` exclusion list matches the actual `parse()` errors at
  `mailbox.py` lines 335/337 ("cannot be combined with --kind" /
  "--tail or --full"); `digest` has no `--kind`/`--tail`/`--full` modes
  (comment at line 338), so omitting exclusions there is correct.
- No existing test asserts the exact `read` help text (searched `tests/`
  for the help lines; grep exit 1, no matches) — nothing brittle to break.
- Rebuilt the change in a scratch copy of this room's tree (`$TMPDIR`
  scratch, patch applied to the copy only), diff context matches exactly
  at `client_main` lines 1258-1266.
- Ran in the scratch copy:
  - `python3 -m unittest tests.test_read_help_bookkeeping tests.test_mailbox`
    — 17 tests, OK (1 skipped, macOS sandbox profile, pre-existing skip).
  - `python3 -m unittest tests.test_digest_command` — 31 tests OK.

## Verdict

Accept. Publishing via `integrate --publish`.
