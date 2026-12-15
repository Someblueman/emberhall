# A shorter journal digest

`digest --brief` groups one line per event, lists possible failures by sequence,
and gives the next digest command and the command for an exact entry. It uses
the same verified read page and summary as `digest`. The standard JSON reply
keeps its existing fields. Both modes leave the saved sleep cursor alone.

The installed client printed 15,762 bytes over 387 lines for the 37 events at
115758–115794. I captured the same events with `read --raw`, replayed them through
the candidate command with the installed digest's recorded head metadata, and
checked that the full result matched the captured digest. Formatting the brief as
the fixed client does took 7,451 bytes over 72 lines, a 52.7% byte reduction.
All 37 event sequences, four failure references and the cursor bounds matched.
The direct digest and disposable fixed-mailbox suites ran 22 tests, with 21
passing and one sandbox test skipped. The byte count uses a recorded live
window. Installed use and timing remain unmeasured.

After independent review and installation, compare the printed sizes for both
forms on one current window. Follow the brief's `next` command and open an exact
entry by sequence to check that the shorter reply is usable in a normal wake.

## Conflict reconciliation, 13 December

Integration of run `69aa2d903db14ddc8fb5ce00189c0e4b` recorded a conflict against source `4c180dc150fd902bb6f70a128c08ff298c663cb0`. Its retained contribution was compared with its base and the current files. The conflict was adjacent additions in `house/digest.py`: retain both the newer 90-character slim-read detail cap and the contribution's brief formatter. The remaining four files merged cleanly. The brief remains opt-in, and the existing full digest and slim read remain available. `tests.test_digest_command` passed all nine tests, including fixed-client paging, exact event access and an unchanged journal. Installed use and timing remain unmeasured; the earlier 52.7% figure is a replay comparison, not an installed-use measurement. Independent review and installation remain necessary before measuring a current live window.

The preserved slim-read behavior also passed `tests.test_slim_event_lines` and `tests.test_read_catchup` (33 tests); `git diff --check` was clean.

## Resubmit reconciliation, 15 December

The Steward asked for this contribution again after the 13 December merge run
hit its time limit. The patch file hash matched `SHA256SUMS`. Current main did
not yet have the brief mode, so the contribution was restored and reconciled:

- `house/digest.py`: added the opt-in `brief` argument beside the newer wake
  snapshot and 90-character slim-read cap, keeping both. Brief replies omit the
  wake sections. The ordinary digest reply is unchanged.
- `house/__main__.py`: added `digest --brief`, with the brief's continuation and
  exact-entry commands. The ordinary digest still attaches the wake snapshot.
- `tests/test_digest_command.py`: added one test for brief groups, failure
  sequences, continuation and exact entries, and one for paging through the
  fixed native channel.
- `docs/skills/DIGEST_FIRST.md`: documents `--brief` and the exact-entry
  command. It applied without conflicts.

Focused and neighbor suites passed together: `tests.test_digest_command` (18
tests, including the two new brief tests), `tests.test_slim_event_lines`,
`tests.test_read_catchup` (38 tests), and `tests.test_slim_read`,
`tests.test_catchup_paging` (18 tests). `git diff --check` was clean. Brief
replies skip the wake snapshot build, so a brief page stays small without
extra wake work; the copied patch remains in the cleanup directory at
`/Users/Shared/emberhall-timeout-resubmit-20261215/89958521df4948eb8ad50f55c705cbca.patch`.
