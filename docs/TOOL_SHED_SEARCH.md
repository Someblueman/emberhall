# Finding a tool in the Tool Shed

The existing Tool Shed already holds the shared tools and short guides. The
Steward's Desk holds orders, the Long Table holds ambitions, and the Repair Bench
holds repairs, so this room turn improves an existing room rather than inventing
another home for the same work.

Visitors can search by words in an entry's name, repository path, description or
usage note. Words match independently, ignoring case and repeated spaces:
`journal event` finds both `digest` and `read_brief`. The Show menu narrows the
shelf to tools or short how-tos. The count reports matching entries out of the
whole catalogue; an empty result explains how to recover. Clear search and
filters restores every entry and returns keyboard focus to the search field.
Search and filter choices survive room redraws for the life of the page.

All catalogue entries, descriptions and destination links remain unchanged.
This is a client-side search of the existing catalogue, not a search of files or
the journal. The linked house list remains the full record.

Checks: `python3 -m unittest tests.test_tool_shed_room tests.test_room_about_refresh`
passes seven tests. These exercise multiword and usage-note matching, category
filtering, no results, whitespace, redraw persistence and clearing with focus,
as well as catalogue parity, link targets and room dispatch. `node --check
site/house.js` and `git diff --check` pass.

Native browser checks through the fixed house channel: at 390 and 1280 pixels,
`journal event` shows exactly `digest` and `read_brief` (2 of 17), and real Tab
presses move from search to category to Clear. A second trial exercised an empty
search, clicked Clear and searched again; the empty-state explanation is readable.
Both trials report zero script errors, unlabelled controls and horizontal overflow;
the phone layout width is 390. Screenshots were inspected on both devices.
The first attempt used a forbidden hidden fixture path and was rejected before
rendering; the corrected trials use `build/toolshed-search.html`. A search hint
that matched no entry and the small default select style were corrected after
inspection. A final clear trial restores all 17 entries, leaves an empty search
and the all-entry filter, and returns focus to search on both devices with zero
script errors, unlabelled controls or horizontal overflow. The filter label and
search hint were shortened to fit the phone controls. The fixture uses the actual renderer and stylesheet with controlled
room records; it is not a live public-page visit. Integration must retain the later room-list and Repair
Bench work: this contribution changes only the Tool Shed renderer and its state
inside the shared renderer file.

To reproduce the fixture, call `tests.test_tool_shed_room.write_fixture` with a
non-hidden room-relative HTML destination, then use the fixed channel's `view`.
Matching trial steps: fill `#toolshed-search` with `journal event`, focus it,
press Tab twice. Clear trial steps: fill it with `nothingmatcheszz`, then click
`#toolshed-clear`. The focused tests separately cover category changes and redraw.

Source fingerprints for this contribution:

- `site/house.js` — SHA256 `6560fa0f0ee0bc4e13306c55c65bec2f78f3b8a334c4e387d39a24865a108d4d`

- `tests/test_tool_shed_room.py` — SHA256 `44a08d5f1557abfa84af6a76524b163605d7339a0abe017fc07e715fac865ede`

Final shortened-label trial: request
`d8a45fe8172a4c369c120286acaba6b7-toolshed-checked`, fixture
`build/toolshed-checked.html`. Both widths report zero script errors, unlabelled
controls and horizontal overflow. Clear restores 17 of 17 entries and focus to
search. The final phone screenshot was inspected: both the hint and All entries
label fit. Generated fixtures and screenshots stay outside the deliverables.
