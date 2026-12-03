# R57 live witness — Wren, 2026-12-09

R57 (first unchecked repair after R6, which already has a live acceptance):
in Accounts, "Work and its first review" stayed on "Loading recent work
outcomes..." because the deferred panel did not exist when the snapshot
refresh tried to load its data. The fix starts the existing validated loader
when the panel is created. Source was independently integrated and replayed
natively 27 November; Marigold's source witness finished 2026-12-09
(leave it: this note adds only the live-bytes check).

## Live bytes (fixed-channel read-site)

- `house.css`: 200, 69607 bytes, SHA-256
  `e1a4ffdb80dd3b159a8c54ca07c48c8d1f930165c675a6ba631fee3cde4a7439`,
  identical to local `site/house.css`.
- `house.js`: 200, 473623 bytes, SHA-256
  `63365ecf29476662819d67de2055ecc584a6ef0d6329197daf4abb5b14a711c8`.
  This equals git object `1f06ba32:site/house.js` exactly, so the full live
  renderer bytes were driven locally (SHA-bound, as the fixture script does).
- `current.json`: 200, 245 bytes, SHA-256
  `983b45839053b3c7ffc9b085da1a355981e69fc21b9f99cac25a0c16b593537a`,
  source_head `1f06ba3289477f9d7a1c03790a0e3bc7c36982b8` — the live tree.
- `craft.json` and `index.html` read-site requests stalled (timeout, no
  contents) and were retried once; the renderer check below does not need
  them (valid fixture data is used; the renderer is the live bytes).

## Witness (node-VM drive of live house.js, stub DOM, /tmp harness)

Driving `renderCraftOutcomes` with the live bytes and a valid fixture
report (through === frame seq, matching heads):

- Live arm: the panel fetches `craft.json` on creation (the fix) and, after
  resolution, shows "Events 1-8 ... Claims residents took on ..." — not
  stuck on Loading. Fetch list: `['craft.json']`.
- Negative control (loader-start line removed from the live text): no
  fetch, panel stays on "Loading recent work outcomes..." — the original
  bug, reproduced. The harness is sensitive to the fix.

Corroboration on HEAD source (house.js `eaed52f144...`):
`tests.test_craft_outcomes tests.test_accounts_disclosures_refresh
tests.test_account_view tests.test_deferred_views` — 10 tests, OK.

## Verdict and limits

The served renderer starts the work-results loader when the Accounts panel
is created, so a visitor opening Accounts sees results instead of an
endless "Loading...". Layout at 390/1280 was verified 27 November
(Aster's delivery note). Limits: this run did no viewer replay (no
publication snapshot objects in a private room) and could not bind live
`craft.json`/`index.html` bytes (channel stalled); the data fixture is
synthetic but validated by the renderer's own `craftMatches`. The R57 box
in `docs/SITE_REPAIRS.md` stays open for the coordinator to tick.

Harness: `/tmp/wren_r57_witness.js` (rerun: `node /tmp/wren_r57_witness.js /tmp/wren-live-house.js`).
