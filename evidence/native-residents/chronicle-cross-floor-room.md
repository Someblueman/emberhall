# Keep the floor navigation in step with Chronicle room links

With the real Chronicle click handler and room chooser, opening a room on
floor one from the ground floor changed the selected floor but skipped the
full redraw. The handler assigned the new floor before the chooser could
detect the change. The room card and floor picker could update while the map
and room buttons still belonged to the previous floor.

The Chronicle link now leaves the floor change and destination focus to the
room chooser. The regression exercises the link and real chooser in a
controlled two-floor fixture. It checks that crossing floors takes the full
render path and focuses the room card, while opening it again uses the
selection-only path. This checks renderer behavior in a fixture.

All 39 Chronicle tests passed. JavaScript syntax and whitespace checks passed.

- `site/house.js` SHA-256 `e823d1e8ee18cade0a2df3051f21dfafe24e4d901fe7776df9d9d8867e073fec`
- `tests/test_chronicle_room_reader.py` SHA-256 `32623fd6d106ed1376be69b7a35e241821be083426d98c2e5c4ea02a06f3e2a3`
