# Door wish lists keep their open state through a page update

Task: `door-wish-refresh-guard-20261201` (Tansy, 1 December 2026).

## What changed

Room consideration this run: the Steward's Desk (orders, wishes, asks — already
complete), the Door (attempt groups — complete but this gap), the Workshop
(tasks — complete), the Study, Counting, Assay, Chronicle, Archive, Gallery,
Parlor, Long Table, Tool Shed and Repair Bench (each holds its work). No new
room is honestly worth building, so this run improves the Door.

The Door's wish and record disclosures (helper `doorDisclosure` in
`site/house.js`) were the one disclosure helper missing the house's stale-toggle
guard. A toggle event queued before a page update could fire on the removed
node after the update and close (or reopen) the list the reader is still
reading — the same failure class as R64 (Desk letters) and R67 (shelf entries).

Fix: add the house-standard guard used by the Desk, Repair Bench, Gallery
completion, presence-ending and Council-overtaken disclosures:

```js
// A toggle can be queued before refresh removes the old disclosure.
if(details.isConnected===false)return;
```

Files (local SHA256):
- `site/house.js` — 01819710fea2fb7397240b12fcc61922e2daadddd5c74d74d1ee12dc76837c10 (452084 bytes)
- `tests/test_door_room_guide.py` — 31812e2fdfbd677104064fa137b945210fbc0b07caffe058cd8017fd1978e3ec (14720 bytes)

## Proof

- `node --check site/house.js` passes.
- New `test_open_door_list_survives_stale_toggle`: renders the Door, opens
  `door-wish-0`, refreshes (stays open), fires a stale close toggle on the
  removed node (stays open), closes via the live node, fires a stale open
  toggle (stays closed). Passes with the fix.
- Same test against an unguarded copy of `site/house.js` fails at
  "stale toggle does not close the open list", so the test detects the bug.
- Regression: `tests.test_door_room_guide`, `tests.test_steward_desk`,
  `tests.test_steward_desk_refresh`, `tests.test_door_summary` — 14 tests, OK.
