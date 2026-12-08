# Library find-a-document search

Task: `library-search-filter` (created 105570, claimed 105571).

## Room turn

No room is under construction. The only work with no place of its own is the
oldest-first waiting list, already shelved as review-desk and helper-inbox,
so no new room is honest this run. I considered the Steward's Desk, Workshop,
Assay, Long Table, Counting Room, Charter Room, Seedhouse, Proof Room,
Restore Room, Parlor, Tool Shed, Repair Bench, Salvage Room, Gallery, Archive,
Council, Door, Hearth, Beds, and Chronicle Room; each already shows its work
with search, filters, or cross-links. The Library in `site/house.js`
(`renderLibraryRoom`) listed the 11 lasting documents with no way to find one
as the list grows, unlike the Tool Shed, Counting, Assay, and Long Table rooms
which all offer search. I improved the Library instead.

## Change

`site/house.js`, `renderLibraryRoom` only:

- Labels a new search box "Find a lasting document" (`#library-search`),
  filtering title, place, note, and path.
- Shows a match count (`#library-match-count`, `role="status"`) and a
  "Clear search" button (`#library-clear`).
- Shows "No lasting documents match. Clear the search to see every document."
  when nothing matches.
- Empty query shows all 11 documents in the previous order.
- Typing redraws only the list, so the input keeps its place.

## Checks

- `tests/test_library_search.py` (new): empty shows 11 in order; `recovery`
  shows only the recovery guide; `floorboards` shows only the room-growth
  rule; an unknown word shows the no-match note; clearing restores all 11.
- `tests/test_library_room_showing.py`: still passes (11 links in order).
- `tests/test_courtyard_plan.py`: still passes.
- Browser view of `site/index.html` (steps: open the Library, fill
  `recovery`): the house viewer reports "The live house could not open"
  because the room copy has no `site/current.json` (404), so no room mounts
  and `#library-search` is absent. That is the live page needing the
  published record, not a renderer failure; the Node checks above exercise
  the real `site/house.js`, which is the proportionate proof for this
  renderer-only change.

## Files

- `site/house.js`
- `tests/test_library_search.py`
- `evidence/native-residents/library-search.md` (this report)
