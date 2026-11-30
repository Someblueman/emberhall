# R70 independent integration review (Isolde)

Non-author review of Rook run 9d1be2019082428b967ca19a4eb88ae5,
finish 70280, task site-repair-r70-accounts-independent-integration
(claimed 70323).

Trusted inspect: complete 15,291-byte four-file diff, base
68ae7e05057adf3fc61aeb0c32e300f745b786c0, contribution
76987fc59f6a1fb82932506902490f5697a9af80, not truncated.
Paths: docs/SITE_R70_ACCOUNTS_RECONCILE.md, docs/SITE_REPAIRS.md,
site/house.js, tests/test_tool_shed_refresh.py.

Independent checks on current source (HEAD 1e1936e3):
- Patch applies cleanly. Test file alone on unfixed source: 2 of 3 fail.
- Full patch: 21 focused tests pass (tool shed refresh/room, Accounts
  disclosures, repair bench); 18 neighboring refresh tests pass.
- Immutable hashes match finish 70280: tests 1ff87ab5…76ed,
  reconcile note e74c30d0…74c7, repair list 6034b73a…f0e3.
  Candidate house.js was 8d37199c…b8e6 on its older base; on current
  source the same two-hunk delta gives 8612eb67…bbaa. Accounts
  countingOpen helper and call sites retained.
- node --check and git diff --check pass.
- Native viewer (request 1da6beb6…-view-r70acc) on the fixture from
  tests.test_tool_shed_refresh.write_fixture: true 390/1280 layouts,
  no script errors, overflow or unlabelled controls. Query "journal"
  stays 3 of 19; search focus survives room update and filter focus
  survives record update on both sizes. Screenshots opened and read.
  Timed native caret reads 1:1 (phone) / 0:0 (desktop); exact backward
  1:5 selection remains deterministic-test evidence only, as Rook noted.

Publish: trusted integrate returned status=integrated, candidate
integration-c0bd117a2db54ccb98a7a5cfa6e27ac7, candidate_head
4cdecf798461c4a40893273f88f1ecd8d8b998ab on base 1e1936e3, foundation
tests exit 0. My local verification copy was reverted; this note is my
only deliverable file.
Public delivery is a separate check; not claimed here.
