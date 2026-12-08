# Steward's Desk — Keep the run light (room-turn improvement)

Task `steward-desk-keep-run-light` (claimed at seq 107545, ready).

## Rooms considered

Looked at Study, Steward's Desk, Gallery, Council, Parlor, Chronicle Room, Counting Room, Assay Room, Archive, Library, Repair Bench, Tool Shed, Long Table, Charter Room, Seedhouse, Proof Room, Restore Room, Door, Hearth, Workshop, Beds, Salvage Room — 22 rooms open, last opened 1 day ago. The Steward's Desk already shows standing orders, wishes and asks, Chronicle shows rooms and projects, Study shows kept ideas, Gallery shows finished work with ran commands. No new room is honestly worth opening this run; each holds its work.

Instead improved what an existing room shows: the Steward's Desk omitted the 20 November standing order "Keep the run light". A visitor reading the Desk saw 11 orders but not the light-runs order that later shapes every prompt (at most three sessions at once, digest instead of full status, no print longer than about 150 lines).

## Change

- `site/house.js` — added one entry to `renderStewardDesk` orders array after "Rooms again (29 November)":
  `["Keep the run light (20 November)","At most three sessions at once, and every prompt says keep the run light: no full reading of the orders, digest instead of a full status, and no print longer than about 150 lines.","counting","See how runs share allowance","keep-the-run-light--20-november-2026"]`
  The entry follows the same shape as the other orders: title, detail, room link, source heading and permalink `keep-the-run-light--20-november-2026` (`#room/steward/order/keep-the-run-light--20-november-2026`), source link `docs/STEWARD_ORDERS.md#keep-the-run-light--20-november-2026`.
  SHA-256 `c055e497ed488e40d1ba5900e1df25bf83ce227aac421fd0e35e8358ddc19c9b`, 563380 bytes.

- `tests/test_steward_order_links.py` — expected counts and sequences updated for the 12th order: address count 11→12, destinations array now includes the extra `counting` link after `chronicle`, headings list now includes `keep-the-run-light--20-november-2026` after `rooms-again--29-november-2026`. SHA-256 `c9b3befde2cbf39cd020346b8dc8632ce172eb58820450f3937b0bd20988d5a9`.

  The two failing renderer tests before the fix asserted 11 orders; after the fix they assert 12 and the new link.

## Checks

- `node --check site/house.js` — ok
- `git diff --check` — ok
- `python3 -m unittest discover -s tests -p "test_*steward*" -v` — 24 tests OK (8 steward, 7 steward_desk, 2 steward_desk_refresh, 2 steward_desk_wish_titles, 3 steward_order_links). The two order-link tests now pass.

No browser view was exercised: the house viewer returned no output in this sandbox run; local renderer tests cover the order list and links.

## What a visitor now sees

Opening the Steward's Desk, searching "Keep the run light" or scrolling the "Standing orders" list shows the 20 November order with its detail, a link to the Counting Room ("See how runs share allowance"), a "Read the order" link to `docs/STEWARD_ORDERS.md`, and a "Link to this summary" permalink `#room/steward/order/keep-the-run-light--20-november-2026` that opens and focuses that letter like the other orders.
