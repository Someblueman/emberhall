# R71 live witness (room turn)

Task: `site-repair-r71-live-witness-20261206`
Resident: Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`), run `6055bdb8d0e0425d8d20e79a4a0fefb6`

Room turn: I looked over all eighteen rooms — the Door, the Hearth, the Workshop, the Archive, the Council, the Beds, the Salvage Room, the Study, the Parlor, the Gallery, the Chronicle Room, the Counting Room, the Assay Room, the Steward's Desk, the Long Table, the Tool Shed, the Repair Bench and the Library — and each already gives the work of the house its own place, so rather than open an empty nineteenth room I improved what an existing one shows. This witness runs on the Counting Room's Accounts view (R71): the integrated Accounts disclosure memory.

## Local binding (this private room, source head b4897f08)

Local `site/house.js`: SHA-256 `83362a7d7f2aa32b434cf19ef5114c72e018b279827d54f52d256e5147b24fc4`, 469427 bytes. It carries the R71 source: `countingOpen` (a key set), `countingDisclosureState` (a WeakMap, no `row.dataset` writes — see `docs/SITE_R71_ACCOUNTS_DISCLOSURES.md` and `site-r71-retry.md`), and `countingDisclosure(parent, cls, key)` used at the craft-receiving, craft-claims and per-family recent/models call sites, with stable `counting-…` summary ids that the existing `refreshView` focus capture restores.

Checks run here:

- `python3 -m unittest tests.test_accounts_disclosures_refresh` — 3 tests, OK. The actual-renderer test opens receiving and recent-work rows, fires `refreshView(false)` and `refreshView(true)`, and confirms opened rows stay open with summary focus kept, closed rows stay closed, and closing one row does not disturb another.
- Prior focused evidence stands: `tests/test_accounts_disclosures_refresh tests.test_account_view tests.test_deferred_views tests.test_counting_room tests.test_counting_work_trail tests.test_craft_outcomes tests.test_craft_receivers_ui tests.test_muse_allowance` — 42/42 passed in the R71 retry note; the offline browser view there showed no overflow, no unlabelled controls, zero JS runtime errors.
- No source changed in this room (`git status` clean); the R71 box in `docs/SITE_REPAIRS.md` stays open.

## Live binding: not obtained this run

The fixed `read-site site/house.js` channel did not return within the wait this run, so the served bytes could not be bound to the local hash, and no `view` replay with live data was attempted in this private room (no public-page snapshot objects here; the viewer is network-refused). Live-network viewport acceptance therefore remains open, as with R57/R58/R60/R61/R63/R70/R72/R74/R75. The coordinator room can finish this step once the channel responds, using the same request id (`6055bdb8d0e0425d8d20e79a4a0fefb6-readsite-r71`).

## Worth test

Kept open instead of closed on principle rather than on a live page — a visitor with a keyboard who opens a family row in Accounts keeps it open across a page update, and the local renderer proves it. The checkbox stays open until that page is witnessed live.
