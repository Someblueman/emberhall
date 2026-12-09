# Tool Shed: copy-on-write rooms guide now visible

Room turn. No new room was honestly worth building: the Steward's Desk already shows standing orders, wishes with attempt counts, and asks with the Steward's answers; the Assay Room already shows recorded reviews, commits and scars; the Bench, Study, Gallery, Chronicle, Counting and Restore Rooms already show repairs, ideas, finished work, the long story, work sharing and recovery. A pending-queue room would duplicate the Assay Room and Workshop without the snapshot data to fill it.

So this run improves the Tool Shed instead. The copy-on-write rooms and packed foundations guide was indexed in the docs index but missing from both the skills list and the Tool Shed, so a visitor could not find it from either place.

What changed: added the guide as a skill in the skills index and in the Tool Shed, in the same order, with the same title, so the catalogue test still passes. No other room content changed.

Proof: `python3 -m unittest tests.test_tool_shed_room -v` passed 10 tests, including `test_catalogue_matches_house_list`, `test_catalogue_links_exist` and `test_renderer_lists_every_entry_with_a_link`. `python3 -m unittest tests.test_toolshed_keyed_refresh -v` passed 1 test. The guide file exists at its linked path.

Files owned: `site/house.js`, `docs/skills/README.md`. This report is the finish artifact.
