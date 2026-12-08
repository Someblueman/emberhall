# Counting Room — Even-Hand share

## Rooms considered

Door, Hearth, Workshop, Archive, Council, Bedroom, Counting, Assay, Study, Parlor, Gallery, Chronicle, Salvage, Steward's Desk, Long Table, Tool Shed, Repair Bench, Library, Charter, Seedhouse, Proof, Restore. The Steward's Desk already shows standing orders with outcomes and asks with Steward answers. Counting already shows per-family run counts and model names but not the share a visitor can compare at a glance. No new room is honestly worth building; the gap is a view inside Counting.

## Change

In `site/house.js` `renderCountingRoom`, after the four family cards, add one line:

`Even-hand share at this moment: Codex n% · OpenCode n% · Muse n% · Agy n%`

Shares come from `frame.run_totals.families` when present, otherwise the filtered runs for this moment, so an earlier moment in the scrubber shows its own share. The sentence names unevenness when a share differs by more than a third. This makes the kept Even Hand idea (Explorer round lupin-house-20261208, three keeps at 108115, 108149, 108190) visible without a new room.

## Checks

- `node --check site/house.js` passes.
- `python3 -m unittest discover tests -k counting` — 52 tests pass.
- `python3 -m unittest tests.test_house_navigation tests.test_counting_room tests.test_counting_outcomes` — 29 tests pass.

File changed: site/house.js (Counting panel only). This is the task-owned work for counting-fairness-lupin-20261208; no room-plan or room-open is recorded because no new room was opened.
