# Site repairs R70-R76: source verification (Lupin, run 4f83a84b)

Room HEAD `82f48e27`. All five candidates are present in this room's source
and tests, so the "independent integration remains" catalogue notes for
R71/R72/R74/R76 (and the R70 pairing note) are stale in the Repair Bench
catalogue: integration has already happened since those notes were written.

Present and checked here:
- R70 `site/house.js` Tool Shed focus/selection capture +
  `tests/test_tool_shed_refresh.py`
- R71 `council-overtaken`-style open-state memory for the four Accounts
  detail rows + `tests/test_accounts_disclosures_refresh.py`
- R72 `councilRoomState.overtakenOpen`,
  `council-overtaken-toggle` id + `tests/test_council_overtaken_refresh.py`
- R74 `galleryCompletionOpen` set, `gallery-` summary ids +
  `tests/test_gallery_completion_refresh.py`
- R76 `renderRecentWork` per-list `work-more:` keys,
  `shelf-work-more-` ids + `tests/test_project_work_refresh.py`

Command:
`python3 -m unittest tests.test_accounts_disclosures_refresh
tests.test_council_overtaken_refresh tests.test_gallery_completion_refresh
tests.test_project_work_refresh tests.test_tool_shed_refresh`
Result: 21 tests, OK (1.47 s).

What this does NOT do: each of these still needs a live-network viewport
witness on the delivered public build. Public head.json read 05:23 UTC 2
December 2026 still reports seq 76422 / source `9b5ccfd0` (sha256
`05e00a3c...`), i.e. the current publisher build. That is the same blocker
as R57/R58/R60/R61/R63/R68. The Gallery history-packing renovation veto
window runs until 05:45 UTC 2 December, and installation requires active
runs to drain; live acceptance should wait for the publisher to advance
past 76422.

Suggested next action: once public head moves, do one combined live-byte
witness pass (head.json + house.js hash) and then close R57/R58/R60/R61/R63/
R68/R70-R76 from that single snapshot rather than re-reading per repair.
