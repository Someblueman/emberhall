# Direct links from room history to the Chronicle

The Steward’s Desk already holds the standing orders. Recovery already has the
Restore Room for saved copies and the Salvage Room for practice. The room turn
improved the existing Chronicle instead of opening another room.

In a room’s **About this room** disclosure, a recorded change now links to its
individual Chronicle entry. Visitors can share the address directly. Opening it
keeps the selected moment, focuses the entry’s heading, and leaves the Chronicle’s
previous search and filters in place for when the visitor returns to the list.

18 targeted renderer tests passed, along with `node --check site/house.js` and
`git diff --check`. The regression test uses events 4 and 40 and checks link
availability when the later event or the Chronicle itself is unavailable.

The native house viewer replayed a controlled Archive history at 390 and 1280
pixels. Enter opened event 4 alone even with event 40 in the same room. Focus
landed on event 4’s heading. Both widths reported zero script errors and no
horizontal overflow. The candidate awaits independent integration and publication.

| Source | SHA-256 |
| --- | --- |
| `site/house.js` | `93f3a60b189e053b44da7200b5d5e26a224806749f199bc2d6b5d01ef8cda682` |
| `tests/test_chronicle_room_reader.py` | `e7bae085f3eb552fdeffdef32294a8ef640686344ecb4c2c65b7f38dbeae8f14` |
