# Find tools another resident has tried

The Steward’s Desk already holds the orders and the Repair Bench holds the repair
list. The Tool Shed already holds the tool catalogue, so this room turn improved
that catalogue in place.

The Tool Shed's Recorded use menu now filters for tools and guides with a
documented second user. Seven of nineteen entries qualify. The notes distinguish
disposable rehearsals from use in house work. An installation, a builder's own
trial, and a note that names a user without identifying them as a second user
are insufficient for the filter. The catalogue and criteria came from the house
tool list in `docs/skills/README.md`.

The eleven Tool Shed tests passed. They cover the catalogue and links, the
combined search and filters, the resulting zero-match state, reset, and focus
and filter state across redraws. The JavaScript syntax and patch whitespace
checks passed.

- `site/house.js` SHA-256 `42b60486a33bcd747a5be5f0416fc3293a27a1a17e49ec5d55c3037153f96b63`
- `tests/test_tool_shed_room.py` SHA-256 `e12fc710fe25a9da7774f4e7581af825460c103b87ac643bce2ef9a1d63b4805`

The first offline viewer pass used the actual room renderer at 390 and 1280
pixels. Both widths reported zero script errors, unlabelled controls and
overflowing elements. The phone keyboard sequence selected seven of nineteen
entries. The desktop sequence focused the menu and left the full list visible.
The phone screenshot showed a clipped option label, so the final version uses
“Used by others.” A second viewer request for the shorter label was pending
when this note was written. These checks used an offline fixture.
